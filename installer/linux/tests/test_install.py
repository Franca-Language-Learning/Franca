"""Tests for the Linux part of the installer (story E01-011), with stand-ins for docker, GitHub and ntfy.

The rehearsal with real containers is infra/tests/rehearse_install.py.
"""

import ast
import hashlib
import json
import os
import shutil
import subprocess
import sys
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "installer" / "linux"))
sys.path.insert(0, str(ROOT / "infra" / "updater"))

import franca_install as fi  # noqa: E402
import franca_updater as fu  # noqa: E402

DIGEST = "sha256:" + "a" * 64
IMAGES = {
    service: f"ghcr.io/franca-language-learning/franca-{service}@{DIGEST}"
    for service in ("app", "caddy", "updater", "backup", "tailscale", "status")
}
RELEASE = fu.Release(fu.Version(1, 0, 0), IMAGES)


def answers(tmp_path: Path, **changes: object) -> fi.Answers:
    backups = tmp_path / "disk-j"
    backups.mkdir(exist_ok=True)
    values = {
        "owner_email": "owner@example.org",
        "google_client_id": "123-abc.apps.googleusercontent.com",
        "google_client_secret": "GOCSPX-secret-value",
        "tailscale_authkey": "tskey-auth-test",
        "backup_dir": str(backups / "franca-backups"),
    } | changes
    return fi.Answers.from_json(json.dumps(values))


# --- the answers


def test_answers_are_read_from_json(tmp_path: Path) -> None:
    given = answers(tmp_path)
    assert given.owner_email == "owner@example.org"
    assert given.backup_dir == tmp_path / "disk-j" / "franca-backups"
    assert given.tailscale_hostname == "franca"


@pytest.mark.parametrize(
    ("field", "value", "named"),
    [
        ("owner_email", "not an address", "e-mail"),
        ("google_client_id", "123-abc", "Google client ID"),
        ("tailscale_authkey", "tskey-api-123", "Tailscale auth key"),
        ("backup_dir", "relative/folder", "backup folder"),
        ("google_client_secret", "line\nbreak", "Google client secret"),
    ],
)
def test_an_answer_that_cannot_be_right_is_refused_with_a_message(tmp_path: Path, field: str, value: str, named: str) -> None:
    with pytest.raises(fi.InstallError, match=named):
        answers(tmp_path, **{field: value})


def test_the_heartbeat_address_is_optional(tmp_path: Path) -> None:
    assert answers(tmp_path).healthchecks_ping_url == ""
    given = answers(
        tmp_path,
        healthchecks_ping_url=" https://hc-ping.com/0f5a7c2e-1b3d-4e8f-9a6b-2c4d6e8f0a1b ",
    )
    assert given.healthchecks_ping_url == "https://hc-ping.com/0f5a7c2e-1b3d-4e8f-9a6b-2c4d6e8f0a1b"


@pytest.mark.parametrize(
    "value",
    [
        "http://hc-ping.com/0f5a7c2e-1b3d-4e8f-9a6b-2c4d6e8f0a1b",
        "https://hc-ping.com/0f5a7c2e-1b3d-4e8f-9a6b-2c4d6e8f0a1b?x=1",
        "https://hc-ping.com/0f5a7c2e-1b3d-4e8f-9a6b-2c4d6e8f0a1b/fail",
        "https://example.org/0f5a7c2e-1b3d-4e8f-9a6b-2c4d6e8f0a1b",
        "https://hc-ping.com.example.org/0f5a7c2e-1b3d-4e8f-9a6b-2c4d6e8f0a1b",
        "https://hc-ping.com/abc123",
        "hc-ping.com/0f5a7c2e-1b3d-4e8f-9a6b-2c4d6e8f0a1b",
        "https://hc-ping.com/",
    ],
)
def test_a_heartbeat_address_that_cannot_be_right_is_refused(tmp_path: Path, value: str) -> None:
    with pytest.raises(fi.InstallError, match="healthchecks.io"):
        answers(tmp_path, healthchecks_ping_url=value)


def test_the_heartbeat_address_is_written_as_a_secret_and_not_to_env(
    tmp_path: Path,
) -> None:
    url = "https://hc-ping.com/0f5a7c2e-1b3d-4e8f-9a6b-2c4d6e8f0a1b"
    given = answers(tmp_path, healthchecks_ping_url=url)
    bundle = tmp_path / "bundle"
    bundle.mkdir()

    fi.write_secrets(bundle / "secrets", given)
    fi.write_env(bundle, RELEASE, given, tailscale_name=None)

    assert (bundle / "secrets" / "healthchecks_ping_url").read_text(encoding="utf-8") == url
    assert oct((bundle / "secrets" / "healthchecks_ping_url").stat().st_mode & 0o777) == "0o644"
    assert url not in (bundle / ".env").read_text(encoding="utf-8")
    assert "0f5a7c2e" not in repr(given)


PING_URL = "https://hc-ping.com/0f5a7c2e-1b3d-4e8f-9a6b-2c4d6e8f0a1b"


def test_without_a_heartbeat_address_on_a_first_installation_the_secret_file_is_empty(
    tmp_path: Path,
) -> None:
    folder = tmp_path / "secrets"

    fi.write_secrets(folder, answers(tmp_path))

    assert (folder / "healthchecks_ping_url").read_text(encoding="utf-8") == ""


def test_an_empty_answer_in_a_later_run_keeps_the_saved_address(tmp_path: Path) -> None:
    folder = tmp_path / "secrets"
    fi.write_secrets(folder, answers(tmp_path, healthchecks_ping_url=PING_URL))

    fi.write_secrets(folder, answers(tmp_path))

    assert (folder / "healthchecks_ping_url").read_text(encoding="utf-8") == PING_URL


@pytest.mark.parametrize("value", ["off", " OFF "])
def test_off_switches_the_heartbeat_off(tmp_path: Path, value: str) -> None:
    folder = tmp_path / "secrets"
    fi.write_secrets(folder, answers(tmp_path, healthchecks_ping_url=PING_URL))

    fi.write_secrets(folder, answers(tmp_path, healthchecks_ping_url=value))

    assert (folder / "healthchecks_ping_url").read_text(encoding="utf-8") == ""


def test_the_refusal_of_a_heartbeat_address_says_what_to_do_after_the_questions(
    tmp_path: Path,
) -> None:
    with pytest.raises(fi.InstallError) as refused:
        answers(tmp_path, healthchecks_ping_url="https://example.org/x")

    message = str(refused.value)
    assert "Run the installer again" in message
    assert "type off" in message
    assert "press Enter for no heartbeat" not in message


# --- a later run without a new Tailscale auth key


def test_the_tailscale_auth_key_may_be_empty(tmp_path: Path) -> None:
    assert answers(tmp_path, tailscale_authkey="").tailscale_authkey == ""


class Volumes:
    """Answers docker volume inspect: the volumes in `present` exist."""

    def __init__(self, present: set[str]) -> None:
        self.present = present
        self.commands: list[list[str]] = []

    def __call__(self, command: Sequence[str]) -> subprocess.CompletedProcess[str]:
        self.commands.append(list(command))
        found = command[:3] == ["docker", "volume", "inspect"] and command[3] in self.present
        return subprocess.CompletedProcess(command, 0 if found else 1, "", "" if found else "no such volume\n")


def test_without_a_key_the_installer_needs_the_saved_tailscale_state(
    tmp_path: Path,
) -> None:
    bundle = tmp_path / "bundle"
    bundle.mkdir()

    with pytest.raises(fi.InstallError, match="tskey-auth-"):
        fi.check_tailscale_key(answers(tmp_path, tailscale_authkey=""), bundle, run=Volumes(set()))


def test_without_a_key_the_saved_tailscale_state_of_this_project_is_used(
    tmp_path: Path,
) -> None:
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / ".env").write_text("COMPOSE_PROJECT_NAME=franca-test\n", encoding="utf-8")
    volumes = Volumes({"franca-test_tailscale-state"})

    fi.check_tailscale_key(answers(tmp_path, tailscale_authkey=""), bundle, run=volumes)

    assert volumes.commands == [["docker", "volume", "inspect", "franca-test_tailscale-state"]]


def test_with_a_key_the_saved_state_is_not_looked_at(tmp_path: Path) -> None:
    volumes = Volumes(set())

    fi.check_tailscale_key(answers(tmp_path), tmp_path, run=volumes)

    assert volumes.commands == []


def test_the_answers_are_not_shown_in_their_text_form(tmp_path: Path) -> None:
    given = answers(tmp_path)
    assert "GOCSPX" not in repr(given)
    assert "tskey" not in repr(given)


# --- the secrets


def test_the_secrets_are_written_and_the_generated_ones_are_returned(
    tmp_path: Path,
) -> None:
    folder = tmp_path / "secrets"

    shown = fi.write_secrets(folder, answers(tmp_path))

    assert set(shown) == {"backup_password", "ntfy_topic"}
    assert (folder / "google_client_secret").read_text() == "GOCSPX-secret-value"
    assert (folder / "tailscale_authkey").read_text() == "tskey-auth-test"
    assert len((folder / "backup_password").read_text()) >= 43  # 32 random bytes
    assert (folder / "ntfy_topic").read_text().startswith("franca-")
    assert len((folder / "status_push_token").read_text()) >= 43
    assert oct(folder.stat().st_mode & 0o777) == "0o700"
    assert all(oct(file.stat().st_mode & 0o777) == "0o644" for file in folder.iterdir())


def test_a_second_run_keeps_the_generated_secrets(tmp_path: Path) -> None:
    folder = tmp_path / "secrets"
    fi.write_secrets(folder, answers(tmp_path))
    password = (folder / "backup_password").read_text()
    fi.mark_shown(folder)

    shown = fi.write_secrets(folder, answers(tmp_path, tailscale_authkey="tskey-auth-next"))

    assert shown == {}
    assert (folder / "backup_password").read_text() == password
    assert (folder / "tailscale_authkey").read_text() == "tskey-auth-next"


def test_the_password_is_shown_again_after_a_run_that_stopped_before_the_end(
    tmp_path: Path,
) -> None:
    folder = tmp_path / "secrets"
    first = fi.write_secrets(folder, answers(tmp_path))
    # The first run stopped before the owner was shown the password, so mark_shown was not called.

    again = fi.write_secrets(folder, answers(tmp_path))

    assert again == first


def test_the_topic_fits_the_status_containers_pattern(tmp_path: Path) -> None:
    folder = tmp_path / "secrets"
    fi.write_secrets(folder, answers(tmp_path))
    topic = (folder / "ntfy_topic").read_text()
    token = (folder / "status_push_token").read_text()
    assert fi.TOPIC_PATTERN.fullmatch(topic)
    assert fi.TOKEN_PATTERN.fullmatch(token)


# --- the .env file


def test_the_env_file_names_the_release_and_the_settings(tmp_path: Path) -> None:
    bundle = tmp_path / "bundle"
    bundle.mkdir()

    fi.write_env(bundle, RELEASE, answers(tmp_path), tailscale_name=None)

    env = fu.EnvFile(bundle / ".env").read()
    assert env["FRANCA_VERSION"] == "1.0.0"
    assert env["FRANCA_APP_IMAGE"] == IMAGES["app"]
    assert env["FRANCA_STATUS_IMAGE"] == IMAGES["status"]
    assert env["FRANCA_BUNDLE_DIR"] == str(bundle)
    assert env["FRANCA_SECRETS_DIR"] == str(bundle / "secrets")
    assert env["COMPOSE_PROFILES"] == "updates,backups,tailnet,monitoring"
    assert env["COMPOSE_PROJECT_NAME"] == "franca"
    assert env["FRANCA_OWNER_EMAIL"] == "owner@example.org"
    assert env["FRANCA_GOOGLE_CLIENT_ID"] == "123-abc.apps.googleusercontent.com"
    assert "FRANCA_TAILSCALE_NAME" not in env
    assert "GOCSPX" not in (bundle / ".env").read_text()


def test_the_env_file_names_the_group_that_can_open_dockers_socket(
    tmp_path: Path,
) -> None:
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    socket = tmp_path / "docker.sock"
    socket.touch()

    fi.write_env(bundle, RELEASE, answers(tmp_path), tailscale_name=None, docker_socket=socket)

    # The socket proxy runs as a user other than root, in this group (infra/compose.yaml).
    assert fu.EnvFile(bundle / ".env").read()["FRANCA_DOCKER_GID"] == str(socket.stat().st_gid)


class RootOwnedSocket:
    """Stands in for a socket that belongs to group 0, as when Docker was installed without a docker group."""

    def exists(self) -> bool:
        return True

    def stat(self) -> os.stat_result:
        return os.stat_result((0o140660, 0, 0, 1, 0, 0, 0, 0, 0, 0))


def test_a_socket_that_belongs_to_the_root_group_gives_group_0(tmp_path: Path) -> None:
    bundle = tmp_path / "bundle"
    bundle.mkdir()

    fi.write_env(
        bundle,
        RELEASE,
        answers(tmp_path),
        tailscale_name=None,
        docker_socket=RootOwnedSocket(),
    )  # type: ignore[arg-type]

    assert fu.EnvFile(bundle / ".env").read()["FRANCA_DOCKER_GID"] == "0"


def test_without_dockers_socket_the_installer_stops_with_a_message(
    tmp_path: Path,
) -> None:
    with pytest.raises(fi.InstallError, match="Restart the PC and run the installer again"):
        fi.check_docker_socket(tmp_path / "missing.sock")


def test_with_dockers_socket_the_check_passes(tmp_path: Path) -> None:
    socket = tmp_path / "docker.sock"
    socket.touch()

    fi.check_docker_socket(socket)


def test_without_dockers_socket_no_group_is_written(tmp_path: Path) -> None:
    bundle = tmp_path / "bundle"
    bundle.mkdir()

    fi.write_env(
        bundle,
        RELEASE,
        answers(tmp_path),
        tailscale_name=None,
        docker_socket=tmp_path / "missing.sock",
    )

    assert "FRANCA_DOCKER_GID" not in fu.EnvFile(bundle / ".env").read()


def test_the_tailscale_name_gives_the_public_address(tmp_path: Path) -> None:
    bundle = tmp_path / "bundle"
    bundle.mkdir()

    fi.write_env(bundle, RELEASE, answers(tmp_path), tailscale_name="franca.tail1234.ts.net")

    env = fu.EnvFile(bundle / ".env").read()
    assert env["FRANCA_TAILSCALE_NAME"] == "franca.tail1234.ts.net"
    assert env["FRANCA_PUBLIC_URL"] == "https://franca.tail1234.ts.net"


# --- the backup folder


def test_the_backup_folder_gets_the_disk_marker_and_belongs_to_the_backup_user(
    tmp_path: Path,
) -> None:
    (tmp_path / "disk-j").mkdir()
    folder = tmp_path / "disk-j" / "franca-backups"
    owners: list[tuple[Path, int, int]] = []

    fi.prepare_backup_folder(
        folder,
        chown=lambda path, uid, gid: owners.append((path, uid, gid)),
        owner_of=lambda _path: 10001,
    )

    assert (folder / ".franca-backup-disk").is_file()
    assert (folder, 10001, 10001) in owners


def test_a_disk_that_does_not_keep_linux_owners_is_refused(tmp_path: Path) -> None:
    (tmp_path / "disk-j").mkdir()

    with pytest.raises(fi.InstallError, match="NTFS"):
        fi.prepare_backup_folder(
            tmp_path / "disk-j" / "franca-backups",
            chown=lambda *_: None,
            owner_of=lambda _path: 0,
        )


def test_a_symlink_in_the_bundle_folder_is_refused(tmp_path: Path) -> None:
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / ".env").symlink_to(tmp_path / "elsewhere")

    with pytest.raises(fi.InstallError, match="link"):
        fi.check_no_links(bundle)


def test_a_release_without_all_its_images_is_refused() -> None:
    class Releases(fu.GitHubReleases):
        def latest(self) -> fu.Release:
            return fu.Release(fu.Version(1, 0, 0), {"app": IMAGES["app"], "caddy": IMAGES["caddy"]})

    class Verifier:
        def verify(self, image: str, version: fu.Version) -> None:
            pass

    with pytest.raises(fi.InstallError, match="status"):
        fi.verified_release(Releases(), Verifier())


def test_a_backup_folder_on_a_disk_that_is_not_there_is_refused(tmp_path: Path) -> None:
    with pytest.raises(fi.InstallError, match="disk"):
        fi.prepare_backup_folder(
            tmp_path / "no-disk" / "franca-backups",
            chown=lambda *_: None,
            owner_of=lambda _path: 10001,
        )


# --- cosign


def test_cosign_is_kept_only_when_its_checksum_matches(tmp_path: Path) -> None:
    good = b"cosign binary"
    target = tmp_path / "cosign"

    fi.install_cosign(target, fetch=lambda _url: good, sha256=hashlib.sha256(good).hexdigest())

    assert target.read_bytes() == good
    assert os.access(target, os.X_OK)
    with pytest.raises(fi.InstallError, match="checksum"):
        fi.install_cosign(
            tmp_path / "other",
            fetch=lambda _url: b"something else",
            sha256=hashlib.sha256(good).hexdigest(),
        )
    assert not (tmp_path / "other").exists()


# --- Docker's own settings


class Systemctl:
    """Records the commands it is given and answers each with success."""

    def __init__(self) -> None:
        self.commands: list[list[str]] = []

    def __call__(self, command: Sequence[str]) -> subprocess.CompletedProcess[str]:
        self.commands.append(list(command))
        return subprocess.CompletedProcess(list(command), 0, "", "")


def test_docker_is_given_log_rotation_live_restore_and_no_new_privileges(
    tmp_path: Path,
) -> None:
    config = tmp_path / "docker" / "daemon.json"
    systemctl = Systemctl()

    fi.configure_docker(config, run=systemctl)

    written = json.loads(config.read_text(encoding="utf-8"))
    # The local log driver with a size limit, so that no container's log grows without end (docs/logs.md).
    assert written["log-driver"] == "local"
    assert written["log-opts"]["max-size"] == "10m"
    assert written["log-opts"]["max-file"] == "3"
    # Containers keep running while Docker itself is upgraded or restarted.
    assert written["live-restore"] is True
    # Also for a container that is started through the socket proxy without the bundle's settings.
    assert written["no-new-privileges"] is True
    # Windows reaches the published loopback ports through Docker's port proxy under WSL, so it is not switched off.
    assert "userland-proxy" not in written
    assert systemctl.commands == [["systemctl", "restart", "docker"]]


def test_other_settings_in_dockers_file_are_kept(tmp_path: Path) -> None:
    config = tmp_path / "daemon.json"
    config.write_text(json.dumps({"dns": ["192.0.2.53"], "live-restore": False}), encoding="utf-8")

    fi.configure_docker(config, run=Systemctl())

    written = json.loads(config.read_text(encoding="utf-8"))
    assert written["dns"] == ["192.0.2.53"]
    assert written["live-restore"] is True


def test_docker_is_not_restarted_when_its_settings_are_already_there(
    tmp_path: Path,
) -> None:
    config = tmp_path / "daemon.json"
    fi.configure_docker(config, run=Systemctl())
    systemctl = Systemctl()

    fi.configure_docker(config, run=systemctl)

    assert systemctl.commands == []


def test_a_docker_settings_file_that_is_not_json_stops_the_installer(
    tmp_path: Path,
) -> None:
    config = tmp_path / "daemon.json"
    config.write_text("{not json", encoding="utf-8")
    systemctl = Systemctl()

    with pytest.raises(fi.InstallError, match=str(config)):
        fi.configure_docker(config, run=systemctl)

    assert config.read_text(encoding="utf-8") == "{not json"
    assert systemctl.commands == []


def test_a_copy_of_dockers_file_is_kept_before_it_is_changed(tmp_path: Path) -> None:
    config = tmp_path / "daemon.json"
    original = json.dumps({"dns": ["192.0.2.53"]})
    config.write_text(original, encoding="utf-8")

    fi.configure_docker(config, run=Systemctl())
    fi.configure_docker(config, run=Systemctl())

    # The copy is the owner's file from before the first run, also after a second run.
    assert (tmp_path / "daemon.json.before-franca").read_text(encoding="utf-8") == original


def test_no_copy_is_made_when_docker_had_no_settings_file(tmp_path: Path) -> None:
    fi.configure_docker(tmp_path / "daemon.json", run=Systemctl())

    assert not (tmp_path / "daemon.json.before-franca").exists()


class FirstRestartFails(Systemctl):
    """Fails the first restart, as Docker does when a setting in the file is also given as a dockerd option."""

    def __call__(self, command: Sequence[str]) -> subprocess.CompletedProcess[str]:
        super().__call__(command)
        if len(self.commands) == 1:
            return subprocess.CompletedProcess(list(command), 1, "", "Job for docker.service failed")
        return subprocess.CompletedProcess(list(command), 0, "", "")


def test_the_old_settings_are_put_back_when_docker_does_not_start_with_the_new_ones(
    tmp_path: Path,
) -> None:
    config = tmp_path / "daemon.json"
    original = json.dumps({"dns": ["192.0.2.53"]})
    config.write_text(original, encoding="utf-8")
    systemctl = FirstRestartFails()

    with pytest.raises(fi.InstallError, match="put back"):
        fi.configure_docker(config, run=systemctl)

    assert config.read_text(encoding="utf-8") == original
    assert systemctl.commands == [["systemctl", "restart", "docker"]] * 2


def test_a_new_settings_file_is_removed_when_docker_does_not_start_with_it(
    tmp_path: Path,
) -> None:
    config = tmp_path / "daemon.json"
    systemctl = FirstRestartFails()

    with pytest.raises(fi.InstallError, match="put back"):
        fi.configure_docker(config, run=systemctl)

    assert not config.exists()
    assert systemctl.commands == [["systemctl", "restart", "docker"]] * 2


def dockerd_runs() -> bool:
    """Whether dockerd can be started here. In the pipeline's server job, Harden-Runner switches Docker off
    (disable-sudo-and-containers), and dockerd is still found on the PATH there but cannot be run."""
    if shutil.which("dockerd") is None:
        return False
    try:
        return subprocess.run(["dockerd", "--version"], capture_output=True, check=False).returncode == 0  # noqa: S607
    except OSError:
        return False


DOCKERD_SKIP_REASON = "dockerd cannot be run here; infra/tests/rehearse_install.py makes this check in the Container bundle job"


def validate_with_dockerd(config: Path) -> subprocess.CompletedProcess[str]:
    """Runs dockerd --validate on the settings file, or skips the test when dockerd cannot be run here.

    The check is made again when the test runs, and not only when the tests are collected: in the server job of pull
    request #72, dockerd was found when the tests were collected and was gone from the PATH when this test ran."""
    if not dockerd_runs():
        pytest.skip(DOCKERD_SKIP_REASON)
    try:
        return subprocess.run(
            ["dockerd", "--validate", "--config-file", str(config)],
            capture_output=True,
            text=True,
            check=False,
        )  # noqa: S603, S607
    except FileNotFoundError:
        pytest.skip(DOCKERD_SKIP_REASON)


def test_the_docker_check_is_skipped_when_dockerd_is_not_on_the_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(shutil, "which", lambda name: None)

    with pytest.raises(pytest.skip.Exception, match="dockerd cannot be run here"):
        validate_with_dockerd(tmp_path / "daemon.json")


def test_the_docker_check_is_skipped_when_dockerd_is_gone_by_the_time_it_runs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def gone(command: list[str], **options: object) -> subprocess.CompletedProcess[str]:
        if "--validate" in command:
            raise FileNotFoundError(2, "No such file or directory", "dockerd")
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(shutil, "which", lambda name: "/usr/bin/dockerd")
    monkeypatch.setattr(subprocess, "run", gone)

    with pytest.raises(pytest.skip.Exception, match="dockerd cannot be run here"):
        validate_with_dockerd(tmp_path / "daemon.json")


# The same check is made with real Docker in infra/tests/rehearse_install.py, in the pipeline's Container bundle job.
@pytest.mark.skipif(not dockerd_runs(), reason=DOCKERD_SKIP_REASON)
def test_docker_accepts_the_settings_file(tmp_path: Path) -> None:
    config = tmp_path / "daemon.json"
    fi.configure_docker(config, run=Systemctl())

    result = validate_with_dockerd(config)

    assert result.returncode == 0, result.stderr


# --- starting the bundle


class FakeDocker:
    """Answers docker compose commands; the tailscale status names the node."""

    def __init__(self, dns_name: str = "franca.tail1234.ts.net.") -> None:
        self.commands: list[list[str]] = []
        self.dns_name = dns_name

    def __call__(self, command: Sequence[str]) -> subprocess.CompletedProcess[str]:
        command = list(command)
        self.commands.append(command)
        if "status" in command and "tailscale" in command:
            return subprocess.CompletedProcess(command, 0, json.dumps({"Self": {"DNSName": self.dns_name}}), "")
        return subprocess.CompletedProcess(command, 0, "", "")


def test_the_bundle_is_started_with_tailscale_first_and_its_name_is_written(
    tmp_path: Path,
) -> None:
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    fi.write_secrets(bundle / "secrets", answers(tmp_path))
    fi.write_env(bundle, RELEASE, answers(tmp_path), tailscale_name=None)
    docker = FakeDocker()

    name = fi.start_bundle(bundle, RELEASE, answers(tmp_path), run=docker)

    assert name == "franca.tail1234.ts.net"
    ups = [command for command in docker.commands if "up" in command]
    assert ups[0][-1] == "tailscale"
    assert "--wait" in ups[-1]
    assert fu.EnvFile(bundle / ".env").read()["FRANCA_PUBLIC_URL"] == "https://franca.tail1234.ts.net"
    # The key has been used to join, so it is not kept.
    assert (bundle / "secrets" / "tailscale_authkey").read_text() == ""


def test_the_key_is_emptied_even_when_the_start_fails(tmp_path: Path) -> None:
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    fi.write_secrets(bundle / "secrets", answers(tmp_path))
    fi.write_env(bundle, RELEASE, answers(tmp_path), tailscale_name=None)

    with pytest.raises(fi.InstallError):
        fi.start_bundle(bundle, RELEASE, answers(tmp_path), run=FakeDocker(dns_name=""))

    assert (bundle / "secrets" / "tailscale_authkey").read_text() == ""


class TailscaleFails(FakeDocker):
    """docker compose up for tailscale fails, as when the saved Tailscale state is no longer accepted."""

    def __call__(self, command: Sequence[str]) -> subprocess.CompletedProcess[str]:
        if "up" in command and "tailscale" in command:
            self.commands.append(list(command))
            return subprocess.CompletedProcess(list(command), 1, "", "container is unhealthy\n")
        return super().__call__(command)


def test_without_a_key_a_failed_join_says_to_make_a_new_key(tmp_path: Path) -> None:
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    given = answers(tmp_path, tailscale_authkey="")
    fi.write_secrets(bundle / "secrets", given)

    with pytest.raises(
        fi.InstallError,
        match="could not sign in to your tailnet with the saved Tailscale state",
    ) as refused:
        fi.start_bundle(bundle, RELEASE, given, run=TailscaleFails())

    assert "steps 8 to 12 of docs/private-network.md" in str(refused.value)


def test_with_a_key_a_failed_join_gives_the_reason(tmp_path: Path) -> None:
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    fi.write_secrets(bundle / "secrets", answers(tmp_path))

    with pytest.raises(fi.InstallError, match="Joining the tailnet failed: container is unhealthy"):
        fi.start_bundle(bundle, RELEASE, answers(tmp_path), run=TailscaleFails())


class Stop(Exception):
    """Ends install() in a test once the checks before any change have run."""


def test_the_installation_checks_dockers_socket_and_the_tailscale_key_before_anything_changes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    called: list[str] = []
    monkeypatch.setattr(fi, "check_docker_socket", lambda *_args: called.append("docker socket"))

    def check_key(*_args: object) -> None:
        called.append("tailscale key")
        raise Stop

    monkeypatch.setattr(fi, "check_tailscale_key", check_key)
    bundle = tmp_path / "bundle"

    with pytest.raises(Stop):
        fi.install(
            answers(tmp_path),
            bundle,
            RELEASE,
            ROOT / "infra" / "compose.yaml",
            run=FakeDocker(),
        )

    assert called == ["docker socket", "tailscale key"]
    assert not (bundle / "secrets").exists()


def test_a_tailnet_without_https_names_is_reported(tmp_path: Path) -> None:
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    fi.write_secrets(bundle / "secrets", answers(tmp_path))
    fi.write_env(bundle, RELEASE, answers(tmp_path), tailscale_name=None)

    with pytest.raises(fi.InstallError, match="MagicDNS"):
        fi.start_bundle(bundle, RELEASE, answers(tmp_path), run=FakeDocker(dns_name=""))


# --- the test alert


def test_the_test_alert_goes_to_the_topic(tmp_path: Path) -> None:
    sent: list[tuple[str, bytes]] = []

    fi.send_test_alert("franca-abc123def456ghi7", post=lambda url, body: sent.append((url, body)))

    assert sent == [
        (
            "https://ntfy.sh/franca-abc123def456ghi7",
            b"Franca test alert. Alerts from Franca will arrive here.",
        )
    ]


# --- the Python of the Franca system


@pytest.mark.parametrize(
    "path",
    [
        ROOT / "installer" / "linux" / "franca_install.py",
        ROOT / "infra" / "updater" / "franca_updater.py",
    ],
)
def test_the_files_run_with_debians_python(path: Path) -> None:
    # The Franca system is Debian 13, whose python3 is 3.13. The updater's image has 3.14, and the installer imports the
    # updater's code, so neither file may use syntax that is new in 3.14.
    ast.parse(path.read_text(encoding="utf-8"), feature_version=(3, 13))


def test_programs_are_downloaded_up_to_their_own_size_limit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[tuple[str, int, str]] = []
    monkeypatch.setattr(
        fi.fu,
        "http_fetch",
        lambda url, limit, accept: calls.append((url, limit, accept)) or b"",
    )
    fi.download_program(fi.COSIGN_URL)
    assert calls == [(fi.COSIGN_URL, fi.PROGRAM_MAX_BYTES, "application/octet-stream")]


# --- a backup disk that has Franca backups already (OPS-01)


def with_backups(tmp_path: Path) -> Path:
    """Makes the backup folder look as it does after Franca has backed up to it: a restic repository with its config."""
    repository = tmp_path / "disk-j" / "franca-backups" / "restic"
    repository.mkdir(parents=True)
    (repository / "config").write_bytes(b"encrypted")
    return repository.parent


# The backup password that opens the stand-in repository.
OLD_SECRET = "the-old-password"


class BackupDisk:
    """Stands in for docker. `docker run -i ... restic cat config` opens the repository when the password on standard
    input is `opens_with`, and exits with restic's code 12 otherwise. `docker volume inspect` finds the volumes in
    `volumes`. The restore answers with `restore_result`."""

    def __init__(
        self,
        opens_with: str = OLD_SECRET,
        volumes: set[str] | None = None,
        restore_result: str = "restored",
    ) -> None:
        self.password = opens_with
        self.volumes = volumes if volumes is not None else {"franca_app-data"}
        self.restore_result = restore_result
        self.commands: list[list[str]] = []
        self.passwords_seen: list[str] = []

    def feed(self, command: Sequence[str], text: str) -> subprocess.CompletedProcess[str]:
        command = list(command)
        self.commands.append(command)
        self.passwords_seen.append(text)
        if text == self.password:
            return subprocess.CompletedProcess(command, 0, "{}", "")
        return subprocess.CompletedProcess(command, 12, "", "Fatal: wrong password or no key found\n")

    def __call__(self, command: Sequence[str]) -> subprocess.CompletedProcess[str]:
        command = list(command)
        self.commands.append(command)
        if command[:3] == ["docker", "volume", "inspect"]:
            found = command[3] in self.volumes
            return subprocess.CompletedProcess(command, 0 if found else 1, "", "")
        if "restore-latest" in command:
            line = json.dumps({"result": self.restore_result, "message": "the reason"})
            return subprocess.CompletedProcess(command, 0 if self.restore_result == "restored" else 1, line + "\n", "")
        if "status" in command and "tailscale" in command:
            return subprocess.CompletedProcess(
                command,
                0,
                json.dumps({"Self": {"DNSName": "franca.tail1234.ts.net."}}),
                "",
            )
        return subprocess.CompletedProcess(command, 0, "", "")


def bundle_folder(tmp_path: Path) -> Path:
    bundle = tmp_path / "bundle"
    bundle.mkdir(exist_ok=True)
    return bundle


def test_the_existing_backup_password_is_an_optional_answer_kept_out_of_repr(
    tmp_path: Path,
) -> None:
    assert answers(tmp_path).backup_password == ""
    given = answers(tmp_path, backup_password=" the-old-password ")
    assert given.backup_password == "the-old-password"
    assert "the-old-password" not in repr(given)


def test_a_backup_password_with_a_line_break_is_refused(tmp_path: Path) -> None:
    with pytest.raises(fi.InstallError, match="backup password"):
        answers(tmp_path, backup_password="two\nlines")


def test_a_backup_folder_with_a_restic_repository_has_backups(tmp_path: Path) -> None:
    folder = tmp_path / "disk-j" / "franca-backups"
    assert fi.has_backups(folder) is False
    with_backups(tmp_path)
    assert fi.has_backups(folder) is True


def test_without_backups_on_the_disk_nothing_is_checked(tmp_path: Path) -> None:
    docker = BackupDisk()

    fi.check_backups(
        answers(tmp_path),
        bundle_folder(tmp_path),
        IMAGES["backup"],
        restore=False,
        run=docker,
        feed=docker.feed,
    )

    assert docker.commands == []


def test_the_typed_backup_password_is_checked_against_the_repository_on_standard_input(
    tmp_path: Path,
) -> None:
    with_backups(tmp_path)
    bundle = bundle_folder(tmp_path)
    docker = BackupDisk()

    fi.check_backups(
        answers(tmp_path, backup_password="the-old-password"),
        bundle,
        IMAGES["backup"],
        restore=True,
        run=docker,
        feed=docker.feed,
    )

    run = next(command for command in docker.commands if command[:2] == ["docker", "run"])
    assert run[-5:] == ["restic", "--no-lock", "--no-cache", "cat", "config"]
    assert IMAGES["backup"] in run
    assert f"{tmp_path / 'disk-j' / 'franca-backups'}:/backups:ro" in run
    assert "--network" in run and run[run.index("--network") + 1] == "none"
    # The password goes to restic on standard input. It is in no argument, and no file is written for it.
    assert "-i" in run and "RESTIC_PASSWORD_FILE=/dev/stdin" in run
    assert not any("the-old-password" in part or "/run/secrets/" in part for part in run)
    assert docker.passwords_seen == ["the-old-password"]
    assert list(bundle.iterdir()) == []


def test_a_wrong_backup_password_stops_the_installer_and_keeps_the_saved_one(
    tmp_path: Path,
) -> None:
    with_backups(tmp_path)
    bundle = bundle_folder(tmp_path)
    (bundle / "secrets").mkdir()
    (bundle / "secrets" / "backup_password").write_text("the-old-password", encoding="utf-8")

    with pytest.raises(fi.InstallError, match="does not open the backups") as stopped:
        docker = BackupDisk()
        fi.check_backups(
            answers(tmp_path, backup_password="mistyped"),
            bundle,
            IMAGES["backup"],
            restore=True,
            run=docker,
            feed=docker.feed,
        )

    assert "password manager" in str(stopped.value)
    assert "Franca was not started" in str(stopped.value)
    assert (bundle / "secrets" / "backup_password").read_text(encoding="utf-8") == "the-old-password"


def test_without_a_typed_password_the_saved_one_is_checked(tmp_path: Path) -> None:
    # A later run on the same PC: the owner presses Enter at the question.
    with_backups(tmp_path)
    bundle = bundle_folder(tmp_path)
    (bundle / "secrets").mkdir()
    (bundle / "secrets" / "backup_password").write_text("the-old-password", encoding="utf-8")
    docker = BackupDisk()

    fi.check_backups(
        answers(tmp_path),
        bundle,
        IMAGES["backup"],
        restore=False,
        run=docker,
        feed=docker.feed,
    )

    assert docker.passwords_seen == ["the-old-password"]


def test_a_new_pc_without_a_typed_password_is_stopped_with_a_message(
    tmp_path: Path,
) -> None:
    with_backups(tmp_path)
    docker = BackupDisk()

    with pytest.raises(fi.InstallError, match="type the backup password from your password manager"):
        fi.check_backups(
            answers(tmp_path),
            bundle_folder(tmp_path),
            IMAGES["backup"],
            restore=True,
            run=docker,
            feed=docker.feed,
        )

    assert docker.commands == []


def test_backups_on_the_disk_and_no_data_on_the_pc_need_a_choice(
    tmp_path: Path,
) -> None:
    # Without a restore, the backup service would back up the new empty database, and that would become the latest.
    with_backups(tmp_path)
    docker = BackupDisk(volumes=set())

    with pytest.raises(fi.InstallError, match="put back the latest backup"):
        fi.check_backups(
            answers(tmp_path, backup_password="the-old-password"),
            bundle_folder(tmp_path),
            IMAGES["backup"],
            restore=False,
            run=docker,
            feed=docker.feed,
        )


def test_an_unfinished_restore_needs_the_restore_answer_again(tmp_path: Path) -> None:
    # An earlier run stopped after the app had made its data volume and before the backup was put back. Without this
    # check, the volume would count as Franca data on this PC, and the backup service would back up the empty database.
    with_backups(tmp_path)
    bundle = bundle_folder(tmp_path)
    (bundle / "secrets").mkdir()
    (bundle / "secrets" / "backup_password").write_text(OLD_SECRET, encoding="utf-8")
    (bundle / "secrets" / fi.RESTORE_PENDING).touch()
    docker = BackupDisk()

    with pytest.raises(fi.InstallError, match="did not finish putting back the latest backup"):
        fi.check_backups(
            answers(tmp_path),
            bundle,
            IMAGES["backup"],
            restore=False,
            run=docker,
            feed=docker.feed,
        )

    fi.check_backups(
        answers(tmp_path),
        bundle,
        IMAGES["backup"],
        restore=True,
        run=docker,
        feed=docker.feed,
    )


def test_a_restore_needs_backups_on_the_disk(tmp_path: Path) -> None:
    with pytest.raises(fi.InstallError, match="no Franca backups"):
        fi.check_backups(
            answers(tmp_path),
            bundle_folder(tmp_path),
            IMAGES["backup"],
            restore=True,
            run=BackupDisk(),
        )


def test_the_typed_backup_password_is_written_and_not_shown_again(
    tmp_path: Path,
) -> None:
    folder = tmp_path / "secrets"

    shown = fi.write_secrets(folder, answers(tmp_path, backup_password="the-old-password"))

    assert (folder / "backup_password").read_text(encoding="utf-8") == "the-old-password"
    assert set(shown) == {"ntfy_topic"}


def test_the_installation_checks_the_backups_before_anything_changes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(fi, "check_docker_socket", lambda *_args: None)
    checked: list[tuple[str, bool]] = []

    def check(
        _answers: fi.Answers,
        _bundle: Path,
        image: str,
        restore: bool,
        run: object,
        project: object = None,
    ) -> None:
        checked.append((image, restore))
        raise Stop

    monkeypatch.setattr(fi, "check_backups", check)
    bundle = tmp_path / "bundle"
    docker = FakeDocker()

    with pytest.raises(Stop):
        fi.install(
            answers(tmp_path, restore_from_backup=True),
            bundle,
            RELEASE,
            ROOT / "infra" / "compose.yaml",
            run=docker,
        )

    assert checked == [(IMAGES["backup"], True)]
    # The images are downloaded first, so the backup image is there for the check.
    assert any(command[:2] == ["docker", "pull"] and IMAGES["backup"] in command for command in docker.commands)
    assert not (bundle / "secrets").exists()
    assert not (bundle / "compose.yaml").exists()


def compose_steps(docker: BackupDisk) -> list[str]:
    """The docker compose commands, shortened to their verb and service."""
    steps = []
    for command in docker.commands:
        if command[:2] != ["docker", "compose"]:
            continue
        verb = next(part for part in command[4:] if part in {"up", "stop", "run", "exec"})
        service = command[-1] if verb in {"up", "stop"} and not command[-1].isdigit() else ""
        if verb == "run":
            service = "restore-latest" if "restore-latest" in command else "?"
        if verb == "exec":
            continue
        steps.append(f"{verb} {service}".strip())
    return steps


def test_a_restore_puts_the_backup_back_before_the_backup_service_starts(
    tmp_path: Path,
) -> None:
    bundle = bundle_folder(tmp_path)
    given = answers(tmp_path)
    fi.write_secrets(bundle / "secrets", given)
    fi.write_env(bundle, RELEASE, given, tailscale_name=None)
    docker = BackupDisk()

    fi.start_bundle(bundle, RELEASE, given, run=docker, restore=True)

    # The app is started once, so its data volume is made, then stopped. The rest, with the backup service, is started
    # after the restore.
    assert compose_steps(docker) == [
        "up tailscale",
        "up app",
        "stop app",
        "run restore-latest",
        "up",
    ]
    assert not (bundle / "secrets" / fi.RESTORE_PENDING).exists()


def test_a_restore_that_fails_stops_the_installer_before_the_backup_service_starts(
    tmp_path: Path,
) -> None:
    bundle = bundle_folder(tmp_path)
    given = answers(tmp_path)
    fi.write_secrets(bundle / "secrets", given)
    fi.write_env(bundle, RELEASE, given, tailscale_name=None)
    docker = BackupDisk(restore_result="restore-failed")

    with pytest.raises(fi.InstallError, match="could not be put back: the reason"):
        fi.start_bundle(bundle, RELEASE, given, run=docker, restore=True)

    assert compose_steps(docker)[-1] == "run restore-latest"
    # A later run is refused unless the owner asks for the restore again (check_backups).
    assert (bundle / "secrets" / fi.RESTORE_PENDING).exists()


def test_without_a_restore_the_bundle_starts_as_before(tmp_path: Path) -> None:
    bundle = bundle_folder(tmp_path)
    given = answers(tmp_path)
    fi.write_secrets(bundle / "secrets", given)
    fi.write_env(bundle, RELEASE, given, tailscale_name=None)
    docker = BackupDisk()

    fi.start_bundle(bundle, RELEASE, given, run=docker)

    assert compose_steps(docker) == ["up tailscale", "up"]


@pytest.mark.parametrize(("given", "restore"), [(True, True), (False, False), ("yes", False), (None, False)])
def test_the_restore_is_one_of_the_answers(tmp_path: Path, given: object, restore: bool) -> None:
    changes = {} if given is None else {"restore_from_backup": given}

    assert answers(tmp_path, **changes).restore_from_backup is restore


# --- security updates of the Franca system (story E01-018)

sys.path.insert(0, str(ROOT / "infra" / "backup"))

import franca_backup  # noqa: E402


class Apt:
    """Stands in for apt, dpkg-query, pgrep and systemctl. The versions of Docker's packages change from `before` to
    `after` when unattended-upgrade runs. A command that starts with one of `fail` exits with an error. `running` has
    the number of times that pgrep finds each program. With `stopped`, Docker does not run after unattended-upgrade
    until it is restarted."""

    def __init__(
        self,
        before: dict[str, str],
        after: dict[str, str] | None = None,
        fail: Sequence[str] = (),
        running: dict[str, int] | None = None,
        stopped: bool = False,
    ) -> None:
        self.installed = dict(before)
        self.after = dict(after if after is not None else before)
        self.fail = list(fail)
        self.running = dict(running or {})
        self.stopped = stopped
        self.docker_runs = True
        self.commands: list[list[str]] = []

    def __call__(self, command: Sequence[str]) -> subprocess.CompletedProcess[str]:
        command = list(command)
        self.commands.append(command)
        if any(" ".join(command).startswith(failing) for failing in self.fail):
            return subprocess.CompletedProcess(command, 1, "", "E: Could not get lock /var/lib/dpkg/lock-frontend\n")
        if command[0] == "pgrep":
            found = self.running.get(command[-1], 0) > 0
            if found:
                self.running[command[-1]] -= 1
            return subprocess.CompletedProcess(command, 0 if found else 1, "4242\n" if found else "", "")
        if command[:3] == ["systemctl", "is-active", "--quiet"]:
            return subprocess.CompletedProcess(command, 0 if self.docker_runs else 3, "", "")
        if command[:2] == ["systemctl", "restart"]:
            self.docker_runs = True
        if command[0] == "unattended-upgrade":
            self.docker_runs = not self.stopped
            self.installed = dict(self.after)
        if command[0] == "dpkg-query":
            listed = "".join(f"{name} {self.installed[name]}\n" for name in command[3:] if name in self.installed)
            return subprocess.CompletedProcess(command, 0, listed, "")
        return subprocess.CompletedProcess(command, 0, "", "")


DOCKER_29_1 = {
    "docker-ce": "5:29.1.0-1~debian.13~trixie",
    "containerd.io": "2.4.1-1~debian.13~trixie",
}
DOCKER_29_2 = {
    "docker-ce": "5:29.2.0-1~debian.13~trixie",
    "containerd.io": "2.4.1-1~debian.13~trixie",
}
SYSTEM_NOW = datetime(2026, 12, 7, 5, 0, tzinfo=UTC)


def system_updates(tmp_path: Path, apt: Apt) -> tuple[fi.SystemUpdates, list[tuple[str, bool, str]]]:
    reports: list[tuple[str, bool, str]] = []

    class Monitor(fu.Monitor):
        def __init__(self) -> None:
            pass

        def report(self, key: str, success: bool, message: str) -> None:
            reports.append((key, success, message))

    updates = fi.SystemUpdates(
        run=apt,
        state=fu.StatusFile(tmp_path / "system-updates.json"),
        monitor=Monitor(),
        sleep=lambda _seconds: None,
    )
    return updates, reports


def test_unattended_upgrades_takes_debians_security_updates_and_docker_engine() -> None:
    settings = fi.UNATTENDED_UPGRADES_SETTINGS
    # Debian's own list is cleared first, so that this list is the one that is used.
    assert "#clear Unattended-Upgrade::Origins-Pattern;" in settings
    assert '"origin=Debian,codename=${distro_codename}-security,label=Debian-Security";' in settings
    # Docker's package source, added by ensure_docker, is named in its Release file with this origin and label.
    assert '"origin=Docker,label=Docker CE";' in settings
    assert 'Unattended-Upgrade::Automatic-Reboot "false";' in settings
    # apt's own timers do nothing, so the updates run at Franca's time.
    assert 'APT::Periodic::Unattended-Upgrade "0";' in settings
    assert 'APT::Periodic::Update-Package-Lists "0";' in settings


def test_the_installer_sets_up_the_nightly_system_updates(tmp_path: Path) -> None:
    apt = Apt(DOCKER_29_1)
    installer = Path("/opt/franca-installer/franca_install.py")

    fi.configure_system_updates(
        run=apt,
        apt_config=tmp_path / "apt" / "52franca",
        units_dir=tmp_path / "systemd",
        installer=installer,
        bundle=Path("/opt/franca"),
    )

    # pgrep, in procps, is used to see whether a backup or an update is running.
    assert ["apt-get", "install", "-y", "unattended-upgrades", "procps"] in apt.commands
    assert (tmp_path / "apt" / "52franca").read_text(encoding="utf-8") == fi.UNATTENDED_UPGRADES_SETTINGS
    service = (tmp_path / "systemd" / "franca-system-updates.service").read_text(encoding="utf-8")
    assert f"ExecStart=/usr/bin/python3 {installer} --bundle-dir /opt/franca --system-updates run" in service
    assert "Environment=DEBIAN_FRONTEND=noninteractive" in service
    timer = (tmp_path / "systemd" / "franca-system-updates.timer").read_text(encoding="utf-8")
    assert f"OnCalendar=*-*-* {fi.SYSTEM_UPDATES_AT_UTC}:00 UTC" in timer
    report = (tmp_path / "systemd" / "franca-system-updates-report.timer").read_text(encoding="utf-8")
    assert "OnCalendar=hourly" in report
    assert apt.commands[-2:] == [
        ["systemctl", "daemon-reload"],
        [
            "systemctl",
            "enable",
            "--now",
            "franca-system-updates.timer",
            "franca-system-updates-report.timer",
        ],
    ]


def minutes(at: str) -> int:
    hour, minute = at.split(":")
    return int(hour) * 60 + int(minute)


@pytest.mark.parametrize("other", [fu.DEFAULT_UPDATE_TIME, franca_backup.DEFAULT_BACKUP_TIME])
def test_the_system_updates_run_well_after_the_nightly_update_and_backup(
    other: str,
) -> None:
    # A restart of Docker during the update or the backup would stop them. The backup at 03:30 can take an hour with the
    # monthly restore test, and the system updates are at least 90 minutes after it.
    assert minutes(fi.SYSTEM_UPDATES_AT_UTC) - minutes(other) >= 90


def test_after_an_update_of_docker_the_timer_checks_that_docker_runs_and_does_not_restart_it_again(
    tmp_path: Path,
) -> None:
    # The packages' own scripts restart Docker when Docker Engine or containerd is upgraded.
    apt = Apt(DOCKER_29_1, after=DOCKER_29_2)
    updates, reports = system_updates(tmp_path, apt)

    assert updates.run_once(SYSTEM_NOW) == "updated"

    assert ["apt-get", "update", "--error-on=any"] in apt.commands
    assert ["unattended-upgrade"] in apt.commands
    assert apt.commands[-1] == ["systemctl", "is-active", "--quiet", "docker"]
    assert ["systemctl", "restart", "docker"] not in apt.commands
    state = json.loads((tmp_path / "system-updates.json").read_text(encoding="utf-8"))
    assert state["result"] == "updated"
    assert "docker-ce" in state["message"]
    assert state["lastSucceededAt"] == "2026-12-07T05:00:00+00:00"
    assert reports == [("nightly_system-updates", True, state["message"])]


def test_docker_is_started_again_when_it_does_not_run_after_its_update(
    tmp_path: Path,
) -> None:
    apt = Apt(DOCKER_29_1, after=DOCKER_29_2, stopped=True)
    updates, _reports = system_updates(tmp_path, apt)

    assert updates.run_once(SYSTEM_NOW) == "updated"

    assert apt.commands[-1] == ["systemctl", "restart", "docker"]


def test_docker_is_not_restarted_when_its_packages_did_not_change(
    tmp_path: Path,
) -> None:
    apt = Apt(DOCKER_29_1)
    updates, _reports = system_updates(tmp_path, apt)

    assert updates.run_once(SYSTEM_NOW) == "updated"

    assert ["systemctl", "restart", "docker"] not in apt.commands


@pytest.mark.parametrize("failing", ["apt-get update", "unattended-upgrade", "systemctl restart docker"])
def test_a_failed_step_is_reported_to_the_health_monitoring(tmp_path: Path, failing: str) -> None:
    apt = Apt(DOCKER_29_1, after=DOCKER_29_2, fail=[failing], stopped=True)
    updates, reports = system_updates(tmp_path, apt)
    updates.state.write(result="updated", message="", lastSucceededAt="2026-12-06T05:00:00+00:00")

    assert updates.run_once(SYSTEM_NOW) == "failed"

    key, success, message = reports[-1]
    assert (key, success) == ("nightly_system-updates", False)
    assert "Could not get lock" in message
    assert json.loads((tmp_path / "system-updates.json").read_text(encoding="utf-8"))["lastSucceededAt"] == "2026-12-06T05:00:00+00:00"


@pytest.mark.parametrize("program", fi.BUSY_PROGRAMS)
def test_the_updates_wait_while_a_backup_or_an_update_is_running(tmp_path: Path, program: str) -> None:
    # Docker is restarted while unattended-upgrade installs a new Docker Engine, which would break off a run of the
    # updater or the hand-over container. The processes of the containers are seen from the Franca system.
    apt = Apt(DOCKER_29_1, after=DOCKER_29_2, running={program: 2})
    updates, _reports = system_updates(tmp_path, apt)
    pauses: list[float] = []
    updates.sleep = pauses.append

    assert updates.run_once(SYSTEM_NOW) == "updated"

    assert pauses == [fi.BUSY_PAUSE, fi.BUSY_PAUSE]
    looked = max(i for i, command in enumerate(apt.commands) if command[0] == "pgrep")
    assert looked < apt.commands.index(["apt-get", "update", "--error-on=any"]) < apt.commands.index(["unattended-upgrade"])


def test_the_updates_are_put_off_to_the_next_night_while_a_backup_or_an_update_goes_on(
    tmp_path: Path,
) -> None:
    apt = Apt(DOCKER_29_1, after=DOCKER_29_2, running={"restic": fi.BUSY_CHECKS + 1})
    updates, reports = system_updates(tmp_path, apt)
    updates.state.write(result="updated", message="", lastSucceededAt="2026-12-06T05:00:00+00:00")

    assert updates.run_once(SYSTEM_NOW) == "postponed"

    assert ["unattended-upgrade"] not in apt.commands
    state = json.loads((tmp_path / "system-updates.json").read_text(encoding="utf-8"))
    assert "restic" in state["message"]
    assert "next night" in state["message"]
    assert state["lastSucceededAt"] == "2026-12-06T05:00:00+00:00"
    # One night put off is not a failure. Two nights without a success are, through the age of the last success.
    assert reports[-1][:2] == ("nightly_system-updates", True)
    updates.report_state(SYSTEM_NOW + timedelta(hours=27))
    assert reports[-1][:2] == ("nightly_system-updates", False)


def test_a_look_at_the_running_programs_that_fails_is_reported(tmp_path: Path) -> None:
    apt = Apt(DOCKER_29_1)

    def run(command: Sequence[str]) -> subprocess.CompletedProcess[str]:
        if command[0] == "pgrep":
            raise FileNotFoundError(2, "No such file or directory", "pgrep")
        return apt(command)

    updates, reports = system_updates(tmp_path, apt)
    updates.run = run

    assert updates.run_once(SYSTEM_NOW) == "failed"

    assert ["unattended-upgrade"] not in apt.commands
    assert reports[-1][:2] == ("nightly_system-updates", False)
    assert "pgrep" in reports[-1][2]


def test_the_state_is_reported_every_hour_and_goes_stale_after_two_missed_nights(
    tmp_path: Path,
) -> None:
    updates, reports = system_updates(tmp_path, Apt(DOCKER_29_1))
    updates.run_once(SYSTEM_NOW)

    updates.report_state(SYSTEM_NOW + timedelta(hours=49))
    updates.report_state(SYSTEM_NOW + timedelta(hours=51))

    assert [success for _key, success, _message in reports] == [True, True, False]
    assert "2026-12-07" in reports[-1][2]


def test_before_the_first_night_the_state_is_reported_as_good(tmp_path: Path) -> None:
    updates, reports = system_updates(tmp_path, Apt(DOCKER_29_1))

    updates.report_state(SYSTEM_NOW)

    assert reports == [("nightly_system-updates", True, "No system update has run yet")]


def test_the_reports_go_to_the_status_container_on_the_pcs_loopback_with_the_push_token(
    tmp_path: Path,
) -> None:
    bundle = tmp_path / "bundle"
    (bundle / "secrets").mkdir(parents=True)
    (bundle / ".env").write_text("FRANCA_STATUS_PORT=8181\n", encoding="utf-8")

    updates = fi.SystemUpdates.for_bundle(bundle, state=tmp_path / "state.json")

    assert updates.monitor is not None
    assert updates.monitor.url == "http://127.0.0.1:8181"
    assert updates.monitor.token_file == bundle / "secrets" / "status_push_token"


@pytest.mark.parametrize(
    ("mode", "result", "exit_code"),
    [
        ("run", "updated", 0),
        ("run", "postponed", 0),
        ("run", "failed", 1),
        ("report", "", 0),
    ],
)
def test_system_updates_in_the_command_line_read_no_answers(
    monkeypatch: pytest.MonkeyPatch, mode: str, result: str, exit_code: int
) -> None:
    done: list[str] = []

    class Stub:
        def run_once(self, now: datetime) -> str:
            done.append("run")
            return result

        def report_state(self, now: datetime) -> None:
            done.append("report")

    monkeypatch.setattr(
        fi.SystemUpdates,
        "for_bundle",
        classmethod(lambda cls, bundle, state=fi.SYSTEM_UPDATES_STATE: Stub()),
    )
    monkeypatch.setattr(fi.sys, "stdin", None)

    assert fi.main(["--system-updates", mode]) == exit_code
    assert done == [mode]
