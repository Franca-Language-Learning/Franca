"""Checks of the log rotation and the resource limits in compose.yaml (whole-app audit, PRIV-01, RUNTIME-06 and -07).

Without a log limit, Docker keeps each container's output for ever, and the app's log has each device's tailnet
address and each path it opened. Without resource limits, one container that runs away can use all of the memory of
the Franca system and stop the others, Gatus included. The limits are sized from the peaks that the rehearsals print
(rehearsal.resource_use), with room to spare. These tests read the file, so that a lost limit fails before any
container is built. test-bundle.sh checks the running containers.
"""

from pathlib import Path
from typing import Any

import pytest
import yaml

INFRA = Path(__file__).resolve().parents[1]
MEBIBYTE = 1024 * 1024
UNITS = {"k": 1024, "m": MEBIBYTE, "g": 1024 * MEBIBYTE}


def compose() -> dict[str, Any]:
    loaded: dict[str, Any] = yaml.safe_load((INFRA / "compose.yaml").read_text(encoding="utf-8"))
    return loaded


SERVICES = sorted(compose()["services"])


def size_in_bytes(size: str) -> int:
    """A Compose size such as 512m or 1g, in bytes."""
    return int(size[:-1]) * UNITS[size[-1].lower()]


@pytest.fixture(params=SERVICES)
def service(request: pytest.FixtureRequest) -> dict[str, Any]:
    found: dict[str, Any] = compose()["services"][request.param]
    return found


def test_each_container_keeps_at_most_30_mb_of_log(service: dict[str, Any]) -> None:
    # docs/logs.md says how long that is. The rotated files are not compressed, so the time is easier to predict.
    logging = service["logging"]
    assert logging["driver"] == "local"
    options = logging["options"]
    assert size_in_bytes(options["max-size"]) * int(options["max-file"]) <= 30 * MEBIBYTE
    assert options["compress"] == "false"


def test_each_container_has_a_memory_limit_without_swap(service: dict[str, Any]) -> None:
    limit = size_in_bytes(service["mem_limit"])
    assert 32 * MEBIBYTE <= limit <= 1024 * MEBIBYTE
    # With the swap limit equal to the memory limit, a container cannot go on in swap past its limit.
    assert service["memswap_limit"] == service["mem_limit"]


def test_each_container_has_a_cpu_limit(service: dict[str, Any]) -> None:
    assert 0 < float(service["cpus"]) <= 2


def test_each_container_has_a_process_limit(service: dict[str, Any]) -> None:
    # A fork bomb or a leak of threads stops at this number. Go programs (Caddy, tailscaled, Gatus, docker compose)
    # start a few dozen threads, and each counts.
    assert 64 <= int(service["pids_limit"]) <= 512


def test_the_limits_together_fit_in_the_memory_of_the_franca_system() -> None:
    # WSL gives the Franca system half of the PC's memory by default; with 8 GB in the PC, that is 4 GB. The one-off
    # restore-check container runs beside the others during the monthly restore test.
    total = sum(size_in_bytes(found["mem_limit"]) for found in compose()["services"].values())
    assert total <= 4 * 1024 * MEBIBYTE


def test_restic_in_the_backup_frees_memory_before_the_container_limit() -> None:
    # restic is a Go program, and Go lets its heap grow to twice the live data before it frees memory. With GOMEMLIMIT
    # below the container's limit, restic frees memory sooner, so a large check or backup is not stopped by the limit.
    backup = compose()["services"]["backup"]
    go_limit = size_in_bytes(backup["environment"]["GOMEMLIMIT"].removesuffix("iB"))
    assert go_limit <= 0.8 * size_in_bytes(backup["mem_limit"])


@pytest.mark.parametrize(("name", "at_least"), [("app", "1g"), ("restore-check", "768m"), ("backup", "768m")])
def test_the_containers_that_work_on_the_whole_database_have_room_for_it(name: str, at_least: str) -> None:
    # The peaks in the Container bundle job are from a database that is nearly empty. With a database of a few hundred
    # MB, the app's queries, the migrations and the app in the restore test, and restic's check of all of the backup
    # data need more.
    assert size_in_bytes(compose()["services"][name]["mem_limit"]) >= size_in_bytes(at_least)
