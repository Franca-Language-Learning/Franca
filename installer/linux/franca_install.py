"""The Linux part of Franca's installer (story E01-011). It runs as root inside the Franca WSL distribution, started by
Install-Franca.ps1 on Windows, and can be run again: secrets that were made before are kept.

The steps:
1. Docker Engine and its compose plugin are installed from Docker's own package source, if they are not there yet,
   and Docker is given log rotation, live restore and no-new-privileges for each container (configure_docker).
   unattended-upgrades is installed, and two systemd timers are added: one installs Debian's security updates and
   Docker's updates each night at 05:00 UTC, and the other reports the result to health monitoring every hour
   (configure_system_updates and SystemUpdates, story E01-018).
2. cosign is downloaded and checked against its published checksum.
3. The latest release is read from GitHub, and the signature of each image is checked with cosign, as the updater
   does each night (franca_updater.py, which is installed beside this file).
4. When the backup folder has Franca backups already (a new PC, or Franca installed again), the backup password is
   checked against them with `restic cat config`, before anything is changed (check_backups).
5. The secrets are written: the answers from the owner (with the optional healthchecks.io ping address and the
   existing backup password), and a backup password, an ntfy topic, a push token and a
   session secret, which are made here. A backup password made here and the topic are shown once.
6. compose.yaml and .env are written to the bundle folder, and the disk marker to the backup folder.
7. The tailscale container is started first. Without an auth key, it signs in with the state saved by an earlier
   installation. When it has joined the tailnet, the PC's Tailscale name is read and
   written to .env, the auth key file is emptied, and the rest of the bundle is started. When the owner chose to put
   back the latest backup, that is done before the backup service is started (put_back_latest_backup).
8. A test alert is sent to the ntfy topic.

The answers come as JSON on standard input, so that no secret appears in a command line.

The systemd timers run this file again with --system-updates run or --system-updates report. Then no answers are read.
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
import time
import urllib.request
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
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
# A command that is given a text on its standard input, such as a password that must not be in a command line or a file.
Feed = Callable[[Sequence[str], str], subprocess.CompletedProcess[str]]
Fetch = Callable[[str], bytes]


class InstallError(Exception):
    """A step that failed, with a message for the owner."""


def run_command(command: Sequence[str]) -> subprocess.CompletedProcess[str]:
    # nosemgrep: dangerous-subprocess-use-audit - a list of arguments from this module, run without a shell
    return subprocess.run(list(command), capture_output=True, text=True, timeout=1800, check=False)  # noqa: S603


def run_with_input(command: Sequence[str], text: str) -> subprocess.CompletedProcess[str]:
    """Runs a command with text on its standard input, so a secret such as the backup password is not on its command line."""
    # nosemgrep: dangerous-subprocess-use-audit - a list of arguments from this module, run without a shell
    return subprocess.run(list(command), input=text, capture_output=True, text=True, timeout=1800, check=False)  # noqa: S603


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
    # The backup password from the owner's password manager, asked for only when the backup folder has Franca backups
    # already. When it is empty, the password saved by an earlier run is used.
    backup_password: str = field(default="", repr=False)
    # Whether to put back the latest backup before the backup service is started (a new PC, or Franca installed again).
    restore_from_backup: bool = False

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
                backup_password=str(given.get("backup_password") or "").strip(),
                restore_from_backup=given.get("restore_from_backup") is True,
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
        if len(self.backup_password) > 500 or any(character in self.backup_password for character in "\r\n\0"):
            raise InstallError("The backup password has a line break in it. Copy it again from your password manager.")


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
    if answers.backup_password:
        # Checked against the backups on the disk before this (check_backups). The owner has it already, so it is not
        # shown.
        _write_private(folder / "backup_password", answers.backup_password)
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
    shown = {name: (folder / name).read_text(encoding="utf-8") for name in SHOWN_ONCE}
    if answers.backup_password:
        del shown["backup_password"]
    return shown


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


def _project_name(bundle: Path, project: str | None) -> str:
    """The Compose project's name, which is the first part of each volume's name."""
    return project or fu.EnvFile(bundle / ".env").read().get("COMPOSE_PROJECT_NAME") or "franca"


def check_tailscale_key(answers: Answers, bundle: Path, run: Run = run_command, project: str | None = None) -> None:
    """Without an auth key, the tailscale container signs in with the state saved at an earlier installation (the
    tailscale-state volume). When there is no saved state, the installer stops here, before anything is changed."""
    if answers.tailscale_authkey:
        return
    name = _project_name(bundle, project)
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


# --- backups that are on the disk already (a new PC, or Franca installed again)

# restic's home folder in the backup image (HOME=/tmp), a tmpfs in the container that checks the backup password.
CONTAINER_HOME = "/tmp"  # noqa: S108 - a folder inside the container, not on the PC
# restic's exit code for a password that does not open the repository.
RESTIC_WRONG_PASSWORD = 12
# A marker in the secrets folder while the latest backup is being put back. The app's data volume is made before the
# restore, so while the marker is there, that volume does not count as Franca data on this PC.
RESTORE_PENDING = ".restore-pending"


def has_backups(folder: Path) -> bool:
    """True when the backup folder has a restic repository, which means Franca has backed up to it before."""
    return (folder / "restic" / "config").is_file()


def check_backups(
    answers: Answers,
    bundle: Path,
    image: str,
    restore: bool,
    run: Run = run_command,
    project: str | None = None,
    feed: Feed = run_with_input,
) -> None:
    """When the backup folder has Franca backups, the backup password (typed by the owner, or saved by an earlier run)
    has to open them. Otherwise the nightly backups would fail, and the backups could not be put back. The check runs
    restic in the backup image, with the password on its standard input and the repository read-only, so the password
    is in no command line and no other file. The installer stops here, before anything is changed.

    Backups on the disk with no Franca data on the PC need restore: without it, the backup service would back up the
    new empty database, and that would become the latest backup. The same holds after a run that stopped before the
    restore was finished."""
    folder = answers.backup_dir
    if not has_backups(folder):
        if restore:
            raise InstallError(
                f"There are no Franca backups in {folder}, so there is nothing to put back. Check the letter of the backup disk."
            )
        return
    secrets_folder = bundle / "secrets"
    saved = secrets_folder / "backup_password"
    password = answers.backup_password or (saved.read_text(encoding="utf-8").strip() if saved.is_file() else "")
    if not password:
        raise InstallError(
            f"The backup disk has Franca backups in {folder}, and this PC has no password for them. Run the installer again "
            "and type the backup password from your password manager when it asks for it."
        )
    opened = feed(
        [
            "docker", "run", "--rm", "-i", "--network", "none", "--read-only", "--tmpfs", CONTAINER_HOME, "--cap-drop", "ALL",
            "--security-opt", "no-new-privileges", "-e", "RESTIC_PASSWORD_FILE=/dev/stdin", "-v", f"{folder}:/backups:ro",
            image, "restic", "--no-lock", "--no-cache", "cat", "config",
        ],
        password,
    )  # fmt: skip
    if opened.returncode == RESTIC_WRONG_PASSWORD:
        raise InstallError(
            f"The backup password does not open the backups in {folder}. Check it in your password manager and run the "
            "installer again. Franca was not started, and the backups were not changed."
        )
    _check(opened, f"Opening the backups in {folder}")
    if restore:
        return
    if (secrets_folder / RESTORE_PENDING).exists():
        raise InstallError(
            "An earlier run of the installer did not finish putting back the latest backup. Run the installer again and "
            "type yes when it asks whether to put back the latest backup."
        )
    if run(["docker", "volume", "inspect", f"{_project_name(bundle, project)}_app-data"]).returncode != 0:
        raise InstallError(
            f"The backup disk has Franca backups in {folder}, and there is no Franca data on this PC yet. To put back the "
            "latest backup, run the installer again and type yes when it asks whether to put it back. To start with no "
            "data, move the franca-backups folder on the backup disk somewhere else first."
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


# --- security updates of the Franca system (story E01-018)

# unattended-upgrades installs Debian's security updates, the fixes of Debian's point releases (as Debian's own
# settings do) and the updates from Docker's package source, which ensure_docker adds. Docker's Release file names its
# origin "Docker" and its label "Docker CE". The updates run at Franca's time, from franca-system-updates.timer, so
# apt's own timers are switched off here. A later file in apt.conf.d would override these settings, so the name starts
# with 52, after Debian's 50unattended-upgrades.
UNATTENDED_UPGRADES_CONFIG = Path("/etc/apt/apt.conf.d/52franca-unattended-upgrades")
UNATTENDED_UPGRADES_SETTINGS = """\
// Franca's settings for unattended-upgrades (story E01-018), written by Franca's installer.
// The updates are installed each night by franca-system-updates.timer, so apt's own timers do nothing.
#clear Unattended-Upgrade::Origins-Pattern;
#clear Unattended-Upgrade::Allowed-Origins;
Unattended-Upgrade::Origins-Pattern {
    "origin=Debian,codename=${distro_codename}-security,label=Debian-Security";
    "origin=Debian,codename=${distro_codename},label=Debian";
    "origin=Docker,label=Docker CE";
};
Unattended-Upgrade::OnlyOnACPower "false";
Unattended-Upgrade::Automatic-Reboot "false";
APT::Periodic::Update-Package-Lists "0";
APT::Periodic::Unattended-Upgrade "0";
"""
SYSTEMD_UNITS = Path("/etc/systemd/system")
# The timers run this file from the folder that the Windows part copied it to (/opt/franca-installer).
THIS_FILE = Path(__file__).resolve()
# The nightly update is at 02:30 UTC and the backup at 03:30 UTC (FRANCA_UPDATE_AT_UTC and FRANCA_BACKUP_AT_UTC). A
# restart of Docker stops neither the containers nor the tailnet connections (live restore), but a backup or an update
# that is running then could fail, so the system updates are at 05:00 UTC.
SYSTEM_UPDATES_AT_UTC = "05:00"
# Docker is restarted by the scripts of its packages when Docker Engine or containerd is upgraded, during
# unattended-upgrade. So unattended-upgrade is not started while one of these programs runs in the Franca system, where
# the processes of the containers can be seen too. restic runs in the backup's container, and cosign and Docker Compose
# run in the updater and in the hand-over container. The programs are looked for every minute for up to 30 minutes. If
# one is still running then, the updates are put off to the next night.
BUSY_PROGRAMS = ("restic", "cosign", "docker-compose")
BUSY_CHECKS = 30
BUSY_PAUSE = 60  # seconds
SYSTEM_UPDATES_STATE = Path("/var/lib/franca/system-updates.json")
# The external endpoint "System updates" in the group "Nightly" of the status container (infra/status/gatus.yaml).
SYSTEM_UPDATES_KEY = "nightly_system-updates"
# The state is reported every hour. Without a successful night for this long, two nights in a row were missed.
SYSTEM_UPDATES_STALE_AFTER = timedelta(hours=50)
# When one of these packages changed, Docker has to be running after the update. The command-line programs are not
# looked at.
DOCKER_DAEMON_PACKAGES = ("docker-ce", "containerd.io")
DEFAULT_STATUS_PORT = "8081"


def system_update_units(installer: Path, bundle: Path) -> dict[str, str]:
    """The systemd units of the system updates, by file name."""
    command = f"/usr/bin/python3 {installer} --bundle-dir {bundle} --system-updates"
    return {
        "franca-system-updates.service": f"""\
[Unit]
Description=Franca: Debian's security updates and Docker's updates (story E01-018)
Wants=network-online.target
After=network-online.target

[Service]
Type=oneshot
Environment=DEBIAN_FRONTEND=noninteractive
ExecStart={command} run
TimeoutStartSec=90min
""",
        "franca-system-updates.timer": f"""\
[Unit]
Description=Franca: Debian's security updates and Docker's updates each night

[Timer]
OnCalendar=*-*-* {SYSTEM_UPDATES_AT_UTC}:00 UTC

[Install]
WantedBy=timers.target
""",
        "franca-system-updates-report.service": f"""\
[Unit]
Description=Franca: the state of the system updates, for health monitoring (story E01-018)

[Service]
Type=oneshot
ExecStart={command} report
""",
        "franca-system-updates-report.timer": """\
[Unit]
Description=Franca: the state of the system updates, every hour

[Timer]
OnCalendar=hourly

[Install]
WantedBy=timers.target
""",
    }


def configure_system_updates(
    run: Run = run_command,
    apt_config: Path = UNATTENDED_UPGRADES_CONFIG,
    units_dir: Path = SYSTEMD_UNITS,
    installer: Path = THIS_FILE,
    bundle: Path = BUNDLE_DIR,
) -> None:
    """Installs unattended-upgrades with Franca's settings, and adds and starts the timers of the system updates. The
    timers run this file from where the installer copied it, so running the installer again updates them too."""
    _check(run(["apt-get", "update"]), "Reading the package lists")
    # pgrep, in procps, is used to see whether a backup or an update is running (SystemUpdates).
    _check(run(["apt-get", "install", "-y", "unattended-upgrades", "procps"]), "Installing unattended-upgrades")
    apt_config.parent.mkdir(parents=True, exist_ok=True)
    _replace_file(apt_config, UNATTENDED_UPGRADES_SETTINGS)
    units_dir.mkdir(parents=True, exist_ok=True)
    for name, text in system_update_units(installer, bundle).items():
        _replace_file(units_dir / name, text)
    _check(run(["systemctl", "daemon-reload"]), "Reading the timers of the system updates")
    _check(
        run(["systemctl", "enable", "--now", "franca-system-updates.timer", "franca-system-updates-report.timer"]),
        "Starting the timers of the system updates",
    )


@dataclass(slots=True)
class SystemUpdates:
    """The nightly security updates of the Franca system, run by franca-system-updates.timer, and the hourly report
    of their state to health monitoring. The state is kept in a file, as the updater keeps its own."""

    run: Run
    state: fu.StatusFile
    monitor: fu.Monitor | None
    sleep: Callable[[float], None] = time.sleep

    @classmethod
    def for_bundle(cls, bundle: Path, state: Path = SYSTEM_UPDATES_STATE) -> SystemUpdates:
        """The reports go to the status container's port on the loopback address, with the push token of the bundle."""
        port = fu.EnvFile(bundle / ".env").read().get("FRANCA_STATUS_PORT") or DEFAULT_STATUS_PORT
        monitor = fu.Monitor(f"http://127.0.0.1:{port}", bundle / "secrets" / "status_push_token")
        return cls(run=run_command, state=fu.StatusFile(state), monitor=monitor)

    def run_once(self, now: datetime) -> str:
        """Waits until no backup or update is running, reads the package lists, installs the updates with
        unattended-upgrade, and checks that Docker runs when its packages changed. Returns "updated", "postponed" or
        "failed", writes the state and reports it."""
        checked = now.astimezone(UTC).isoformat(timespec="seconds")
        last_success = self.state.read().get("lastSucceededAt", "")
        try:
            busy = self._wait_until_idle()
            if busy is not None:
                result = "postponed"
                message = f"A backup or an update was still running ({busy}), so the updates are installed the next night"
            else:
                result, message = "updated", self._install()
                last_success = checked
        except (InstallError, OSError, subprocess.SubprocessError) as error:
            result, message = "failed", str(error)
        line = {"result": result, "checkedAt": checked, "message": message, "lastSucceededAt": last_success}
        print(json.dumps(line), flush=True)
        self.state.write(**line)
        self.report_state(now)
        return result

    def _install(self) -> str:
        """Reads the package lists and installs the updates. Returns the message for the state."""
        before = self._docker_versions()
        # With --error-on=any, a package source that cannot be read is a failure, so a stuck update is seen.
        _check(self.run(["apt-get", "update", "--error-on=any"]), "Reading the package lists")
        _check(self.run(["unattended-upgrade"]), "Installing the updates")
        after = self._docker_versions()
        changed = [
            f"{name} {before.get(name, 'none')} to {after.get(name, 'none')}"
            for name in DOCKER_DAEMON_PACKAGES
            if before.get(name) != after.get(name)
        ]
        if not changed:
            return "The updates were installed"
        # The packages' scripts restarted Docker. If it did not start, it is started once more here.
        if self.run(["systemctl", "is-active", "--quiet", "docker"]).returncode != 0:
            _check(self.run(["systemctl", "restart", "docker"]), "Restarting Docker")
        return f"The updates were installed. Docker was restarted after the update of {', '.join(changed)}"

    def _wait_until_idle(self) -> str | None:
        """Waits while a program in BUSY_PROGRAMS runs. Returns the program that is still running after the last look,
        or None."""
        for look in range(BUSY_CHECKS):
            running = next((name for name in BUSY_PROGRAMS if self.run(["pgrep", "-x", name]).returncode == 0), None)
            if running is None or look == BUSY_CHECKS - 1:
                return running
            self.sleep(BUSY_PAUSE)
        return None

    def _docker_versions(self) -> dict[str, str]:
        listed = self.run(["dpkg-query", "-W", "-f=${Package} ${Version}\n", *DOCKER_DAEMON_PACKAGES])
        return dict(line.split(" ", 1) for line in listed.stdout.splitlines() if " " in line)

    def report_state(self, now: datetime) -> None:
        """Reports the state: good while the last night succeeded, or was put off, and the last success is less than 50
        hours old."""
        if self.monitor is None:
            return
        state = self.state.read()
        if not state:
            self.monitor.report(SYSTEM_UPDATES_KEY, True, "No system update has run yet")
            return
        if state.get("result") not in {"updated", "postponed"}:
            self.monitor.report(SYSTEM_UPDATES_KEY, False, state.get("message", "The last system update failed"))
            return
        last_success = state.get("lastSucceededAt", "")
        try:
            stale = now - datetime.fromisoformat(last_success) > SYSTEM_UPDATES_STALE_AFTER
        except ValueError:
            stale = True
        message = f"No successful system update since {last_success or 'the start'}" if stale else state.get("message", "")
        self.monitor.report(SYSTEM_UPDATES_KEY, not stale, message)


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


def pull_images(release: fu.Release, run: Run = run_command) -> None:
    """A release names its images by digest, and they are downloaded. In the rehearsal the images are on the PC already."""
    for image in release.images.values():
        if "@sha256:" in image:
            _check(run(["docker", "pull", "--quiet", image]), f"Downloading {image.split('/')[-1][:40]}")


def put_back_latest_backup(bundle: Path, run: Run = run_command) -> None:
    """Puts the latest backup in place before the backup service is started, in the order of docs/moving-to-unraid.md:
    the app is started once, so that its data volume is made with the right owner, and stopped again. Then the backup
    container's restore-latest is run. If the backup service were started first, it would back up the new empty
    database, and that would become the latest backup. The marker RESTORE_PENDING is in the secrets folder until the
    backup is back, so a later run does not take the app's new data volume for Franca data (check_backups)."""
    pending = bundle / "secrets" / RESTORE_PENDING
    pending.touch()
    _check(run(_compose(bundle, "up", "--detach", "--no-build", "--wait", "--wait-timeout", "300", "app")), "Starting the app")
    _check(run(_compose(bundle, "stop", "app")), "Stopping the app")
    result = run(_compose(bundle, "run", "--rm", "--no-deps", "-T", "backup", "python", "/app/franca_backup.py", "restore-latest"))
    lines = result.stdout.strip().splitlines()
    try:
        report = json.loads(lines[-1]) if lines else {}
    except ValueError:
        report = {}
    if result.returncode == 0 and isinstance(report, dict) and report.get("result") == "restored":
        pending.unlink()
        return
    reason = (
        report.get("message") if isinstance(report, dict) and report.get("message") else (result.stderr or result.stdout).strip()[-300:]
    )
    raise InstallError(
        f"The latest backup could not be put back: {reason}. The backup service was not started, so no new backup was "
        "made. Copy this message and ask for help."
    )


def start_bundle(bundle: Path, release: fu.Release, answers: Answers, run: Run = run_command, restore: bool = False) -> str:
    """Starts tailscale, writes the PC's Tailscale name, empties the used auth key and starts the rest. With restore,
    the latest backup is put back before the rest is started. Returns the Tailscale name."""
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
    if restore:
        put_back_latest_backup(bundle, run)
    _check(run(_compose(bundle, "up", "--detach", "--no-build", "--wait", "--wait-timeout", "300")), "Starting Franca")
    return name


def _post(url: str, body: bytes) -> None:
    request = urllib.request.Request(url, data=body, method="POST")  # noqa: S310 - a fixed https address
    # nosemgrep: dynamic-urllib-use-detected - a fixed https address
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
    """Writes the bundle and starts it. When the owner chose to put back the latest backup, that is done before the
    backup service is started. Returns what the owner is shown at the end."""
    restore = answers.restore_from_backup
    check_docker_socket()
    bundle.mkdir(parents=True, exist_ok=True)
    check_no_links(bundle)
    check_tailscale_key(answers, bundle, run, project)
    pull_images(release, run)
    check_backups(answers, bundle, release.images["backup"], restore, run, project)
    for leftover in (bundle / "compose.yaml.new", bundle / ".env.new"):
        leftover.unlink(missing_ok=True)
    shutil.copyfile(compose_file, bundle / "compose.yaml.new")
    os.replace(bundle / "compose.yaml.new", bundle / "compose.yaml")
    shown = write_secrets(bundle / "secrets", answers)
    prepare_backup_folder(answers.backup_dir)
    write_env(bundle, release, answers, tailscale_name=None, project=project)
    os.lchown(bundle, UPDATER_UID, UPDATER_UID)
    os.lchown(bundle / ".env", UPDATER_UID, UPDATER_UID)
    name = start_bundle(bundle, release, answers, run, restore=restore)
    topic = (bundle / "secrets" / "ntfy_topic").read_text(encoding="utf-8")
    send_test_alert(topic, post, ntfy_url)
    # The values are printed for the Windows part straight after this, so later runs do not show them again.
    mark_shown(bundle / "secrets")
    return {"address": f"https://{name}", **shown, **({"restored": "yes"} if restore else {})}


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
    parser.add_argument("--system-updates", choices=("run", "report"), help="for the systemd timers: the system updates, with no answers")
    options = parser.parse_args(argv)
    if options.system_updates:
        updates = SystemUpdates.for_bundle(options.bundle_dir)
        if options.system_updates == "report":
            updates.report_state(datetime.now(UTC))
            return 0
        return 0 if updates.run_once(datetime.now(UTC)) in {"updated", "postponed"} else 1
    try:
        answers = Answers.from_json(sys.stdin.read())
        if not options.skip_docker:
            ensure_docker()
            configure_docker()
            configure_system_updates(bundle=options.bundle_dir)
        if options.release_file:
            release = release_from_file(options.release_file)
        else:
            install_cosign(COSIGN)
            release = verified_release(fu.GitHubReleases(), fu.CosignVerifier())
        shown = install(
            answers,
            options.bundle_dir,
            release,
            options.compose_file,
            ntfy_url=options.ntfy_url,
            project=options.project_name,
        )
    except (InstallError, fu.UpdateError, OSError) as error:
        print(f"The installation stopped: {error}", file=sys.stderr)
        return 1
    print(json.dumps(shown))
    return 0


if __name__ == "__main__":
    sys.exit(main())
