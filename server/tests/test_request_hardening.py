"""Smaller protections from the identity audit: the sign-in state cookie's name, no caching of API answers, the host
names the app answers on, and no query strings in the access log."""

import logging
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from franca.api import create_app
from franca.platform import load_settings
from franca.platform.access_log import LeaveOutQueryStrings

PUBLIC_URL = "https://franca.example.ts.net"


def settings_for(database_path: Path, **extra: str) -> dict[str, str]:
    return {"FRANCA_DATABASE_PATH": str(database_path), "FRANCA_SESSION_SECRET": "x" * 32, **extra}


def test_over_https_the_sign_in_state_cookie_has_the_host_prefix(database_path: Path) -> None:
    app = create_app(load_settings(settings_for(database_path, FRANCA_PUBLIC_URL=PUBLIC_URL)))
    client = TestClient(app, base_url=PUBLIC_URL)

    client.post("/api/v1/auth/passkey/options", headers={"X-CSRF-Token": client.get("/api/v1/health").cookies["__Host-franca_csrf"]})

    assert "__Host-franca_oauth" in client.cookies
    assert "franca_oauth" not in client.cookies


def test_over_http_the_sign_in_state_cookie_has_no_prefix(database_path: Path) -> None:
    client = TestClient(create_app(load_settings(settings_for(database_path))), base_url="http://localhost:8080")

    client.post("/api/v1/auth/passkey/options", headers={"X-CSRF-Token": client.get("/api/v1/health").cookies["franca_csrf"]})

    assert "franca_oauth" in client.cookies


@pytest.mark.parametrize("path", ["/api/v1/me", "/api/v1/sessions", "/api/v1/passkeys", "/api/v1/invitations", "/api/v1/health"])
def test_api_answers_are_not_cached_by_the_browser(database_path: Path, path: str) -> None:
    client = TestClient(create_app(load_settings(settings_for(database_path))))
    assert client.get(path).headers["cache-control"] == "no-store"


def production(database_path: Path) -> TestClient:
    settings = load_settings(settings_for(database_path, FRANCA_PUBLIC_URL=PUBLIC_URL, FRANCA_ENVIRONMENT="production"))
    return TestClient(create_app(settings))


@pytest.mark.parametrize("host", ["franca.example.ts.net", "localhost:8080", "127.0.0.1:8080", "app:8000", "caddy:8080"])
def test_in_production_the_app_answers_on_its_own_names(database_path: Path, host: str) -> None:
    assert production(database_path).get("/api/v1/health", headers={"host": host}).status_code == 200


@pytest.mark.parametrize("host", ["rebind.attacker.example:8080", "franca.example.ts.net.attacker.example", "testserver"])
def test_in_production_the_app_refuses_other_host_names(database_path: Path, host: str) -> None:
    # A page on another site that points its own name at 127.0.0.1 (DNS rebinding) is refused.
    assert production(database_path).get("/api/v1/health", headers={"host": host}).status_code == 400


def test_the_access_log_has_no_query_strings() -> None:
    record = logging.LogRecord(
        "uvicorn.access",
        logging.INFO,
        __file__,
        1,
        '%s - "%s %s HTTP/%s" %d',
        ("100.64.0.2:51000", "GET", "/api/v1/auth/google/callback?state=s&code=secret-code", "1.1", 303),
        None,
    )

    assert LeaveOutQueryStrings().filter(record)

    assert "secret-code" not in record.getMessage()
    assert '"GET /api/v1/auth/google/callback HTTP/1.1" 303' in record.getMessage()


def test_the_app_adds_the_filter_to_uvicorns_access_log(database_path: Path) -> None:
    create_app(load_settings(settings_for(database_path)))
    create_app(load_settings(settings_for(database_path)))
    filters = [f for f in logging.getLogger("uvicorn.access").filters if isinstance(f, LeaveOutQueryStrings)]
    assert len(filters) == 1
