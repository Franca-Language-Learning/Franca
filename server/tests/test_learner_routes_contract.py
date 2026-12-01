"""The routes for the owner's screen for learners, added to the M1 contract for story E02-008 (decision record 0008).

The owner lists the learners, disables or enables one, and withdraws an invitation by its id. These tests fail when a
route, its method, its operation ID or the name of its request or response schema changes. The tests of what a route
does once it is built are skipped while the route is in STUBS (test_stub_routes.py).
"""

import json
import re
import sqlite3
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from api_calls import LEARNER_EMAIL, PATHS, call, client_for, sign_in, signed_in_client
from franca.api import create_app
from test_m1_contract import check_values, schema_name
from test_stub_routes import STUBS

SPEC = create_app().openapi()
TIMESTAMP = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$")

# operationId: (method, path, story, success status, response schema or None)
LEARNER_OPERATIONS: dict[str, tuple[str, str, str, str, str | None]] = {
    "listLearners": ("get", "/api/v1/learners", "E02-008", "200", "LearnerList"),
    "disableLearner": ("post", "/api/v1/learners/{learnerUuid}/disable", "E02-008", "204", None),
    "enableLearner": ("post", "/api/v1/learners/{learnerUuid}/enable", "E02-008", "204", None),
    "withdrawInvitation": ("delete", "/api/v1/invitations/{invitationId}", "E02-008", "204", None),
}
CHANGES = sorted(op for op, (method, *_) in LEARNER_OPERATIONS.items() if method != "get")


def operation(operation_id: str) -> dict[str, Any]:
    method, path, *_ = LEARNER_OPERATIONS[operation_id]
    found: dict[str, Any] = SPEC["paths"][path][method]
    return found


def built(*operation_ids: str) -> None:
    missing = [op for op in operation_ids if op in STUBS]
    if missing:
        pytest.skip(f"not built yet: {', '.join(missing)}; this test runs once story E02-008 takes them out of STUBS")


# --- the contract


@pytest.mark.parametrize("operation_id", sorted(LEARNER_OPERATIONS))
def test_each_learner_operation_is_served_with_its_method_path_and_schemas(operation_id: str) -> None:
    method, path, story, status, response = LEARNER_OPERATIONS[operation_id]
    served = SPEC["paths"].get(path, {}).get(method)
    assert served is not None, f"{method.upper()} {path} is not served"
    assert served["operationId"] == operation_id
    assert "requestBody" not in served
    assert story in served["description"]
    assert status in served["responses"], f"{operation_id} has no {status} answer"
    assert schema_name(served["responses"][status].get("content", {})) == response


@pytest.mark.parametrize("operation_id", sorted(LEARNER_OPERATIONS))
def test_each_learner_operation_describes_who_is_refused(operation_id: str) -> None:
    assert {"401", "403"} <= set(operation(operation_id)["responses"])
    assert "owner" in operation(operation_id)["responses"]["403"]["description"]


@pytest.mark.parametrize("operation_id", CHANGES)
def test_each_change_describes_its_errors(operation_id: str) -> None:
    responses = operation(operation_id)["responses"]
    assert {"404", "422"} <= set(responses)
    assert "sign-in-again" in responses["403"]["description"]
    # A learner who is not the owner gets 403 before the id is looked up, so that ids cannot be probed.
    assert "whatever the id" in responses["403"]["description"]


@pytest.mark.parametrize("operation_id", ["disableLearner", "enableLearner"])
def test_disabling_and_enabling_say_what_happens_to_the_sessions(operation_id: str) -> None:
    served = operation(operation_id)
    assert "owner-cannot-be-disabled" in served["responses"]["409"]["description"]
    assert "status cannot be changed" in served["responses"]["409"]["description"]
    assert "idempotent" in served["description"]
    assert "sessions" in served["description"]


def test_the_learner_values_match_the_database() -> None:
    learner = SPEC["components"]["schemas"]["LearnerOut"]
    assert set(learner["properties"]["role"]["enum"]) == check_values("identity_learner", "role")
    assert set(learner["properties"]["status"]["enum"]) == check_values("identity_learner", "status")
    assert set(learner["required"]) == {"uuid", "displayName", "email", "role", "status", "createdAt"}
    assert "Only the owner can see it" in learner["properties"]["email"]["description"]


def test_an_invitation_has_an_id_and_one_of_four_statuses() -> None:
    invitation = SPEC["components"]["schemas"]["InvitationOut"]
    assert invitation["properties"]["id"]["type"] == "integer"
    assert set(invitation["properties"]["status"]["enum"]) == {"open", "accepted", "withdrawn", "expired"}


# --- who can use the routes, as served


@pytest.mark.parametrize("operation_id", sorted(LEARNER_OPERATIONS))
def test_each_learner_route_needs_a_signed_in_learner(database_path: Path, operation_id: str) -> None:
    assert call(client_for(database_path), SPEC, operation_id).status_code == 401


@pytest.mark.parametrize("operation_id", sorted(LEARNER_OPERATIONS))
def test_each_learner_route_is_for_the_owner(database_path: Path, operation_id: str) -> None:
    # The learner signed in 20 minutes ago, so a route that checks the sign-in time first answers sign-in-again.
    learner = signed_in_client(database_path, LEARNER_EMAIL, minutes_ago=20)
    answer = call(learner, SPEC, operation_id)
    assert answer.status_code == 403
    assert answer.json()["detail"] != "sign-in-again"


@pytest.mark.parametrize("operation_id", CHANGES)
def test_each_change_needs_a_recent_sign_in(database_path: Path, operation_id: str) -> None:
    owner = signed_in_client(database_path, minutes_ago=20)
    answer = call(owner, SPEC, operation_id)
    assert (answer.status_code, answer.json()) == (403, {"detail": "sign-in-again"})


@pytest.mark.parametrize("operation_id", CHANGES)
def test_each_change_needs_the_anti_forgery_token(database_path: Path, operation_id: str) -> None:
    method, path, *_ = LEARNER_OPERATIONS[operation_id]
    answer = TestClient.request(signed_in_client(database_path), method.upper(), path.format(**PATHS))
    assert answer.status_code == 403


@pytest.mark.parametrize(
    ("operation_id", "path_values"),
    [
        ("disableLearner", {"learnerUuid": "not-a-uuid"}),
        ("enableLearner", {"learnerUuid": "7C6B5A49-3827-4165-9F0E-D1C2B3A49586"}),
        ("withdrawInvitation", {"invitationId": "0"}),
        ("withdrawInvitation", {"invitationId": "first"}),
        ("withdrawInvitation", {"invitationId": "partner@example.org"}),
    ],
)
def test_a_path_value_in_the_wrong_form_is_refused(database_path: Path, operation_id: str, path_values: dict[str, str]) -> None:
    method, path, *_ = LEARNER_OPERATIONS[operation_id]
    answer = signed_in_client(database_path).request(method.upper(), path.format(**(PATHS | path_values)))
    assert answer.status_code == 422


# --- invitation ids, which the built invitation routes give now


def test_a_new_invitation_has_the_id_that_the_list_gives(database_path: Path) -> None:
    owner = signed_in_client(database_path)
    created = owner.post("/api/v1/invitations", json={"email": "partner@example.org"}).json()
    listed = owner.get("/api/v1/invitations").json()["invitations"]
    assert isinstance(created["id"], int)
    assert [(i["id"], i["email"]) for i in listed] == [(created["id"], "partner@example.org")]


# --- what the routes do once they are built


SECOND_LEARNER_EMAIL = "second@example.org"


def learner_list(client: TestClient) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = call(client, SPEC, "listLearners").json()["learners"]
    return found


def learners(client: TestClient) -> dict[str, dict[str, Any]]:
    """The learners by role, for a test with the owner and one other learner."""
    return {learner["role"]: learner for learner in learner_list(client)}


def learners_by_email(client: TestClient) -> dict[str, dict[str, Any]]:
    return {learner["email"]: learner for learner in learner_list(client)}


def test_the_list_has_the_owner_first_and_the_learners(database_path: Path) -> None:
    built("listLearners")
    sign_in(client_for(database_path), database_path, LEARNER_EMAIL)
    owner = signed_in_client(database_path)
    assert [learner["role"] for learner in learner_list(owner)] == ["owner", "learner"]
    found = learners(owner)
    assert found["learner"]["email"] == LEARNER_EMAIL
    assert all(learner["status"] == "active" and TIMESTAMP.match(learner["createdAt"]) for learner in found.values())


def test_disabling_ends_the_learners_sessions_and_enabling_does_not_bring_them_back(database_path: Path) -> None:
    built("listLearners", "disableLearner", "enableLearner")
    owner = signed_in_client(database_path)
    devices = [signed_in_client(database_path, LEARNER_EMAIL) for _ in range(2)]
    other = signed_in_client(database_path, SECOND_LEARNER_EMAIL)
    uuid = learners_by_email(owner)[LEARNER_EMAIL]["uuid"]
    for _ in range(2):
        assert owner.post(f"/api/v1/learners/{uuid}/disable").status_code == 204
    assert learners_by_email(owner)[LEARNER_EMAIL]["status"] == "disabled"
    # The learner is enabled before their sessions are used again. A session of a disabled learner is also ended when it
    # is used, so a /me call before enabling would not show that disabling ended the sessions at once.
    for _ in range(2):
        assert owner.post(f"/api/v1/learners/{uuid}/enable").status_code == 204
    assert [device.get("/api/v1/me").status_code for device in devices] == [401, 401]
    assert learners_by_email(owner)[LEARNER_EMAIL]["status"] == "active"
    assert other.get("/api/v1/me").status_code == 200
    assert learners_by_email(owner)[SECOND_LEARNER_EMAIL]["status"] == "active"


@pytest.mark.parametrize("operation_id", ["disableLearner", "enableLearner"])
def test_the_owner_cannot_be_disabled(database_path: Path, operation_id: str) -> None:
    built("listLearners", operation_id)
    owner = signed_in_client(database_path)
    method, path, *_ = LEARNER_OPERATIONS[operation_id]
    answer = owner.request(method.upper(), path.format(learnerUuid=learners(owner)["owner"]["uuid"]))
    assert (answer.status_code, answer.json()) == (409, {"detail": "owner-cannot-be-disabled"})


@pytest.mark.parametrize("operation_id", ["disableLearner", "enableLearner", "withdrawInvitation"])
def test_an_unknown_learner_or_invitation_is_not_found(database_path: Path, operation_id: str) -> None:
    built(operation_id)
    assert call(signed_in_client(database_path), SPEC, operation_id).status_code == 404


def invitation_statuses(owner: TestClient) -> dict[str, str]:
    return {i["email"]: i["status"] for i in owner.get("/api/v1/invitations").json()["invitations"]}


def test_an_invitation_is_withdrawn_by_its_id_once(database_path: Path) -> None:
    built("withdrawInvitation")
    owner = signed_in_client(database_path)
    invitation_id = owner.post("/api/v1/invitations", json={"email": "partner@example.org"}).json()["id"]
    owner.post("/api/v1/invitations", json={"email": "friend@example.org"})
    assert owner.delete(f"/api/v1/invitations/{invitation_id}").status_code == 204
    assert invitation_statuses(owner) == {"partner@example.org": "withdrawn", "friend@example.org": "open"}
    assert owner.delete(f"/api/v1/invitations/{invitation_id}").status_code == 404


def test_an_accepted_invitation_cannot_be_withdrawn(database_path: Path) -> None:
    built("withdrawInvitation")
    sign_in(client_for(database_path), database_path, LEARNER_EMAIL)
    owner = signed_in_client(database_path)
    accepted = next(i["id"] for i in owner.get("/api/v1/invitations").json()["invitations"] if i["email"] == LEARNER_EMAIL)
    assert owner.delete(f"/api/v1/invitations/{accepted}").status_code == 404
    assert invitation_statuses(owner) == {LEARNER_EMAIL: "accepted"}


def audit_rows(database_path: Path, event: str) -> list[tuple[int | None, dict[str, str]]]:
    with sqlite3.connect(database_path) as connection:
        rows = connection.execute("SELECT learner_id, detail FROM identity_audit_event WHERE event = ? ORDER BY audit_event_id", (event,))
        return [(learner_id, json.loads(detail)) for learner_id, detail in rows]


def test_the_changes_through_the_routes_are_written_to_the_audit_log(database_path: Path) -> None:
    built("listLearners", "disableLearner", "enableLearner", "withdrawInvitation")
    owner = signed_in_client(database_path)
    signed_in_client(database_path, LEARNER_EMAIL)
    found = learners(owner)
    invitation_id = owner.post("/api/v1/invitations", json={"email": "partner@example.org"}).json()["id"]

    owner.post(f"/api/v1/learners/{found['learner']['uuid']}/disable")
    owner.post(f"/api/v1/learners/{found['learner']['uuid']}/enable")
    owner.delete(f"/api/v1/invitations/{invitation_id}")

    with sqlite3.connect(database_path) as connection:
        ids = dict(connection.execute("SELECT role, learner_id FROM identity_learner").fetchall())
    assert audit_rows(database_path, "learner_disabled") == [(ids["learner"], {"by": found["owner"]["uuid"], "sessions_ended": "1"})]
    assert audit_rows(database_path, "learner_enabled") == [(ids["learner"], {"by": found["owner"]["uuid"]})]
    # The address is not in the audit row of the withdrawal, only the invitation's id.
    assert audit_rows(database_path, "invitation_revoked")[-1] == (ids["owner"], {"invitation": str(invitation_id), "reason": "withdrawn"})


def test_a_disabled_learner_is_refused_at_sign_in_and_the_owner_still_sees_them(database_path: Path) -> None:
    built("listLearners", "disableLearner")
    owner = signed_in_client(database_path)
    learner = signed_in_client(database_path, LEARNER_EMAIL)
    uuid = learners(owner)["learner"]["uuid"]

    assert owner.post(f"/api/v1/learners/{uuid}/disable").status_code == 204

    assert learner.get("/api/v1/me").status_code == 401
    assert learners(owner)["learner"]["status"] == "disabled"
