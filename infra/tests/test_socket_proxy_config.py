"""Checks of the socket proxy's settings in compose.yaml (stories E01-005 and E01-007).

The socket proxy passes a limited set of Docker API calls from the updater to Docker's socket. These tests read the
file, so that a lost limit fails before any container is built. rehearse_update.py and rehearse_install.py check the
running container: its user and its health.
"""

from pathlib import Path
from typing import Any

import pytest
import yaml

INFRA = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def compose() -> dict[str, Any]:
    loaded: dict[str, Any] = yaml.safe_load((INFRA / "compose.yaml").read_text(encoding="utf-8"))
    return loaded


@pytest.fixture(scope="module")
def proxy(compose: dict[str, Any]) -> dict[str, Any]:
    service: dict[str, Any] = compose["services"]["socket-proxy"]
    return service


def test_the_proxy_runs_as_a_user_other_than_root(proxy: dict[str, Any]) -> None:
    user, group = str(proxy["user"]).split(":")
    assert int(user) >= 10000
    assert int(group) >= 10000


def test_the_proxy_can_read_the_socket_through_the_docker_group(proxy: dict[str, Any]) -> None:
    # The installer writes the group of /var/run/docker.sock to .env. Without it, a group that cannot read the socket
    # is used, so the health check fails and the fault is seen.
    assert proxy["group_add"] == ["${FRANCA_DOCKER_GID:-65534}"]


def test_the_proxy_has_a_health_check_that_goes_through_to_docker(proxy: dict[str, Any]) -> None:
    check = proxy["healthcheck"]
    assert check["test"] == ["CMD", "wget", "-q", "-O", "/dev/null", "http://127.0.0.1:2375/_ping"]
    assert check["interval"] == "30s"


def test_the_proxy_is_hardened(proxy: dict[str, Any]) -> None:
    assert proxy["read_only"] is True
    assert proxy["cap_drop"] == ["ALL"]
    assert "no-new-privileges:true" in proxy["security_opt"]
    # HAProxy writes its configuration and its process id to /run, as user 10006. Without the mode, the tmpfs belongs to
    # root and HAProxy does not start (seen in the update rehearsal).
    assert "/run:mode=1777" in proxy["tmpfs"]


def test_the_proxy_is_on_a_network_that_has_no_way_out_and_only_the_updater_joins(compose: dict[str, Any]) -> None:
    assert compose["services"]["socket-proxy"]["networks"] == ["docker-api"]
    assert compose["networks"]["docker-api"]["internal"] is True
    joined = sorted(name for name, service in compose["services"].items() if "docker-api" in (service.get("networks") or []))
    assert joined == ["socket-proxy", "updater"]


def test_the_calls_that_could_take_over_the_pc_without_a_container_are_refused(proxy: dict[str, Any]) -> None:
    environment = proxy["environment"]
    for name in ("EXEC", "BUILD", "SWARM", "SECRETS", "PLUGINS", "SYSTEM", "AUTH"):
        assert environment[name] == 0, name


def test_the_updater_waits_until_the_proxy_is_healthy(compose: dict[str, Any]) -> None:
    assert compose["services"]["updater"]["depends_on"] == {"socket-proxy": {"condition": "service_healthy"}}


# --- the hand-over container (story E01-018)


@pytest.fixture(scope="module")
def hand_over(compose: dict[str, Any]) -> dict[str, Any]:
    service: dict[str, Any] = compose["services"]["updater-handover"]
    return service


def test_only_the_proxy_and_the_hand_over_container_mount_dockers_socket(compose: dict[str, Any]) -> None:
    mounting = sorted(
        name for name, service in compose["services"].items() if any("docker.sock" in str(volume) for volume in service.get("volumes", []))
    )
    assert mounting == ["socket-proxy", "updater-handover"]


def test_the_hand_over_container_runs_the_running_updaters_image_once_and_only_when_asked_for(
    compose: dict[str, Any], hand_over: dict[str, Any]
) -> None:
    # The updater writes the image of its own container to .env as FRANCA_HANDOVER_IMAGE before it starts the hand-over
    # container. So the hand-over is done by the code that has worked so far, and a broken new updater image cannot
    # remove the updater that works. Without that value, the image is the one built on a developer's computer, as for the
    # updater. The profile is never in COMPOSE_PROFILES, so the container is started only by `docker compose run`.
    assert hand_over["image"] == compose["services"]["updater"]["image"].replace("FRANCA_UPDATER_IMAGE", "FRANCA_HANDOVER_IMAGE")
    assert hand_over["profiles"] == ["handover"]
    assert hand_over["restart"] == "no"
    assert hand_over["command"] == ["python", "/app/franca_updater.py", "--hand-over"]


def test_the_hand_over_container_has_no_network_and_reads_the_socket_through_the_docker_group(hand_over: dict[str, Any]) -> None:
    assert hand_over["network_mode"] == "none"
    assert "/var/run/docker.sock:/var/run/docker.sock:ro" in hand_over["volumes"]
    assert hand_over["user"] == "10003:10003"
    assert hand_over["group_add"] == ["${FRANCA_DOCKER_GID:-65534}"]
    assert hand_over["environment"]["DOCKER_HOST"] == "unix:///var/run/docker.sock"


def test_the_hand_over_container_sees_the_bundle_and_the_updaters_status_as_the_updater_does(
    compose: dict[str, Any], hand_over: dict[str, Any]
) -> None:
    updater = compose["services"]["updater"]
    for volume in ("${FRANCA_BUNDLE_DIR:-/franca-bundle-not-set}:${FRANCA_BUNDLE_DIR:-/franca-bundle-not-set}", "updater-status:/status"):
        assert volume in updater["volumes"]
        assert volume in hand_over["volumes"]
    for name in ("FRANCA_BUNDLE_DIR", "COMPOSE_PROJECT_NAME"):
        assert hand_over["environment"][name] == updater["environment"][name]


def test_the_hand_over_container_is_hardened(hand_over: dict[str, Any]) -> None:
    assert hand_over["read_only"] is True
    assert hand_over["cap_drop"] == ["ALL"]
    assert "no-new-privileges:true" in hand_over["security_opt"]


@pytest.mark.parametrize("name", ["updater", "backup"])
def test_a_new_updater_or_backup_is_checked_soon_after_it_starts(compose: dict[str, Any], name: str) -> None:
    # Their images check health every minute and every five minutes. A shorter first check lets the updater and the
    # hand-over container see a new container's health within seconds.
    healthcheck = compose["services"][name]["healthcheck"]
    assert "test" not in healthcheck  # the image's own check is kept
    assert healthcheck["start_interval"] == "5s"
