"""Tests for the updater (story E01-007), with stand-ins for GitHub, cosign, docker compose and the health check.

The rehearsal against real containers is infra/tests/rehearse-update.sh.
"""

import http.client
import json
import os
import ssl
import subprocess
import sys
import urllib.error
import urllib.request
from collections.abc import Callable, Sequence
from datetime import UTC, datetime, timedelta
from email.message import Message
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import franca_updater as fu  # noqa: E402

NOW = datetime(2026, 12, 7, 2, 30, tzinfo=UTC)
DIGEST = "sha256:" + "a" * 64
APP = f"ghcr.io/franca-language-learning/franca-app@{DIGEST}"
CADDY = f"ghcr.io/franca-language-learning/franca-caddy@sha256:{'b' * 64}"
OLD_APP = f"ghcr.io/franca-language-learning/franca-app@sha256:{'c' * 64}"


class FakeReleases(fu.GitHubReleases):
    def __init__(self, release: fu.Release | Exception) -> None:
        self.release = release

    def latest(self) -> fu.Release:
        if isinstance(self.release, Exception):
            raise self.release
        return self.release


class FakeVerifier:
    def __init__(self, refuse: str | None = None) -> None:
        self.refuse = refuse
        self.checked: list[tuple[str, str]] = []

    def verify(self, image: str, version: fu.Version) -> None:
        self.checked.append((image, version.tag))
        if image == self.refuse:
            raise fu.UpdateError(f"The signature check of {image} failed: no matching signatures")


class FakeCompose(fu.Compose):
    """Records the steps, and fails the step named in fail_on."""

    def __init__(self, log: list[str], fail_on: set[str] | None = None) -> None:
        self.log = log
        self.fail_on = fail_on or set()
        # The services whose container was made from another image than the one the bundle names (story E01-018). A
        # service is up to date once it has been started.
        self.stale: set[str] = set()
        # The image reference of each service's container, and the answers to "is restic running in the backup?".
        self.containers: dict[str, str] = {}
        self.busy_answers: list[bool] = []
        self.waits: dict[str, int | None] = {}
        self.on_hand_over: Callable[[], None] | None = None
        # Called with the services before each start, to see the files as they are at that moment.
        self.on_up: Callable[[str], None] | None = None

    def _step(self, name: str) -> None:
        self.log.append(name)
        if name in self.fail_on:
            self.fail_on.discard(name)
            raise fu.UpdateError(f"{name} failed")

    def pull(self, image: str) -> None:
        self._step(f"pull {image.split('/')[-1][:12]}")

    def stop(self, *services: str) -> None:
        self._step("stop " + " ".join(services))

    def up(self, *services: str, wait: int | None = None) -> None:
        if self.on_up is not None:
            self.on_up(" ".join(services))
        self._step("up " + " ".join(services))
        self.waits[" ".join(services)] = wait
        self.stale.difference_update(services)

    def out_of_date(self, services: Sequence[str]) -> list[str]:
        return [service for service in services if service in self.stale]

    def container_image(self, service: str) -> str | None:
        return self.containers.get(service)

    def busy(self, service: str, program: str) -> bool:
        return self.busy_answers.pop(0) if self.busy_answers else False

    def start_hand_over(self) -> None:
        self._step("hand-over")
        if self.on_hand_over is not None:
            self.on_hand_over()


class FakeDatabase(fu.Database):
    def __init__(self, log: list[str], fail: bool = False) -> None:
        self.log = log
        self.fail = fail

    def snapshot(self, label: str) -> str:
        self.log.append(f"snapshot {label}")
        if self.fail:
            raise fu.UpdateError("The database step failed: disk full")
        return f"/data/snapshots/franca-{label}.db"

    def restore(self, snapshot: str) -> None:
        self.log.append(f"restore {snapshot}")


def make(
    tmp_path: Path,
    release: fu.Release | Exception,
    *,
    healthy: Sequence[str | None] = ("1.1.0",),
    refuse: str | None = None,
    fail_on: set[str] | None = None,
    snapshot_fails: bool = False,
) -> tuple[fu.Updater, list[str], FakeVerifier]:
    env = tmp_path / ".env"
    env.write_text(f"# Franca\nFRANCA_VERSION=1.0.0\nFRANCA_APP_IMAGE={OLD_APP}\nFRANCA_PORT=8080\n", encoding="utf-8")
    log: list[str] = []
    answers = list(healthy)
    compose = FakeCompose(log, fail_on)

    def probe() -> str | None:
        return answers.pop(0) if len(answers) > 1 else answers[0]

    verifier = FakeVerifier(refuse)
    updater = fu.Updater(
        releases=FakeReleases(release),
        verifier=verifier,
        env=fu.EnvFile(env),
        compose=compose,
        database=FakeDatabase(log, snapshot_fails),
        probe=probe,
        status=fu.StatusFile(tmp_path / "status" / "updater.json"),
        health_timeout=0,
        sleep=lambda _seconds: None,
    )
    return updater, log, verifier


def status(tmp_path: Path) -> dict[str, str]:
    result: dict[str, str] = json.loads((tmp_path / "status" / "updater.json").read_text(encoding="utf-8"))
    return result


NEW = fu.Release(fu.Version(1, 1, 0), {"app": APP, "caddy": CADDY})


# --- versions and releases


def test_versions_compare_as_numbers() -> None:
    assert fu.Version.parse("v1.10.0") > fu.Version.parse("1.9.9")
    assert fu.Version.parse("v2.0.0").tag == "v2.0.0"
    with pytest.raises(fu.UpdateError):
        fu.Version.parse("1.0.0-dev")


def test_the_image_list_names_the_images_by_digest() -> None:
    assert fu.parse_images([APP, "", CADDY]) == {"app": APP, "caddy": CADDY}
    updater = f"ghcr.io/franca-language-learning/franca-updater@{DIGEST}"
    assert fu.parse_images([APP, CADDY, updater])["updater"] == updater
    tailscale = f"ghcr.io/franca-language-learning/franca-tailscale@{DIGEST}"
    assert fu.parse_images([APP, CADDY, tailscale])["tailscale"] == tailscale


@pytest.mark.parametrize(
    "lines",
    [
        [APP],  # no caddy image
        [APP, "ghcr.io/franca-language-learning/franca-caddy:latest"],  # a tag, not a digest
        [APP, f"ghcr.io/someone-else/franca-caddy@{DIGEST}"],  # another registry account
        [APP, CADDY, f"docker.io/library/alpine@{DIGEST}"],
    ],
)
def test_an_unexpected_image_list_is_refused(lines: list[str]) -> None:
    with pytest.raises(fu.UpdateError):
        fu.parse_images(lines)


RELEASES_URL = "https://api.github.com/repos/Franca-Language-Learning/Franca/releases?per_page=10"
RELEASE_PAGE = "https://github.com/Franca-Language-Learning/Franca/releases/download"


def listed_release(tag: str, *, draft: bool = False, prerelease: bool = False) -> dict[str, object]:
    """A release as GitHub lists it, with the image lists of app and caddy."""
    return {
        "tag_name": tag,
        "draft": draft,
        "prerelease": prerelease,
        "assets": [
            {"name": "digest-app.txt", "browser_download_url": f"{RELEASE_PAGE}/{tag}/digest-app.txt"},
            {"name": "digest-caddy.txt", "browser_download_url": f"{RELEASE_PAGE}/{tag}/digest-caddy.txt"},
            {"name": "sbom-app.spdx.json", "browser_download_url": f"{RELEASE_PAGE}/{tag}/sbom-app.spdx.json"},
        ],
    }


def test_the_latest_release_is_read_from_github() -> None:
    pages = {
        RELEASES_URL: json.dumps([listed_release("v1.1.0")]),
        f"{RELEASE_PAGE}/v1.1.0/digest-app.txt": APP + "\n",
        f"{RELEASE_PAGE}/v1.1.0/digest-caddy.txt": CADDY + "\n",
    }
    release = fu.GitHubReleases(fetch=lambda url: pages[url].encode()).latest()
    assert release == NEW


def test_a_release_whose_tag_is_not_a_version_is_skipped_and_the_newest_version_is_read() -> None:
    # Audit finding OPS-16: a tag such as v1.3.0-rc.1 stopped every update. Only the image lists of v1.1.0 can be
    # fetched here, so reading another release fails the test.
    listed = [
        listed_release("v1.3.0-rc.1"),
        listed_release("nightly"),
        listed_release("v1.4.0", draft=True),
        listed_release("v1.5.0", prerelease=True),
        listed_release("1.6.0"),  # without the v, the signature check could not pass (see Version.tag)
        listed_release("v1.0.5"),
        listed_release("v1.1.0"),
        {"name": "a release with no tag"},
    ]
    pages = {
        RELEASES_URL: json.dumps(listed),
        f"{RELEASE_PAGE}/v1.1.0/digest-app.txt": APP + "\n",
        f"{RELEASE_PAGE}/v1.1.0/digest-caddy.txt": CADDY + "\n",
    }
    release = fu.GitHubReleases(fetch=lambda url: pages[url].encode()).latest()
    assert release == NEW


def test_a_list_with_no_version_tag_is_an_update_error() -> None:
    page = json.dumps([listed_release("v1.3.0-rc.1"), listed_release("v1.4.0", prerelease=True)])
    with pytest.raises(fu.UpdateError, match="version tag such as v1.2.3"):
        fu.GitHubReleases(fetch=lambda url: page.encode()).latest()


def test_a_github_answer_that_is_not_a_list_is_an_update_error() -> None:
    page = json.dumps({"message": "Not Found"})
    with pytest.raises(fu.UpdateError, match="could not be read"):
        fu.GitHubReleases(fetch=lambda url: page.encode()).latest()


def test_an_image_list_from_somewhere_else_is_refused() -> None:
    page = json.dumps(
        [{"tag_name": "v1.1.0", "assets": [{"name": "digest-app.txt", "browser_download_url": "https://evil.example/digest-app.txt"}]}]
    )
    with pytest.raises(fu.UpdateError, match="not on the repository's release page"):
        fu.GitHubReleases(fetch=lambda url: page.encode()).latest()


def test_a_github_that_does_not_answer_is_an_update_error() -> None:
    def fail(url: str) -> bytes:
        raise OSError("network unreachable")

    with pytest.raises(fu.UpdateError, match="could not be read"):
        fu.GitHubReleases(fetch=fail).latest()


# --- the signature check


def test_cosign_checks_the_release_workflow_identity_for_this_tag() -> None:
    commands: list[Sequence[str]] = []

    def run(command: Sequence[str]) -> subprocess.CompletedProcess[str]:
        commands.append(command)
        return subprocess.CompletedProcess(command, 0, "[]", "")

    fu.CosignVerifier(run=run).verify(APP, fu.Version(1, 1, 0))
    (command,) = commands
    assert command[:3] == ["cosign", "verify", APP]
    identity = command[command.index("--certificate-identity") + 1]
    assert identity == "https://github.com/Franca-Language-Learning/Franca/.github/workflows/release.yml@refs/tags/v1.1.0"
    assert command[command.index("--certificate-oidc-issuer") + 1] == "https://token.actions.githubusercontent.com"
    assert "--certificate-identity-regexp" not in command


def test_a_failed_cosign_check_is_an_update_error() -> None:
    def run(command: Sequence[str]) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(command, 1, "", "Error: no matching signatures\n")

    with pytest.raises(fu.UpdateError, match="no matching signatures"):
        fu.CosignVerifier(run=run).verify(APP, fu.Version(1, 1, 0))


# --- the .env file


def test_the_env_file_keeps_other_lines_and_is_replaced_whole(tmp_path: Path) -> None:
    env = fu.EnvFile(tmp_path / ".env")
    (tmp_path / ".env").write_text("# comment\nFRANCA_PORT=8080\nFRANCA_VERSION=1.0.0\n", encoding="utf-8")
    env.write({"FRANCA_PORT": "8080", "FRANCA_VERSION": "1.1.0", "FRANCA_APP_IMAGE": APP})
    assert (tmp_path / ".env").read_text(encoding="utf-8") == f"# comment\nFRANCA_PORT=8080\nFRANCA_VERSION=1.1.0\nFRANCA_APP_IMAGE={APP}\n"
    assert not (tmp_path / ".env.new").exists()


# --- a run


def test_a_newer_signed_release_is_installed(tmp_path: Path) -> None:
    updater, log, verifier = make(tmp_path, NEW)

    assert updater.run_once(NOW) == "installed"

    assert [image for image, _tag in verifier.checked] == [APP, CADDY]
    assert log == [
        "pull franca-app@s",
        "pull franca-caddy",
        "stop app",
        "snapshot 20261207T023000Z-before-1.1.0",
        "up app caddy",
    ]
    env = fu.EnvFile(tmp_path / ".env").read()
    assert env == {"FRANCA_VERSION": "1.1.0", "FRANCA_APP_IMAGE": APP, "FRANCA_CADDY_IMAGE": CADDY, "FRANCA_PORT": "8080"}
    assert status(tmp_path)["result"] == "installed"
    assert status(tmp_path)["installed"] == "1.1.0"


TAILSCALE = f"ghcr.io/franca-language-learning/franca-tailscale@sha256:{'d' * 64}"
OLD_TAILSCALE = f"ghcr.io/franca-language-learning/franca-tailscale@sha256:{'e' * 64}"
WITH_TAILSCALE = fu.Release(fu.Version(1, 1, 0), {"app": APP, "caddy": CADDY, "tailscale": TAILSCALE})


def with_tailnet(tmp_path: Path, profiles: str = "updates,backups,tailnet") -> None:
    env = tmp_path / ".env"
    env.write_text(
        env.read_text(encoding="utf-8") + f"COMPOSE_PROFILES={profiles}\nFRANCA_TAILSCALE_IMAGE={OLD_TAILSCALE}\n", encoding="utf-8"
    )


def test_a_new_tailscale_image_is_started_after_the_app_is_healthy(tmp_path: Path) -> None:
    updater, log, _verifier = make(tmp_path, WITH_TAILSCALE)
    with_tailnet(tmp_path)

    assert updater.run_once(NOW) == "installed"

    assert log[-2:] == ["up app caddy", "up tailscale"]
    assert fu.EnvFile(tmp_path / ".env").read()["FRANCA_TAILSCALE_IMAGE"] == TAILSCALE


def test_tailscale_is_not_started_when_the_private_network_is_switched_off(tmp_path: Path) -> None:
    updater, log, _verifier = make(tmp_path, WITH_TAILSCALE)
    with_tailnet(tmp_path, profiles="updates,backups")

    assert updater.run_once(NOW) == "installed"

    assert "up tailscale" not in log


def test_an_unchanged_tailscale_image_is_not_restarted(tmp_path: Path) -> None:
    updater, log, _verifier = make(tmp_path, fu.Release(fu.Version(1, 1, 0), {"app": APP, "caddy": CADDY, "tailscale": OLD_TAILSCALE}))
    with_tailnet(tmp_path)

    assert updater.run_once(NOW) == "installed"

    assert "up tailscale" not in log


def test_a_tailscale_image_that_does_not_start_is_put_back_and_the_app_update_kept(tmp_path: Path) -> None:
    updater, log, _verifier = make(tmp_path, WITH_TAILSCALE, fail_on={"up tailscale"})
    with_tailnet(tmp_path)

    assert updater.run_once(NOW) == "installed"

    assert log[-3:] == ["up app caddy", "up tailscale", "up tailscale"]
    env = fu.EnvFile(tmp_path / ".env").read()
    assert env["FRANCA_TAILSCALE_IMAGE"] == OLD_TAILSCALE
    assert env["FRANCA_APP_IMAGE"] == APP
    assert "tailscale" in status(tmp_path)["message"]


STATUS = f"ghcr.io/franca-language-learning/franca-status@sha256:{'f' * 64}"


def test_a_new_status_image_is_started_after_the_app_when_the_monitoring_is_on(tmp_path: Path) -> None:
    release = fu.Release(fu.Version(1, 1, 0), {"app": APP, "caddy": CADDY, "tailscale": TAILSCALE, "status": STATUS})
    updater, log, _verifier = make(tmp_path, release)
    with_tailnet(tmp_path, profiles="updates,backups,tailnet,monitoring")

    assert updater.run_once(NOW) == "installed"

    assert log[-3:] == ["up app caddy", "up tailscale", "up status"]
    assert fu.EnvFile(tmp_path / ".env").read()["FRANCA_STATUS_IMAGE"] == STATUS


def test_the_same_release_is_not_installed_again(tmp_path: Path) -> None:
    updater, log, verifier = make(tmp_path, fu.Release(fu.Version(1, 0, 0), {"app": APP, "caddy": CADDY}))
    assert updater.run_once(NOW) == "up-to-date"
    assert log == [] and verifier.checked == []


def test_an_older_release_is_not_installed(tmp_path: Path) -> None:
    updater, log, verifier = make(tmp_path, fu.Release(fu.Version(0, 9, 0), {"app": APP, "caddy": CADDY}))
    assert updater.run_once(NOW) == "up-to-date"
    assert log == [] and verifier.checked == []
    assert fu.EnvFile(tmp_path / ".env").read()["FRANCA_VERSION"] == "1.0.0"


def test_a_development_build_is_replaced_by_the_first_release(tmp_path: Path) -> None:
    updater, _log, _verifier = make(tmp_path, NEW)
    (tmp_path / ".env").write_text("FRANCA_VERSION=0.1.0-dev\n", encoding="utf-8")
    assert updater.run_once(NOW) == "installed"


def test_an_image_with_a_bad_signature_is_not_installed_and_nothing_is_stopped(tmp_path: Path) -> None:
    updater, log, _verifier = make(tmp_path, NEW, refuse=CADDY)

    assert updater.run_once(NOW) == "not-installed"

    assert log == []
    assert fu.EnvFile(tmp_path / ".env").read()["FRANCA_VERSION"] == "1.0.0"
    assert "signature" in status(tmp_path)["message"]


def test_a_failed_pull_installs_nothing(tmp_path: Path) -> None:
    updater, log, _verifier = make(tmp_path, NEW, fail_on={"pull franca-caddy"})
    assert updater.run_once(NOW) == "not-installed"
    assert "stop app" not in log


def test_when_github_cannot_be_reached_nothing_changes(tmp_path: Path) -> None:
    updater, log, _verifier = make(tmp_path, fu.UpdateError("The latest release could not be read from GitHub: timed out"))
    assert updater.run_once(NOW) == "check-failed"
    assert log == []


def test_when_the_snapshot_fails_the_old_version_is_started_again(tmp_path: Path) -> None:
    updater, log, _verifier = make(tmp_path, NEW, healthy=("1.0.0",), snapshot_fails=True)

    assert updater.run_once(NOW) == "not-installed"

    assert log[-1] == "up app caddy"
    assert fu.EnvFile(tmp_path / ".env").read()["FRANCA_VERSION"] == "1.0.0"
    assert "disk full" in status(tmp_path)["message"]


def test_a_new_version_that_does_not_start_is_rolled_back_with_its_database(tmp_path: Path) -> None:
    # The new version never answers; after the rollback, the old version does.
    updater, log, _verifier = make(tmp_path, NEW, healthy=(None, "1.0.0"))

    assert updater.run_once(NOW) == "rolled-back"

    snapshot = "/data/snapshots/franca-20261207T023000Z-before-1.1.0.db"
    assert log[log.index("up app caddy") + 1 :] == ["stop app", f"restore {snapshot}", "up app caddy"]
    assert fu.EnvFile(tmp_path / ".env").read() == {"FRANCA_VERSION": "1.0.0", "FRANCA_APP_IMAGE": OLD_APP, "FRANCA_PORT": "8080"}
    assert status(tmp_path)["result"] == "rolled-back"
    assert "did not answer the health check" in status(tmp_path)["message"]


def test_a_version_reported_with_its_tag_counts_as_the_same_version(tmp_path: Path) -> None:
    updater, _log, _verifier = make(tmp_path, NEW, healthy=("v1.1.0",))
    assert updater.run_once(NOW) == "installed"


def test_a_new_version_that_reports_the_wrong_version_is_rolled_back(tmp_path: Path) -> None:
    updater, _log, _verifier = make(tmp_path, NEW, healthy=("1.0.0",))
    assert updater.run_once(NOW) == "rolled-back"


def test_a_failed_rollback_is_reported_as_such(tmp_path: Path) -> None:
    updater, _log, _verifier = make(tmp_path, NEW, healthy=(None,))
    assert updater.run_once(NOW) == "rollback-failed"
    assert "failed too" in status(tmp_path)["message"]


# --- the database steps and the schedule


def test_tailscale_and_status_are_started_with_a_wait_for_their_health_check(tmp_path: Path) -> None:
    commands: list[Sequence[str]] = []

    def run(command: Sequence[str]) -> subprocess.CompletedProcess[str]:
        commands.append(list(command))
        return subprocess.CompletedProcess(command, 0, "", "")

    updater, _log, _verifier = make(tmp_path, fu.Release(fu.Version(1, 1, 0), {"app": APP, "caddy": CADDY, "status": STATUS}))
    with_tailnet(tmp_path, profiles="monitoring")
    real = fu.Compose(tmp_path, run=run)
    updater.compose = real

    updater._start_new_images(fu.EnvFile(tmp_path / ".env").read(), {"FRANCA_STATUS_IMAGE": STATUS})

    assert commands[-1][-4:] == ["--wait", "--wait-timeout", "120", "status"]


def test_the_database_steps_run_in_a_one_off_app_container(tmp_path: Path) -> None:
    commands: list[Sequence[str]] = []

    def run(command: Sequence[str]) -> subprocess.CompletedProcess[str]:
        commands.append(command)
        return subprocess.CompletedProcess(command, 0, "", "")

    database = fu.Database(fu.Compose(tmp_path, run=run, project_name="franca"))
    snapshot = database.snapshot("20261207T023000Z-before-1.1.0")
    database.restore(snapshot)

    assert snapshot == "/data/snapshots/franca-20261207T023000Z-before-1.1.0.db"
    for command in commands:
        assert command[:6] == ["docker", "compose", "--project-directory", str(tmp_path), "--project-name", "franca"]
        assert command[6:12] == ["run", "--rm", "--no-deps", "--entrypoint", "python", "app"]


def test_the_snapshot_and_restore_scripts_work_on_a_real_database(tmp_path: Path) -> None:
    import sqlite3

    live = tmp_path / "franca.db"
    with sqlite3.connect(live) as connection:
        connection.execute("CREATE TABLE t (x)")
        connection.execute("INSERT INTO t VALUES (1)")
    snapshot = tmp_path / "snapshots" / "franca-1.db"
    exec(fu._with_arguments(fu.SNAPSHOT_SCRIPT.format(kept=fu.SNAPSHOTS_KEPT), str(live), str(snapshot)), {})  # noqa: S102
    with sqlite3.connect(live) as connection:
        connection.execute("INSERT INTO t VALUES (2)")
    exec(fu._with_arguments(fu.RESTORE_SCRIPT, str(snapshot), str(live)), {})  # noqa: S102
    with sqlite3.connect(live) as connection:
        assert connection.execute("SELECT x FROM t").fetchall() == [(1,)]


class Killed(BaseException):
    """Stands in for the one-off container being killed."""


def test_the_old_write_ahead_log_is_removed_before_the_snapshot_is_put_in_place(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # From the review of pull request 64: if the old -wal and -shm files were removed after the snapshot was put in
    # place, a kill between the two steps would leave the old write-ahead log beside the restored database, and SQLite
    # would apply it to the restored database at the next start.
    import sqlite3

    live = tmp_path / "franca.db"
    snapshot = tmp_path / "snapshots" / "franca-1.db"
    snapshot.parent.mkdir()
    with sqlite3.connect(snapshot) as connection:
        connection.execute("CREATE TABLE t (x)")
    live.write_bytes(b"the database of the version that did not start")
    for suffix in ("-wal", "-shm"):
        live.with_name(live.name + suffix).write_bytes(b"left by the version that did not start")

    files_when_replaced: list[set[str]] = []

    def killed_at_the_replace(source: object, target: object) -> None:
        files_when_replaced.append({path.name for path in tmp_path.iterdir()})
        raise Killed

    monkeypatch.setattr(os, "replace", killed_at_the_replace)
    with pytest.raises(Killed):
        exec(fu._with_arguments(fu.RESTORE_SCRIPT, str(snapshot), str(live)), {})  # noqa: S102

    assert files_when_replaced == [{"franca.db", "franca.db.restore", "snapshots"}]


def test_old_snapshots_are_removed_and_the_last_five_kept(tmp_path: Path) -> None:
    live = tmp_path / "franca.db"
    live.touch()
    for n in range(7):
        target = tmp_path / "snapshots" / f"franca-2026120{n}T000000Z.db"
        exec(fu._with_arguments(fu.SNAPSHOT_SCRIPT.format(kept=fu.SNAPSHOTS_KEPT), str(live), str(target)), {})  # noqa: S102
    kept = sorted(p.name for p in (tmp_path / "snapshots").iterdir())
    assert kept == [f"franca-2026120{n}T000000Z.db" for n in range(2, 7)]


def test_the_next_run_is_at_the_time_of_day_given() -> None:
    assert fu.next_run(datetime(2026, 12, 7, 1, 0, tzinfo=UTC), "02:30") == datetime(2026, 12, 7, 2, 30, tzinfo=UTC)
    assert fu.next_run(datetime(2026, 12, 7, 2, 30, tzinfo=UTC), "02:30") == datetime(2026, 12, 8, 2, 30, tzinfo=UTC)


# --- after the security review


class BrokenEnv(fu.EnvFile):
    """An .env file that cannot be written, as on a disk with the wrong owner."""

    def write(self, values: object) -> None:  # type: ignore[override]
        raise PermissionError("[Errno 13] Permission denied: '.env.new'")


def test_an_unexpected_error_after_the_app_is_stopped_still_leads_to_a_rollback(tmp_path: Path) -> None:
    updater, log, _verifier = make(tmp_path, NEW, healthy=("1.0.0",))
    updater.env = BrokenEnv(tmp_path / ".env")

    assert updater.run_once(NOW) == "rolled-back"

    assert log[-1] == "up app caddy"
    assert "Permission denied" in status(tmp_path)["message"]


def test_a_command_that_hangs_leads_to_a_rollback(tmp_path: Path) -> None:
    updater, log, _verifier = make(tmp_path, NEW, healthy=("1.0.0",))

    class HangingCompose(FakeCompose):
        def up(self, *services: str) -> None:
            if "hung once" not in self.log:
                self.log.append("hung once")
                raise subprocess.TimeoutExpired(["docker", "compose", "up"], 900)
            super().up(*services)

    updater.compose = HangingCompose(log)
    assert updater.run_once(NOW) == "rolled-back"
    assert log[-1] == "up app caddy"


def test_a_release_older_than_the_newest_ever_installed_is_refused_even_if_env_says_otherwise(tmp_path: Path) -> None:
    updater, log, _verifier = make(tmp_path, NEW)
    updater.high_water = fu.HighWaterMark(tmp_path / "status" / "newest-installed")
    updater.high_water.raise_to(fu.Version(1, 2, 0))

    assert updater.run_once(NOW) == "up-to-date"
    assert log == []


def test_installing_raises_the_newest_ever_installed(tmp_path: Path) -> None:
    updater, _log, _verifier = make(tmp_path, NEW)
    updater.high_water = fu.HighWaterMark(tmp_path / "status" / "newest-installed")
    assert updater.run_once(NOW) == "installed"
    assert updater.high_water.read() == fu.Version(1, 1, 0)


def test_a_quoted_version_in_env_is_read(tmp_path: Path) -> None:
    (tmp_path / ".env").write_text('FRANCA_VERSION="1.1.0"\n', encoding="utf-8")
    assert fu.EnvFile(tmp_path / ".env").read() == {"FRANCA_VERSION": "1.1.0"}


def test_a_development_build_that_is_rolled_back_to_is_recognised(tmp_path: Path) -> None:
    updater, _log, _verifier = make(tmp_path, NEW, healthy=(None, "0.1.0-dev"))
    (tmp_path / ".env").write_text("FRANCA_VERSION=0.1.0-dev\n", encoding="utf-8")
    assert updater.run_once(NOW) == "rolled-back"


@pytest.mark.parametrize("problem", ["placeholder", "no compose.yaml", "no .env"])
def test_a_wrong_bundle_folder_is_reported_and_nothing_is_done(tmp_path: Path, problem: str) -> None:
    updater, log, verifier = make(tmp_path, NEW)
    (tmp_path / "compose.yaml").write_text("services: {}\n", encoding="utf-8")
    updater.bundle = Path(fu.PLACEHOLDER_BUNDLE_DIR) if problem == "placeholder" else tmp_path
    if problem == "no compose.yaml":
        (tmp_path / "compose.yaml").unlink()
    if problem == "no .env":
        (tmp_path / ".env").unlink()

    assert updater.run_once(NOW) == "misconfigured"
    assert log == [] and verifier.checked == []


def test_a_right_bundle_folder_passes_the_check(tmp_path: Path) -> None:
    updater, _log, _verifier = make(tmp_path, NEW)
    (tmp_path / "compose.yaml").write_text("services: {}\n", encoding="utf-8")
    updater.bundle = tmp_path
    assert updater.run_once(NOW) == "installed"


@pytest.mark.parametrize(("given", "used"), [("03:15", "03:15"), ("3:15", "02:30"), ("24:00", "02:30"), ("soon", "02:30")])
def test_an_update_time_that_cannot_be_read_is_replaced_by_the_default(given: str, used: str) -> None:
    assert fu.update_time(given) == used


def test_a_failed_restore_copy_leaves_the_database_as_it_was(tmp_path: Path) -> None:
    import sqlite3

    live = tmp_path / "franca.db"
    with sqlite3.connect(live) as connection:
        connection.execute("CREATE TABLE t (x)")
    missing_snapshot = tmp_path / "snapshots" / "not-there.db"
    with pytest.raises(FileNotFoundError):
        exec(fu._with_arguments(fu.RESTORE_SCRIPT, str(missing_snapshot), str(live)), {})  # noqa: S102
    with sqlite3.connect(live) as connection:
        assert connection.execute("SELECT name FROM sqlite_master").fetchall() == [("t",)]


# --- reports to health monitoring (story E01-010)


class FakeMonitor(fu.Monitor):
    def __init__(self) -> None:
        self.reports: list[tuple[str, bool, str]] = []

    def report(self, key: str, success: bool, message: str) -> None:
        self.reports.append((key, success, message))


@pytest.mark.parametrize(
    ("release", "fail_on", "expected"),
    [
        (NEW, None, True),  # installed
        (fu.Release(fu.Version(1, 0, 0), {"app": APP, "caddy": CADDY}), None, True),  # up to date
        (NEW, {"up app caddy"}, False),  # rolled back
    ],
)
def test_each_run_is_reported_to_the_health_monitoring(
    tmp_path: Path, release: fu.Release, fail_on: set[str] | None, expected: bool
) -> None:
    updater, _log, _verifier = make(tmp_path, release, fail_on=fail_on)
    monitor = FakeMonitor()
    updater.monitor = monitor

    updater.run_once(NOW)

    assert len(monitor.reports) == 1
    key, success, message = monitor.reports[0]
    assert (key, success) == ("nightly_update", expected)
    assert message == status(tmp_path)["message"]


def test_the_state_is_reported_again_later_so_a_restart_of_the_monitoring_loses_nothing(tmp_path: Path) -> None:
    updater, _log, _verifier = make(tmp_path, NEW)
    monitor = FakeMonitor()
    updater.monitor = monitor
    updater.run_once(NOW)

    updater.report_state(NOW + timedelta(hours=5))

    assert [(key, success) for key, success, _message in monitor.reports] == [("nightly_update", True)] * 2


def test_no_successful_run_for_26_hours_is_reported_as_a_failure(tmp_path: Path) -> None:
    updater, _log, _verifier = make(tmp_path, NEW)
    monitor = FakeMonitor()
    updater.monitor = monitor
    updater.run_once(NOW)

    updater.report_state(NOW + timedelta(hours=27))

    key, success, message = monitor.reports[-1]
    assert (key, success) == ("nightly_update", False)
    assert "2026-12-07" in message


def test_a_failed_run_stays_a_failure_until_a_run_succeeds(tmp_path: Path) -> None:
    updater, _log, _verifier = make(tmp_path, NEW)
    monitor = FakeMonitor()
    updater.monitor = monitor
    updater.run_once(NOW)
    updater.releases = FakeReleases(fu.UpdateError("GitHub did not answer"))
    updater.run_once(NOW + timedelta(days=1))

    updater.report_state(NOW + timedelta(days=1, hours=1))

    key, success, message = monitor.reports[-1]
    assert (key, success) == ("nightly_update", False)
    assert "GitHub did not answer" in message


def test_before_the_first_run_the_state_is_reported_as_good(tmp_path: Path) -> None:
    updater, _log, _verifier = make(tmp_path, NEW)
    monitor = FakeMonitor()
    updater.monitor = monitor

    updater.report_state(NOW)

    assert monitor.reports == [("nightly_update", True, "No update has run yet")]


def test_a_report_is_a_post_with_the_token_and_the_reason(tmp_path: Path) -> None:
    token = tmp_path / "status_push_token"
    token.write_text("t" * 40 + "\n", encoding="utf-8")
    sent: list[urllib.request.Request] = []
    monitor = fu.Monitor("http://status:8080/", token, send=sent.append)

    monitor.report("nightly_update", False, "Starting app failed & more")

    request = sent[0]
    assert request.get_method() == "POST"
    assert request.full_url == (
        "http://status:8080/api/v1/endpoints/nightly_update/external?success=false&error=Starting+app+failed+%26+more"
    )
    assert request.get_header("Authorization") == "Bearer " + "t" * 40


def test_monitoring_that_cannot_be_reached_does_not_stop_the_updater(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    token = tmp_path / "status_push_token"
    token.write_text("t" * 40, encoding="utf-8")

    def unreachable(_request: urllib.request.Request) -> None:
        raise OSError("connection refused")

    fu.Monitor("http://status:8080", token, send=unreachable).report("nightly_update", True, "Installed")

    assert "connection refused" in capsys.readouterr().out


def test_without_a_push_token_nothing_is_reported(tmp_path: Path) -> None:
    token = tmp_path / "status_push_token"
    token.write_text("", encoding="utf-8")
    sent: list[urllib.request.Request] = []

    fu.Monitor("http://status:8080", token, send=sent.append).report("nightly_update", True, "Installed")

    assert sent == []


# --- reading from GitHub


class FakeResponse:
    def __init__(self, body: bytes, length: int | None = None) -> None:
        self.body = body
        self.headers = Message()
        if length is not None:
            self.headers["Content-Length"] = str(length)

    def __enter__(self) -> FakeResponse:
        return self

    def __exit__(self, *_exc: object) -> None:
        return None

    def read(self, size: int = -1) -> bytes:
        return self.body if size < 0 else self.body[:size]


def test_a_body_up_to_the_limit_is_read_whole(monkeypatch: pytest.MonkeyPatch) -> None:
    body = b"x" * 2_000_000
    monkeypatch.setattr(urllib.request, "urlopen", lambda request, timeout: FakeResponse(body))
    assert fu.http_fetch("https://example.org/cosign", limit=2_000_000) == body


def test_a_body_over_the_limit_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(urllib.request, "urlopen", lambda request, timeout: FakeResponse(b"x" * 1_000_001))
    with pytest.raises(fu.UpdateError, match="larger than"):
        fu.http_fetch("https://example.org/release.json")


# --- the socket proxy (stories E01-007 and E01-010)


def test_the_docker_api_is_checked_at_the_proxys_ping_address(monkeypatch: pytest.MonkeyPatch) -> None:
    asked: list[str] = []

    def answer(url: str, timeout: float) -> FakeResponse:
        asked.append(url)
        return FakeResponse(b"OK")

    monkeypatch.setattr(urllib.request, "urlopen", answer)

    assert fu.docker_api_probe("tcp://socket-proxy:2375")() is None
    assert asked == ["http://socket-proxy:2375/_ping"]


def test_a_proxy_that_does_not_answer_gives_the_reason(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(url: str, timeout: float) -> FakeResponse:
        raise OSError("Connection refused")

    monkeypatch.setattr(urllib.request, "urlopen", refuse)

    problem = fu.docker_api_probe("tcp://socket-proxy:2375")()

    assert problem is not None
    assert "Connection refused" in problem


def test_a_proxy_that_answers_something_else_is_a_problem(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(urllib.request, "urlopen", lambda url, timeout: FakeResponse(b"<html>Forbidden</html>"))

    assert fu.docker_api_probe("tcp://socket-proxy:2375")() is not None


@pytest.mark.parametrize(("problem", "success"), [(None, True), ("Connection refused", False)])
def test_the_state_of_the_docker_api_is_reported(tmp_path: Path, problem: str | None, success: bool) -> None:
    updater, _log, _verifier = make(tmp_path, NEW)
    monitor = FakeMonitor()
    updater.monitor = monitor
    updater.docker_api = lambda: problem

    updater.report_docker_api()

    assert len(monitor.reports) == 1
    key, reported, message = monitor.reports[0]
    assert (key, reported) == ("franca_socket-proxy", success)
    assert message
    if problem:
        assert problem in message


def test_without_a_docker_api_probe_nothing_is_reported(tmp_path: Path) -> None:
    updater, _log, _verifier = make(tmp_path, NEW)
    monitor = FakeMonitor()
    updater.monitor = monitor

    updater.report_docker_api()

    assert monitor.reports == []


def test_the_service_checks_the_proxy_each_minute_reports_its_state_each_hour_and_updates_at_night(tmp_path: Path) -> None:
    updater, _log, _verifier = make(tmp_path, NEW)
    monitor = FakeMonitor()
    updater.monitor = monitor
    updater.docker_api = lambda: None
    service = fu.Service(updater, "02:30", wake=NOW)

    for minute in range(61):
        service.tick(NOW - timedelta(hours=1) + timedelta(minutes=minute))
    keys = [key for key, _success, _message in monitor.reports]

    assert keys.count("franca_socket-proxy") == 61
    # The first tick reports the state; the run at 02:30 reports it after the update.
    assert keys.count("nightly_update") == 2
    assert status(tmp_path)["result"] == "installed"
    assert service.wake == NOW + timedelta(days=1)


@pytest.mark.parametrize(("wake_in", "sleep"), [(timedelta(hours=5), 60.0), (timedelta(seconds=30), 30.0), (-timedelta(minutes=1), 1.0)])
def test_the_service_sleeps_a_minute_at_most_and_wakes_for_the_update(tmp_path: Path, wake_in: timedelta, sleep: float) -> None:
    updater, _log, _verifier = make(tmp_path, NEW)
    service = fu.Service(updater, "02:30", wake=NOW + wake_in)

    assert service.seconds_to_sleep(NOW) == sleep


def test_a_garbled_answer_from_the_proxy_is_a_problem_and_not_an_error(monkeypatch: pytest.MonkeyPatch) -> None:
    def garbled(url: str, timeout: float) -> FakeResponse:
        raise http.client.BadStatusLine("garbage")

    monkeypatch.setattr(urllib.request, "urlopen", garbled)

    problem = fu.docker_api_probe("tcp://socket-proxy:2375")()

    assert problem is not None
    assert "garbage" in problem


def test_an_error_in_the_proxy_check_does_not_stop_the_nightly_update(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    updater, _log, _verifier = make(tmp_path, NEW)
    monitor = FakeMonitor()
    updater.monitor = monitor

    def broken() -> str | None:
        raise http.client.BadStatusLine("garbage")

    updater.docker_api = broken
    service = fu.Service(updater, "02:30", wake=NOW)

    service.tick(NOW)

    assert status(tmp_path)["result"] == "installed"
    printed = [json.loads(line) for line in capsys.readouterr().out.splitlines() if line.startswith("{")]
    assert {"result": "error", "step": "socket proxy check"} == {k: v for k, v in printed[0].items() if k != "message"}


def test_an_error_in_the_nightly_update_does_not_stop_the_proxy_check_at_the_next_tick(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    updater, _log, _verifier = make(tmp_path, NEW)
    monitor = FakeMonitor()
    updater.monitor = monitor
    updater.docker_api = lambda: None

    def broken(_self: fu.Updater, now: datetime) -> str:
        raise RuntimeError("the status volume is full")

    monkeypatch.setattr(fu.Updater, "run_once", broken)
    service = fu.Service(updater, "02:30", wake=NOW)

    service.tick(NOW)
    service.tick(NOW + timedelta(minutes=1))

    assert [key for key, _success, _message in monitor.reports].count("franca_socket-proxy") == 2
    assert service.wake == NOW + timedelta(days=1)


# --- the app on the restored copy, for the backup's monthly restore test (story E01-008)

SERVER_SOURCE = Path(__file__).resolve().parents[3] / "server" / "src"


def restore_check(tmp_path: Path) -> tuple[fu.Updater, list[Sequence[str]], Path]:
    folder = tmp_path / "restore-test"
    folder.mkdir()
    commands: list[Sequence[str]] = []

    def run_limited(command: Sequence[str], timeout: float) -> subprocess.CompletedProcess[str]:
        commands.append(command)
        return subprocess.CompletedProcess(command, 0, "", "")

    updater, _log, _verifier = make(tmp_path, NEW)

    def run(command: Sequence[str]) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(command, 0, "", "")

    updater.compose = fu.Compose(tmp_path, run=run, project_name="franca", run_limited=run_limited)
    updater.restore_test_dir = folder
    return updater, commands, folder


def test_without_a_request_no_container_is_started(tmp_path: Path) -> None:
    updater, commands, _folder = restore_check(tmp_path)

    updater.check_restored_copy()

    assert commands == []


REQUEST = "2026-12-07T03:30:00+00:00-0a1b2c3d"


def write_request(folder: Path, request: object = REQUEST) -> None:
    (folder / "request.json").write_text(json.dumps({"id": request}), encoding="utf-8")


def test_a_request_starts_the_app_on_the_restored_copy_in_a_one_off_container_once(tmp_path: Path) -> None:
    updater, commands, folder = restore_check(tmp_path)
    write_request(folder)

    updater.check_restored_copy()
    updater.check_restored_copy()

    assert len(commands) == 1
    command = list(commands[0])
    assert command[:6] == ["docker", "compose", "--project-directory", str(tmp_path), "--project-name", "franca"]
    assert command[6:12] == ["run", "--rm", "--no-deps", "--entrypoint", "python", "restore-check"]
    assert command[12] == "-c"


def test_a_request_that_has_its_answer_is_not_started_again(tmp_path: Path) -> None:
    updater, commands, folder = restore_check(tmp_path)
    write_request(folder)
    (folder / "answer.json").write_text(json.dumps({"id": REQUEST, "passed": True}), encoding="utf-8")

    updater.check_restored_copy()

    assert commands == []


@pytest.mark.parametrize("request_id", [7, None, "one", REQUEST + "x", "2026-12-07T03:30:00+00:00-0A1B2C3D", "x" * 2000])
def test_a_request_with_an_id_that_the_backup_does_not_make_is_ignored(tmp_path: Path, request_id: object) -> None:
    updater, commands, folder = restore_check(tmp_path)
    write_request(folder, request_id)

    updater.check_restored_copy()

    assert commands == []


@pytest.mark.parametrize("text", ["not json", "[1, 2]", "{" + " " * 2000 + '"id": "' + REQUEST + '"}'])
def test_a_request_file_that_cannot_be_read_or_is_too_long_is_ignored(tmp_path: Path, text: str) -> None:
    updater, commands, folder = restore_check(tmp_path)
    (folder / "request.json").write_text(text, encoding="utf-8")

    updater.check_restored_copy()

    assert commands == []


def test_only_the_last_request_tried_is_kept(tmp_path: Path) -> None:
    updater, commands, folder = restore_check(tmp_path)
    write_request(folder)
    updater.check_restored_copy()
    write_request(folder, REQUEST.replace("0a1b2c3d", "11111111"))
    updater.check_restored_copy()

    assert len(commands) == 2
    assert updater.restore_check_tried == REQUEST.replace("0a1b2c3d", "11111111")


def test_a_one_off_container_that_cannot_start_gets_a_failure_answer_for_the_backup(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    updater, _commands, folder = restore_check(tmp_path)
    updater.compose = fu.Compose(
        tmp_path, run_limited=lambda command, timeout: subprocess.CompletedProcess(command, 1, "", "no such image\n")
    )
    write_request(folder)

    updater.check_restored_copy()

    assert "restore-check-not-run" in capsys.readouterr().out
    answer = json.loads((folder / "answer.json").read_text(encoding="utf-8"))
    assert answer["id"] == REQUEST
    assert answer["passed"] is False
    assert "no such image" in answer["message"]


def test_a_one_off_container_that_hangs_gets_a_failure_answer_and_the_loop_goes_on(tmp_path: Path) -> None:
    updater, _commands, folder = restore_check(tmp_path)

    limits: list[float] = []

    def hangs(command: Sequence[str], timeout: float) -> subprocess.CompletedProcess[str]:
        limits.append(timeout)
        raise subprocess.TimeoutExpired(list(command), timeout)

    updater.compose = fu.Compose(tmp_path, run_limited=hangs)
    write_request(folder)

    updater.check_restored_copy()

    answer = json.loads((folder / "answer.json").read_text(encoding="utf-8"))
    assert answer["passed"] is False
    assert "600 seconds" in answer["message"]
    # The backup waits 15 minutes, so a hang is reported to it before it stops waiting.
    assert limits == [600]
    assert fu.RESTORE_CHECK_TIMEOUT < 15 * 60


def failing(tmp_path: Path) -> fu.Compose:
    return fu.Compose(tmp_path, run_limited=lambda command, timeout: subprocess.CompletedProcess(command, 1, "", "no such image\n"))


def test_a_link_planted_for_the_failure_answer_is_not_followed(tmp_path: Path) -> None:
    updater, _commands, folder = restore_check(tmp_path)
    updater.compose = failing(tmp_path)
    outside = tmp_path / "env-file"
    outside.write_text("FRANCA_VERSION=1.0.0\n", encoding="utf-8")
    (folder / "answer.json.new").symlink_to(outside)
    write_request(folder)

    updater.check_restored_copy()

    assert outside.read_text(encoding="utf-8") == "FRANCA_VERSION=1.0.0\n"
    answer_file = folder / "answer.json"
    assert answer_file.is_file() and not answer_file.is_symlink()
    assert json.loads(answer_file.read_text(encoding="utf-8"))["passed"] is False
    assert oct(answer_file.stat().st_mode & 0o777) == "0o644"


def test_a_failure_answer_that_cannot_be_written_is_printed_and_leaves_no_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    updater, _commands, folder = restore_check(tmp_path)
    updater.compose = failing(tmp_path)
    write_request(folder)

    def refuse(*_arguments: object) -> None:
        raise OSError("read-only file system")

    monkeypatch.setattr(fu.os, "replace", refuse)

    updater.check_restored_copy()

    assert "restore-check-answer-not-written" in capsys.readouterr().out
    assert sorted(path.name for path in folder.iterdir()) == ["request.json"]


def test_a_request_file_that_is_a_link_is_ignored(tmp_path: Path) -> None:
    updater, commands, folder = restore_check(tmp_path)
    elsewhere = tmp_path / "elsewhere.json"
    elsewhere.write_text(json.dumps({"id": REQUEST}), encoding="utf-8")
    (folder / "request.json").symlink_to(elsewhere)

    updater.check_restored_copy()

    assert commands == []


def test_a_request_file_that_is_a_named_pipe_is_ignored_without_waiting(tmp_path: Path) -> None:
    updater, commands, folder = restore_check(tmp_path)
    os.mkfifo(folder / "request.json")

    updater.check_restored_copy()

    assert commands == []


def test_an_id_with_digits_from_other_scripts_is_refused() -> None:
    assert fu.REQUEST_ID_PATTERN.fullmatch(REQUEST)
    assert not fu.REQUEST_ID_PATTERN.fullmatch(REQUEST.replace("2026", "\u0662\u0660\u0662\u0666"))


def test_an_error_in_the_restore_check_does_not_stop_the_nightly_update(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    updater, _commands, _folder = restore_check(tmp_path)

    def broken(_self: fu.Updater) -> None:
        raise PermissionError("the restore-test folder cannot be read")

    monkeypatch.setattr(fu.Updater, "check_restored_copy", broken)
    service = fu.Service(updater, "02:30", wake=NOW)

    service.tick(NOW)

    assert status(tmp_path)["result"] == "installed"


def test_the_service_looks_for_a_request_each_minute(tmp_path: Path) -> None:
    updater, commands, folder = restore_check(tmp_path)
    service = fu.Service(updater, "02:30", wake=NOW + timedelta(hours=5))
    service.tick(NOW)
    write_request(folder)

    service.tick(NOW + timedelta(minutes=1))

    assert len(commands) == 1


def run_check_script(folder: Path, port: int) -> dict[str, object]:
    """Runs the script of the one-off container on this computer, with the server's code, as the container would."""
    script = fu.restore_check_script(str(folder), port)
    # As in the container: production settings, with no session secret given. The script makes a throwaway one.
    environment = {
        "PATH": str(Path(sys.executable).parent) + ":/usr/bin:/bin",
        "PYTHONPATH": str(SERVER_SOURCE),
        "FRANCA_ENVIRONMENT": "production",
    }
    subprocess.run([sys.executable, "-c", script], env=environment, timeout=120, check=True, capture_output=True)
    answer: dict[str, object] = json.loads((folder / "answer.json").read_text(encoding="utf-8"))
    return answer


def free_port() -> int:
    import socket

    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port: int = probe.getsockname()[1]
        return port


def test_the_script_starts_the_app_on_a_restored_copy_and_reads_its_health_answer(tmp_path: Path) -> None:
    folder = tmp_path / "restore-test"
    folder.mkdir()
    environment = {"PYTHONPATH": str(SERVER_SOURCE), "FRANCA_DATABASE_PATH": str(folder / "franca.db"), "PATH": "/usr/bin:/bin"}
    subprocess.run([sys.executable, "-m", "franca.platform.migrate"], env=environment, check=True, capture_output=True)
    write_request(folder)

    answer = run_check_script(folder, free_port())

    assert answer["id"] == REQUEST
    assert answer["passed"] is True, answer
    assert answer["version"] == "0.1.0-dev"


def test_the_script_reports_a_copy_the_app_cannot_start_on(tmp_path: Path) -> None:
    folder = tmp_path / "restore-test"
    folder.mkdir()
    (folder / "franca.db").write_bytes(b"not a database, but long enough to be read as a file " * 100)
    write_request(folder)

    answer = run_check_script(folder, free_port())

    assert answer["id"] == REQUEST
    assert answer["passed"] is False
    assert answer["message"]


class StubbornServer:
    """Stands in for the app's process in the script: it does not stop when asked to."""

    def __init__(self, *_arguments: object, **_options: object) -> None:
        self.killed = False

    def poll(self) -> None:
        return None

    def terminate(self) -> None:
        pass

    def kill(self) -> None:
        self.killed = True
        StubbornServer.last = self

    def wait(self, timeout: float | None = None) -> int:
        if timeout is not None and not self.killed:
            raise subprocess.TimeoutExpired("app", timeout)
        return 0


def test_the_script_writes_its_answer_when_the_app_does_not_stop(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    folder = tmp_path / "restore-test"
    folder.mkdir()
    (folder / "franca.db").write_bytes(b"")
    write_request(folder)
    monkeypatch.setattr(sys, "argv", list(sys.argv))
    monkeypatch.setattr(subprocess, "run", lambda *_a, **_k: subprocess.CompletedProcess([], 0, "", ""))
    monkeypatch.setattr(subprocess, "Popen", StubbornServer)
    monkeypatch.setattr(urllib.request, "urlopen", lambda url, timeout: FakeResponse(b'{"status": "ok", "version": "1.4.0"}'))
    monkeypatch.setenv("TMPDIR", str(tmp_path))

    exec(fu.restore_check_script(str(folder), 8000), {})  # noqa: S102 - the script of the one-off container, run here with stand-ins

    answer = json.loads((folder / "answer.json").read_text(encoding="utf-8"))
    assert answer["passed"] is True
    assert StubbornServer.last.killed


class FlakyOpener:
    """Stands in for urlopen: raises the given errors in turn, then answers with the body."""

    def __init__(self, errors: list[Exception], body: bytes = b"ok", short_answers: int = 0) -> None:
        self.errors = errors
        self.body = body
        self.short_answers = short_answers
        self.calls = 0

    def __call__(self, request: urllib.request.Request, timeout: float) -> FakeResponse:
        self.calls += 1
        if self.errors:
            raise self.errors.pop(0)
        if self.short_answers:
            self.short_answers -= 1
            return FakeResponse(self.body[: len(self.body) // 2], length=len(self.body))
        return FakeResponse(self.body, length=len(self.body))


@pytest.mark.parametrize(
    "error",
    [
        TimeoutError("timed out"),
        urllib.error.URLError(TimeoutError("timed out")),
        ConnectionResetError("reset"),
        urllib.error.HTTPError("https://example.org/cosign", 503, "Service Unavailable", Message(), None),
    ],
)
def test_a_download_that_times_out_or_meets_a_server_error_is_tried_again(monkeypatch: pytest.MonkeyPatch, error: Exception) -> None:
    opener = FlakyOpener([error])
    pauses: list[float] = []
    monkeypatch.setattr(urllib.request, "urlopen", opener)

    assert fu.http_fetch("https://example.org/cosign", pause=pauses.append) == b"ok"
    assert opener.calls == 2
    assert pauses == [fu.RETRY_PAUSES[0]]


def test_a_download_is_given_up_after_the_last_try(monkeypatch: pytest.MonkeyPatch) -> None:
    opener = FlakyOpener([TimeoutError("timed out") for _ in range(len(fu.RETRY_PAUSES) + 1)])
    pauses: list[float] = []
    monkeypatch.setattr(urllib.request, "urlopen", opener)

    with pytest.raises(TimeoutError):
        fu.http_fetch("https://example.org/cosign", pause=pauses.append)
    assert opener.calls == len(fu.RETRY_PAUSES) + 1
    assert pauses == list(fu.RETRY_PAUSES)


@pytest.mark.parametrize(
    "error",
    [
        urllib.error.HTTPError("https://example.org/cosign", 404, "Not Found", Message(), None),
        urllib.error.HTTPError("https://example.org/cosign", 499, "Client Closed Request", Message(), None),
        urllib.error.URLError("unknown url type"),
        urllib.error.URLError(ssl.SSLCertVerificationError("certificate verify failed")),
    ],
)
def test_a_client_error_or_a_bad_certificate_is_not_tried_again(monkeypatch: pytest.MonkeyPatch, error: Exception) -> None:
    opener = FlakyOpener([error])
    pauses: list[float] = []
    monkeypatch.setattr(urllib.request, "urlopen", opener)

    with pytest.raises(urllib.error.URLError):
        fu.http_fetch("https://example.org/cosign", pause=pauses.append)
    assert opener.calls == 1
    assert pauses == []


def test_an_answer_cut_short_is_tried_again(monkeypatch: pytest.MonkeyPatch) -> None:
    opener = FlakyOpener([], body=b"0123456789", short_answers=1)
    pauses: list[float] = []
    monkeypatch.setattr(urllib.request, "urlopen", opener)

    assert fu.http_fetch("https://example.org/cosign", pause=pauses.append) == b"0123456789"
    assert opener.calls == 2
    assert pauses == [fu.RETRY_PAUSES[0]]


def test_a_body_over_the_limit_is_not_tried_again(monkeypatch: pytest.MonkeyPatch) -> None:
    opener = FlakyOpener([], body=b"x" * 11)
    monkeypatch.setattr(urllib.request, "urlopen", opener)

    with pytest.raises(fu.UpdateError, match="larger than"):
        fu.http_fetch("https://example.org/release.json", limit=10, pause=lambda _seconds: None)
    assert opener.calls == 1


# --- the update on request (story E01-019)


class OneRun:
    """A stand-in for the updater that records each run and gives the result it was made with."""

    def __init__(self, result: str) -> None:
        self.result = result
        self.runs: list[datetime] = []

    def run_once(self, now: datetime) -> str:
        self.runs.append(now)
        return self.result


@pytest.mark.parametrize(("result", "exit_code"), [("installed", 0), ("up-to-date", 0), ("rolled-back", 1), ("check-failed", 1)])
def test_once_runs_one_update_now_and_exits_with_its_result(monkeypatch: pytest.MonkeyPatch, result: str, exit_code: int) -> None:
    """The owner starts an update now with `docker compose exec updater python /app/franca_updater.py --once`
    (docs/m0-rehearsal.md). It runs one check and install, in place of the nightly loop, and the exit code says whether
    it succeeded."""
    updater = OneRun(result)
    monkeypatch.setattr(fu, "from_environment", lambda environ: updater)
    monkeypatch.setattr(fu.time, "sleep", lambda seconds: pytest.fail("--once must not start the nightly loop"))

    assert fu.main(["--once"], environ={}) == exit_code
    assert len(updater.runs) == 1


# --- the backup, the socket proxy and the updater after an update (story E01-018)

BACKUP = f"ghcr.io/franca-language-learning/franca-backup@sha256:{'1' * 64}"
OLD_BACKUP = f"ghcr.io/franca-language-learning/franca-backup@sha256:{'2' * 64}"
UPDATER = f"ghcr.io/franca-language-learning/franca-updater@sha256:{'3' * 64}"
OLD_UPDATER = f"ghcr.io/franca-language-learning/franca-updater@sha256:{'4' * 64}"
WITH_HELPERS = fu.Release(fu.Version(1, 1, 0), {"app": APP, "caddy": CADDY, "backup": BACKUP, "updater": UPDATER})


def with_helpers(tmp_path: Path, profiles: str = "updates,backups") -> None:
    env = tmp_path / ".env"
    env.write_text(
        env.read_text(encoding="utf-8")
        + f"COMPOSE_PROFILES={profiles}\nFRANCA_BACKUP_IMAGE={OLD_BACKUP}\nFRANCA_UPDATER_IMAGE={OLD_UPDATER}\n",
        encoding="utf-8",
    )


def fake_compose(updater: fu.Updater) -> FakeCompose:
    assert isinstance(updater.compose, FakeCompose)
    return updater.compose


def test_a_new_backup_image_replaces_the_backup_container_once_the_app_is_healthy(tmp_path: Path) -> None:
    updater, log, _verifier = make(tmp_path, WITH_HELPERS)
    with_helpers(tmp_path)
    fake_compose(updater).stale = {"backup"}

    assert updater.run_once(NOW) == "installed"

    assert log[-2:] == ["up app caddy", "up backup"]
    # The backup's health check runs every five minutes, so the wait is longer than that.
    assert (fake_compose(updater).waits["backup"] or 0) > 300
    assert fu.EnvFile(tmp_path / ".env").read()["FRANCA_BACKUP_IMAGE"] == BACKUP
    assert "backup" in status(tmp_path)["message"]


def test_the_backup_is_not_replaced_while_restic_runs_in_it(tmp_path: Path) -> None:
    updater, log, _verifier = make(tmp_path, WITH_HELPERS)
    with_helpers(tmp_path)
    fake_compose(updater).stale = {"backup"}
    fake_compose(updater).busy_answers = [True, True, False]
    pauses: list[float] = []
    updater.sleep = pauses.append

    assert updater.run_once(NOW) == "installed"

    assert log[-1] == "up backup"
    assert len(pauses) == 2


def test_a_backup_that_is_still_running_after_the_wait_is_replaced_at_the_next_run(tmp_path: Path) -> None:
    updater, log, _verifier = make(tmp_path, WITH_HELPERS)
    with_helpers(tmp_path)
    fake_compose(updater).stale = {"backup"}
    fake_compose(updater).busy_answers = [True] * (fu.BACKUP_BUSY_CHECKS + 1)

    assert updater.run_once(NOW) == "installed"

    assert "up backup" not in log
    assert "next" in status(tmp_path)["message"]


def test_a_backup_image_that_does_not_start_is_put_back_and_the_owner_is_alerted(tmp_path: Path) -> None:
    updater, log, _verifier = make(tmp_path, WITH_HELPERS, fail_on={"up backup"})
    with_helpers(tmp_path)
    fake_compose(updater).stale = {"backup"}
    fake_compose(updater).containers = {"backup": OLD_BACKUP}
    monitor = FakeMonitor()
    updater.monitor = monitor

    assert updater.run_once(NOW) == "partly-updated"

    assert log[-2:] == ["up backup", "up backup"]
    env = fu.EnvFile(tmp_path / ".env").read()
    assert env["FRANCA_BACKUP_IMAGE"] == OLD_BACKUP
    assert env["FRANCA_APP_IMAGE"] == APP
    assert status(tmp_path)["installed"] == "1.1.0"
    key, success, message = monitor.reports[-1]
    assert (key, success) == ("nightly_update", False)
    assert "backup" in message


def test_the_backup_is_left_alone_when_the_backups_are_switched_off(tmp_path: Path) -> None:
    updater, log, _verifier = make(tmp_path, WITH_HELPERS)
    with_helpers(tmp_path, profiles="updates")
    fake_compose(updater).stale = {"backup"}

    assert updater.run_once(NOW) == "installed"

    assert "up backup" not in log


def test_a_backup_left_on_an_old_image_is_replaced_by_a_run_with_no_new_release(tmp_path: Path) -> None:
    updater, log, _verifier = make(tmp_path, fu.Release(fu.Version(1, 0, 0), {"app": APP, "caddy": CADDY}))
    with_helpers(tmp_path)
    fake_compose(updater).stale = {"backup"}

    assert updater.run_once(NOW) == "up-to-date"

    assert log == ["up backup"]


def test_the_updater_hands_over_to_a_one_off_container_after_writing_its_status(tmp_path: Path) -> None:
    updater, log, _verifier = make(tmp_path, WITH_HELPERS)
    with_helpers(tmp_path)
    compose = fake_compose(updater)
    compose.stale = {"backup", "updater"}
    written_before: list[dict[str, str]] = []

    def hand_over() -> None:
        written_before.append(status(tmp_path))
        compose.stale.discard("updater")  # the hand-over container replaces the updater

    compose.on_hand_over = hand_over

    assert updater.run_once(NOW) == "installed"

    # The app and the others first, then the backup, and the updater last, from outside its own container.
    assert log[-3:] == ["up app caddy", "up backup", "hand-over"]
    assert written_before[0]["result"] == "installed"
    assert "hand-over" in written_before[0]["message"]
    assert status(tmp_path)["result"] == "installed"


def test_the_hand_over_container_runs_the_image_of_the_updater_that_is_running(tmp_path: Path) -> None:
    # The code that replaces the updater, and puts the old one back when the new one does not start, is the code that
    # has worked so far, so a broken new updater image cannot remove the updater that works.
    updater, _log, _verifier = make(tmp_path, WITH_HELPERS)
    with_helpers(tmp_path)
    compose = fake_compose(updater)
    compose.stale = {"updater"}
    compose.containers = {"updater": OLD_UPDATER}
    seen: list[dict[str, str]] = []

    def hand_over() -> None:
        seen.append(fu.EnvFile(tmp_path / ".env").read())
        compose.stale.discard("updater")

    compose.on_hand_over = hand_over

    assert updater.run_once(NOW) == "installed"

    assert seen[0][fu.HAND_OVER_IMAGE_KEY] == OLD_UPDATER
    assert seen[0]["FRANCA_UPDATER_IMAGE"] == UPDATER


def test_without_an_updater_container_the_hand_over_runs_the_updater_image_in_env(tmp_path: Path) -> None:
    updater, _log, _verifier = make(tmp_path, fu.Release(fu.Version(1, 0, 0), {"app": APP, "caddy": CADDY}))
    with_helpers(tmp_path)
    fu.EnvFile(tmp_path / ".env").write({fu.HAND_OVER_IMAGE_KEY: "an image from an earlier night"})
    fake_compose(updater).stale = {"socket-proxy"}

    assert updater.run_once(NOW) == "up-to-date"

    assert fu.EnvFile(tmp_path / ".env").read()[fu.HAND_OVER_IMAGE_KEY] == OLD_UPDATER


def test_the_wait_ends_when_the_hand_over_adds_a_problem_to_a_night_that_was_partly_updated_already(tmp_path: Path) -> None:
    updater, _log, _verifier = make(tmp_path, WITH_HELPERS, fail_on={"up backup"})
    with_helpers(tmp_path)
    compose = fake_compose(updater)
    compose.stale = {"backup", "updater"}
    compose.containers = {"backup": OLD_BACKUP, "updater": OLD_UPDATER}
    pauses: list[float] = []

    def pause(seconds: float) -> None:
        pauses.append(seconds)
        if len(pauses) == 3:  # the hand-over container finds its problem on the third look
            updater._add_problem("The new updater image did not start")

    updater.sleep = pause

    assert updater.run_once(NOW) == "partly-updated"

    # The updater waits for the hand-over container's answer instead of returning at once, while the socket proxy may be
    # stopped, and the hand-over container's problem is kept in the status file.
    assert pauses == [fu.HAND_OVER_PAUSE] * 3
    assert "The new updater image did not start" in status(tmp_path)["message"]


def test_a_hand_over_that_does_not_replace_the_updater_is_reported(tmp_path: Path) -> None:
    updater, _log, _verifier = make(tmp_path, WITH_HELPERS)
    with_helpers(tmp_path)
    fake_compose(updater).stale = {"updater"}
    pauses: list[float] = []
    updater.sleep = pauses.append

    assert updater.run_once(NOW) == "partly-updated"

    assert sum(pauses) >= fu.HAND_OVER_DELAY + 2 * fu.HELPER_WAIT
    assert "did not replace the updater" in status(tmp_path)["message"]


def test_a_hand_over_container_that_cannot_start_is_reported(tmp_path: Path) -> None:
    updater, _log, _verifier = make(tmp_path, WITH_HELPERS, fail_on={"hand-over"})
    with_helpers(tmp_path)
    fake_compose(updater).stale = {"updater"}

    assert updater.run_once(NOW) == "partly-updated"

    assert "hand-over container could not be started" in status(tmp_path)["message"]


def test_a_socket_proxy_on_another_image_than_compose_yaml_names_is_handed_over_too(tmp_path: Path) -> None:
    updater, log, _verifier = make(tmp_path, fu.Release(fu.Version(1, 0, 0), {"app": APP, "caddy": CADDY}))
    with_helpers(tmp_path)
    fake_compose(updater).stale = {"socket-proxy"}

    assert updater.run_once(NOW) == "up-to-date"

    assert log == ["hand-over"]


def test_nothing_is_handed_over_when_the_updates_are_switched_off(tmp_path: Path) -> None:
    updater, log, _verifier = make(tmp_path, WITH_HELPERS)
    with_helpers(tmp_path, profiles="backups")
    fake_compose(updater).stale = {"updater", "socket-proxy"}

    assert updater.run_once(NOW) == "installed"

    assert "hand-over" not in log


def test_no_helper_is_replaced_after_a_rollback(tmp_path: Path) -> None:
    updater, log, _verifier = make(tmp_path, WITH_HELPERS, healthy=(None, "1.0.0"))
    with_helpers(tmp_path)
    fake_compose(updater).stale = {"backup", "updater"}

    assert updater.run_once(NOW) == "rolled-back"

    assert "up backup" not in log and "hand-over" not in log


def hand_over_updater(tmp_path: Path, fail_on: set[str] | None = None) -> tuple[fu.Updater, list[str]]:
    updater, log, _verifier = make(tmp_path, NEW, fail_on=fail_on)
    with_helpers(tmp_path)
    fu.EnvFile(tmp_path / ".env").write({"FRANCA_UPDATER_IMAGE": UPDATER})
    updater.status.write(result="installed", message="Installed 1.1.0", lastSucceededAt="2026-12-07T02:30:00+00:00")
    compose = fake_compose(updater)
    compose.containers = {"updater": OLD_UPDATER}
    return updater, log


def test_the_hand_over_replaces_the_socket_proxy_and_then_the_updater(tmp_path: Path) -> None:
    updater, log = hand_over_updater(tmp_path)
    fake_compose(updater).stale = {"updater", "socket-proxy"}
    pauses: list[float] = []
    updater.sleep = pauses.append

    assert updater.hand_over() == "handed-over"

    assert log == ["up socket-proxy", "up updater"]
    # The run that started the hand-over is given time to finish first.
    assert pauses == [fu.HAND_OVER_DELAY]
    assert status(tmp_path)["result"] == "installed"


def test_the_hand_over_leaves_a_service_that_is_up_to_date(tmp_path: Path) -> None:
    updater, log = hand_over_updater(tmp_path)
    fake_compose(updater).stale = {"updater"}

    assert updater.hand_over() == "handed-over"

    assert log == ["up updater"]


def test_an_updater_image_that_does_not_start_is_put_back_by_the_hand_over(tmp_path: Path) -> None:
    updater, log = hand_over_updater(tmp_path, fail_on={"up updater"})
    fake_compose(updater).stale = {"updater"}

    assert updater.hand_over() == "partly-updated"

    assert log == ["up updater", "up updater"]
    assert fu.EnvFile(tmp_path / ".env").read()["FRANCA_UPDATER_IMAGE"] == OLD_UPDATER
    written = status(tmp_path)
    assert written["result"] == "partly-updated"
    assert "Installed 1.1.0" in written["message"]
    assert "updater" in written["message"]
    assert written["lastSucceededAt"] == "2026-12-07T02:30:00+00:00"


def test_the_problem_is_in_the_status_file_before_the_old_updater_is_started_again(tmp_path: Path) -> None:
    # The old updater reports the status file to health monitoring as soon as it starts, so the problem has to be there
    # by then, or the alert would wait for the next hourly report.
    updater, log = hand_over_updater(tmp_path, fail_on={"up updater"})
    compose = fake_compose(updater)
    compose.stale = {"updater"}
    seen: list[str] = []
    compose.on_up = lambda services: seen.append(status(tmp_path)["result"])

    assert updater.hand_over() == "partly-updated"

    assert log == ["up updater", "up updater"]
    assert seen == ["installed", "partly-updated"]
    assert "The old one was started again" in status(tmp_path)["message"]


def test_when_the_old_updater_does_not_start_either_that_is_in_the_status_file(tmp_path: Path) -> None:
    updater, log = hand_over_updater(tmp_path, fail_on={"up updater"})
    compose = fake_compose(updater)
    compose.stale = {"updater"}
    compose.on_up = lambda services: compose.fail_on.add("up updater") if log else None

    assert updater.hand_over() == "partly-updated"

    message = status(tmp_path)["message"]
    assert "The new updater image did not start" in message
    assert "Starting the old one failed too" in message


def test_when_the_new_socket_proxy_does_not_start_the_updater_is_not_replaced(tmp_path: Path) -> None:
    updater, log = hand_over_updater(tmp_path, fail_on={"up socket-proxy"})
    fake_compose(updater).stale = {"updater", "socket-proxy"}

    assert updater.hand_over() == "partly-updated"

    assert log == ["up socket-proxy"]
    assert "socket-proxy" in status(tmp_path)["message"]


def test_a_failed_hand_over_is_reported_to_the_health_monitoring_by_the_next_report(tmp_path: Path) -> None:
    updater, _log = hand_over_updater(tmp_path, fail_on={"up updater"})
    fake_compose(updater).stale = {"updater"}
    monitor = FakeMonitor()
    updater.monitor = monitor
    updater.hand_over()

    updater.report_state(NOW + timedelta(minutes=5))

    key, success, message = monitor.reports[-1]
    assert (key, success) == ("nightly_update", False)
    assert "updater" in message


def recorded(tmp_path: Path, answers: dict[str, str]) -> tuple[fu.Compose, list[list[str]]]:
    """A Compose whose commands are recorded and answered by the first key that the command line contains."""
    commands: list[list[str]] = []

    def run(command: Sequence[str]) -> subprocess.CompletedProcess[str]:
        commands.append(list(command))
        line = " ".join(command)
        for part, answer in answers.items():
            if part in line:
                return subprocess.CompletedProcess(command, 0, answer, "")
        return subprocess.CompletedProcess(command, 1, "", "not found")

    return fu.Compose(tmp_path, run=run, project_name="franca"), commands


def test_a_service_is_out_of_date_when_its_container_was_made_from_another_image(tmp_path: Path) -> None:
    compose, commands = recorded(
        tmp_path,
        {
            "config --format json backup": json.dumps({"services": {"backup": {"image": BACKUP}}}),
            "ps --all --quiet backup": "c0ffee\n",
            "inspect --format {{.Image}} c0ffee": "sha256:old\n",
            f"image inspect --format {{{{.Id}}}} {BACKUP}": "sha256:new\n",
        },
    )

    assert compose.out_of_date(["backup"]) == ["backup"]
    assert [
        "docker",
        "compose",
        "--project-directory",
        str(tmp_path),
        "--project-name",
        "franca",
        "config",
        "--format",
        "json",
        "backup",
    ] in commands


def test_a_service_whose_container_has_the_image_named_is_up_to_date(tmp_path: Path) -> None:
    compose, _commands = recorded(
        tmp_path,
        {
            "config --format json backup": json.dumps({"services": {"backup": {"image": BACKUP}}}),
            "ps --all --quiet backup": "c0ffee\n",
            "inspect --format {{.Image}} c0ffee": "sha256:same\n",
            "image inspect": "sha256:same\n",
        },
    )

    assert compose.out_of_date(["backup"]) == []


def test_a_service_with_no_container_is_not_started_by_the_comparison(tmp_path: Path) -> None:
    compose, _commands = recorded(tmp_path, {"ps --all --quiet backup": ""})

    assert compose.out_of_date(["backup"]) == []


def test_the_image_reference_of_a_container_is_read_for_a_put_back(tmp_path: Path) -> None:
    compose, _commands = recorded(tmp_path, {"ps --all --quiet updater": "c0ffee\n", "{{.Config.Image}} c0ffee": f"{OLD_UPDATER}\n"})

    assert compose.container_image("updater") == OLD_UPDATER


def test_restic_in_the_backup_is_found_in_the_list_of_its_processes(tmp_path: Path) -> None:
    listing = "SERVICE  #  UID  PID  PPID  C  STIME  TTY  TIME  CMD\nbackup  1  10001  12  1  0  02:31  ?  00:00:01  restic backup /data\n"
    compose, _commands = recorded(tmp_path, {"top backup": listing})

    assert compose.busy("backup", "restic") is True
    assert compose.busy("backup", "cosign") is False


def test_the_hand_over_container_is_started_detached_and_removed_when_it_ends(tmp_path: Path) -> None:
    compose, commands = recorded(tmp_path, {"run --detach": "c0ffee\n"})

    compose.start_hand_over()

    assert commands[-1][-5:] == ["run", "--detach", "--rm", "--no-deps", "updater-handover"]


def test_hand_over_in_the_command_line_runs_the_hand_over_and_exits_with_its_result(monkeypatch: pytest.MonkeyPatch) -> None:
    class HandOver:
        def hand_over(self) -> str:
            return "partly-updated"

    monkeypatch.setattr(fu, "from_environment", lambda environ: HandOver())
    monkeypatch.setattr(fu.time, "sleep", lambda seconds: pytest.fail("--hand-over must not start the nightly loop"))

    assert fu.main(["--hand-over"], environ={}) == 1


def test_the_wait_for_the_hand_over_goes_on_while_the_socket_proxy_is_replaced(tmp_path: Path) -> None:
    updater, _log, _verifier = make(tmp_path, WITH_HELPERS)
    with_helpers(tmp_path)
    compose = fake_compose(updater)
    compose.stale = {"updater", "socket-proxy"}
    answers: list[list[str] | Exception] = [fu.UpdateError("Looking for the container of updater failed: connection refused"), []]
    original = compose.out_of_date

    def out_of_date(services: Sequence[str]) -> list[str]:
        if compose.log[-1:] != ["hand-over"] or not answers:
            return original(services)
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    compose.out_of_date = out_of_date  # type: ignore[method-assign]

    assert updater.run_once(NOW) == "installed"

    assert answers == []


def test_the_image_of_a_service_is_read_without_the_images_of_the_services_it_depends_on(tmp_path: Path) -> None:
    # `docker compose config --images updater` also prints the socket proxy's image, because the updater depends on it,
    # so the updater looked out of date after it was replaced (seen in the update rehearsal).
    configured = {
        "services": {"socket-proxy": {"image": "lscr.io/linuxserver/socket-proxy@sha256:" + "5" * 64}, "updater": {"image": UPDATER}}
    }
    compose, _commands = recorded(
        tmp_path,
        {
            "config --format json updater": json.dumps(configured),
            "ps --all --quiet updater": "c0ffee\n",
            "inspect --format {{.Image}} c0ffee": "sha256:new\n",
            f"image inspect --format {{{{.Id}}}} {UPDATER}": "sha256:new\n",
        },
    )

    assert compose.out_of_date(["updater"]) == []


def test_a_service_that_is_being_recreated_counts_as_out_of_date(tmp_path: Path) -> None:
    # While Compose recreates a container, the new one exists under a temporary name beside the old one (seen in the
    # update rehearsal), so the updater's replacement is not taken as done too early.
    compose, _commands = recorded(
        tmp_path,
        {
            "config --format json updater": json.dumps({"services": {"updater": {"image": UPDATER}}}),
            "ps --all --quiet updater": "c0ffee\nbadbad\n",
            "inspect --format {{.Image}} c0ffee badbad": "sha256:new\nsha256:old\n",
            f"image inspect --format {{{{.Id}}}} {UPDATER}": "sha256:new\n",
        },
    )

    assert compose.out_of_date(["updater"]) == ["updater"]
