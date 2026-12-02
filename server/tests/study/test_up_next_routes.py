"""Story E06-002: Up next and retake anything, through getUpNext and startLessonRun.

User story: as a learner, I want a clear next lesson and the freedom to redo or preview any lesson, so that I am guided
but never locked.

Acceptance criteria and the tests that show them:

- Up next follows unit order: test_up_next_goes_through_the_lessons_in_unit_order, with the rule in more detail in
  test_up_next.py.
- Redo and preview work on every lesson: test_a_new_learner_can_preview_every_lesson and
  test_a_new_learner_can_learn_and_redo_every_lesson_in_any_order.
- No lock exists in code: the same two tests, in which a new learner starts the lessons from the last to the first.

The course is the fixture pack with two more lessons, so that it has three lessons in two units: fx:lesson:a1-u05-l02
and fx:lesson:a1-u05-l03 in unit a1-u05, then fx:lesson:a1-u06-l01 in unit a1-u06. The lesson in a1-u06 has the lowest
position number, so in position order it would be first, and in unit order it is last. Enrolment is story
E04-002 and finishLessonRun is story E14-003, so a learner is enrolled, and a run is ended, by changing the rows.
"""

import shutil
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
import yaml
from sqlalchemy import Engine, text
from sqlalchemy.orm import Session

from api_calls import LEARNER_EMAIL, client_for, sign_in
from catalogue.catalogue_fixture_pack import FIXTURE, load_pack
from conftest import FrancaTestClient

UP_NEXT = "/api/v1/courses/fx/up-next"
UNIT_FIVE = {"key": "fx:unit:a1-u05", "type": "unit", "title": {"tl": "Fixture boodschappen", "en": "Fixture shopping"}}
UNIT_SIX = {"key": "fx:unit:a1-u06", "type": "unit", "title": {"tl": "Fixture unit zes", "en": "Fixture unit six"}}
LESSON_TWO = "fx:lesson:a1-u05-l02"
LESSON_THREE = "fx:lesson:a1-u05-l03"
LESSON_SIX = "fx:lesson:a1-u06-l01"
LESSONS = [LESSON_TWO, LESSON_THREE, LESSON_SIX]


def small_lesson(key: str, unit: str, position: int, title: str, grammar: str) -> dict[str, Any]:
    """A lesson with one rule card, which is enough for a run."""
    return {
        "id": key,
        "title": {"tl": f"Fixture {title}", "en": f"Fixture {title} in English"},
        "unit": unit,
        "position": position,
        "role": "core",
        "estimated_minutes": 15,
        "level": "a1",
        "teaches": [grammar],
        "builds_on": [],
        "preteach": [],
        "activities": [{"id": "rule-card", "step": "notice", "type": "rule_card", "grammar": grammar, "items": []}],
    }


def write(folder: Path, relative: str, document: dict[str, Any]) -> None:
    (folder / relative).write_text(yaml.safe_dump(document, allow_unicode=True, sort_keys=False), encoding="utf-8")


@pytest.fixture(scope="module")
def three_lessons(tmp_path_factory: pytest.TempPathFactory) -> Path:
    folder = tmp_path_factory.mktemp("pack") / "pack"
    shutil.copytree(FIXTURE, folder)
    write(
        folder,
        "course/a1-u06.node.yaml",
        {"key": "fx:unit:a1-u06", "type": "unit", "parent": "fx:level:a1", "position": 5, "level": "a1", "title": UNIT_SIX["title"]},
    )
    write(
        folder, "course/u05-l02.lesson.yaml", small_lesson(LESSON_TWO, "fx:unit:a1-u05", 1, "lesson two", "fx:grammar:article-indefinite")
    )
    write(folder, "course/u06-l01.lesson.yaml", small_lesson(LESSON_SIX, "fx:unit:a1-u06", 0, "unit six lesson", "fx:grammar:kofschip"))
    return folder


@pytest.fixture
def course(engine: Engine, three_lessons: Path) -> None:
    with Session(engine) as session, session.begin():
        load_pack(session, three_lessons)


@dataclass
class Learner:
    """A signed-in learner with a client. Each run they start has a new run UUID."""

    client: FrancaTestClient
    learner_id: int
    engine: Engine
    run_numbers: Iterator[int]

    def up_next(self) -> Any:
        answer = self.client.get(UP_NEXT)
        assert answer.status_code == 200, answer.text
        return answer.json()

    def start(self, lesson_key: str, mode: str) -> Any:
        body = {
            "runUuid": f"6f1c2a4e-8b3d-4c5e-9f7a-1b2c3d4e{next(self.run_numbers):04d}",
            "mode": mode,
            "deviceKind": "desktop",
            "startedAt": "2026-12-01T09:00:00.000Z",
        }
        return self.client.post(f"/api/v1/courses/fx/lessons/{lesson_key}/runs", json=body)

    def end(self, run_uuid: str) -> None:
        with self.engine.begin() as connection:
            connection.execute(
                text("UPDATE study_session SET ended_at = '2026-12-01T09:30:00.000Z' WHERE uuid = :uuid"), {"uuid": run_uuid}
            )

    def complete(self, lesson_key: str, mode: str = "learn") -> None:
        answer = self.start(lesson_key, mode)
        assert answer.status_code == 201, answer.text
        self.end(answer.json()["runUuid"])


def enrol(engine: Engine, learner_id: int) -> None:
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO study_enrolment (learner_id, pack_id, variety_id, started_at) SELECT :learner, pack_id, variety_id,"
                " '2026-12-01T08:00:00.000Z' FROM catalogue_variety WHERE code = 'fx-north'"
            ),
            {"learner": learner_id},
        )


@pytest.fixture
def make_learner(database_path: Path, engine: Engine, course: None) -> Callable[..., Learner]:
    def make(email: str = "owner@example.org", *, enrolled: bool = True) -> Learner:
        client = client_for(database_path)
        learner_id = sign_in(client, database_path, email).learner_id
        if enrolled:
            enrol(engine, learner_id)
        return Learner(client, learner_id, engine, iter(range(10_000)))

    return make


@pytest.fixture
def learner(make_learner: Callable[..., Learner]) -> Learner:
    return make_learner()


def lesson_keys_in_tree(learner: Learner) -> list[str]:
    """The lessons of the course, read from the course tree: those below a unit, in the order the tree gives them."""
    tree = learner.client.get("/api/v1/courses/fx/tree").json()
    found: list[str] = []

    def walk(nodes: list[dict[str, Any]], in_unit: bool) -> None:
        for node in nodes:
            if node["type"] == "lesson" and in_unit:
                found.append(node["key"])
            walk(node["children"], node["type"] in ("unit", "module"))

    walk(tree["levels"], in_unit=False)
    return found


# --- Up next


def test_a_new_learner_gets_the_first_lesson_with_its_unit(learner: Learner) -> None:
    assert learner.up_next() == {
        "lesson": {
            "key": LESSON_TWO,
            "title": {"tl": "Fixture lesson two", "en": "Fixture lesson two in English"},
            "unit": UNIT_FIVE,
            "estimatedMinutes": 15,
            "runUuid": None,
        },
        "reason": "next",
    }


def test_up_next_goes_through_the_lessons_in_unit_order(learner: Learner) -> None:
    seen = []
    for _ in LESSONS:
        up_next = learner.up_next()
        seen.append((up_next["lesson"]["key"], up_next["lesson"]["unit"]["key"], up_next["reason"]))
        learner.complete(up_next["lesson"]["key"])

    assert seen == [(LESSON_TWO, UNIT_FIVE["key"], "next"), (LESSON_THREE, UNIT_FIVE["key"], "next"), (LESSON_SIX, UNIT_SIX["key"], "next")]
    assert learner.up_next() == {"lesson": None, "reason": "finished"}


def test_a_lesson_in_progress_is_up_next_with_its_run(learner: Learner) -> None:
    started = learner.start(LESSON_SIX, "learn").json()

    up_next = learner.up_next()

    assert (up_next["reason"], up_next["lesson"]["key"], up_next["lesson"]["runUuid"]) == ("resume", LESSON_SIX, started["runUuid"])
    assert up_next["lesson"]["unit"] == UNIT_SIX


def test_a_preview_with_an_answer_does_not_change_up_next_or_make_a_card(learner: Learner, engine: Engine) -> None:
    before = learner.up_next()
    preview = learner.start(LESSON_THREE, "preview").json()
    answer = {
        "attemptUuid": "a1b2c3d4-e5f6-4a7b-8c9d-0e1f2a3b4c5d",
        "activityId": "fill-gap",
        "answers": [{"slot": 0, "text": "fixture answer"}],
        "inputMode": "typed",
        "helpRung": 0,
        "steps": [],
        "startedAt": "2026-12-01T09:07:00.000Z",
        "answeredAt": "2026-12-01T09:07:12.000Z",
    }
    assert learner.client.post(f"/api/v1/lesson-runs/{preview['runUuid']}/attempts", json=answer).status_code == 200
    assert learner.up_next() == before

    learner.end(preview["runUuid"])

    assert learner.up_next() == before
    with engine.connect() as connection:
        assert connection.execute(text("SELECT count(*) FROM memory_card")).scalar_one() == 0


def test_a_learner_who_is_not_enrolled_gets_the_first_lesson(make_learner: Callable[..., Learner]) -> None:
    learner = make_learner(enrolled=False)

    up_next = learner.up_next()

    assert (up_next["reason"], up_next["lesson"]["key"]) == ("next", LESSON_TWO)


def test_another_learners_progress_does_not_change_up_next(learner: Learner, make_learner: Callable[..., Learner]) -> None:
    other = make_learner(LEARNER_EMAIL)
    other.complete(LESSON_TWO)
    other.start(LESSON_THREE, "learn")

    assert learner.up_next()["lesson"]["key"] == LESSON_TWO
    assert learner.up_next()["reason"] == "next"


def test_up_next_needs_a_signed_in_learner_and_a_course(database_path: Path, learner: Learner) -> None:
    assert client_for(database_path).get(UP_NEXT).status_code == 401
    assert learner.client.get("/api/v1/courses/xx/up-next").status_code == 404


# --- no lesson is locked


def test_the_course_has_the_three_lessons(learner: Learner) -> None:
    assert lesson_keys_in_tree(learner) == LESSONS


def test_a_new_learner_can_preview_every_lesson(learner: Learner) -> None:
    for lesson_key in reversed(lesson_keys_in_tree(learner)):
        answer = learner.start(lesson_key, "preview")
        assert answer.status_code == 201, (lesson_key, answer.text)
        assert (answer.json()["lessonKey"], answer.json()["mode"]) == (lesson_key, "preview")
        learner.end(answer.json()["runUuid"])
    assert learner.up_next()["lesson"]["key"] == LESSON_TWO


def test_a_new_learner_can_learn_and_redo_every_lesson_in_any_order(learner: Learner) -> None:
    for lesson_key in reversed(lesson_keys_in_tree(learner)):
        learn = learner.start(lesson_key, "learn")
        assert learn.status_code == 201, (lesson_key, learn.text)
        learner.end(learn.json()["runUuid"])

        redo = learner.start(lesson_key, "redo")

        assert redo.status_code == 201, (lesson_key, redo.text)
        assert (redo.json()["lessonKey"], redo.json()["mode"], redo.json()["activities"]) == (lesson_key, "redo", [])
        learner.end(redo.json()["runUuid"])
        assert learner.start(lesson_key, "preview").status_code == 201


# --- an unfinished run when a run is asked for


def test_learn_after_an_unfinished_preview_starts_a_learn_run_that_completes_the_lesson(learner: Learner) -> None:
    preview = learner.start(LESSON_TWO, "preview").json()

    learn = learner.start(LESSON_TWO, "learn")

    assert learn.status_code == 201, learn.text
    assert (learn.json()["mode"], learn.json()["resumed"]) == ("learn", False)
    assert learner.client.get(f"/api/v1/lesson-runs/{preview['runUuid']}").json()["endedAt"] is not None
    assert learner.up_next()["lesson"]["runUuid"] == learn.json()["runUuid"]
    learner.end(learn.json()["runUuid"])
    assert learner.up_next()["lesson"]["key"] == LESSON_THREE
    assert learner.start(LESSON_TWO, "redo").status_code == 201


def test_a_preview_asked_for_during_an_unfinished_learn_run_resumes_the_learn_run(learner: Learner) -> None:
    learn = learner.start(LESSON_TWO, "learn").json()

    preview = learner.start(LESSON_TWO, "preview")

    assert preview.status_code == 200, preview.text
    assert (preview.json()["runUuid"], preview.json()["mode"], preview.json()["resumed"]) == (learn["runUuid"], "learn", True)
    assert preview.json()["endedAt"] is None
