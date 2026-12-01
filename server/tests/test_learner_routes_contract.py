"""The routes for the owner's screen for learners, added to the M1 contract for story E02-008 (decision record 0008).

The owner lists the learners, disables or enables one, and withdraws an invitation by its id. These tests fail when a
route, its method, its operation ID or the name of its request or response schema changes. The tests of what a route
does once it is built are skipped while the route is in STUBS (test_stub_routes.py).
"""

import re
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


@pytest.mark.parametrize("operation_id", ["disableLearner", "enableLearner"])
def test_disabling_and_enabling_say_what_happens_to_the_sessions(operation_id: str) -> None:
    served = operation(operation_id)
    assert "owner-cannot-be-disabled" in served["responses"]["409"]["description"]
    assert "idempotent" in served["description"]
    assert "sessions" in served["description"]


def test_the_learner_values_match_the_database() -> None:
    learner = SPEC["components"]["schemas"]["LearnerOut"]
    assert set(learner["properties"]["role"]["enum"]) == check_values("identity_learner", "role")
    assert set(learner["properties"]["status"]["enum"]) == check_values("identity_learner", "status")
    assert set(learner["required"]) == {"uuid", "displayName", "email", "role", "status", "createdAt"}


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
    learner = signed_in_client(database_path, LEARNER_EMAIL)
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


@pytest.mark.parametrize("operation_id", sorted(STUBS & set(LEARNER_OPERATIONS)))
def test_a_learner_route_that_is_not_built_names_its_story(database_path: Path, operation_id: str) -> None:
    answer = call(signed_in_client(database_path), SPEC, operation_id)
    assert answer.status_code == 501
    assert "E02-008" in answer.json()["detail"]


# --- invitation ids, which the built invitation routes give now


def test_a_new_invitation_has_the_id_that_the_list_gives(database_path: Path) -> None:
    owner = signed_in_client(database_path)
    created = owner.post("/api/v1/invitations", json={"email": "partner@example.org"}).json()
    listed = owner.get("/api/v1/invitations").json()["invitations"]
    assert isinstance(created["id"], int)
    assert [(i["id"], i["email"]) for i in listed] == [(created["id"], "partner@example.org")]


# --- what the routes do once they are built


def learners(client: TestClient) -> dict[str, dict[str, Any]]:
    return {learner["role"]: learner for learner in call(client, SPEC, "listLearners").json()["learners"]}


def test_the_list_has_the_owner_and_the_learners(database_path: Path) -> None:
    built("listLearners")
    owner = signed_in_client(database_path)
    sign_in(client_for(database_path), database_path, LEARNER_EMAIL)
    found = learners(owner)
    assert set(found) == {"owner", "learner"}
    assert found["learner"]["email"] == LEARNER_EMAIL
    assert all(learner["status"] == "active" and TIMESTAMP.match(learner["createdAt"]) for learner in found.values())


def test_disabling_ends_the_learners_sessions_and_enabling_does_not_bring_them_back(database_path: Path) -> None:
    built("listLearners", "disableLearner", "enableLearner")
    owner = signed_in_client(database_path)
    learner = signed_in_client(database_path, LEARNER_EMAIL)
    uuid = learners(owner)["learner"]["uuid"]
    for _ in range(2):
        assert owner.post(f"/api/v1/learners/{uuid}/disable").status_code == 204
    assert learner.get("/api/v1/me").status_code == 401
    assert learners(owner)["learner"]["status"] == "disabled"
    for _ in range(2):
        assert owner.post(f"/api/v1/learners/{uuid}/enable").status_code == 204
    assert learner.get("/api/v1/me").status_code == 401
    assert learners(owner)["learner"]["status"] == "active"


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


def test_an_invitation_is_withdrawn_by_its_id_once(database_path: Path) -> None:
    built("withdrawInvitation")
    owner = signed_in_client(database_path)
    invitation_id = owner.post("/api/v1/invitations", json={"email": "partner@example.org"}).json()["id"]
    assert owner.delete(f"/api/v1/invitations/{invitation_id}").status_code == 204
    assert [i["status"] for i in owner.get("/api/v1/invitations").json()["invitations"]] == ["withdrawn"]
    assert owner.delete(f"/api/v1/invitations/{invitation_id}").status_code == 404
