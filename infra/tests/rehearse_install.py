"""A rehearsal of the Linux part of the installer with real containers (story E01-011). Run from the repository root:
    python3 infra/tests/rehearse_install.py

It needs Docker with Compose, sudo without a password and uv, and builds the images itself. The installer runs as root
with Python 3.13, the version in the Franca WSL system. Headscale is used in place of Tailscale's control server, and a
small web server in this script is used in place of ntfy.sh. Inside the bundle, hc-ping.com is pointed at the status
container's own loopback address, so no heartbeat reaches healthchecks.io. As in the tailnet rehearsal, nothing is sent
to Tailscale or to a public certificate authority (see rehearse_tailnet.py). The Windows part (Install-Franca.ps1) is
tried on the owner's PC.

The rehearsal:
1. has the installer's Docker settings file checked by dockerd --validate, starts Headscale and makes a sign-up key;
2. runs the installer with the owner's answers on its standard input and a local release;
3. checks that each service of the bundle is running and has a passing health check, that the socket proxy runs as a
   user other than root, that the PC's Tailscale name is in .env, that the used key is gone, that the secrets and the
   backup folder have the right owners and permissions, and that a test alert was sent;
4. runs the installer again with no Tailscale auth key and no ping address, and checks that the saved Tailscale state
   is used, that the backup password is kept and not shown again, and that the saved ping address is kept;
5. rehearses a new PC (OPS-01): writes a row and backs it up, removes the bundle with its volumes and secrets and the
   old machine in Headscale, and runs the installer again over the same backup folder. A wrong backup password and no
   password have to stop it before anything is started. With the old password and the restore answer, the latest
   backup has to be put back: the row is back, and the backup password is not shown again.
"""

import http.server
import json
import os
import subprocess
import sys
import tempfile
import threading
from collections.abc import Callable
from pathlib import Path

from rehearsal import (
    HEADSCALE,
    ROOT,
    TAILSCALE_REHEARSAL_ENVIRONMENT,
    Checks,
    build_image,
    check_hardened,
    compose_command,
    environment_lines,
    headscale_config,
    services_not_healthy,
    sh,
    tear_down,
)

sys.path[:0] = [str(ROOT / "installer" / "linux"), str(ROOT / "infra" / "updater")]

import franca_install  # noqa: E402

PROJECT = f"franca-install-rehearsal-{os.getpid()}"
NETWORK = f"franca-install-rehearsal-{os.getpid()}"
HEADSCALE_NAME = f"franca-install-headscale-{os.getpid()}"
# A ping address in the form the installer accepts, with a random id. The rehearsal checks that it is kept as a secret
# and not shown. hc-ping.com is pointed at the loopback address in override(), so no heartbeat leaves the computer.
PING_URL = "https://hc-ping.com/{}-{}-{}-{}-{}".format(*(os.urandom(n).hex() for n in (4, 2, 2, 2, 6)))
IMAGES = {service: f"franca/{service}:rehearsal-install" for service in ("app", "caddy", "updater", "backup", "tailscale", "status")}


def override() -> str:
    """The rehearsal's additions to the bundle. The bundle's tailscale container is pointed at Headscale, which runs
    outside the bundle on its own network."""
    return f"""\
services:
  tailscale:
    environment:
      TS_EXTRA_ARGS: --login-server=http://headscale:8080
{environment_lines(TAILSCALE_REHEARSAL_ENVIRONMENT, 6)}    networks: [internal, rehearsal]
  # The HTTPS check fails, because Headscale issues no certificate, so Caddy has none for the Tailscale name. The status
  # container's alerts go to a closed port, not to ntfy.sh.
  status:
    environment:
      FRANCA_NTFY_URL: http://127.0.0.1:9
    extra_hosts:
      hc-ping.com: 127.0.0.1
networks:
  rehearsal:
    external: true
    name: {NETWORK}
"""


class AlertRecorder(http.server.BaseHTTPRequestHandler):
    """Stands in for ntfy.sh: keeps the path and body of each POST."""

    received: list[tuple[str, str]] = []

    def do_POST(self) -> None:  # noqa: N802 - the name http.server calls
        length = int(self.headers.get("Content-Length", 0))
        AlertRecorder.received.append((self.path, self.rfile.read(length).decode()))
        self.send_response(200)
        self.end_headers()

    def log_message(self, *_arguments: object) -> None:
        pass


def headscale(*arguments: str) -> str:
    return sh("docker", "exec", HEADSCALE_NAME, "headscale", *arguments).stdout


def new_key() -> str:
    # Headscale lists no users as null.
    users = json.loads(headscale("users", "list", "--output", "json") or "null") or []
    if not any(user["name"] == "rehearsal" for user in users):
        headscale("users", "create", "rehearsal")
        users = json.loads(headscale("users", "list", "--output", "json"))
    user_id = str(next(user["id"] for user in users if user["name"] == "rehearsal"))
    created = json.loads(headscale("preauthkeys", "create", "--user", user_id, "--expiration", "1h", "--output", "json"))
    key: str = created["key"]
    return key


def in_app(compose: list[str], script: str) -> str:
    return sh(*compose, "run", "--rm", "--no-deps", "--entrypoint", "python", "app", "-c", script).stdout.strip()


COUNT_ROWS = "import sqlite3; print(sqlite3.connect('/data/franca.db').execute('SELECT count(*) FROM identity_invitation').fetchone()[0])"


def project_containers() -> str:
    return sh("sudo", "docker", "ps", "--all", "--quiet", "--filter", f"label=com.docker.compose.project={PROJECT}").stdout.strip()


def rehearse_new_pc(
    checks: Checks,
    compose: list[str],
    bundle: Path,
    run_installer: Callable[..., subprocess.CompletedProcess[str]],
    password: str,
) -> None:
    """Step 5: the PC dies, and Franca is installed on a new one with the old backup disk (docs/restoring-a-backup.md,
    "Restoring onto a new PC")."""
    in_app(
        compose,
        "import sqlite3; c = sqlite3.connect('/data/franca.db'); "
        'c.execute("INSERT INTO identity_invitation (email_norm, created_at, expires_at) '
        "VALUES ('kept@example.org', '2026-12-01T09:00:00.000Z', '2026-12-08T09:00:00.000Z')\"); c.commit()",
    )
    backed_up = sh(*compose, "exec", "-T", "backup", "python", "/app/franca_backup.py", "backup", check=False)
    checks.check(backed_up.returncode == 0, "the row is backed up before the PC is replaced")

    # The new PC has none of the old one: no bundle folder, no volumes, no secrets. The owner removes the old machine in
    # the Tailscale admin console, so the new PC gets the same name.
    sh(*compose, "down", "--volumes", "--remove-orphans")
    sh("sudo", "rm", "-rf", str(bundle / "secrets"), str(bundle / ".env"), str(bundle / "compose.yaml"))
    for node in json.loads(headscale("nodes", "list", "--output", "json") or "null") or []:
        headscale("nodes", "delete", "--identifier", str(node["id"]), "--force")

    wrong = run_installer(new_key(), backup_password=os.urandom(16).hex(), restore_from_backup=True)
    checks.check(
        wrong.returncode != 0 and "does not open the backups" in wrong.stderr,
        "on a new PC, a wrong backup password stops the installer with a message",
    )
    checks.check(not (bundle / "secrets").exists() and not project_containers(), "after a wrong backup password, nothing is started")
    missing = run_installer(new_key(), restore_from_backup=True)
    checks.check(
        missing.returncode != 0 and "type the backup password" in missing.stderr,
        "on a new PC, the installer stops when the backup password is not given",
    )

    restored = run_installer(new_key(), backup_password=password, restore_from_backup=True)
    checks.check(restored.returncode == 0, "on a new PC, the installer finishes with the old backup password and the restore answer")
    if restored.returncode != 0:
        print(restored.stdout[-3000:], restored.stderr[-3000:], sep="\n")
    shown = json.loads(restored.stdout.strip().splitlines()[-1]) if restored.stdout.strip() else {}
    checks.check(shown.get("restored") == "yes", "the installer says that the latest backup was put back")
    checks.check("backup_password" not in shown, "the backup password typed by the owner is not shown again")
    checks.check(shown.get("address") == "https://franca.rehearsal.ts.net", "the new PC has the old machine's Tailscale name")
    checks.check(in_app(compose, COUNT_ROWS) == "1", "on the new PC, the row from the backup is back")
    kept = in_app(compose, "import pathlib; print(len(list(pathlib.Path('/data').glob('franca-before-restore-*.db'))))")
    checks.check(kept == "1", "the empty database of the new PC is kept beside the restored one")
    listed = sh(*compose, "ps", "--format", "{{.Service}} {{.State}} {{.Health}}").stdout.splitlines()
    problems = services_not_healthy(listed, sh(*compose, "config", "--services").stdout.split())
    checks.check(not problems, "on the new PC, all services of the bundle are running, and their health checks pass")
    if problems:
        print(f"info: {problems}", flush=True)


def check_docker_settings(checks: Checks, folder: Path) -> None:
    """Docker's own check of the daemon.json that the installer writes. The unit test in
    installer/linux/tests/test_install.py makes the same check, but it is skipped in the pipeline's server job, where
    Harden-Runner switches Docker off. Docker is not restarted here: the restart is answered by a stand-in."""
    config = folder / "daemon.json"
    franca_install.configure_docker(config, run=lambda command: subprocess.CompletedProcess(list(command), 0, "", ""))
    validated = sh("dockerd", "--validate", "--config-file", str(config), check=False)
    checks.check(validated.returncode == 0, "Docker accepts the settings file that the installer writes (dockerd --validate)")
    if validated.returncode != 0:
        print(validated.stdout[-3000:], validated.stderr[-3000:], sep="\n")


def main() -> int:
    os.chdir(ROOT)
    for service, image in IMAGES.items():
        build_image(service, image, "1.0.0")
    python = sh("uv", "run", "--no-project", "--python", "3.13", "python", "-c", "import sys; print(sys.executable)").stdout.strip()
    checks = Checks()
    recorder = http.server.HTTPServer(("127.0.0.1", 0), AlertRecorder)
    threading.Thread(target=recorder.serve_forever, daemon=True).start()
    ntfy_url = f"http://127.0.0.1:{recorder.server_address[1]}"
    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder)
        check_docker_settings(checks, work)
        bundle = work / "opt-franca"
        disk = work / "disk-j"
        disk.mkdir()
        bundle.mkdir()
        (bundle / "compose.override.yaml").write_text(override(), encoding="utf-8")
        (work / "headscale").mkdir()
        (work / "headscale" / "config.yaml").write_text(headscale_config(base_domain="rehearsal.ts.net"), encoding="utf-8")
        release = work / "release.json"
        release.write_text(json.dumps({"version": "1.0.0", "images": IMAGES}), encoding="utf-8")
        compose = ["sudo", *compose_command(bundle)]

        def run_installer(key: str, ping_url: str = PING_URL, **more: object) -> subprocess.CompletedProcess[str]:
            answers: dict[str, object] = {
                "owner_email": "owner@example.org",
                "google_client_id": "123-rehearsal.apps.googleusercontent.com",
                "google_client_secret": "rehearsal-client-secret",
                "tailscale_authkey": key,
                "backup_dir": str(disk / "franca-backups"),
                "healthchecks_ping_url": ping_url,
            } | more
            command = [python, "installer/linux/franca_install.py", "--bundle-dir", str(bundle), "--compose-file", "infra/compose.yaml"]
            command += ["--release-file", str(release), "--skip-docker", "--ntfy-url", ntfy_url, "--project-name", PROJECT]
            # The installer's own folder has the updater's code beside it in the package; here it is found through PYTHONPATH.
            return sh("sudo", f"PYTHONPATH={ROOT / 'infra' / 'updater'}", *command, check=False, stdin=json.dumps(answers))

        try:
            sh("docker", "network", "create", NETWORK)
            sh(
                "docker", "run", "--detach", "--name", HEADSCALE_NAME, "--network", NETWORK, "--network-alias", "headscale",
                "--read-only", "--cap-drop", "ALL", "--tmpfs", "/var/lib/headscale", "--tmpfs", "/var/run/headscale",
                "-v", f"{work / 'headscale'}:/etc/headscale:ro", HEADSCALE, "serve",
            )  # fmt: skip
            for _ in range(30):
                if sh("docker", "exec", HEADSCALE_NAME, "headscale", "health", check=False).returncode == 0:
                    break
                sh("sleep", "2")

            installed = run_installer(new_key())
            checks.check(installed.returncode == 0, "the installer finishes")
            if installed.returncode != 0:
                print(installed.stdout[-3000:], installed.stderr[-3000:], sep="\n")
            shown = json.loads(installed.stdout.strip().splitlines()[-1]) if installed.stdout.strip() else {}
            checks.check(shown.get("address") == "https://franca.rehearsal.ts.net", "the address on the tailnet is shown")
            checks.check(
                bool(shown.get("backup_password")) and bool(shown.get("ntfy_topic")),
                "the backup password and the topic are shown",
            )

            env = sh("sudo", "cat", str(bundle / ".env")).stdout
            checks.check("FRANCA_PUBLIC_URL=https://franca.rehearsal.ts.net" in env, ".env has the public address on the Tailscale name")
            checks.check("rehearsal-client-secret" not in env and PING_URL not in env, ".env has no secret in it")
            ping_secret = sh("sudo", "cat", str(bundle / "secrets" / "healthchecks_ping_url")).stdout
            checks.check(ping_secret == PING_URL, "the healthchecks.io ping address is kept as a secret")
            checks.check(PING_URL not in installed.stdout + installed.stderr, "the installer does not show the ping address")
            key_left = sh("sudo", "cat", str(bundle / "secrets" / "tailscale_authkey")).stdout
            checks.check(key_left == "", "the used auth key is not kept")
            modes = sh("sudo", "stat", "-c", "%n %a %u", str(bundle), str(bundle / "secrets"), str(disk / "franca-backups")).stdout
            checks.check(f"{bundle} 755 10003" in modes, "the bundle folder belongs to the updater's user")
            checks.check(f"{bundle / 'secrets'} 700 0" in modes, "the secrets folder is root's alone")
            checks.check(f"{disk / 'franca-backups'} 755 10001" in modes, "the backup folder belongs to the backup's user")
            checks.check((disk / "franca-backups" / ".franca-backup-disk").exists(), "the backup folder has the disk marker")

            services = sh(*compose, "config", "--services").stdout.split()
            listed = sh(*compose, "ps", "--format", "{{.Service}} {{.State}} {{.Health}}").stdout.splitlines()
            # A service with no health check counts as a failure here.
            problems = services_not_healthy(listed, services)
            checks.check(not problems, f"all {len(services)} services of the bundle are running, and their health checks pass")
            if problems:
                print(f"info: {problems}", flush=True)
            env_values = dict(line.split("=", 1) for line in env.splitlines() if "=" in line)
            checks.check(bool(env_values.get("FRANCA_DOCKER_GID", "").isdigit()), ".env names the group of Docker's socket")
            check_hardened(checks, compose, "socket-proxy", "the socket proxy")
            status_log = sh(*compose, "logs", "--no-color", "status", check=False)
            checks.check(PING_URL not in status_log.stdout + status_log.stderr, "the ping address is not in the status container's log")
            topic = shown.get("ntfy_topic", "")
            checks.check(any(path == f"/{topic}" and "test alert" in body for path, body in AlertRecorder.received), "a test alert is sent")

            # A later run, as when the owner changes an answer: no new Tailscale key, and Enter at the ping question.
            again = run_installer("", ping_url="")
            checks.check(again.returncode == 0, "the installer can be run again without a new Tailscale auth key")
            if again.returncode != 0:
                print(again.stdout[-2000:], again.stderr[-2000:], sep="\n")
            shown_again = json.loads(again.stdout.strip().splitlines()[-1]) if again.stdout.strip() else {}
            checks.check(shown_again.get("address") == "https://franca.rehearsal.ts.net", "the second run uses the saved Tailscale state")
            checks.check("backup_password" not in shown_again, "a second run keeps the backup password and does not show it")
            kept = sh("sudo", "cat", str(bundle / "secrets" / "healthchecks_ping_url")).stdout
            checks.check(kept == PING_URL, "an empty answer at the ping question keeps the saved address")

            rehearse_new_pc(checks, compose, bundle, run_installer, shown.get("backup_password", ""))
        finally:
            tear_down(compose, show_logs=bool(checks.failures), tail=40)
            sh("docker", "rm", "--force", HEADSCALE_NAME, check=False)
            sh("docker", "network", "rm", NETWORK, check=False)
            sh("sudo", "rm", "-rf", str(bundle), str(disk / "franca-backups"), check=False)
    recorder.shutdown()
    return checks.exit_code()


if __name__ == "__main__":
    sys.exit(main())
