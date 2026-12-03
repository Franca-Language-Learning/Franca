"""One learner's access to another learner's data, through the API, with two learners (story E18-007).

The owner and an invited learner are signed in on two clients. Each test shows that one of them cannot read or change
the other's data through a route. The routes that hold learner data, and the tests with two learners that cover them:

- getMe, signOut, listSessions, signOutDevice, signOutOtherDevices, getPasskeyRegistrationOptions, addPasskey,
  listPasskeys, removePasskey, getRecoveryCodeStatus, makeRecoveryCodes, listInvitations and createInvitation: this
  file.
- getLesson (each learner's opaque keys): catalogue/test_course_routes.py,
  test_another_learner_gets_another_opaque_key.
- getCourseTree and getUnitOverview (progress): catalogue/test_course_routes.py,
  test_a_learner_sees_their_own_progress_and_not_another_learners.
- getRuleCard (the depth the learner chose): catalogue/test_rule_card_route.py,
  test_the_default_depth_is_the_one_the_learner_chose_for_the_course.
- getUpNext: study/test_up_next_routes.py, test_another_learners_progress_does_not_change_up_next.
- startLessonRun: study/test_lesson_run_routes.py, test_a_run_uuid_of_another_learner_is_refused_with_no_content and
  test_a_run_uuid_of_a_session_of_another_kind_is_refused_with_no_content.
- getLessonRun and completeActivity: study/test_lesson_run_routes.py, test_a_run_of_another_learner_is_not_found.
- submitAttempt: study/test_lesson_run_routes.py, test_a_learner_cannot_save_into_another_learners_run,
  test_an_answer_uuid_of_another_learner_is_refused_with_no_content and
  test_an_answer_uuid_saved_at_the_same_time_by_another_learner_is_refused.
- getHelp: study/test_help_ladder.py, test_another_learner_cannot_ask_for_help_in_the_run.
- listLearners, disableLearner, enableLearner and withdrawInvitation (owner only): test_learner_routes_contract.py,
  test_each_learner_route_is_for_the_owner.

The routes that are still stubs (x-franca-stub, test_stub_routes.py) answer 501 to both learners. When one of them is
built, its test with two learners is added here or beside its other tests, and to this list.
"""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from identity_helpers import ORIGIN, api_client, signed_in
from passkey_device import PasskeyDevice

LEARNER_EMAIL = "learner@example.org"
LAPTOP = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0 Safari/537.36"
PHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1"


@pytest.fixture
def owner(database_path: Path) -> TestClient:
    client = api_client(database_path, user_agent=LAPTOP)
    signed_in(client, database_path, agent=LAPTOP)
    return client


@pytest.fixture
def learner(database_path: Path, owner: TestClient) -> TestClient:
    # The owner signs in first, so that the learner can be invited.
    client = api_client(database_path, user_agent=PHONE)
    signed_in(client, database_path, subject="g-learner", email=LEARNER_EMAIL, agent=PHONE)
    return client


def add_passkey(client: TestClient) -> str:
    options = client.post("/api/v1/passkeys/options").json()["publicKey"]
    added = client.post("/api/v1/passkeys", json={"credential": PasskeyDevice(ORIGIN).register(options), "label": "Laptop"})
    assert added.status_code == 201, added.text
    passkey_id: str = added.json()["id"]
    return passkey_id


def test_each_learner_gets_their_own_account(owner: TestClient, learner: TestClient) -> None:
    assert owner.get("/api/v1/me").json()["role"] == "owner"
    assert learner.get("/api/v1/me").json()["role"] == "learner"


def test_signing_out_leaves_another_learner_signed_in(owner: TestClient, learner: TestClient) -> None:
    assert learner.post("/api/v1/auth/sign-out").status_code == 204

    assert learner.get("/api/v1/me").status_code == 401
    assert owner.get("/api/v1/me").status_code == 200


def test_a_learner_sees_their_own_devices_and_not_another_learners(owner: TestClient, learner: TestClient) -> None:
    owners = owner.get("/api/v1/sessions").json()["sessions"]
    learners = learner.get("/api/v1/sessions").json()["sessions"]

    assert [s["browser"] for s in owners] == ["Chrome on Windows"]
    assert [s["browser"] for s in learners] == ["Safari on iPhone"]
    assert not {s["id"] for s in owners} & {s["id"] for s in learners}


def test_a_learner_cannot_sign_out_another_learners_device(owner: TestClient, learner: TestClient) -> None:
    owners_session = owner.get("/api/v1/sessions").json()["sessions"][0]["id"]

    assert learner.delete(f"/api/v1/sessions/{owners_session}").status_code == 404
    assert owner.get("/api/v1/me").status_code == 200


def test_signing_out_other_devices_leaves_another_learner_signed_in(owner: TestClient, learner: TestClient) -> None:
    answer = learner.post("/api/v1/sessions/sign-out-others")

    assert answer.json() == {"signedOut": 0}
    assert owner.get("/api/v1/me").status_code == 200


def test_a_learner_sees_their_own_passkeys_and_not_another_learners(owner: TestClient, learner: TestClient) -> None:
    owners_passkey = add_passkey(owner)

    assert learner.get("/api/v1/passkeys").json() == {"passkeys": []}
    assert [p["id"] for p in owner.get("/api/v1/passkeys").json()["passkeys"]] == [owners_passkey]


def test_a_learners_passkey_options_leave_out_another_learners_passkeys(owner: TestClient, learner: TestClient) -> None:
    # The options list the learner's own passkeys, so that the browser does not make a second one on the same device.
    owners_passkey = add_passkey(owner)

    assert [c["id"] for c in owner.post("/api/v1/passkeys/options").json()["publicKey"]["excludeCredentials"]] == [owners_passkey]
    assert learner.post("/api/v1/passkeys/options").json()["publicKey"]["excludeCredentials"] == []


def test_a_passkey_is_added_to_the_learner_who_adds_it(owner: TestClient, learner: TestClient) -> None:
    learners_passkey = add_passkey(learner)

    assert owner.get("/api/v1/passkeys").json() == {"passkeys": []}
    assert [p["id"] for p in learner.get("/api/v1/passkeys").json()["passkeys"]] == [learners_passkey]


def test_a_learner_cannot_remove_another_learners_passkey(owner: TestClient, learner: TestClient, database_path: Path) -> None:
    device = PasskeyDevice(ORIGIN)
    options = owner.post("/api/v1/passkeys/options").json()["publicKey"]
    owners_passkey = owner.post("/api/v1/passkeys", json={"credential": device.register(options), "label": "Laptop"}).json()["id"]
    # The owner is signed in with the passkey on a second device, whose session would end if the passkey were removed.
    tablet = api_client(database_path, user_agent=LAPTOP)
    sign_in_options = tablet.post("/api/v1/auth/passkey/options").json()["publicKey"]
    assert tablet.post("/api/v1/auth/passkey", json={"credential": device.sign_in(sign_in_options)}).status_code == 200

    assert learner.delete(f"/api/v1/passkeys/{owners_passkey}").status_code == 404
    assert [p["id"] for p in owner.get("/api/v1/passkeys").json()["passkeys"]] == [owners_passkey]
    assert tablet.get("/api/v1/me").status_code == 200


def test_a_learner_sees_and_replaces_their_own_recovery_codes_and_not_another_learners(owner: TestClient, learner: TestClient) -> None:
    assert owner.post("/api/v1/recovery-codes").status_code == 201
    before = owner.get("/api/v1/recovery-codes").json()

    assert learner.get("/api/v1/recovery-codes").json() == {"unused": 0, "createdAt": None}
    assert learner.post("/api/v1/recovery-codes").status_code == 201
    assert owner.get("/api/v1/recovery-codes").json() == before


def test_a_learner_can_neither_see_nor_make_invitations(owner: TestClient, learner: TestClient) -> None:
    assert owner.post("/api/v1/invitations", json={"email": "friend@example.org"}).status_code == 201

    assert learner.get("/api/v1/invitations").status_code == 403
    assert learner.post("/api/v1/invitations", json={"email": "stranger@example.org"}).status_code == 403
    assert {i["email"] for i in owner.get("/api/v1/invitations").json()["invitations"]} == {LEARNER_EMAIL, "friend@example.org"}
