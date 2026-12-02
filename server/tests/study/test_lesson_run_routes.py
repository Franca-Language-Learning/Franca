"""Story E06-001: lessons, activities and attempts, through the lesson run routes, with the fixture lesson.

User story: as a learner, I want every answer saved as I go, so that I can stop at any point without losing work.

Acceptance criteria and the tests that show them:

- An attempt per answer: test_an_answer_is_saved_as_one_attempt_as_soon_as_it_is_sent, and
  test_an_answer_sent_twice_is_saved_once_and_gets_the_same_result.
- Resume where I left off: test_an_unfinished_run_is_resumed_where_the_learner_left_off.
- Tests for interruption at every step: test_a_run_stopped_after_each_activity_is_resumed_at_the_next_one, for each
  activity of the fixture lesson.

The fixture pack is built with the pack builder and loaded with the test loader of the catalogue tests. Enrolment is
story E04-002, so the learners are enrolled with a row in study_enrolment.
"""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import Engine, text
from sqlalchemy.orm import Session

from api_calls import LEARNER_EMAIL, client_for, sign_in
from catalogue.catalogue_fixture_pack import FIXTURE, load_pack
from conftest import FrancaTestClient
from franca import study
from franca.api.recall_keys import RecallKeys
from franca.platform import load_settings

LESSON_KEY = "fx:lesson:a1-u05-l03"
START = f"/api/v1/courses/fx/lessons/{LESSON_KEY}/runs"
RUN = "6f1c2a4e-8b3d-4c5e-9f7a-1b2c3d4e5f60"
OTHER_RUN = "7a2d3b5f-9c4e-4d6f-8a8b-2c3d4e5f6a71"
ATTEMPT = "a1b2c3d4-e5f6-4a7b-8c9d-0e1f2a3b4c5d"
ZAKJE = "fx:lexeme:zakje"
NIET_GEEN = "fx:grammar:niet-geen"
BAG_WORD = "9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08"
# The activities of the fixture lesson in lesson order.
ACTIVITIES = ["listen-fixture", "rule-card", "fill-gap", "choose-sentence", "recall-word", "market-role-play", "wrap-up-story"]


@dataclass
class Learner:
    """A signed-in learner with a client, enrolled in the fixture course."""

    client: FrancaTestClient
    learner_id: int

    def start(self, run: str = RUN, mode: str = "learn") -> Any:
        body = {"runUuid": run, "mode": mode, "deviceKind": "desktop", "startedAt": "2026-12-01T09:00:00.000Z"}
        return self.client.post(START, json=body)

    def run(self, run: str = RUN) -> Any:
        return self.client.get(f"/api/v1/lesson-runs/{run}")

    def done(self, activity_id: str, run: str = RUN, at: str = "2026-12-01T09:06:00.000Z") -> Any:
        return self.client.put(f"/api/v1/lesson-runs/{run}/activities/{activity_id}/done", json={"doneAt": at})

    def answer(self, run: str = RUN, **fields: Any) -> Any:
        return self.client.post(f"/api/v1/lesson-runs/{run}/attempts", json=attempt(**fields))

    def recall_key(self, item_key: str = ZAKJE) -> str:
        keys = RecallKeys.for_settings(load_settings({"FRANCA_SESSION_SECRET": "x" * 32}))
        return keys.key_for(self.learner_id, LESSON_KEY, item_key)


def attempt(**fields: Any) -> dict[str, Any]:
    """An answer to the gap of fill-gap, right, with no help. fields change or add fields of the request."""
    body: dict[str, Any] = {
        "attemptUuid": ATTEMPT,
        "activityId": "fill-gap",
        "answers": [{"slot": 0, "text": "fixture answer"}],
        "inputMode": "typed",
        "helpRung": 0,
        "steps": [],
        "startedAt": "2026-12-01T09:07:00.000Z",
        "answeredAt": "2026-12-01T09:07:12.000Z",
    }
    return body | fields


def enrol(engine: Engine, learner_id: int) -> None:
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO study_enrolment (learner_id, pack_id, variety_id, started_at) SELECT :learner, pack_id, variety_id,"
                " '2026-12-01T08:00:00.000Z' FROM catalogue_variety WHERE code = 'fx-north'"
            ),
            {"learner": learner_id},
        )


def count(engine: Engine, sql: str) -> int:
    with engine.connect() as connection:
        return int(connection.execute(text(sql)).scalar_one())


@pytest.fixture
def course(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        load_pack(session, FIXTURE)


@pytest.fixture
def make_learner(database_path: Path, engine: Engine, course: None) -> Callable[..., Learner]:
    def make(email: str = "owner@example.org", *, enrolled: bool = True) -> Learner:
        client = client_for(database_path)
        learner = sign_in(client, database_path, email)
        if enrolled:
            enrol(engine, learner.learner_id)
        return Learner(client, learner.learner_id)

    return make


@pytest.fixture
def learner(make_learner: Callable[..., Learner]) -> Learner:
    return make_learner()


@pytest.fixture
def other(learner: Learner, make_learner: Callable[..., Learner]) -> Learner:
    return make_learner(LEARNER_EMAIL)


# --- starting and resuming


def test_a_new_run_starts_at_the_first_activity(learner: Learner) -> None:
    answer = learner.start()

    assert answer.status_code == 201, answer.text
    run = answer.json()
    assert (run["runUuid"], run["lessonKey"], run["mode"], run["packVersion"]) == (RUN, LESSON_KEY, "learn", "0.1.0")
    assert (run["startedAt"], run["endedAt"], run["resumed"]) == ("2026-12-01T09:00:00.000Z", None, False)
    assert run["currentActivityId"] == "listen-fixture"
    assert run["activities"] == []


def test_a_start_sent_again_gives_the_same_run_once(learner: Learner, engine: Engine) -> None:
    first = learner.start().json()

    again = learner.start()

    assert again.status_code == 201
    assert again.json() == first
    assert count(engine, "SELECT count(*) FROM study_session") == 1


def test_a_learner_who_is_not_enrolled_cannot_start_a_run(make_learner: Callable[..., Learner]) -> None:
    learner = make_learner(enrolled=False)

    assert learner.start().status_code == 404


def test_a_lesson_that_is_not_in_the_course_cannot_be_started(learner: Learner) -> None:
    body = {"runUuid": RUN, "mode": "learn", "deviceKind": "desktop", "startedAt": "2026-12-01T09:00:00.000Z"}

    assert learner.client.post("/api/v1/courses/fx/lessons/fx:lesson:a1-u05-l99/runs", json=body).status_code == 404
    assert learner.client.post(f"/api/v1/courses/xx/lessons/{LESSON_KEY}/runs", json=body).status_code == 404


def test_a_redo_of_a_lesson_that_is_not_completed_is_refused(learner: Learner) -> None:
    answer = learner.start(mode="redo")

    assert answer.status_code == 409
    assert answer.content == b""


def test_a_run_uuid_of_another_learner_is_refused_with_no_content(learner: Learner, other: Learner, engine: Engine) -> None:
    learner.start()

    answer = other.start()

    assert answer.status_code == 409
    assert answer.content == b""
    assert count(engine, "SELECT count(*) FROM study_session") == 1


def test_an_unfinished_run_is_resumed_where_the_learner_left_off(learner: Learner) -> None:
    learner.start()
    learner.done("listen-fixture")
    learner.done("rule-card")
    learner.answer(answers=[{"slot": 0, "text": "fixture wrong answer"}], helpRung=1)

    answer = learner.start(OTHER_RUN, mode="preview")

    assert answer.status_code == 200
    run = answer.json()
    assert (run["runUuid"], run["mode"], run["resumed"], run["currentActivityId"]) == (RUN, "learn", True, "fill-gap")
    assert run["activities"] == [
        {"activityId": "listen-fixture", "done": True, "lastAttemptUuid": None, "verdict": None, "helpRung": 0},
        {"activityId": "rule-card", "done": True, "lastAttemptUuid": None, "verdict": None, "helpRung": 0},
        {"activityId": "fill-gap", "done": False, "lastAttemptUuid": ATTEMPT, "verdict": "wrong", "helpRung": 1},
    ]
    assert learner.run(OTHER_RUN).status_code == 404


def test_a_run_of_another_learner_is_not_found(learner: Learner, other: Learner) -> None:
    learner.start()

    assert other.run().status_code == 404
    assert other.done("listen-fixture").status_code == 404
    assert learner.run(OTHER_RUN).status_code == 404


# --- interruption at every step


def do_activity(learner: Learner, activity_id: str, number: int) -> None:
    """Does one activity of the fixture lesson as the player would: an answer for an activity that has one, and
    completeActivity for the others."""
    uuid = f"a1b2c3d4-e5f6-4a7b-8c9d-0e1f2a3b4c{number:02d}"
    match activity_id:
        case "fill-gap":
            answer = learner.answer(attemptUuid=uuid)
        case "choose-sentence":
            answer = learner.answer(attemptUuid=uuid, activityId=activity_id, answers=[], choices=[0], inputMode="tapped")
        case "recall-word":
            answer = learner.answer(attemptUuid=uuid, activityId=activity_id, answers=[{"slot": 0, "text": "fixture word"}])
        case _:
            answer = learner.done(activity_id)
    assert answer.status_code in (200, 204), answer.text


@pytest.mark.parametrize("stopped_after", range(len(ACTIVITIES) + 1))
def test_a_run_stopped_after_each_activity_is_resumed_at_the_next_one(
    make_learner: Callable[..., Learner], database_path: Path, engine: Engine, stopped_after: int
) -> None:
    learner = make_learner()
    learner.start()
    for number, activity_id in enumerate(ACTIVITIES[:stopped_after]):
        do_activity(learner, activity_id, number)
    before = learner.run().json()

    # The learner closes the browser and comes back on another device, which makes a new run UUID.
    later = Learner(client_for(database_path), learner.learner_id)
    later.client.cookies = learner.client.cookies
    resumed = later.start(OTHER_RUN)

    assert resumed.status_code == 200
    run = resumed.json()
    expected_next = ACTIVITIES[stopped_after] if stopped_after < len(ACTIVITIES) else None
    assert run["currentActivityId"] == expected_next
    assert run["resumed"] is True
    assert {key: value for key, value in run.items() if key != "resumed"} == {
        key: value for key, value in before.items() if key != "resumed"
    }
    assert [state["activityId"] for state in run["activities"]] == ACTIVITIES[:stopped_after]
    assert all(state["done"] for state in run["activities"])
    answered = [name for name in ACTIVITIES[:stopped_after] if name in {"fill-gap", "choose-sentence", "recall-word"}]
    assert count(engine, "SELECT count(*) FROM study_attempt") == len(answered)


# --- marking activities done


def test_an_activity_is_marked_done_once(learner: Learner, engine: Engine) -> None:
    learner.start()

    assert learner.done("rule-card").status_code == 204
    assert learner.done("rule-card", at="2026-12-01T09:09:00.000Z").status_code == 204

    assert count(engine, "SELECT count(*) FROM study_activity_completion") == 1
    states = learner.run().json()["activities"]
    assert states == [{"activityId": "rule-card", "done": True, "lastAttemptUuid": None, "verdict": None, "helpRung": 0}]
    assert learner.run().json()["currentActivityId"] == "listen-fixture"


def test_an_activity_that_is_not_in_the_lesson_cannot_be_marked_done(learner: Learner) -> None:
    learner.start()

    assert learner.done("no-such-activity").status_code == 404
    assert learner.done("rule-card", run=OTHER_RUN).status_code == 404


# --- answers


def test_an_answer_is_saved_as_one_attempt_as_soon_as_it_is_sent(learner: Learner, engine: Engine) -> None:
    learner.start()

    answer = learner.answer()

    assert answer.status_code == 200, answer.text
    result = answer.json()
    assert (result["attemptUuid"], result["verdict"]) == (ATTEMPT, "correct")
    assert result["slots"] == [{"slot": 0, "verdict": "correct", "expected": "fixture answer", "expectedAudio": None}]
    assert result["ladder"] == {"rung": 0, "next": None}
    assert (result["choices"], result["steps"], result["feedback"]) == ([], [], [])
    with engine.connect() as connection:
        row = connection.execute(
            text(
                "SELECT activity_type, input_mode, is_correct, help_rung, latency_ms, started_at, answered_at, response FROM study_attempt"
            )
        ).one()
    assert tuple(row)[:7] == ("cloze", "typed", 1, 0, 12_000, "2026-12-01T09:07:00.000Z", "2026-12-01T09:07:12.000Z")
    assert "fixture answer" in row.response
    # A right answer marks its activity done. A resumed run opens at the first activity that is not done, which is
    # still listen-fixture.
    assert learner.run().json()["currentActivityId"] == "listen-fixture"
    assert learner.run().json()["activities"][0]["done"] is True


def test_a_right_answer_schedules_the_cards_of_the_production_targets(learner: Learner, engine: Engine) -> None:
    learner.start()

    result = learner.answer().json()

    cards = {card["itemKey"]: card for card in result["scheduled"]}
    # The word is asked for by the lesson's recall card, so it has its opaque key (decision record 0010).
    assert set(cards) == {NIET_GEEN, learner.recall_key()}
    for card in cards.values():
        assert card["direction"] == "recall"
        assert card["scheduleUpdated"] is True
        assert (card["grade"], card["gradeSource"], card["gradeChangeable"]) == (4, "auto", True)
    assert count(engine, "SELECT count(*) FROM memory_review_log WHERE attempt_id IS NOT NULL AND context = 'lesson'") == 2
    # When the word was met, its recognition card was made as well.
    assert count(engine, "SELECT count(*) FROM memory_card") == 3


def test_a_wrong_answer_leaves_the_activity_open_and_offers_the_next_rung(learner: Learner) -> None:
    learner.start()

    result = learner.answer(answers=[{"slot": 0, "text": "fixture wrong answer"}]).json()

    assert result["verdict"] == "wrong"
    assert result["slots"][0]["expected"] is None
    assert result["ladder"] == {"rung": 0, "next": 1}
    assert {card["grade"] for card in result["scheduled"]} == {1}
    assert learner.run().json()["currentActivityId"] == "listen-fixture"
    assert learner.run().json()["activities"][0]["done"] is False


def test_an_answer_after_the_answer_rung_marks_the_activity_done(learner: Learner) -> None:
    learner.start()

    result = learner.answer(answers=[{"slot": 0, "text": "fixture wrong answer"}], helpRung=3).json()

    assert result["verdict"] == "wrong"
    assert result["slots"][0]["expected"] == "fixture answer"
    assert result["ladder"] == {"rung": 3, "next": None}
    assert learner.run().json()["activities"][0]["done"] is True


def test_a_right_answer_after_step_by_step_is_hard_and_cannot_be_changed(learner: Learner, engine: Engine) -> None:
    learner.start()

    result = learner.answer(helpRung=2, steps=[{"stepKey": "fx:grammar:niet-geen-rule#ng-1", "outcomeNo": 1}]).json()

    assert result["steps"] == [{"stepKey": "fx:grammar:niet-geen-rule#ng-1", "correct": True}]
    assert {(card["grade"], card["gradeSource"], card["gradeChangeable"]) for card in result["scheduled"]} == {(2, "step_by_step", False)}
    assert count(engine, "SELECT count(*) FROM study_help_step WHERE is_correct = 1") == 1


def test_a_wrong_step_is_marked_wrong(learner: Learner) -> None:
    learner.start()

    result = learner.answer(helpRung=2, steps=[{"stepKey": "fx:grammar:niet-geen-rule#ng-2", "outcomeNo": 1}]).json()

    assert result["steps"] == [{"stepKey": "fx:grammar:niet-geen-rule#ng-2", "correct": False}]


def test_an_answer_with_a_slip_is_almost_and_counts_as_right(learner: Learner) -> None:
    learner.start()

    result = learner.answer(answers=[{"slot": 0, "text": "fixture answr"}]).json()

    assert result["slots"][0]["verdict"] == "almost"
    assert result["verdict"] == "correct"
    assert learner.run().json()["activities"][0]["verdict"] == "correct"


def test_a_gap_left_empty_is_wrong(learner: Learner) -> None:
    learner.start()

    result = learner.answer(answers=[]).json()

    assert result["slots"][0]["verdict"] == "wrong"


def test_the_answer_for_another_variety_counts_for_the_learner_variety(learner: Learner) -> None:
    learner.start()

    result = learner.answer(answers=[{"slot": 0, "text": "fixture northern answer"}]).json()

    assert result["verdict"] == "correct"


def test_a_wrong_choice_before_the_answer_rung_is_marked_without_naming_the_right_option(learner: Learner) -> None:
    learner.start()

    result = learner.answer(activityId="choose-sentence", answers=[], choices=[1], inputMode="tapped").json()

    assert result["verdict"] == "wrong"
    assert result["choices"] == [
        {"no": 1, "correct": False, "chosen": True, "feedback": {"en": "Fixture feedback on option two.", "tl": None}},
    ]
    assert result["ladder"] == {"rung": 0, "next": 1}
    assert result["scheduled"] == []


@pytest.mark.parametrize(("chosen", "help_rung"), [(1, 3), (0, 0)])
def test_a_choice_that_is_right_or_after_the_answer_rung_is_marked_with_each_option(learner: Learner, chosen: int, help_rung: int) -> None:
    learner.start()

    result = learner.answer(activityId="choose-sentence", answers=[], choices=[chosen], inputMode="tapped", helpRung=help_rung).json()

    assert [(option["no"], option["correct"], option["chosen"]) for option in result["choices"]] == [
        (0, True, chosen == 0),
        (1, False, chosen == 1),
    ]
    assert result["ladder"]["next"] is None


def test_a_recall_card_answer_gives_the_word_and_its_recording(learner: Learner) -> None:
    learner.start()

    result = learner.answer(activityId="recall-word", answers=[{"slot": 0, "text": "fixture word"}]).json()

    [slot] = result["slots"]
    assert (slot["verdict"], slot["expected"]) == ("correct", "fixture word")
    assert slot["expectedAudio"]["sha256"] == BAG_WORD
    assert [(card["itemKey"], card["direction"]) for card in result["scheduled"]] == [(learner.recall_key(), "recall")]


def test_an_answer_sent_twice_is_saved_once_and_gets_the_same_result(learner: Learner, engine: Engine) -> None:
    learner.start()
    first = learner.answer(answers=[{"slot": 0, "text": "fixture wrong answer"}], helpRung=1)

    again = learner.answer(answers=[{"slot": 0, "text": "fixture wrong answer"}], helpRung=1)

    assert again.status_code == 200
    assert again.json() == first.json()
    assert count(engine, "SELECT count(*) FROM study_attempt") == 1
    assert count(engine, "SELECT count(*) FROM memory_review_log") == 2


def test_a_practice_answer_sent_twice_gets_the_same_result(learner: Learner) -> None:
    learner.start()
    learner.answer()
    # A second answer in the same minute: the cards are in their learning steps and not due, and they were changed by
    # the first answer already, so they are not changed again.
    first = learner.answer(attemptUuid="b2c3d4e5-f6a7-4b8c-9d0e-1f2a3b4c5d6e", answeredAt="2026-12-01T09:07:30.000Z")

    again = learner.answer(attemptUuid="b2c3d4e5-f6a7-4b8c-9d0e-1f2a3b4c5d6e", answeredAt="2026-12-01T09:07:30.000Z")

    assert {card["scheduleUpdated"] for card in first.json()["scheduled"]} == {False}
    assert again.json() == first.json()


def test_an_answer_uuid_sent_again_with_other_content_is_refused(learner: Learner, engine: Engine) -> None:
    learner.start()
    learner.answer()

    answer = learner.answer(answers=[{"slot": 0, "text": "another answer"}])

    assert answer.status_code == 409
    assert answer.content == b""
    assert count(engine, "SELECT count(*) FROM study_attempt") == 1


def test_a_learner_cannot_save_into_another_learners_run(learner: Learner, other: Learner, engine: Engine) -> None:
    learner.start()

    answer = other.answer(attemptUuid="b2c3d4e5-f6a7-4b8c-9d0e-1f2a3b4c5d6e")

    assert answer.status_code == 404
    assert count(engine, "SELECT count(*) FROM study_attempt") == 0


def test_an_answer_uuid_of_another_learner_is_refused_with_no_content(learner: Learner, other: Learner, engine: Engine) -> None:
    learner.start()
    learner.answer()
    other.start(OTHER_RUN)

    answer = other.answer(OTHER_RUN)

    assert answer.status_code == 409
    assert answer.content == b""
    assert count(engine, "SELECT count(*) FROM study_attempt") == 1


def test_in_a_preview_no_new_card_is_made(learner: Learner, engine: Engine) -> None:
    learner.start(mode="preview")

    result = learner.answer().json()

    assert result["verdict"] == "correct"
    assert result["scheduled"] == []
    assert count(engine, "SELECT count(*) FROM memory_card") == 0


@pytest.mark.parametrize(
    ("fields", "status"),
    [
        ({"activityId": "rule-card"}, 422),
        ({"activityId": "market-role-play"}, 422),
        ({"activityId": "no-such-activity"}, 404),
        ({"answers": [{"slot": 3, "text": "fixture answer"}]}, 422),
        ({"answers": [{"slot": 0, "text": "fixture answer"}, {"slot": 0, "text": "fixture answer"}]}, 422),
        ({"activityId": "choose-sentence", "answers": [], "choices": [5]}, 422),
        ({"activityId": "choose-sentence", "answers": [], "choices": [0, 0]}, 422),
        ({"steps": [{"stepKey": "fx:grammar:niet-geen-rule#no-such-step", "outcomeNo": 1}]}, 422),
        ({"answeredAt": "2026-12-01T09:06:00.000Z"}, 422),
        ({"answers": [{"slot": n, "text": "x" * 1000} for n in range(5)]}, 422),
    ],
)
def test_an_answer_that_cannot_be_saved_is_refused(learner: Learner, engine: Engine, fields: dict[str, Any], status: int) -> None:
    learner.start()

    answer = learner.answer(**fields)

    assert answer.status_code == status, answer.text
    assert count(engine, "SELECT count(*) FROM study_attempt") == 0


@pytest.mark.parametrize(
    ("route", "field"),
    [("start", "startedAt"), ("done", "doneAt"), ("answer", "startedAt"), ("answer", "answeredAt")],
)
@pytest.mark.parametrize("value", ["2026-02-30T09:07:00.000Z", "2026-13-01T09:07:00.000Z", "2026-12-01T24:07:00.000Z"])
def test_a_time_that_is_not_a_date_is_refused(learner: Learner, engine: Engine, route: str, field: str, value: str) -> None:
    if route != "start":
        learner.start()
    sessions = count(engine, "SELECT count(*) FROM study_session")

    if route == "start":
        body = {"runUuid": OTHER_RUN, "mode": "learn", "deviceKind": "desktop", field: value}
        answer = learner.client.post(START, json=body)
    elif route == "done":
        answer = learner.done("rule-card", at=value)
    else:
        answer = learner.answer(**{field: value})

    assert answer.status_code == 422, answer.text
    assert count(engine, "SELECT count(*) FROM study_session") == sessions
    assert count(engine, "SELECT count(*) FROM study_attempt") == 0
    assert count(engine, "SELECT count(*) FROM study_activity_completion") == 0


def test_an_answer_that_took_too_long_to_time_is_saved_with_no_time_and_graded_good(learner: Learner, engine: Engine) -> None:
    learner.start()

    result = learner.answer(startedAt="0001-01-01T00:00:00.000Z").json()

    assert {card["grade"] for card in result["scheduled"]} == {3}
    assert count(engine, "SELECT count(*) FROM study_attempt WHERE latency_ms IS NULL") == 1


@pytest.mark.parametrize("route", ["start", "done", "answer"])
def test_a_change_to_a_run_without_the_anti_forgery_token_is_refused(learner: Learner, engine: Engine, route: str) -> None:
    if route != "start":
        learner.start()
    sessions = count(engine, "SELECT count(*) FROM study_session")
    no_token = {"X-CSRF-Token": ""}

    if route == "start":
        body = {"runUuid": OTHER_RUN, "mode": "preview", "deviceKind": "desktop", "startedAt": "2026-12-01T09:00:00.000Z"}
        answer = learner.client.post(START, json=body, headers=no_token)
    elif route == "done":
        answer = learner.client.put(
            f"/api/v1/lesson-runs/{RUN}/activities/rule-card/done", json={"doneAt": "2026-12-01T09:06:00.000Z"}, headers=no_token
        )
    else:
        answer = learner.client.post(f"/api/v1/lesson-runs/{RUN}/attempts", json=attempt(), headers=no_token)

    assert answer.status_code == 403
    assert count(engine, "SELECT count(*) FROM study_session") == sessions
    assert count(engine, "SELECT count(*) FROM study_attempt") == 0
    assert count(engine, "SELECT count(*) FROM study_activity_completion") == 0


def test_a_run_uuid_of_a_session_of_another_kind_is_refused_with_no_content(learner: Learner, other: Learner, engine: Engine) -> None:
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO study_session (uuid, enrolment_id, kind, pack_version, device_kind, started_at) SELECT :uuid, enrolment_id,"
                " 'review', '0.1.0', 'desktop', '2026-12-01T08:00:00.000Z' FROM study_enrolment WHERE learner_id = :learner"
            ),
            {"uuid": RUN, "learner": other.learner_id},
        )

    answer = learner.start()

    assert answer.status_code == 409
    assert answer.content == b""
    assert count(engine, "SELECT count(*) FROM study_session") == 1


@pytest.fixture
def first_lookup_misses(monkeypatch: pytest.MonkeyPatch) -> None:
    """The first lookup of a saved answer UUID finds nothing, as when two requests with the same UUID arrive at the
    same time and both look before either has saved. The UNIQUE constraint on study_attempt.uuid then refuses the
    second row, and the route looks again."""
    real = study.find_attempt
    missed: set[str] = set()

    def find_attempt(connection: Any, uuid: str) -> Any:
        found = real(connection, uuid)
        if found is not None and uuid not in missed:
            missed.add(uuid)
            return None
        return found

    monkeypatch.setattr(study, "find_attempt", find_attempt)


@pytest.mark.usefixtures("first_lookup_misses")
def test_an_answer_saved_by_a_request_at_the_same_time_gets_the_same_result(learner: Learner, engine: Engine) -> None:
    learner.start()
    first = learner.answer()

    again = learner.answer()

    assert again.status_code == 200, again.text
    assert again.json() == first.json()
    assert count(engine, "SELECT count(*) FROM study_attempt") == 1
    assert count(engine, "SELECT count(*) FROM memory_review_log") == 2


@pytest.mark.usefixtures("first_lookup_misses")
def test_an_answer_uuid_saved_at_the_same_time_with_other_content_is_refused(learner: Learner, engine: Engine) -> None:
    learner.start()
    learner.answer()

    answer = learner.answer(answers=[{"slot": 0, "text": "another answer"}])

    assert (answer.status_code, answer.content) == (409, b"")
    assert count(engine, "SELECT count(*) FROM study_attempt") == 1


@pytest.mark.usefixtures("first_lookup_misses")
def test_an_answer_uuid_saved_at_the_same_time_by_another_learner_is_refused(learner: Learner, other: Learner, engine: Engine) -> None:
    learner.start()
    learner.answer()
    other.start(OTHER_RUN)

    answer = other.answer(OTHER_RUN)

    assert (answer.status_code, answer.content) == (409, b"")
    assert count(engine, "SELECT count(*) FROM study_attempt") == 1


def test_an_answer_to_a_run_that_is_not_there_is_refused(learner: Learner) -> None:
    assert learner.answer(OTHER_RUN).status_code == 404


def test_an_opaque_key_that_maps_to_no_item_of_the_activity_is_not_found(learner: Learner, monkeypatch: pytest.MonkeyPatch) -> None:
    learner.start()
    monkeypatch.setattr(RecallKeys, "item_for", lambda *_args: None)

    assert learner.answer().status_code == 404


def test_a_run_whose_pack_version_is_gone_is_not_found(learner: Learner, engine: Engine) -> None:
    learner.start()
    with engine.begin() as connection:
        connection.execute(text("UPDATE study_session SET pack_version = '9.9.9'"))

    assert learner.run().status_code == 404


def test_an_answer_older_than_the_card_last_answer_leaves_the_card_as_it_is(learner: Learner, engine: Engine) -> None:
    learner.start()
    learner.answer(answeredAt="2026-12-01T09:07:30.000Z")
    with engine.connect() as connection:
        before = connection.execute(text("SELECT card_id, due_at, reps FROM memory_card ORDER BY card_id")).all()

    # An answer given earlier on another device and sent later.
    result = learner.answer(attemptUuid="b2c3d4e5-f6a7-4b8c-9d0e-1f2a3b4c5d6e", answeredAt="2026-12-01T09:07:20.000Z").json()

    assert result["scheduled"] and {card["scheduleUpdated"] for card in result["scheduled"]} == {False}
    with engine.connect() as connection:
        assert connection.execute(text("SELECT card_id, due_at, reps FROM memory_card ORDER BY card_id")).all() == before


@pytest.mark.parametrize(
    ("activity_type", "fields"),
    [("cloze", {}), ("structured_input", {"activityId": "choose-sentence", "answers": [], "choices": [0], "inputMode": "tapped"})],
)
def test_an_answer_to_an_activity_that_is_not_checked_automatically_has_no_verdict(
    learner: Learner, engine: Engine, activity_type: str, fields: dict[str, Any]
) -> None:
    with engine.begin() as connection:
        connection.execute(text("UPDATE catalogue_activity_type SET auto_graded = 0 WHERE activity_type = :type"), {"type": activity_type})
    learner.start()

    result = learner.answer(**fields).json()

    assert result["verdict"] == "not_checked"
    assert result["scheduled"] == []
    assert result["ladder"]["next"] is None
    assert count(engine, "SELECT count(*) FROM study_attempt WHERE is_correct IS NULL") == 1
    assert learner.run().json()["activities"][0]["done"] is False
