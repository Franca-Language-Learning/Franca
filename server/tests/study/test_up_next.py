"""Story E06-002: Up next and the lessons a learner has completed, in franca.study.

These tests cover the rule in the database rows. The route, with a fixture course of three lessons, is tested in
test_up_next_routes.py.
"""

from datetime import UTC, datetime

import pytest
from sqlalchemy import Connection, text

from franca import study
from memory.memory_world import add_item, enrol_learner, make_world

STARTED = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)
RUNS = [
    "6f1c2a4e-8b3d-4c5e-9f7a-1b2c3d4e5f60",
    "7a2d3b5f-9c4e-4d6f-8a8b-2c3d4e5f6a71",
    "8b3e4c6a-ad5f-4e7a-9b9c-3d4e5f6a7b82",
    "9c4f5d7b-be6a-4f8b-8cad-4e5f6a7b8c93",
    "ad5a6e8c-cf7b-4a9c-9dbe-5f6a7b8c9da4",
]


class Course:
    """Three lessons in unit order, with a learner enrolled in their course and a second learner."""

    def __init__(self, connection: Connection) -> None:
        self.connection = connection
        world = make_world(connection)
        self.pack_id = world.pack_id
        self.lessons = [
            world.items["course_node"],
            add_item(connection, world.pack_id, "fx:lesson:a1-u05-l04", "course_node"),
            add_item(connection, world.pack_id, "fx:lesson:a1-u06-l01", "course_node"),
        ]
        self.enrolment = self.enrolment_of(enrol_learner(connection, world, "Learner one"))
        self.other = self.enrolment_of(enrol_learner(connection, world, "Learner two"))
        self.free_runs = list(RUNS)

    def enrolment_of(self, enrolment_id: int) -> study.Enrolment:
        learner_id = self.connection.execute(
            text("SELECT learner_id FROM study_enrolment WHERE enrolment_id = :id"), {"id": enrolment_id}
        ).scalar_one()
        found = study.enrolment(self.connection, learner_id, self.pack_id)
        assert found is not None
        return found

    def start(self, lesson_no: int, mode: study.LessonMode = "learn", enrolment: study.Enrolment | None = None) -> study.LessonRun:
        return self.start_or_resume(lesson_no, mode, enrolment).run

    def start_or_resume(self, lesson_no: int, mode: study.LessonMode, enrolment: study.Enrolment | None = None) -> study.RunStart:
        return study.start_or_resume_run(
            self.connection,
            enrolment=enrolment or self.enrolment,
            lesson_item_id=self.lessons[lesson_no],
            pack_version="0.1.0",
            uuid=self.free_runs.pop(0),
            mode=mode,
            device_kind="desktop",
            started_at=STARTED,
        )

    def is_ended(self, run: study.LessonRun) -> bool:
        found = study.find_run(self.connection, run.uuid)
        assert found is not None
        return found.ended_at is not None

    def end(self, run: study.LessonRun) -> None:
        # Ending a run is finishLessonRun (story E14-003), which is not built yet, so the row is changed here.
        self.connection.execute(
            text("UPDATE study_session SET ended_at = '2026-12-01T09:30:00.000Z' WHERE session_id = :id"), {"id": run.session_id}
        )

    def complete(self, lesson_no: int, enrolment: study.Enrolment | None = None) -> None:
        self.end(self.start(lesson_no, enrolment=enrolment))

    def progress_row(self, lesson_no: int, status: str) -> None:
        self.connection.execute(
            text(
                "INSERT INTO study_node_progress (enrolment_id, node_item_id, status, started_at, completed_at) VALUES (:enrolment, :node,"
                " :status, '2026-11-30T09:00:00.000Z', CASE WHEN :status = 'completed' THEN '2026-11-30T09:30:00.000Z' END)"
            ),
            {"enrolment": self.enrolment.enrolment_id, "node": self.lessons[lesson_no], "status": status},
        )

    def up_next(self) -> study.UpNextChoice:
        return study.up_next(self.lessons, study.lesson_progress(self.connection, self.enrolment.enrolment_id))

    def completed(self, lesson_no: int) -> bool:
        return self.lessons[lesson_no] in study.lesson_progress(self.connection, self.enrolment.enrolment_id).completed


@pytest.fixture
def course(connection: Connection) -> Course:
    return Course(connection)


def test_a_new_learner_starts_with_the_first_lesson_in_unit_order(course: Course) -> None:
    assert course.up_next() == study.UpNextChoice(course.lessons[0], "next", None)


def test_up_next_is_the_first_lesson_not_completed(course: Course) -> None:
    course.complete(0)
    assert course.up_next() == study.UpNextChoice(course.lessons[1], "next", None)


def test_a_lesson_completed_out_of_order_does_not_move_up_next_past_an_earlier_one(course: Course) -> None:
    course.complete(1)
    assert course.up_next() == study.UpNextChoice(course.lessons[0], "next", None)


def test_a_lesson_in_progress_comes_first(course: Course) -> None:
    run = course.start(2)
    assert course.up_next() == study.UpNextChoice(course.lessons[2], "resume", run.uuid)


def test_of_two_lessons_in_progress_the_one_first_in_unit_order_comes_first(course: Course) -> None:
    course.start(2)
    second = course.start(1)
    assert course.up_next() == study.UpNextChoice(course.lessons[1], "resume", second.uuid)


def test_an_unfinished_redo_is_resumed(course: Course) -> None:
    course.complete(0)
    redo = course.start(0, "redo")
    assert course.up_next() == study.UpNextChoice(course.lessons[0], "resume", redo.uuid)


@pytest.mark.parametrize("ended", [False, True])
def test_a_preview_does_not_change_up_next_or_complete_the_lesson(course: Course, ended: bool) -> None:
    preview = course.start(2, "preview")
    if ended:
        course.end(preview)
    assert course.up_next() == study.UpNextChoice(course.lessons[0], "next", None)
    assert not course.completed(2)


def test_when_every_lesson_is_completed_the_course_is_finished(course: Course) -> None:
    for lesson_no in range(3):
        course.complete(lesson_no)
    assert course.up_next() == study.UpNextChoice(None, "finished", None)


def test_a_completed_lesson_in_the_progress_rows_counts_as_completed(course: Course) -> None:
    course.progress_row(0, "completed")
    assert course.completed(0)
    assert course.up_next() == study.UpNextChoice(course.lessons[1], "next", None)


def test_a_lesson_only_started_in_the_progress_rows_is_not_completed(course: Course) -> None:
    course.progress_row(0, "started")
    assert not course.completed(0)
    assert course.up_next() == study.UpNextChoice(course.lessons[0], "next", None)


def test_a_skipped_lesson_is_passed_over_and_can_still_be_learnt(course: Course) -> None:
    course.progress_row(0, "skipped")
    assert course.up_next() == study.UpNextChoice(course.lessons[1], "next", None)
    assert not course.completed(0)
    assert course.start(0, "learn").mode == "learn"


def test_another_learners_runs_do_not_change_up_next(course: Course) -> None:
    course.complete(0, enrolment=course.other)
    course.start(1, enrolment=course.other)
    assert course.up_next() == study.UpNextChoice(course.lessons[0], "next", None)


def test_a_run_of_a_lesson_that_is_not_in_the_course_is_not_up_next(course: Course) -> None:
    run = course.start(2)
    assert study.up_next(course.lessons[:2], study.lesson_progress(course.connection, course.enrolment.enrolment_id)) == (
        study.UpNextChoice(course.lessons[0], "next", None)
    )
    assert run.ended_at is None


def test_an_ended_learn_run_completes_the_lesson_so_learn_is_refused_and_redo_fits(course: Course) -> None:
    course.complete(0)
    with pytest.raises(study.ModeDoesNotFit):
        course.start(0, "learn")
    assert course.start(0, "redo").mode == "redo"


def test_an_ended_redo_run_keeps_the_lesson_completed(course: Course) -> None:
    course.progress_row(0, "completed")
    course.end(course.start(0, "redo"))
    assert course.completed(0)
    assert course.start(0, "redo").mode == "redo"


def test_an_ended_preview_does_not_complete_the_lesson_so_redo_is_refused(course: Course) -> None:
    course.end(course.start(0, "preview"))
    with pytest.raises(study.ModeDoesNotFit):
        course.start(0, "redo")
    assert course.start(0, "learn").mode == "learn"


# --- an unfinished run when a run is asked for


def test_learn_after_an_unfinished_preview_ends_the_preview_and_starts_a_learn_run_that_completes_the_lesson(course: Course) -> None:
    preview = course.start(0, "preview")

    learn = course.start_or_resume(0, "learn")

    assert (learn.outcome, learn.run.mode) == ("started", "learn")
    assert course.is_ended(preview)
    assert course.up_next() == study.UpNextChoice(course.lessons[0], "resume", learn.run.uuid)
    course.end(learn.run)
    assert course.completed(0)
    assert course.up_next() == study.UpNextChoice(course.lessons[1], "next", None)


def test_redo_after_an_unfinished_preview_of_a_completed_lesson_ends_the_preview_and_starts_a_redo_run(course: Course) -> None:
    course.complete(0)
    preview = course.start(0, "preview")

    redo = course.start_or_resume(0, "redo")

    assert (redo.outcome, redo.run.mode) == ("started", "redo")
    assert course.is_ended(preview)


def test_a_refused_redo_leaves_the_unfinished_preview_as_it_is(course: Course) -> None:
    preview = course.start(0, "preview")

    with pytest.raises(study.ModeDoesNotFit):
        course.start(0, "redo")

    assert not course.is_ended(preview)
    assert course.start_or_resume(0, "preview").run.uuid == preview.uuid


@pytest.mark.parametrize("asked", ["learn", "redo", "preview"])
def test_an_unfinished_learn_run_is_resumed_in_learn_mode_whatever_mode_is_asked_for(course: Course, asked: study.LessonMode) -> None:
    learn = course.start(0, "learn")

    again = course.start_or_resume(0, asked)

    assert (again.outcome, again.run.uuid, again.run.mode) == ("resumed", learn.uuid, "learn")
    assert not course.is_ended(learn)


def test_a_preview_asked_for_during_an_unfinished_redo_resumes_the_redo(course: Course) -> None:
    course.complete(0)
    redo = course.start(0, "redo")

    again = course.start_or_resume(0, "preview")

    assert (again.outcome, again.run.uuid, again.run.mode) == ("resumed", redo.uuid, "redo")


def test_a_preview_asked_for_during_an_unfinished_preview_resumes_the_preview(course: Course) -> None:
    preview = course.start(0, "preview")

    again = course.start_or_resume(0, "preview")

    assert (again.outcome, again.run.uuid) == ("resumed", preview.uuid)
