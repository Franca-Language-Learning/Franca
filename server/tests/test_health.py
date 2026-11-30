"""The health endpoint, which Docker, Gatus, the updater and the monthly restore test call to see whether the service
works. It reads the database, so a database that cannot be read gives an unhealthy app (whole-app audit, RUNTIME-08)."""

import logging
import socket
import sqlite3
import threading
import time
import urllib.request
from collections.abc import Iterator
from pathlib import Path

import pytest
import uvicorn

from conftest import FrancaTestClient
from franca.api import create_app
from franca.api.health import DatabaseCheck
from franca.platform import load_settings


def client_for(database_path: Path) -> FrancaTestClient:
    return FrancaTestClient(create_app(load_settings({"FRANCA_DATABASE_PATH": str(database_path)})))


def test_health_reports_ok_and_the_version(database_path: Path) -> None:
    response = client_for(database_path).get("/api/v1/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["version"]


def test_health_response_is_not_cached(database_path: Path) -> None:
    response = client_for(database_path).get("/api/v1/health")
    assert response.headers["cache-control"] == "no-store"


def test_unknown_api_path_returns_404_as_json(database_path: Path) -> None:
    response = client_for(database_path).get("/api/v1/no-such-thing")
    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/json")


def test_a_database_without_franca_schema_gives_503(tmp_path: Path) -> None:
    # For example a database file that was replaced by an empty one, or a volume that was mounted in the wrong place.
    response = client_for(tmp_path / "empty.db").get("/api/v1/health")
    assert response.status_code == 503
    assert response.json()["status"] == "database"
    assert response.json()["version"]
    assert response.headers["cache-control"] == "no-store"


def test_a_database_file_that_cannot_be_read_gives_503(tmp_path: Path) -> None:
    broken = tmp_path / "franca.db"
    broken.write_bytes(b"this is not a database file" * 200)
    response = client_for(broken).get("/api/v1/health")
    assert response.status_code == 503
    assert response.json()["status"] == "database"


def test_health_answers_at_once_while_a_request_holds_the_write_lock(database_path: Path) -> None:
    # The check reads without a transaction, so it waits for no writer and takes no lock that a writer would wait for.
    writer = sqlite3.connect(database_path, isolation_level=None)
    writer.execute("BEGIN IMMEDIATE")
    try:
        started = time.monotonic()
        response = client_for(database_path).get("/api/v1/health")
        took = time.monotonic() - started
    finally:
        writer.execute("ROLLBACK")
        writer.close()
    assert response.status_code == 200
    assert took < 1


class Probe:
    """Counts its calls and answers with the given result."""

    def __init__(self, result: bool = True, delay: float = 0) -> None:
        self.calls = 0
        self.result = result
        self.delay = delay

    def __call__(self) -> bool:
        self.calls += 1
        time.sleep(self.delay)
        return self.result


def test_the_database_is_read_at_most_once_in_a_few_seconds() -> None:
    # So that many calls of the health route, from Docker, Gatus or anyone on the tailnet, do not load the database.
    now = [100.0]
    probe = Probe()
    check = DatabaseCheck(probe, reuse_for=5, clock=lambda: now[0])

    assert [check.answers() for _ in range(50)] == [True] * 50
    assert probe.calls == 1
    now[0] += 5.1
    assert check.answers() is True
    assert probe.calls == 2


def test_a_failed_read_is_reused_for_the_same_time() -> None:
    now = [100.0]
    probe = Probe(result=False)
    check = DatabaseCheck(probe, reuse_for=5, clock=lambda: now[0])

    assert check.answers() is False
    assert check.answers() is False
    assert probe.calls == 1


def test_calls_during_a_slow_read_wait_for_it_and_do_not_start_another() -> None:
    probe = Probe(delay=0.3)
    check = DatabaseCheck(probe, reuse_for=5, wait_for=2)
    answers: list[bool] = []
    threads = [threading.Thread(target=lambda: answers.append(check.answers())) for _ in range(10)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert answers == [True] * 10
    assert probe.calls == 1


def test_a_read_that_takes_too_long_counts_as_a_failure() -> None:
    probe = Probe(delay=1)
    check = DatabaseCheck(probe, reuse_for=5, wait_for=0.1)
    slow = threading.Thread(target=check.answers)
    slow.start()
    time.sleep(0.05)

    started = time.monotonic()
    assert check.answers() is False
    assert time.monotonic() - started < 0.5
    slow.join()


# --- the access log


@pytest.fixture
def access_lines() -> Iterator[list[str]]:
    lines: list[str] = []

    class Keep(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            lines.append(record.getMessage())

    handler = Keep()
    access = logging.getLogger("uvicorn.access")
    access.addHandler(handler)
    yield lines
    access.removeHandler(handler)


@pytest.fixture
def app_port(database_path: Path) -> Iterator[int]:
    """The port of the app, started by uvicorn as in the container (--factory)."""
    settings = load_settings({"FRANCA_DATABASE_PATH": str(database_path)})
    config = uvicorn.Config(lambda: create_app(settings), factory=True, host="127.0.0.1", port=0, log_config=None, log_level="info")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        for _ in range(100):
            if server.started:
                break
            time.sleep(0.05)
        yield server.servers[0].sockets[0].getsockname()[1]
    finally:
        server.should_exit = True
        thread.join(timeout=10)


def test_the_access_log_leaves_out_query_strings(app_port: int, access_lines: list[str]) -> None:
    # Sign-in with Google comes back with a one-time code and the state in the query string, and signed media links
    # have their signature there.
    url = f"http://127.0.0.1:{app_port}/api/v1/health?code=4%2F0-made-up-code&state=made-up-state"
    with urllib.request.urlopen(url, timeout=5) as response:  # noqa: S310 - a local address
        assert response.status == 200

    assert any('"GET /api/v1/health HTTP/1.1" 200' in line for line in access_lines), access_lines
    assert not [line for line in access_lines if "made-up" in line or "?" in line]


def test_the_access_log_leaves_out_the_query_string_of_a_request_with_a_full_address(app_port: int, access_lines: list[str]) -> None:
    # A request line may name the whole address (http://host/path?query) in place of the path. uvicorn's h11 parser
    # passes that on as the path, so the query string is not after a path that starts with "/".
    with socket.create_connection(("127.0.0.1", app_port), timeout=5) as connection:
        connection.sendall(b"GET http://app:8000/api/v1/health?code=made-up-code HTTP/1.1\r\nHost: app:8000\r\nConnection: close\r\n\r\n")
        while connection.recv(4096):
            pass

    assert any("/api/v1/health" in line for line in access_lines), access_lines
    assert not [line for line in access_lines if "made-up" in line or "?" in line]
