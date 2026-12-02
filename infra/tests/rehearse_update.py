"""A rehearsal of an update and a rollback against real containers (story E01-007). Run from the repository root:
    python3 infra/tests/rehearse_update.py

It needs Docker with Compose and builds the app and Caddy images itself. The updater's own code does the work, with
two stand-ins: the release comes from a list in this script in place of GitHub, and the signature check is skipped,
because local images have no signature. Everything else is real: compose stops and starts the containers, the
database snapshot is taken and put back in a one-off app container, and the health check goes through Caddy.

The rehearsal:
1. starts version 1.0.0 and writes a row to the database;
2. updates to 1.1.0, which has to answer the health check, and keeps the row;
3. tries 1.2.0, which adds a column to a table (as a migration would), writes a row and then fails to start. The
   updater has to go back to 1.1.0 and put back the database as it was before 1.2.0, so the row and the column are
   gone;
4. is offered 1.0.0 again, which is older and is not installed;
5. starts the socket proxy and checks that it runs as a user other than root and that its health check passes;
6. runs the updater's own container through the socket proxy: it can list the bundle's containers, its check of the
   Docker API passes, and the proxy blocks docker exec;
7. starts the updater's and the backup's containers, and updates to 1.3.0, which has new updater and backup images
   (story E01-018). The backup's container has to be made from the new backup image after the run, and the updater's
   container from the new updater image, replaced by the hand-over container. The hand-over container has to be made
   from the old updater image, and it has to be gone at the end.
"""

import os
import subprocess
import sys
import tempfile
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

from rehearsal import (
    ROOT,
    Checks,
    build_image,
    check_hardened,
    copy_compose_file,
    docker_group,
    free_port,
    pull_if_missing,
    service_image,
    sh,
    tear_down,
    write_secrets,
)

sys.path.insert(0, str(ROOT / "infra" / "updater"))

import franca_updater as fu  # noqa: E402

PROJECT = f"franca-rehearsal-{os.getpid()}"
CADDY = "franca/caddy:rehearsal"
UPDATER = "franca/updater:rehearsal"
BACKUP = "franca/backup:rehearsal"
# The images of the release that has new updater and backup images. They are the same programs with another label, so
# their image ids differ.
NEW_UPDATER = "franca/updater:rehearsal-new"
NEW_BACKUP = "franca/backup:rehearsal-new"


def app_image(version: str) -> str:
    return f"franca/app:rehearsal-{version}"


def build_images() -> None:
    for version in ("1.0.0", "1.1.0"):
        build_image("app", app_image(version), version)
    build_image("caddy", CADDY)
    # Version 1.2.0 changes the schema and the data, and then stops, as a broken release might.
    broken = f"""FROM {app_image("1.1.0")}
ENV FRANCA_VERSION=1.2.0
CMD ["python", "-c", "import sqlite3, sys; c = sqlite3.connect('/data/franca.db'); c.execute('ALTER TABLE rehearsal ADD COLUMN added_by_120 TEXT'); c.execute(\\"INSERT INTO rehearsal (note) VALUES ('written by 1.2.0')\\"); c.commit(); sys.exit(1)"]
"""
    sh("docker", "build", "--quiet", "-t", app_image("1.2.0"), "-", stdin=broken)
    sh("docker", "build", "--quiet", "-t", app_image("1.3.0"), "-", stdin=f"FROM {app_image('1.1.0')}\nENV FRANCA_VERSION=1.3.0\n")
    build_image("updater", UPDATER)
    build_image("backup", BACKUP)
    for old, new in ((UPDATER, NEW_UPDATER), (BACKUP, NEW_BACKUP)):
        sh("docker", "build", "--quiet", "-t", new, "-", stdin=f"FROM {old}\nLABEL org.franca.rehearsal=new-release\n")


class LocalCompose(fu.Compose):
    """The images are built here, so pulling is checking that the image is there."""

    def pull(self, image: str) -> None:
        sh("docker", "image", "inspect", image)


class AcceptLocalImages:
    def verify(self, image: str, version: fu.Version) -> None:
        if not image.startswith("franca/"):
            raise fu.UpdateError(f"The rehearsal only installs its own images, not {image}")


class Offer(fu.GitHubReleases):
    def __init__(self, version: str, images: dict[str, str] | None = None) -> None:
        self.release = fu.Release(fu.Version.parse(version), {"app": app_image(version), "caddy": CADDY} | (images or {}))

    def latest(self) -> fu.Release:
        return self.release


def rows(compose: fu.Compose) -> list[str]:
    script = "import sqlite3; print('|'.join(r[0] for r in sqlite3.connect('/data/franca.db').execute('SELECT note FROM rehearsal ORDER BY rowid')))"
    result = compose.run(compose._compose("run", "--rm", "--no-deps", "--entrypoint", "python", "app", "-c", script))
    return [row for row in result.stdout.strip().split("|") if row]


def columns(compose: fu.Compose) -> list[str]:
    script = "import sqlite3; print('|'.join(r[1] for r in sqlite3.connect('/data/franca.db').execute('PRAGMA table_info(rehearsal)')))"
    result = compose.run(compose._compose("run", "--rm", "--no-deps", "--entrypoint", "python", "app", "-c", script))
    return result.stdout.strip().split("|")


def through_proxy(compose: fu.Compose, script: str) -> subprocess.CompletedProcess[str]:
    """Runs a shell script in the updater's container, which reaches Docker only through the socket proxy."""
    return compose.run(compose._compose("--profile", "updates", "run", "--rm", "--no-deps", "--entrypoint", "sh", "updater", "-c", script))


def image_of(compose: fu.Compose, service: str) -> str:
    """The id of the image that the service's container was made from, or an empty string."""
    container = compose.run(compose._compose("ps", "--all", "--quiet", service)).stdout.strip()
    return sh("docker", "inspect", "--format", "{{.Image}}", container, check=False).stdout.strip() if container else ""


def image_id(image: str) -> str:
    return sh("docker", "image", "inspect", "--format", "{{.Id}}", image).stdout.strip()


def hand_over_containers() -> str:
    """The containers of the hand-over service that are left, running or stopped."""
    labels = [
        "--filter",
        f"label=com.docker.compose.project={PROJECT}",
        "--filter",
        f"label=com.docker.compose.service={fu.HAND_OVER_SERVICE}",
    ]
    return sh("docker", "ps", "--all", "--quiet", *labels).stdout.strip()


def add_row(compose: fu.Compose, note: str) -> None:
    script = (
        "import sqlite3; c = sqlite3.connect('/data/franca.db'); c.execute('CREATE TABLE IF NOT EXISTS rehearsal (note TEXT)'); "
        f"c.execute('INSERT INTO rehearsal VALUES (?)', ({note!r},)); c.commit()"
    )
    compose.run_in_app(script)


def main() -> int:
    os.chdir(ROOT)
    build_images()
    checks = Checks()
    with tempfile.TemporaryDirectory() as folder:
        bundle = Path(folder)
        # The updater's container runs as user 10003 and reads the bundle folder.
        bundle.chmod(0o755)
        copy_compose_file(bundle)
        # The tailnet and monitoring profiles are not used here, and with no push token nothing is reported.
        key_folder = write_secrets(bundle / "secrets")
        backups = bundle / "disk-j"
        backups.mkdir()
        backups.chmod(0o777)  # the backup container's user (10001) writes here, as it will on disk J:
        (backups / ".franca-backup-disk").write_text("Franca backups\n", encoding="utf-8")  # the installer puts this here
        port = free_port()
        env = fu.EnvFile(bundle / ".env")
        env.write(
            {
                "FRANCA_VERSION": "1.0.0",
                "FRANCA_APP_IMAGE": app_image("1.0.0"),
                "FRANCA_CADDY_IMAGE": CADDY,
                "FRANCA_PORT": str(port),
                "FRANCA_SECRETS_DIR": str(key_folder),
                "FRANCA_UPDATER_IMAGE": UPDATER,
                "FRANCA_BACKUP_IMAGE": BACKUP,
                "FRANCA_BACKUP_DIR": str(backups),
                # The updater's container runs in step 7. Its nightly run is put twelve hours away from now.
                "FRANCA_UPDATE_AT_UTC": f"{datetime.now(UTC) + timedelta(hours=12):%H:%M}",
                "FRANCA_BUNDLE_DIR": str(bundle),
                "FRANCA_DOCKER_GID": docker_group(),
                "COMPOSE_PROJECT_NAME": PROJECT,
            }
        )
        (bundle / ".env").chmod(0o644)
        compose = LocalCompose(bundle, project_name=PROJECT)

        def run_updater(offer: str, images: dict[str, str] | None = None) -> str:
            updater = fu.Updater(
                releases=Offer(offer, images),
                verifier=AcceptLocalImages(),
                env=env,
                compose=compose,
                database=fu.Database(compose),
                probe=fu.health_probe(f"http://127.0.0.1:{port}/api/v1/health"),
                status=fu.StatusFile(bundle / "status" / "updater.json"),
                health_timeout=90,
            )
            return updater.run_once(datetime.now(UTC))

        try:
            sh(*compose._compose("up", "--detach", "--no-build", "--wait", "--wait-timeout", "120", "app", "caddy"))
            add_row(compose, "written by 1.0.0")
            probe = fu.health_probe(f"http://127.0.0.1:{port}/api/v1/health")

            checks.check(run_updater("1.1.0") == "installed", "1.1.0 is installed")
            checks.check(probe() == "1.1.0", "the health check answers with 1.1.0")
            checks.check(rows(compose) == ["written by 1.0.0"], "the data written by 1.0.0 is kept")
            add_row(compose, "written by 1.1.0")

            checks.check(run_updater("1.2.0") == "rolled-back", "1.2.0 does not start and is rolled back")
            checks.check(probe() == "1.1.0", "after the rollback, the health check answers with 1.1.0")
            checks.check(
                rows(compose) == ["written by 1.0.0", "written by 1.1.0"],
                "the database is as it was before 1.2.0: the row written by 1.2.0 is gone",
            )
            checks.check(columns(compose) == ["note"], "the column added by 1.2.0 is gone")
            checks.check(env.read()["FRANCA_APP_IMAGE"] == app_image("1.1.0"), ".env names the 1.1.0 image again")

            checks.check(run_updater("1.0.0") == "up-to-date", "the older 1.0.0 is not installed")
            checks.check(probe() == "1.1.0", "1.1.0 is still running")

            # The socket proxy is the one container of this rehearsal whose image is pulled and not built. Both failures of
            # the rehearsal on 2 December were toomanyrequests from lscr.io when compose pulled it here, so it is pulled
            # first, with retries (story E18-011). In the Container bundle job it is on the runner already.
            pull_if_missing(service_image(compose._compose("--profile", "updates"), "socket-proxy"))
            started = compose.run(
                compose._compose("--profile", "updates", "up", "--detach", "--no-build", "--wait", "--wait-timeout", "60", "socket-proxy")
            )
            checks.check(started.returncode == 0, "the socket proxy starts and its health check passes")
            if started.returncode != 0:
                print(started.stdout, started.stderr, sep="\n", file=sys.stderr)
            check_hardened(checks, compose._compose("--profile", "updates"), "socket-proxy", "the socket proxy")
            probed = through_proxy(
                compose, "cd /app && python -c 'import franca_updater as fu; print(fu.docker_api_probe(\"tcp://socket-proxy:2375\")())'"
            )
            checks.check(probed.stdout.strip() == "None", "the updater's check of the Docker API passes through the proxy")
            listed = through_proxy(compose, 'docker compose --project-directory "$FRANCA_BUNDLE_DIR" ps --quiet app')
            checks.check(listed.returncode == 0 and bool(listed.stdout.strip()), "the updater lists the app's container through the proxy")
            app_id = listed.stdout.strip().splitlines()[-1] if listed.stdout.strip() else "none"
            refused = through_proxy(compose, f"docker exec {app_id} true")
            checks.check(refused.returncode != 0, "the proxy blocks docker exec")

            env.write({"COMPOSE_PROFILES": "updates,backups"})
            started = compose.run(
                compose._compose("up", "--detach", "--no-build", "--no-deps", "--wait", "--wait-timeout", "420", "updater", "backup")
            )
            checks.check(started.returncode == 0, "the updater's and the backup's containers start")
            if started.returncode != 0:
                print(started.stdout, started.stderr, sep="\n", file=sys.stderr)
            result = run_updater("1.3.0", {"updater": NEW_UPDATER, "backup": NEW_BACKUP})
            checks.check(result == "installed", f"1.3.0, with new updater and backup images, is installed ({result})")
            if result != "installed":
                print((bundle / "status" / "updater.json").read_text(encoding="utf-8"), file=sys.stderr)
            checks.check(probe() == "1.3.0", "the health check answers with 1.3.0")
            checks.check(image_of(compose, "backup") == image_id(NEW_BACKUP), "the backup's container is made from the new backup image")
            replaced = image_of(compose, "updater") == image_id(NEW_UPDATER)
            checks.check(replaced, "the updater's container is made from the new updater image")
            hand_over_image = env.read().get(fu.HAND_OVER_IMAGE_KEY)
            checks.check(hand_over_image == UPDATER, f"the hand-over container was made from the old updater image ({hand_over_image})")
            if not replaced:
                # The hand-over container writes its problems to the status file in the updater's volume.
                status = compose.run(compose._compose("run", "--rm", "--no-deps", "--entrypoint", "cat", "updater", "/status/updater.json"))
                print(status.stdout, status.stderr, sep="\n", file=sys.stderr)
            healthy = compose.run(compose._compose("ps", "--format", "{{.Health}}", "updater")).stdout.strip()
            checks.check(healthy == "healthy", f"the new updater's container is healthy ({healthy or 'no container'})")
            deadline = time.monotonic() + 30
            while hand_over_containers() and time.monotonic() < deadline:
                time.sleep(1)
            checks.check(not hand_over_containers(), "the hand-over container is removed when it ends")
        finally:
            tear_down(compose._compose(), show_logs=bool(checks.failures))
            # The files written by the backup container's user are removed by root in a container, so the temporary
            # folder can be removed.
            sh("docker", "run", "--rm", "--user", "0", "--entrypoint", "rm", "-v", f"{backups}:/b", BACKUP, "-rf", "/b/restic", check=False)
    return checks.exit_code()


if __name__ == "__main__":
    sys.exit(main())
