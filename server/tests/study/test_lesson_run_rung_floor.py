"""Story E07-011: the help rung does not go down within a run, through submitAttempt, with the fixture lesson.

User story: as a learner, I want the help I used to count towards the grade, so that a card I needed help with comes
back sooner even if my device loses track of the rung.

Acceptance criteria and the tests that show them:

- submitAttempt uses the higher of the rung the device sends and the highest rung reached before in the same activity
  of the run: test_a_right_answer_sent_with_rung_0_after_rung_2_is_graded_hard_by_step_by_step, with
  test_a_rung_reached_in_another_activity_does_not_count as its control. The rule itself is tested in
  test_lesson_runs.py.
- Offline replay (story E05-004) keeps the same rule: the answers that count are those given before the answer, by
  answeredAt, so answers that arrive in the order they were given get the rungs they would have had if they had been
  sent online. An answer that arrives late is not raised by an answer given after it:
  test_an_answer_that_arrives_after_a_later_one_keeps_its_own_rung.
- Decision record 0004 has a dated change line (docs/decisions/0004-m1-contracts.md).
- An answer sent again gets the result of the first send:
  test_an_answer_sent_again_gets_the_same_result_as_the_first_send, and
  test_an_answer_sent_again_after_an_earlier_answer_arrived_late_gets_the_same_result. The same is the case when two
  requests with the same UUID meet:
  test_an_answer_saved_at_the_same_time_after_an_earlier_answer_arrived_late_gets_the_same_result.

The gap of fill-gap in the fixture lesson has the accepted answer "fixture answer". Enrolment is story E04-002, so the
learner is enrolled with a row in study_enrolment.
"""

from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from catalogue_fixture_pack import FIXTURE, load_pack
from sqlalchemy import Engine, text
from sqlalchemy.orm import Session

from api_calls import client_for, sign_in
from conftest import FrancaTestClient
from franca import study
from franca.platform import iso

LESSON_KEY = "fx:lesson:a1-u05-l03"
RUN = "6f1c2a4e-8b3d-4c5e-9f7a-1b2c3d4e5f60"
WRONG_WITH_STEPS = "a1b2c3d4-e5f6-4a7b-8c9d-0e1f2a3b4c5d"
RIGHT_WITHOUT_RUNG = "b2c3d4e5-f6a7-4b8c-9d0e-1f2a3b4c5d6e"
LATE = "c3d4e5f6-a7b8-4c9d-8e0f-1a2b3c4d5e6f"
HARD, STEP_BY_STEP = 2, "step_by_step"


def answer(client: FrancaTestClient, uuid: str, *, right: bool, rung: int, answered_at: str, **fields: Any) -> Any:
    """Sends an answer to the gap of fill-gap, given at answered_at, ten seconds after it was started."""
    started_at = iso(datetime.fromisoformat(answered_at) - timedelta(seconds=10))
    body = {
        "attemptUuid": uuid,
        "activityId": "fill-gap",
        "answers": [{"slot": 0, "text": "fixture answer" if right else "fixture wrong answer"}],
        "inputMode": "typed",
        "helpRung": rung,
        "steps": [],
        "startedAt": started_at,
        "answeredAt": answered_at,
    }
    return client.post(f"/api/v1/lesson-runs/{RUN}/attempts", json=body | fields)


def grades(result: Any) -> set[tuple[int, str, bool]]:
    return {(card["grade"], card["gradeSource"], card["gradeChangeable"]) for card in result.json()["scheduled"]}


def saved_rungs(engine: Engine) -> dict[str, int]:
    with engine.connect() as connection:
        return {uuid: int(rung) for uuid, rung in connection.execute(text("SELECT uuid, help_rung FROM study_attempt"))}


@pytest.fixture
def client(database_path: Path, engine: Engine) -> FrancaTestClient:
    """A signed-in learner's client, enrolled in the fixture course, with a learn run of the fixture lesson."""
    with Session(engine) as session, session.begin():
        load_pack(session, FIXTURE)
    client = client_for(database_path)
    learner = sign_in(client, database_path, "owner@example.org")
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO study_enrolment (learner_id, pack_id, variety_id, started_at) SELECT :learner, pack_id, variety_id,"
                " '2026-12-01T08:00:00.000Z' FROM catalogue_variety WHERE code = 'fx-north'"
            ),
            {"learner": learner.learner_id},
        )
    start = {"runUuid": RUN, "mode": "learn", "deviceKind": "desktop", "startedAt": "2026-12-01T09:00:00.000Z"}
    assert client.post(f"/api/v1/courses/fx/lessons/{LESSON_KEY}/runs", json=start).status_code == 201
    return client


def test_a_right_answer_sent_with_rung_0_after_rung_2_is_graded_hard_by_step_by_step(client: FrancaTestClient, engine: Engine) -> None:
    answer(client, WRONG_WITH_STEPS, right=False, rung=2, answered_at="2026-12-01T09:07:12.000Z")

    result = answer(client, RIGHT_WITHOUT_RUNG, right=True, rung=0, answered_at="2026-12-01T09:07:40.000Z")

    assert result.status_code == 200
    assert result.json()["verdict"] == "correct"
    assert result.json()["ladder"] == {"rung": 2, "next": None}
    assert grades(result) == {(HARD, STEP_BY_STEP, False)}
    assert saved_rungs(engine) == {WRONG_WITH_STEPS: 2, RIGHT_WITHOUT_RUNG: 2}
    # The run gives the rung reached, so a device that lost track of it can pick it up again.
    fill_gap = next(state for state in client.get(f"/api/v1/lesson-runs/{RUN}").json()["activities"] if state["activityId"] == "fill-gap")
    assert fill_gap["helpRung"] == 2


def test_a_rung_reached_in_another_activity_does_not_count(client: FrancaTestClient) -> None:
    answer(client, WRONG_WITH_STEPS, right=False, rung=2, answered_at="2026-12-01T09:07:12.000Z")

    result = answer(
        client,
        RIGHT_WITHOUT_RUNG,
        right=True,
        rung=0,
        answered_at="2026-12-01T09:07:40.000Z",
        activityId="recall-word",
        answers=[{"slot": 0, "text": "fixture word"}],
    )

    assert result.json()["ladder"]["rung"] == 0
    assert {source for _grade, source, _changeable in grades(result)} == {"auto"}


def test_an_answer_sent_again_gets_the_same_result_as_the_first_send(client: FrancaTestClient, engine: Engine) -> None:
    answer(client, WRONG_WITH_STEPS, right=False, rung=2, answered_at="2026-12-01T09:07:12.000Z")
    first = answer(client, RIGHT_WITHOUT_RUNG, right=True, rung=0, answered_at="2026-12-01T09:07:40.000Z")

    again = answer(client, RIGHT_WITHOUT_RUNG, right=True, rung=0, answered_at="2026-12-01T09:07:40.000Z")

    assert again.status_code == 200
    assert again.json() == first.json()
    assert grades(again) == {(HARD, STEP_BY_STEP, False)}
    assert len(saved_rungs(engine)) == 2


def test_an_answer_that_arrives_after_a_later_one_keeps_its_own_rung(client: FrancaTestClient, engine: Engine) -> None:
    answer(client, WRONG_WITH_STEPS, right=False, rung=2, answered_at="2026-12-01T09:07:40.000Z")

    late = answer(client, LATE, right=False, rung=0, answered_at="2026-12-01T09:07:20.000Z")

    assert late.json()["ladder"]["rung"] == 0
    assert saved_rungs(engine)[LATE] == 0


def test_an_answer_sent_again_after_an_earlier_answer_arrived_late_gets_the_same_result(client: FrancaTestClient) -> None:
    first = answer(client, RIGHT_WITHOUT_RUNG, right=True, rung=0, answered_at="2026-12-01T09:07:40.000Z")
    # An answer given before it, with step by step, arrives after its first send.
    answer(client, LATE, right=False, rung=2, answered_at="2026-12-01T09:07:20.000Z")

    again = answer(client, RIGHT_WITHOUT_RUNG, right=True, rung=0, answered_at="2026-12-01T09:07:40.000Z")

    assert again.status_code == 200
    assert again.json() == first.json()
    assert first.json()["ladder"]["rung"] == 0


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
def test_an_answer_saved_at_the_same_time_after_an_earlier_answer_arrived_late_gets_the_same_result(client: FrancaTestClient) -> None:
    first = answer(client, RIGHT_WITHOUT_RUNG, right=True, rung=0, answered_at="2026-12-01T09:07:40.000Z")
    answer(client, LATE, right=False, rung=2, answered_at="2026-12-01T09:07:20.000Z")

    # The lookup misses, so the rung is worked out as for a new answer before the save is refused and the route
    # looks again.
    again = answer(client, RIGHT_WITHOUT_RUNG, right=True, rung=0, answered_at="2026-12-01T09:07:40.000Z")

    assert again.status_code == 200, again.text
    assert again.json() == first.json()
