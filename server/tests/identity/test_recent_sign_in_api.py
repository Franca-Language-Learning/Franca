"""Steps that end sessions, remove a way in or let someone else in need a sign-in in the last 15 minutes (ASVS 5.0 7.5.1
and 7.5.2). With an older sign-in they answer 403 with the detail sign-in-again, as adding a passkey does."""

from pathlib import Path

import pytest
from identity_helpers import ORIGIN, api_client, new_session, signed_in
from passkey_device import PasskeyDevice

from conftest import FrancaTestClient

SIGN_IN_AGAIN = {"detail": "sign-in-again"}


@pytest.fixture
def client(database_path: Path) -> FrancaTestClient:
    return api_client(database_path)


def test_signing_out_another_device_needs_a_recent_sign_in(client: FrancaTestClient, database_path: Path) -> None:
    signed_in(client, database_path, minutes_ago=20)
    new_session(database_path)
    other = next(s["id"] for s in client.get("/api/v1/sessions").json()["sessions"] if not s["current"])

    response = client.delete(f"/api/v1/sessions/{other}")

    assert (response.status_code, response.json()) == (403, SIGN_IN_AGAIN)
    assert len(client.get("/api/v1/sessions").json()["sessions"]) == 2


def test_signing_out_all_other_devices_needs_a_recent_sign_in(client: FrancaTestClient, database_path: Path) -> None:
    signed_in(client, database_path, minutes_ago=20)
    new_session(database_path)

    response = client.post("/api/v1/sessions/sign-out-others")

    assert (response.status_code, response.json()) == (403, SIGN_IN_AGAIN)
    assert len(client.get("/api/v1/sessions").json()["sessions"]) == 2


def test_removing_a_passkey_needs_a_recent_sign_in(client: FrancaTestClient, database_path: Path) -> None:
    signed_in(client, database_path)
    options = client.post("/api/v1/passkeys/options").json()["publicKey"]
    passkey_id = client.post("/api/v1/passkeys", json={"credential": PasskeyDevice(ORIGIN).register(options)}).json()["id"]
    signed_in(client, database_path, minutes_ago=20)

    response = client.delete(f"/api/v1/passkeys/{passkey_id}")

    assert (response.status_code, response.json()) == (403, SIGN_IN_AGAIN)
    assert len(client.get("/api/v1/passkeys").json()["passkeys"]) == 1


def test_making_an_invitation_needs_a_recent_sign_in(client: FrancaTestClient, database_path: Path) -> None:
    signed_in(client, database_path, minutes_ago=20)

    response = client.post("/api/v1/invitations", json={"email": "friend@example.org"})

    assert (response.status_code, response.json()) == (403, SIGN_IN_AGAIN)
    assert client.get("/api/v1/invitations").json() == {"invitations": []}


def test_the_same_steps_work_after_a_recent_sign_in(client: FrancaTestClient, database_path: Path) -> None:
    signed_in(client, database_path, minutes_ago=5)
    new_session(database_path)

    assert client.post("/api/v1/invitations", json={"email": "friend@example.org"}).status_code == 201
    assert client.post("/api/v1/sessions/sign-out-others").json() == {"signedOut": 1}
