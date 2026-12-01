"""Requests for the API's routes that pass the checks of their parameters and bodies, so that the answer shows what the
handler does. Used by the contract tests (test_m1_contract.py) and the stub tests (test_stub_routes.py).

A route that is added needs its path values here, and its request body in BODIES under the name of its schema.
"""

from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from conftest import FrancaTestClient
from franca import identity
from franca.api import create_app
from franca.api.dependencies import SESSION_COOKIE, cookie_name
from franca.platform import db, load_settings

ORIGIN = "https://franca.example.ts.net"
OWNER_EMAIL = "owner@example.org"
LEARNER_EMAIL = "learner@example.org"
RUN = "6f1c2a4e-8b3d-4c5e-9f7a-1b2c3d4e5f60"
SESSION = "0b8e7d6c-5a4f-4e3d-8c2b-1a0f9e8d7c6b"

PATHS = {
    "language": "fx",
    "unitKey": "fx:unit:a1-u05",
    "lessonKey": "fx:lesson:a1-u05-l03",
    "grammarKey": "fx:grammar:niet-geen",
    "itemKey": "fx:lexeme:zakje",
    "sha256": "9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08",
    "runUuid": RUN,
    "activityId": "fill-gap",
    "rung": "1",
    "sessionUuid": SESSION,
    "cardId": "41",
    "passkeyId": "fixture-passkey",
    "sessionId": "1",
    "learnerUuid": "7c6b5a49-3827-4165-9f0e-d1c2b3a49586",
    "invitationId": "7",
}

QUERIES: dict[str, dict[str, str]] = {
    "getMediaFile": {"expires": "1764583200", "signature": "fixture"},
    "headMediaFile": {"expires": "1764583200", "signature": "fixture"},
    "getReviewHelp": {"exerciseKey": "fx:lesson:a1-u05-l03#fill-gap"},
}

BODIES: dict[str, dict[str, Any]] = {
    "EnrolmentIn": {"varietyCode": "fx-north"},
    "PreferencesIn": {"enMarks": "content_only", "timeZone": "Europe/Brussels"},
    "LookupIn": {
        "lookupUuid": "3d2c1b0a-9f8e-4d7c-8b6a-5f4e3d2c1b0a",
        "itemKey": "fx:lexeme:zakje",
        "source": "word_card",
        "lookedUpAt": "2026-12-01T09:05:00.000Z",
    },
    "LessonRunStart": {"runUuid": RUN, "mode": "learn", "deviceKind": "desktop", "startedAt": "2026-12-01T09:00:00.000Z"},
    "ActivityDone": {"doneAt": "2026-12-01T09:06:00.000Z"},
    "AttemptIn": {
        "attemptUuid": "a1b2c3d4-e5f6-4a7b-8c9d-0e1f2a3b4c5d",
        "activityId": "fill-gap",
        "answers": [{"slot": 0, "text": "fixture answer"}],
        "inputMode": "typed",
        "helpRung": 2,
        "steps": [{"stepKey": "fx:grammar:niet-geen-rule#ng-1", "outcomeNo": 1}],
        "startedAt": "2026-12-01T09:07:00.000Z",
        "answeredAt": "2026-12-01T09:07:12.000Z",
    },
    "LessonRunFinish": {"endedAt": "2026-12-01T09:30:00.000Z", "difficulty": "about_right"},
    "ReviewAnswerIn": {
        "attemptUuid": "c3d4e5f6-a7b8-4c9d-8e0f-1a2b3c4d5e6f",
        "cardId": 41,
        "exerciseKey": "fx:lesson:a1-u05-l03#fill-gap",
        "answers": [{"slot": 0, "text": "fixture answer"}],
        "inputMode": "typed",
        "helpRung": 0,
        "deviceKind": "desktop",
        "startedAt": "2026-12-02T08:00:00.000Z",
        "answeredAt": "2026-12-02T08:00:06.000Z",
    },
    "ReviewSessionFinish": {"endedAt": "2026-12-02T08:10:00.000Z"},
}


def operations(spec: dict[str, Any]) -> dict[str, tuple[str, str, dict[str, Any]]]:
    """Each operation by its ID: its method, its path and the operation itself."""
    return {op["operationId"]: (method, path, op) for path, item in spec["paths"].items() for method, op in item.items()}


def request_body_schema(operation: dict[str, Any]) -> str | None:
    ref: str | None = operation.get("requestBody", {}).get("content", {}).get("application/json", {}).get("schema", {}).get("$ref")
    return ref.rsplit("/", 1)[-1] if ref else None


def client_for(database_path: Path) -> FrancaTestClient:
    settings = load_settings({"FRANCA_DATABASE_PATH": str(database_path), "FRANCA_PUBLIC_URL": ORIGIN, "FRANCA_SESSION_SECRET": "x" * 32})
    return FrancaTestClient(create_app(settings), base_url=ORIGIN)


def sign_in(client: TestClient, database_path: Path, email: str = OWNER_EMAIL, *, minutes_ago: int = 0) -> identity.Learner:
    """Signs a learner in on the client. The owner signs in first; another address is invited by the owner. With
    minutes_ago, the session was started that many minutes in the past."""
    now = datetime.now(UTC)
    engine = db.make_engine(database_path)
    with engine.begin() as connection:
        owner = identity.sign_in_with_google(
            connection, subject="g-owner", email=OWNER_EMAIL, email_verified=True, name="Owner", owner_email=OWNER_EMAIL, now=now
        )
        learner = owner
        if email != OWNER_EMAIL:
            identity.invite(connection, owner, email, now)
            learner = identity.sign_in_with_google(
                connection, subject="g-" + email, email=email, email_verified=True, name="Learner", owner_email=OWNER_EMAIL, now=now
            )
        token = identity.start_session(connection, learner, "pytest", now - timedelta(minutes=minutes_ago))
    engine.dispose()
    client.cookies.set(cookie_name(SESSION_COOKIE, secure=True), token)
    return learner


def signed_in_client(database_path: Path, email: str = OWNER_EMAIL, *, minutes_ago: int = 0) -> FrancaTestClient:
    client = client_for(database_path)
    sign_in(client, database_path, email, minutes_ago=minutes_ago)
    return client


def call(client: TestClient, spec: dict[str, Any], operation_id: str, body: dict[str, Any] | None = None) -> Any:
    """Sends a request for the operation, with the path values, query values and body from this module."""
    method, path, operation = operations(spec)[operation_id]
    schema = request_body_schema(operation)
    if body is None and schema is not None:
        body = BODIES.get(schema, {})
    return client.request(method.upper(), path.format(**PATHS), json=body, params=QUERIES.get(operation_id))
