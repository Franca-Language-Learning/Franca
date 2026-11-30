"""Security events in the audit log (ASVS 5.0 16.3.1 and 16.3.2): invitations, signing out on this device, refused
sign-ins, and the use and replacement of recovery codes. The detail has no secrets and no whole e-mail address."""

import json
from datetime import timedelta
from pathlib import Path
from typing import Any

import httpx2
import pytest
from fastapi.testclient import TestClient
from identity_helpers import NOW, ORIGIN, OWNER_EMAIL, api_client, sign_in, signed_in
from passkey_device import PasskeyDevice
from sqlalchemy import Connection, text
from test_sign_in_api import CLIENT_ID, FakeGoogle
from test_sign_in_api import sign_in as google_sign_in

from conftest import FrancaTestClient
from franca import identity
from franca.api import create_app
from franca.platform import db, load_settings

FRIEND = "friend@example.org"


def events_in(connection: Connection) -> list[tuple[int | None, str, dict[str, Any]]]:
    rows = connection.execute(text("SELECT learner_id, event, detail FROM identity_audit_event ORDER BY audit_event_id"))
    return [(row.learner_id, row.event, json.loads(row.detail) if row.detail else {}) for row in rows]


def events(database_path: Path) -> list[tuple[int | None, str, dict[str, Any]]]:
    engine = db.make_engine(database_path)
    with engine.begin() as connection:
        found = events_in(connection)
    engine.dispose()
    return found


def test_making_and_accepting_an_invitation_are_recorded(connection: Connection) -> None:
    owner = sign_in(connection)

    identity.invite(connection, owner, FRIEND, NOW)
    identity.invite(connection, owner, FRIEND, NOW + timedelta(minutes=1))  # the first one is withdrawn
    friend = sign_in(connection, "g-friend", FRIEND, now=NOW + timedelta(minutes=2))

    found = [(learner, event, detail) for learner, event, detail in events_in(connection) if event.startswith("invitation_")]
    assert [(learner, event) for learner, event, _ in found] == [
        (owner.learner_id, "invitation_created"),
        (owner.learner_id, "invitation_revoked"),
        (owner.learner_id, "invitation_created"),
        (friend.learner_id, "invitation_accepted"),
    ]
    assert found[0][2]["domain"] == "example.org"
    assert all(FRIEND not in json.dumps(detail) for _, _, detail in found)


@pytest.mark.parametrize(
    ("subject", "email", "verified", "reason"),
    [
        ("g-stranger", "stranger@example.net", True, "not_invited"),
        ("g-stranger", "stranger@example.net", False, "email_not_verified"),
    ],
)
def test_a_refused_google_sign_in_is_recorded(connection: Connection, subject: str, email: str, verified: bool, reason: str) -> None:
    with pytest.raises(identity.SignInRefused):
        identity.sign_in_with_google(
            connection, subject=subject, email=email, email_verified=verified, name=None, owner_email=OWNER_EMAIL, now=NOW
        )

    assert events_in(connection) == [(None, "sign_in_failed", {"method": "google", "reason": reason, "domain": "example.net"})]


def test_a_refused_google_sign_in_of_a_disabled_learner_names_the_learner(connection: Connection) -> None:
    owner = sign_in(connection)
    identity.invite(connection, owner, FRIEND, NOW)
    friend = sign_in(connection, "g-friend", FRIEND)
    identity.disable_learner(connection, owner, friend.uuid, NOW)

    with pytest.raises(identity.SignInRefused):
        sign_in(connection, "g-friend", FRIEND)

    assert events_in(connection)[-1] == (
        friend.learner_id,
        "sign_in_failed",
        {"method": "google", "reason": "disabled", "domain": "example.org"},
    )


def test_a_google_callback_that_fails_its_checks_is_recorded(database_path: Path) -> None:
    google = FakeGoogle()
    settings = load_settings(
        {
            "FRANCA_DATABASE_PATH": str(database_path),
            "FRANCA_PUBLIC_URL": ORIGIN,
            "FRANCA_SESSION_SECRET": "x" * 32,
            "FRANCA_GOOGLE_CLIENT_ID": CLIENT_ID,
            "FRANCA_GOOGLE_CLIENT_SECRET": "s",
            "FRANCA_OWNER_EMAIL": OWNER_EMAIL,
        }
    )
    client = FrancaTestClient(create_app(settings, google_transport=httpx2.MockTransport(google.handler)), base_url=ORIGIN)

    finish = google_sign_in(client, google, nonce="replayed")
    refused = google_sign_in(client, google, sub="g-stranger", email="stranger@example.net")

    assert finish.headers["location"] == "/sign-in?error=failed"
    assert refused.headers["location"] == "/sign-in?error=not-invited"
    assert [detail for _, _, detail in events(database_path)] == [
        {"method": "google", "reason": "failed"},
        {"method": "google", "reason": "not_invited", "domain": "example.net"},
    ]


def test_signing_out_on_this_device_is_recorded(database_path: Path) -> None:
    client = api_client(database_path)
    learner = signed_in(client, database_path)

    assert client.post("/api/v1/auth/sign-out").status_code == 204

    assert events(database_path)[-1] == (learner.learner_id, "sign_out", {"scope": "this_device"})


def test_a_refused_passkey_sign_in_is_recorded(database_path: Path) -> None:
    client = api_client(database_path)
    learner = signed_in(client, database_path)
    device = PasskeyDevice(ORIGIN)
    options = client.post("/api/v1/passkeys/options").json()["publicKey"]
    assert client.post("/api/v1/passkeys", json={"credential": device.register(options)}).status_code == 201
    client.cookies.clear()

    unknown = PasskeyDevice(ORIGIN)
    options = client.post("/api/v1/auth/passkey/options").json()["publicKey"]
    assert client.post("/api/v1/auth/passkey", json={"credential": unknown.sign_in(options)}).status_code == 401
    options = client.post("/api/v1/auth/passkey/options").json()["publicKey"]
    wrong_origin = device.sign_in(options, origin="https://evil.example")
    assert client.post("/api/v1/auth/passkey", json={"credential": wrong_origin}).status_code == 401

    refusals = [(who, detail) for who, event, detail in events(database_path) if event == "sign_in_failed"]
    assert refusals == [
        (None, {"method": "passkey", "reason": "unknown_passkey"}),
        (learner.learner_id, {"method": "passkey", "reason": "not_accepted"}),
    ]


def test_using_and_replacing_recovery_codes_are_recorded_for_the_learner(client_codes: TestClient, database_path: Path) -> None:
    learner = signed_in(client_codes, database_path)
    code = client_codes.post("/api/v1/recovery-codes").json()["codes"][0]
    client_codes.cookies.clear()
    assert client_codes.post("/api/v1/auth/recovery-code", json={"email": OWNER_EMAIL, "code": code}).status_code == 200
    assert client_codes.post("/api/v1/recovery-codes").status_code == 201

    found = [(who, event, detail) for who, event, detail in events(database_path) if event.startswith("recovery_code")]
    assert found == [
        (learner.learner_id, "recovery_codes_replaced", {"unused_codes_replaced": "0"}),
        (learner.learner_id, "recovery_code_used", {"unused_codes_left": "9"}),
        (learner.learner_id, "recovery_codes_replaced", {"unused_codes_replaced": "9"}),
    ]


@pytest.fixture
def client_codes(database_path: Path) -> TestClient:
    return api_client(database_path)


def test_a_refused_recovery_code_sign_in_is_recorded(client_codes: TestClient, database_path: Path) -> None:
    friend = signed_in(client_codes, database_path, subject="g-friend", email=FRIEND)
    code = client_codes.post("/api/v1/recovery-codes").json()["codes"][0]
    client_codes.cookies.clear()
    engine = db.make_engine(database_path)
    with engine.begin() as connection:
        connection.execute(text("UPDATE identity_learner SET status = 'disabled' WHERE learner_id = :id"), {"id": friend.learner_id})
    engine.dispose()

    disabled = client_codes.post("/api/v1/auth/recovery-code", json={"email": FRIEND, "code": code})
    unknown = client_codes.post("/api/v1/auth/recovery-code", json={"email": "stranger@example.net", "code": code})

    assert (disabled.status_code, disabled.json()) == (401, {"detail": "disabled"})
    assert unknown.status_code == 401
    refusals = [(who, detail) for who, event, detail in events(database_path) if event == "sign_in_failed"]
    assert refusals == [
        (friend.learner_id, {"method": "recovery_code", "reason": "disabled"}),
        (None, {"method": "recovery_code", "reason": "unknown_address"}),
    ]
