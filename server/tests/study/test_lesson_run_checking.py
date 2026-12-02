"""Story E06-012: lesson runs use the learner's tolerance and the item's other forms.

User story: as a learner, I want my typo and accent setting, and the other forms of a word, used when my lesson answers
are checked, so that typos are marked as I chose and a wrong form of a word is not marked almost right.

Acceptance criteria and the tests that show them:

- submitAttempt passes the learner's identity_preferences.typo_tolerance and the item's other forms to check_answer:
  test_a_typo_and_an_accent_slip_are_marked_by_the_learners_tolerance, for each tolerance value,
  test_a_learner_with_no_preferences_has_the_default_tolerance, and
  test_the_verdict_in_the_run_is_marked_with_the_learners_tolerance.
- A typed answer timed under a stated minimum is graded as having no known time:
  test_an_answer_quicker_than_a_person_can_type_is_graded_good, with the rule tests in tests/memory/test_grading.py.
- A typo that makes another form: test_a_typo_that_makes_another_form_of_an_item_is_wrong, with
  test_the_same_typo_is_almost_when_it_makes_no_form_of_an_item as its control.
- An answer sent again gets the same result after the learner changes the setting (the promise of submitAttempt):
  test_an_answer_sent_again_after_the_learner_changes_the_setting_gives_the_same_result and
  test_the_run_keeps_the_saved_verdict_after_the_learner_changes_the_setting.

The gap of fill-gap in the fixture lesson has the accepted answer "fixture answer". "fixture answr" has a typo and
"fixture ánswer" has an accent slip. The activity uses the noun zakje, and a form "answers" is added to zakje in the
tests that need it, so that "fixture answers" is a typo of the accepted answer that makes another form of a word of
the activity.
"""

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import Engine, text
from sqlalchemy.orm import Session

from api_calls import client_for, sign_in
from catalogue.catalogue_fixture_pack import FIXTURE, load_pack
from conftest import FrancaTestClient
from franca import memory

LESSON_KEY = "fx:lesson:a1-u05-l03"
RUN = "6f1c2a4e-8b3d-4c5e-9f7a-1b2c3d4e5f60"
TYPO = "fixture answr"
ACCENT_SLIP = "fixture ánswer"
OTHER_FORM = "fixture answers"


@dataclass
class Learner:
    """A signed-in learner with a client, enrolled in the fixture course, with a lesson run of the fixture lesson."""

    client: FrancaTestClient
    learner_id: int

    def answer(
        self,
        text: str,
        *,
        attempt_uuid: str | None = None,
        started_at: str = "2026-12-01T09:07:00.000Z",
        answered_at: str = "2026-12-01T09:07:12.000Z",
    ) -> Any:
        """Answers the gap of fill-gap with text, with no help, and returns the result. With attempt_uuid, the answer
        has that UUID, so that it can be sent again."""
        body = {
            "attemptUuid": attempt_uuid or str(uuid.uuid4()),
            "activityId": "fill-gap",
            "answers": [{"slot": 0, "text": text}],
            "inputMode": "typed",
            "helpRung": 0,
            "steps": [],
            "startedAt": started_at,
            "answeredAt": answered_at,
        }
        answer = self.client.post(f"/api/v1/lesson-runs/{RUN}/attempts", json=body)
        assert answer.status_code == 200, answer.text
        return answer.json()

    def gap_verdict(self, text: str) -> str:
        verdict: str = self.answer(text)["slots"][0]["verdict"]
        return verdict


def choose_tolerance(engine: Engine, learner_id: int, tolerance: str) -> None:
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO identity_preferences (learner_id, typo_tolerance, updated_at) VALUES (:learner, :tolerance, :at) "
                "ON CONFLICT (learner_id) DO UPDATE SET typo_tolerance = excluded.typo_tolerance"
            ),
            {"learner": learner_id, "tolerance": tolerance, "at": "2026-12-01T08:00:00.000Z"},
        )


def load_course(engine: Engine, zakje_form: str | None) -> None:
    """Loads the fixture pack. With zakje_form, the noun zakje, which fill-gap uses, has it as a second plural. Rows are
    added to a pack version while it is importing, so the form is added before the version is made active."""
    with Session(engine) as session, session.begin():
        loaded = load_pack(session, FIXTURE, activate=False)
        if zakje_form is not None:
            session.execute(
                text(
                    "INSERT INTO catalogue_form_v (pack_version_id, lexeme_item_id, cell_key, variant_no, form) "
                    "SELECT f.pack_version_id, f.lexeme_item_id, f.cell_key, 2, :form FROM catalogue_form_v f "
                    "JOIN catalogue_item i ON i.item_id = f.lexeme_item_id "
                    "WHERE i.item_key = 'fx:lexeme:zakje' AND f.cell_key = 'plural' AND f.pack_version_id = :version"
                ),
                {"form": zakje_form, "version": loaded.pack_version_id},
            )
        session.execute(
            text("UPDATE catalogue_pack_version SET status = 'active', activated_at = :at WHERE pack_version_id = :version"),
            {"at": "2026-12-01T07:00:00.000Z", "version": loaded.pack_version_id},
        )


@pytest.fixture
def make_learner(database_path: Path, engine: Engine) -> Callable[..., Learner]:
    def make(tolerance: str | None = None, *, zakje_form: str | None = None) -> Learner:
        load_course(engine, zakje_form)
        client = client_for(database_path)
        signed_in = sign_in(client, database_path, "owner@example.org")
        with engine.begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO study_enrolment (learner_id, pack_id, variety_id, started_at) SELECT :learner, pack_id, variety_id,"
                    " '2026-12-01T08:00:00.000Z' FROM catalogue_variety WHERE code = 'fx-north'"
                ),
                {"learner": signed_in.learner_id},
            )
        if tolerance is not None:
            choose_tolerance(engine, signed_in.learner_id, tolerance)
        body = {"runUuid": RUN, "mode": "learn", "deviceKind": "desktop", "startedAt": "2026-12-01T09:00:00.000Z"}
        assert client.post(f"/api/v1/courses/fx/lessons/{LESSON_KEY}/runs", json=body).status_code == 201
        return Learner(client, signed_in.learner_id)

    return make


# --- the learner's tolerance


@pytest.mark.parametrize(
    ("tolerance", "typo", "accent_slip"),
    [("strict", "wrong", "wrong"), ("accents_strict", "almost", "wrong"), ("lenient", "almost", "almost")],
)
def test_a_typo_and_an_accent_slip_are_marked_by_the_learners_tolerance(
    make_learner: Callable[..., Learner], tolerance: str, typo: str, accent_slip: str
) -> None:
    learner = make_learner(tolerance)

    assert learner.gap_verdict("fixture answer") == "correct"
    assert learner.gap_verdict(TYPO) == typo
    assert learner.gap_verdict(ACCENT_SLIP) == accent_slip


def test_a_learner_with_no_preferences_has_the_default_tolerance(make_learner: Callable[..., Learner]) -> None:
    learner = make_learner()

    assert (learner.gap_verdict(TYPO), learner.gap_verdict(ACCENT_SLIP)) == ("almost", "wrong")


@pytest.mark.parametrize(("tolerance", "verdict"), [("strict", "wrong"), ("lenient", "correct")])
def test_an_almost_answer_counts_as_right_and_a_wrong_one_does_not(
    make_learner: Callable[..., Learner], tolerance: str, verdict: str
) -> None:
    result = make_learner(tolerance).answer(TYPO)

    assert result["verdict"] == verdict


@pytest.mark.parametrize(("tolerance", "verdict"), [("strict", "wrong"), ("lenient", "correct")])
def test_the_verdict_in_the_run_is_marked_with_the_learners_tolerance(
    make_learner: Callable[..., Learner], tolerance: str, verdict: str
) -> None:
    learner = make_learner(tolerance)
    learner.answer(TYPO)

    run = learner.client.get(f"/api/v1/lesson-runs/{RUN}").json()

    assert {state["activityId"]: state["verdict"] for state in run["activities"]}["fill-gap"] == verdict


# --- an answer that was saved before


@pytest.mark.parametrize(("first", "then", "verdict"), [("lenient", "strict", "correct"), ("strict", "lenient", "wrong")])
def test_an_answer_sent_again_after_the_learner_changes_the_setting_gives_the_same_result(
    make_learner: Callable[..., Learner], engine: Engine, first: str, then: str, verdict: str
) -> None:
    learner = make_learner(first)
    attempt = str(uuid.uuid4())
    result = learner.answer(TYPO, attempt_uuid=attempt)
    choose_tolerance(engine, learner.learner_id, then)

    again = learner.answer(TYPO, attempt_uuid=attempt)

    assert result["verdict"] == verdict
    assert again == result


@pytest.mark.parametrize(("first", "then", "verdict"), [("lenient", "strict", "correct"), ("strict", "lenient", "wrong")])
def test_the_run_keeps_the_saved_verdict_after_the_learner_changes_the_setting(
    make_learner: Callable[..., Learner], engine: Engine, first: str, then: str, verdict: str
) -> None:
    learner = make_learner(first)
    learner.answer(TYPO)
    choose_tolerance(engine, learner.learner_id, then)

    run = learner.client.get(f"/api/v1/lesson-runs/{RUN}").json()

    assert {state["activityId"]: state["verdict"] for state in run["activities"]}["fill-gap"] == verdict


# --- the item's other forms


@pytest.mark.parametrize("tolerance", ["accents_strict", "lenient"])
def test_a_typo_that_makes_another_form_of_an_item_is_wrong(make_learner: Callable[..., Learner], tolerance: str) -> None:
    learner = make_learner(tolerance, zakje_form="answers")

    result = learner.answer(OTHER_FORM)

    assert result["slots"][0]["verdict"] == "wrong"
    assert result["verdict"] == "wrong"


def test_the_same_typo_is_almost_when_it_makes_no_form_of_an_item(make_learner: Callable[..., Learner]) -> None:
    assert make_learner().gap_verdict(OTHER_FORM) == "almost"


def test_a_form_of_an_item_that_is_an_accepted_answer_is_still_correct(make_learner: Callable[..., Learner]) -> None:
    assert make_learner(zakje_form="fixture answer").gap_verdict("fixture answer") == "correct"


# --- the time of an answer


def test_an_answer_quicker_than_a_person_can_type_is_graded_good(make_learner: Callable[..., Learner]) -> None:
    learner = make_learner()

    too_quick = learner.answer("fixture answer", answered_at="2026-12-01T09:07:00.299Z")["scheduled"]

    assert memory.FASTEST_TYPED_ANSWER_MS == 300
    assert too_quick
    assert {(card["grade"], card["gradeSource"]) for card in too_quick} == {(memory.GOOD, "auto")}


def test_an_answer_at_the_quickest_time_a_person_can_type_is_graded_by_its_time(make_learner: Callable[..., Learner]) -> None:
    learner = make_learner()

    quick = learner.answer("fixture answer", answered_at="2026-12-01T09:07:00.300Z")["scheduled"]

    assert quick
    assert {card["grade"] for card in quick} == {memory.EASY}
