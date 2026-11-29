"""The Linux part of Franca's installer (story E01-011). It runs as root inside the Franca WSL distribution, started by
Install-Franca.ps1 on Windows, and can be run again: secrets that were made before are kept.

The steps:
1. Docker Engine and its compose plugin are installed from Docker's own package source, if they are not there yet,
   and Docker is given log rotation, live restore and no-new-privileges for each container (configure_docker).
2. cosign is downloaded and checked against its published checksum.
3. The latest release is read from GitHub, and the signature of each image is checked with cosign, as the updater
   does each night (franca_updater.py, which is installed beside this file).
4. The secrets are written: the answers from the owner (with the optional healthchecks.io ping address), and a
   backup password, an ntfy topic, a push token and a
   session secret, which are made here. The backup password and the topic are shown once.
5. compose.yaml and .env are written to the bundle folder, and the disk marker to the backup folder.
6. The tailscale container is started first. Without an auth key, it signs in with the state saved by an earlier
   installation. When it has joined the tailnet, the PC's Tailscale name is read and
   written to .env, the auth key file is emptied, and the rest of the bundle is started.
7. A test alert is sent to the ntfy topic.

The answers come as JSON on standard input, so that no secret appears in a command line.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import secrets
import shutil
import string
import subprocess
import sys
import urllib.request
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

import franca_updater as fu

BUNDLE_DIR = Path("/opt/franca")
COSIGN = Path("/usr/local/bin/cosign")
COSIGN_URL = "https://github.com/sigstore/cosign/releases/download/v3.1.4/cosign-linux-amd64"  # renovate: datasource=github-release-attachments depName=sigstore/cosign
COSIGN_SHA256 = "424e2c97d0b45fd7a6b608a87f090f35633f4c23ece5f092d48bba11aaf4bbfa"
PROGRAM_MAX_BYTES = 300_000_000
# Docker's signing key for its Debian packages, checked by fingerprint before it is trusted.
DOCKER_KEY_URL = "https://download.docker.com/linux/debian/gpg"
DOCKER_KEY_FINGERPRINT = "9DC858229FC7DD38854AE2D88D81803C0EBFCD88"
# Docker's own settings for each container on the PC (whole-app audit, RUNTIME-07). With the local log driver, at most
# 30 MB of each container's log is kept, as in compose.yaml for the bundle (docs/logs.md). With live restore, the containers
# keep running while Docker is upgraded or restarted. The ports on the loopback address are closed until Docker is back,
# because Docker's port proxy stops and starts with Docker (tried with Docker 29.9). no-new-privileges is the default for
# a container that is started without the bundle's settings; a container can still be started with it switched off.
# Docker's port proxy (userland-proxy) is left on, because Windows reaches the published loopback ports under WSL
# through it.
DOCKER_DAEMON_CONFIG = Path("/etc/docker/daemon.json")
DOCKER_DAEMON_SETTINGS: dict[str, object] = {
    "log-driver": "local",
    "log-opts": {"max-size": "10m", "max-file": "3", "compress": "false"},
    "live-restore": True,
    "no-new-privileges": True,
}
PROFILES = "updates,backups,tailnet,monitoring"
BACKUP_UID = 10001  # the app's user, which the backup container runs as
UPDATER_UID = 10003  # the updater container's user, which writes .env when it installs a release
DISK_MARKER = ".franca-backup-disk"
NTFY_URL = "https://ntfy.sh"
# The socket proxy runs as a user other than root, in the group that owns Docker's socket (infra/compose.yaml).
DOCKER_SOCKET = Path("/var/run/docker.sock")
# The same patterns as the status container's start script (infra/status/entrypoint.sh).
TOPIC_PATTERN = re.compile(r"[A-Za-z0-9_-]{16,64}")
TOKEN_PATTERN = re.compile(r"[A-Za-z0-9_-]{32,128}")
# The ping address of the owner's check on healthchecks.io: https://hc-ping.com/ followed by the check's id (a UUID).
# Other hosts are refused. The status container's start script has a looser pattern, so the rehearsal can use a
# stand-in.
# The answer that switches the heartbeat off. When the answer is empty, the address saved by an earlier run is kept.
PING_OFF = "off"
PING_URL_PATTERN = re.compile(r"https://hc-ping\.com/[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")

Run = Callable[[Sequence[str]], subprocess.CompletedProcess[str]]
Fetch = Callable[[str], bytes]


class InstallError(Exception):
    """A step that failed, with a message for the owner."""


def run_command(command: Sequence[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(list(command), capture_output=True, text=True, timeout=1800, check=False)  # noqa: S603


def _check(result: subprocess.CompletedProcess[str], what: str) -> str:
    if result.returncode != 0:
        detail = (result.stderr or result.stdout).strip().splitlines()[-1:] or ["no output"]
        raise InstallError(f"{what} failed: {detail[0][:300]}")
    return result.stdout


# --- the answers


@dataclass(frozen=True, slots=True)
class Answers:
    """The owner's answers. The secret ones are left out of repr, so they do not reach a log by mistake."""

    owner_email: str
    google_client_id: str
    google_client_secret: str = field(repr=False)
    tailscale_authkey: str = field(repr=False)
    backup_dir: Path
    tailscale_hostname: str = "franca"
    # Optional (story E01-012). When the answer is empty, the address saved by an earlier run is kept, or there is no
    # heartbeat on a first installation. With "off", the heartbeat is switched off.
    healthchecks_ping_url: str = field(default="", repr=False)

    @classmethod
    def from_json(cls, text: str) -> Answers:
        try:
            given = json.loads(text)
            made = cls(
                owner_email=str(given["owner_email"]).strip(),
                google_client_id=str(given["google_client_id"]).strip(),
                google_client_secret=str(given["google_client_secret"]).strip(),
                tailscale_authkey=str(given["tailscale_authkey"]).strip(),
                backup_dir=Path(str(given["backup_dir"]).strip()),
                tailscale_hostname=str(given.get("tailscale_hostname", "franca")).strip(),
                healthchecks_ping_url=str(given.get("healthchecks_ping_url") or "").strip(),
            )
        except (ValueError, KeyError, TypeError) as error:
            raise InstallError(f"The answers could not be read: {error}") from error
        made.check()
        return made

    def check(self) -> None:
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", self.owner_email):
            raise InstallError("The e-mail address is not valid. Check it for typing errors.")
        if not re.fullmatch(r"[0-9]+-[A-Za-z0-9_-]+\.apps\.googleusercontent\.com", self.google_client_id):
            raise InstallError("The Google client ID has to end in .apps.googleusercontent.com.")
        if not re.fullmatch(r"[A-Za-z0-9_-]{8,200}", self.google_client_secret):
            raise InstallError("The Google client secret has unexpected characters. Copy it again from the Google console.")
        # Headscale, a self-hosted control server that the rehearsal uses, gives keys that start with hskey-auth-. The
        # key may be empty when the PC has joined the tailnet before (check_tailscale_key).
        if self.tailscale_authkey and not re.fullmatch(r"(?:tskey|hskey)-auth-[A-Za-z0-9_-]{4,200}", self.tailscale_authkey):
            raise InstallError("The Tailscale auth key has to start with tskey-auth-.")
        if not self.backup_dir.is_absolute():
            raise InstallError("The backup folder has to be a full path, such as /mnt/j/franca-backups.")
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,62}", self.tailscale_hostname):
            raise InstallError("The Tailscale machine name can have lowercase letters, digits and hyphens only.")
        ping = self.healthchecks_ping_url
        if ping and ping.lower() != PING_OFF and not PING_URL_PATTERN.fullmatch(ping):
            raise InstallError(
                "The healthchecks.io ping address has to be https://hc-ping.com/ followed by the check's id, such as "
                "https://hc-ping.com/0f5a7c2e-1b3d-4e8f-9a6b-2c4d6e8f0a1b. Run the installer again and paste the address from "
                "the check's page. To install without the heartbeat, type off at the question about the ping address."
            )


# --- secrets


def _random_text(length: int) -> str:
    alphabet = string.ascii_lowercase + string.digits
    return "".join(secrets.choice(alphabet) for _ in range(length))


def _write_private(path: Path, value: str) -> None:
    """Writes a secret file. Only root can open the folder. The file is readable by all users, because Docker gives it to containers
    with the file's own permissions and each container reads it as its own user."""
    temporary = path.with_name(path.name + ".new")
    temporary.write_text(value, encoding="utf-8")
    temporary.chmod(0o644)
    os.replace(temporary, path)


def _write_ping_url(path: Path, answer: str) -> None:
    """Writes the healthchecks.io ping address. With "off", the file is emptied. When the answer is empty, the saved
    address is kept, so the heartbeat is not switched off by mistake in a later run of the installer."""
    if answer.lower() == PING_OFF:
        _write_private(path, "")
    elif answer or not path.is_file():
        _write_private(path, answer)


NOT_YET_SHOWN = ".not-yet-shown"
SHOWN_ONCE = ("backup_password", "ntfy_topic")


def write_secrets(folder: Path, answers: Answers) -> dict[str, str]:
    """Writes the secret files. The generated ones are kept when they exist. Returns the backup password and the ntfy
    topic as long as the owner has not been shown them. A marker file stays in the folder until mark_shown is called,
    so if a run stops before the end, the values are shown in the next run."""
    folder.mkdir(parents=True, exist_ok=True)
    folder.chmod(0o700)
    _write_private(folder / "google_client_secret", answers.google_client_secret)
    _write_private(folder / "tailscale_authkey", answers.tailscale_authkey)
    _write_ping_url(folder / "healthchecks_ping_url", answers.healthchecks_ping_url)
    generated: dict[str, Callable[[], str]] = {
        "session_secret": lambda: secrets.token_urlsafe(48),
        "backup_password": lambda: secrets.token_urlsafe(32),
        "ntfy_topic": lambda: "franca-" + _random_text(20),
        "status_push_token": lambda: secrets.token_urlsafe(48),
    }
    marker = folder / NOT_YET_SHOWN
    for name, make in generated.items():
        path = folder / name
        if path.is_file() and path.read_text(encoding="utf-8").strip():
            continue
        _write_private(path, make())
        if name in SHOWN_ONCE:
            marker.touch()
    if not marker.exists():
        return {}
    return {name: (folder / name).read_text(encoding="utf-8") for name in SHOWN_ONCE}


def mark_shown(folder: Path) -> None:
    """Notes that the owner has been shown the backup password and the topic, so later runs do not show them."""
    (folder / NOT_YET_SHOWN).unlink(missing_ok=True)


def check_no_links(bundle: Path) -> None:
    """The bundle folder belongs to the updater's user, and root writes in it. A symbolic link there could make root
    write elsewhere, so the installer stops when it finds one."""
    for path in (bundle, *bundle.iterdir()) if bundle.exists() else ():
        if path.is_symlink():
            raise InstallError(f"{path} is a symbolic link. Remove it and run the installer again.")
    for path in (bundle / "secrets").iterdir() if (bundle / "secrets").is_dir() else ():
        if path.is_symlink():
            raise InstallError(f"{path} is a symbolic link. Remove it and run the installer again.")


# --- the bundle's files


# The message when the PC was to sign in with the saved Tailscale state and that failed. docs/health-alerts.md and
# docs/private-network.md have the same sentence.
SAVED_STATE_REFUSED = (
    "Franca could not sign in to your tailnet with the saved Tailscale state. Make a new auth key with steps 8 to 12 of "
    "docs/private-network.md and run the installer again with that key."
)


def check_tailscale_key(answers: Answers, bundle: Path, run: Run = run_command, project: str | None = None) -> None:
    """Without an auth key, the tailscale container signs in with the state saved at an earlier installation (the
    tailscale-state volume). When there is no saved state, the installer stops here, before anything is changed."""
    if answers.tailscale_authkey:
        return
    name = project or fu.EnvFile(bundle / ".env").read().get("COMPOSE_PROJECT_NAME") or "franca"
    if run(["docker", "volume", "inspect", f"{name}_tailscale-state"]).returncode != 0:
        raise InstallError(
            "The Tailscale auth key is needed, because this PC has not joined your tailnet yet. Make a key with steps 8 to 12 "
            "of docs/private-network.md (it starts with tskey-auth-) and run the installer again."
        )


def check_docker_socket(socket: Path = DOCKER_SOCKET) -> None:
    """The socket proxy needs Docker's socket and its group (FRANCA_DOCKER_GID). Without the socket, the installer stops
    here, before anything is started."""
    if not socket.exists():
        raise InstallError(f"Docker's socket {socket} was not found. Restart the PC and run the installer again.")


def write_env(
    bundle: Path,
    release: fu.Release,
    answers: Answers,
    tailscale_name: str | None,
    project: str | None = None,
    docker_socket: Path = DOCKER_SOCKET,
) -> None:
    """Writes .env. The Compose project is named franca, unless the rehearsal names another one. The group that owns
    Docker's socket is written as FRANCA_DOCKER_GID, for the socket proxy. When the socket belongs to group 0 (Docker
    installed without a docker group), that is 0."""
    env = fu.EnvFile(bundle / ".env")
    values = {
        "COMPOSE_PROJECT_NAME": project or env.read().get("COMPOSE_PROJECT_NAME") or "franca",
        "COMPOSE_PROFILES": PROFILES,
        fu.VERSION_KEY: str(release.version),
        "FRANCA_BUNDLE_DIR": str(bundle),
        "FRANCA_SECRETS_DIR": str(bundle / "secrets"),
        "FRANCA_BACKUP_DIR": str(answers.backup_dir),
        "FRANCA_OWNER_EMAIL": answers.owner_email,
        "FRANCA_GOOGLE_CLIENT_ID": answers.google_client_id,
    } | {fu.IMAGE_KEYS[service]: image for service, image in release.images.items()}
    if docker_socket.exists():
        values["FRANCA_DOCKER_GID"] = str(docker_socket.stat().st_gid)
    if tailscale_name:
        values |= {"FRANCA_TAILSCALE_NAME": tailscale_name, "FRANCA_PUBLIC_URL": f"https://{tailscale_name}"}
    env.write(values)


def _owner(path: Path) -> int:
    return path.stat().st_uid


def prepare_backup_folder(
    folder: Path, chown: Callable[[Path, int, int], None] = os.chown, owner_of: Callable[[Path], int] = _owner
) -> None:
    """Makes the backup folder on the backup disk, owned by the backup container's user, with the disk marker that
    is checked before each backup."""
    if not folder.parent.is_dir():
        raise InstallError(f"The backup disk was not found ({folder.parent} does not exist). Check that the disk is connected.")
    folder.mkdir(exist_ok=True)
    marker = folder / DISK_MARKER
    if not marker.exists():
        marker.write_text("Franca backups. Leave this file here: without it, no backup is made on this disk.\n", encoding="utf-8")
    chown(folder, BACKUP_UID, BACKUP_UID)
    chown(marker, BACKUP_UID, BACKUP_UID)
    if owner_of(folder) != BACKUP_UID:
        raise InstallError(
            f"The backup disk does not keep Linux file owners, so backups cannot be written to {folder}. Use a disk formatted as NTFS."
        )


# --- programs


def download_program(url: str) -> bytes:
    """A program from a release page, up to PROGRAM_MAX_BYTES."""
    return fu.http_fetch(url, limit=PROGRAM_MAX_BYTES, accept="application/octet-stream")


def install_cosign(target: Path, fetch: Fetch = download_program, sha256: str = COSIGN_SHA256) -> None:
    """Downloads cosign and keeps it only when its checksum is the published one."""
    data = fetch(COSIGN_URL)
    if hashlib.sha256(data).hexdigest() != sha256:
        raise InstallError("The downloaded cosign does not have the published checksum, so it was not installed.")
    temporary = target.with_name(target.name + ".new")
    temporary.write_bytes(data)
    temporary.chmod(0o755)
    os.replace(temporary, target)


def ensure_docker(run: Run = run_command) -> None:
    """Installs Docker Engine and the compose plugin from Docker's package source, unless they work already."""
    if run(["docker", "compose", "version"]).returncode == 0:
        return
    _check(run(["apt-get", "update"]), "Reading the package lists")
    _check(run(["apt-get", "install", "-y", "ca-certificates", "curl", "gnupg"]), "Installing curl and gnupg")
    keyring = "/etc/apt/keyrings/docker.asc"
    _check(run(["install", "-m", "0755", "-d", "/etc/apt/keyrings"]), "Making the keyring folder")
    _check(run(["curl", "-fsSL", DOCKER_KEY_URL, "-o", keyring]), "Downloading Docker's signing key")
    shown = _check(run(["gpg", "--show-keys", "--with-colons", keyring]), "Reading Docker's signing key")
    fingerprints = {line.split(":")[9] for line in shown.splitlines() if line.startswith("fpr:")}
    if DOCKER_KEY_FINGERPRINT not in fingerprints:
        Path(keyring).unlink(missing_ok=True)
        raise InstallError("Docker's signing key does not have the expected fingerprint, so Docker was not installed.")
    codename = _check(run(["sh", "-c", ". /etc/os-release && echo $VERSION_CODENAME"]), "Reading the Debian version").strip()
    architecture = _check(run(["dpkg", "--print-architecture"]), "Reading the processor type").strip()
    source = f"deb [arch={architecture} signed-by={keyring}] https://download.docker.com/linux/debian {codename} stable\n"
    Path("/etc/apt/sources.list.d/docker.list").write_text(source, encoding="utf-8")
    _check(run(["apt-get", "update"]), "Reading Docker's package list")
    _check(
        run(["apt-get", "install", "-y", "docker-ce", "docker-ce-cli", "containerd.io", "docker-compose-plugin"]),
        "Installing Docker Engine",
    )
    _check(run(["systemctl", "enable", "--now", "docker"]), "Starting Docker")


def _replace_file(path: Path, text: str) -> None:
    """Writes the file beside its place and then puts it there in one step, so a crash leaves the old file or the new."""
    temporary = path.with_name(path.name + ".new")
    temporary.write_text(text, encoding="utf-8")
    temporary.chmod(0o644)
    os.replace(temporary, path)


def configure_docker(path: Path = DOCKER_DAEMON_CONFIG, run: Run = run_command) -> None:
    """Writes Franca's settings to Docker's daemon.json, keeping the other settings in it, and restarts Docker when the
    file changed. A file that is not a JSON object stops the installer, and is left as it is.

    Before the first change, the file is copied to daemon.json.before-franca, and that copy is not replaced in later
    runs. When Docker does not start with the new file (for example because a setting in it is also given as a dockerd
    option), the old file is put back, Docker is started with it, and the installer stops with a message."""
    try:
        old_text = path.read_text(encoding="utf-8") if path.exists() else None
        current = json.loads(old_text) if old_text is not None else {}
    except (OSError, ValueError) as error:
        raise InstallError(f"Docker's settings file {path} could not be read: {error}") from error
    if not isinstance(current, dict):
        raise InstallError(f"Docker's settings file {path} is not a JSON object, so Franca's settings were not added.")
    wanted = current | DOCKER_DAEMON_SETTINGS
    if wanted == current:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    original = path.with_name(path.name + ".before-franca")
    if old_text is not None and not original.exists():
        _replace_file(original, old_text)
    _replace_file(path, json.dumps(wanted, indent=2) + "\n")
    restarted = run(["systemctl", "restart", "docker"])
    if restarted.returncode == 0:
        return
    if old_text is None:
        path.unlink()
    else:
        _replace_file(path, old_text)
    _check(run(["systemctl", "restart", "docker"]), "Starting Docker with its old settings")
    detail = (restarted.stderr or restarted.stdout).strip().splitlines()[-1:] or ["no output"]
    raise InstallError(
        f"Docker did not start with Franca's settings, so its old settings were put back and it was started with them: {detail[0][:300]}"
    )


def verified_release(releases: fu.GitHubReleases, verifier: fu.Verifier) -> fu.Release:
    release = releases.latest()
    missing = sorted(set(fu.IMAGE_KEYS) - set(release.images))
    if missing:
        raise InstallError(f"The latest release has no image for {', '.join(missing)}, so it cannot be installed.")
    for image in release.images.values():
        verifier.verify(image, release.version)
    return release


# --- starting the bundle


def _compose(bundle: Path, *arguments: str) -> list[str]:
    return ["docker", "compose", "--project-directory", str(bundle), *arguments]


def tailscale_name(bundle: Path, run: Run) -> str:
    status = json.loads(
        _check(run(_compose(bundle, "exec", "-T", "tailscale", "tailscale", "status", "--json")), "Reading the Tailscale status")
    )
    name = str((status.get("Self") or {}).get("DNSName") or "").rstrip(".")
    if not name:
        raise InstallError(
            "The PC has no Tailscale name. Check that MagicDNS is on in the Tailscale admin console (docs/private-network.md)."
        )
    return name


def start_bundle(bundle: Path, release: fu.Release, answers: Answers, run: Run = run_command) -> str:
    """Starts tailscale, writes the PC's Tailscale name, empties the used auth key and starts the rest. Returns the
    Tailscale name."""
    # A release names its images by digest, and they are downloaded. In the rehearsal the images are on the PC already.
    for image in release.images.values():
        if "@sha256:" in image:
            _check(run(["docker", "pull", "--quiet", image]), f"Downloading {image.split('/')[-1][:40]}")
    try:
        _check(run(_compose(bundle, "up", "--detach", "--no-build", "--wait", "--wait-timeout", "180", "tailscale")), "Joining the tailnet")
        name = tailscale_name(bundle, run)
    except InstallError as error:
        if answers.tailscale_authkey:
            raise
        raise InstallError(SAVED_STATE_REFUSED) from error
    finally:
        # An auth key can be used once, so it is emptied here whether the PC joined the tailnet or not.
        _write_private(bundle / "secrets" / "tailscale_authkey", "")
    write_env(bundle, release, answers, tailscale_name=name)
    _check(run(_compose(bundle, "up", "--detach", "--no-build", "--wait", "--wait-timeout", "300")), "Starting Franca")
    return name


def _post(url: str, body: bytes) -> None:
    request = urllib.request.Request(url, data=body, method="POST")  # noqa: S310 - a fixed https address
    with urllib.request.urlopen(request, timeout=30):  # noqa: S310 - a fixed https address
        pass


def send_test_alert(topic: str, post: Callable[[str, bytes], None] = _post, url: str = NTFY_URL) -> None:
    post(f"{url}/{topic}", b"Franca test alert. Alerts from Franca will arrive here.")


# --- the whole installation


def install(
    answers: Answers,
    bundle: Path,
    release: fu.Release,
    compose_file: Path,
    run: Run = run_command,
    post: Callable[[str, bytes], None] = _post,
    ntfy_url: str = NTFY_URL,
    project: str | None = None,
) -> dict[str, str]:
    """Writes the bundle and starts it. Returns what the owner is shown at the end."""
    check_docker_socket()
    bundle.mkdir(parents=True, exist_ok=True)
    check_no_links(bundle)
    check_tailscale_key(answers, bundle, run, project)
    for leftover in (bundle / "compose.yaml.new", bundle / ".env.new"):
        leftover.unlink(missing_ok=True)
    shutil.copyfile(compose_file, bundle / "compose.yaml.new")
    os.replace(bundle / "compose.yaml.new", bundle / "compose.yaml")
    shown = write_secrets(bundle / "secrets", answers)
    prepare_backup_folder(answers.backup_dir)
    write_env(bundle, release, answers, tailscale_name=None, project=project)
    os.lchown(bundle, UPDATER_UID, UPDATER_UID)
    os.lchown(bundle / ".env", UPDATER_UID, UPDATER_UID)
    name = start_bundle(bundle, release, answers, run)
    topic = (bundle / "secrets" / "ntfy_topic").read_text(encoding="utf-8")
    send_test_alert(topic, post, ntfy_url)
    # The values are printed for the Windows part straight after this, so later runs do not show them again.
    mark_shown(bundle / "secrets")
    return {"address": f"https://{name}", **shown}


def release_from_file(path: Path) -> fu.Release:
    """A release named in a local file, for the rehearsal: {"version": "1.0.0", "images": {"app": "...", ...}}."""
    given = json.loads(path.read_text(encoding="utf-8"))
    images: Mapping[str, str] = given["images"]
    return fu.Release(fu.Version.parse(given["version"]), dict(images))


def main(argv: Sequence[str] = sys.argv[1:]) -> int:
    parser = argparse.ArgumentParser(
        description="Installs Franca inside the Franca WSL distribution. Answers come as JSON on standard input."
    )
    parser.add_argument("--bundle-dir", type=Path, default=BUNDLE_DIR)
    parser.add_argument("--compose-file", type=Path, default=Path(__file__).with_name("compose.yaml"))
    parser.add_argument("--release-file", type=Path, help="for the rehearsal: local images, with no download and no signature check")
    parser.add_argument("--skip-docker", action="store_true", help="for the rehearsal: Docker is there already")
    parser.add_argument("--ntfy-url", default=NTFY_URL, help="for the rehearsal: a stand-in for ntfy.sh")
    parser.add_argument("--project-name", help="for the rehearsal: a Compose project name other than franca")
    options = parser.parse_args(argv)
    try:
        answers = Answers.from_json(sys.stdin.read())
        if not options.skip_docker:
            ensure_docker()
            configure_docker()
        if options.release_file:
            release = release_from_file(options.release_file)
        else:
            install_cosign(COSIGN)
            release = verified_release(fu.GitHubReleases(), fu.CosignVerifier())
        shown = install(answers, options.bundle_dir, release, options.compose_file, ntfy_url=options.ntfy_url, project=options.project_name)
    except (InstallError, fu.UpdateError, OSError) as error:
        print(f"The installation stopped: {error}", file=sys.stderr)
        return 1
    print(json.dumps(shown))
    return 0


if __name__ == "__main__":
    sys.exit(main())
