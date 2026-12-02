"""Story E06-001: lessons, activities and attempts, in franca.study.

Acceptance criteria: an attempt per answer; resume where I left off; tests for interruption at every step. These tests
cover the rows of a lesson run in the database. The routes, with the fixture lesson, are tested in
test_lesson_run_routes.py.
"""

from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import Connection, text

from franca import checking, study
from memory.memory_world import add_item, enrol_learner, make_world

STARTED = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)
RUN = "6f1c2a4e-8b3d-4c5e-9f7a-1b2c3d4e5f60"
OTHER_RUN = "7a2d3b5f-9c4e-4d6f-8a8b-2c3d4e5f6a71"
ATTEMPT = "a1b2c3d4-e5f6-4a7b-8c9d-0e1f2a3b4c5d"


class World:
    """The fx pack of the memory tests with two learners enrolled, a lesson and two of its activities."""

    def __init__(self, connection: Connection) -> None:
        self.connection = connection
        world = make_world(connection)
        self.pack_id = world.pack_id
        self.lesson = world.items["course_node"]
        self.activity = world.items["activity"]
        self.other_activity = add_item(connection, world.pack_id, "fx:lesson:a1-u05-l03#recall-word", "activity")
        self.word = world.items["lexeme"]
        self.enrolment = self.enrolment_of(enrol_learner(connection, world, "Learner one"))
        self.other = self.enrolment_of(enrol_learner(connection, world, "Learner two"))

    def enrolment_of(self, enrolment_id: int) -> study.Enrolment:
        learner_id = self.connection.execute(
            text("SELECT learner_id FROM study_enrolment WHERE enrolment_id = :id"), {"id": enrolment_id}
        ).scalar_one()
        found = study.enrolment(self.connection, learner_id, self.pack_id)
        assert found is not None and found.enrolment_id == enrolment_id
        return found

    def start(
        self, uuid: str = RUN, mode: study.LessonMode = "learn", enrolment: study.Enrolment | None = None, lesson: int | None = None
    ) -> study.RunStart:
        return study.start_or_resume_run(
            self.connection,
            enrolment=enrolment or self.enrolment,
            lesson_item_id=lesson or self.lesson,
            pack_version="0.1.0",
            uuid=uuid,
            mode=mode,
            device_kind="desktop",
            started_at=STARTED,
        )

    def given(self, run: study.LessonRun, uuid: str = ATTEMPT, *, activity: int | None = None, text: str = "fixture") -> study.GivenAnswer:
        return study.GivenAnswer(
            uuid=uuid,
            session_id=run.session_id,
            activity_item_id=activity or self.activity,
            response=f'{{"answers":[{{"slot":0,"text":"{text}"}}]}}',
            input_mode="typed",
            help_rung=1,
            started_at=STARTED + timedelta(minutes=5),
            answered_at=STARTED + timedelta(minutes=5, seconds=12, milliseconds=345),
        )

    def marks(self, is_correct: bool | None = True) -> study.AttemptMarks:
        return study.AttemptMarks(activity_type="cloze", item_id=self.word, direction="recall", is_correct=is_correct, steps=())


@pytest.fixture
def world(connection: Connection) -> World:
    return World(connection)


def test_an_enrolment_is_found_for_the_learner_and_pack(world: World) -> None:
    assert world.enrolment.pack_id == world.pack_id
    assert study.enrolment(world.connection, 10_000, world.pack_id) is None


def test_a_new_run_is_started_with_its_mode_and_device(world: World) -> None:
    started = world.start()

    assert started.outcome == "started"
    run = started.run
    assert (run.uuid, run.mode, run.device_kind, run.pack_version) == (RUN, "learn", "desktop", "0.1.0")
    assert (run.learner_id, run.enrolment_id, run.lesson_item_id) == (
        world.enrolment.learner_id,
        world.enrolment.enrolment_id,
        world.lesson,
    )
    assert run.started_at == STARTED
    assert run.ended_at is None
    assert study.find_run(world.connection, RUN) == run


def test_a_start_sent_again_gives_the_same_run(world: World) -> None:
    first = world.start()

    again = world.start()

    assert again.outcome == "sent_again"
    assert again.run == first.run
    assert world.connection.execute(text("SELECT count(*) FROM study_session")).scalar_one() == 1


def test_an_unfinished_run_is_resumed_in_its_own_mode(world: World) -> None:
    # An unfinished preview is not resumed by a learn or redo start (story E06-002, test_up_next.py).
    first = world.start(mode="learn")

    resumed = world.start(OTHER_RUN, mode="preview")

    assert resumed.outcome == "resumed"
    assert resumed.run == first.run
    assert study.find_run(world.connection, OTHER_RUN) is None


def test_a_run_uuid_of_another_learner_is_refused(world: World) -> None:
    world.start()

    with pytest.raises(study.RunUuidTaken):
        world.start(enrolment=world.other)


def test_a_run_uuid_sent_again_for_another_lesson_is_refused(world: World) -> None:
    world.start()
    other_lesson = add_item(world.connection, world.pack_id, "fx:lesson:a1-u05-l04", "course_node")

    with pytest.raises(study.RunUuidTaken):
        world.start(lesson=other_lesson)


@pytest.mark.parametrize(
    ("completed", "mode", "fits"),
    [
        (False, "learn", True),
        (False, "redo", False),
        (True, "learn", False),
        (True, "redo", True),
        (True, "preview", True),
        (False, "preview", True),
    ],
)
def test_the_mode_has_to_fit_the_lesson(world: World, completed: bool, mode: study.LessonMode, fits: bool) -> None:
    if completed:
        world.connection.execute(
            text(
                "INSERT INTO study_node_progress (enrolment_id, node_item_id, status, started_at, completed_at) "
                "VALUES (:enrolment, :node, 'completed', '2026-11-30T09:00:00.000Z', '2026-11-30T09:30:00.000Z')"
            ),
            {"enrolment": world.enrolment.enrolment_id, "node": world.lesson},
        )
    if fits:
        assert world.start(mode=mode).outcome == "started"
    else:
        with pytest.raises(study.ModeDoesNotFit):
            world.start(mode=mode)


def test_a_run_uuid_of_a_session_of_another_kind_is_refused(world: World) -> None:
    world.connection.execute(
        text(
            "INSERT INTO study_session (uuid, enrolment_id, kind, pack_version, device_kind, started_at) "
            "VALUES (:uuid, :enrolment, 'review', '0.1.0', 'desktop', '2026-12-01T08:00:00.000Z')"
        ),
        {"uuid": RUN, "enrolment": world.other.enrolment_id},
    )

    with pytest.raises(study.RunUuidTaken):
        world.start()

    assert world.connection.execute(text("SELECT count(*) FROM study_session WHERE kind = 'lesson'")).scalar_one() == 0


def test_an_ended_run_is_not_resumed(world: World) -> None:
    world.start()
    world.connection.execute(text("UPDATE study_session SET ended_at = '2026-12-01T09:30:00.000Z' WHERE uuid = :uuid"), {"uuid": RUN})

    started = world.start(OTHER_RUN, mode="preview")

    assert started.outcome == "started"
    assert started.run.uuid == OTHER_RUN


def test_an_answer_is_saved_as_one_attempt_with_its_time(world: World) -> None:
    run = world.start().run
    given = world.given(run)

    attempt_id = study.save_attempt(world.connection, given, world.marks())

    saved = study.find_attempt(world.connection, ATTEMPT)
    assert saved is not None
    assert saved.attempt_id == attempt_id
    assert (saved.learner_id, saved.run_uuid) == (world.enrolment.learner_id, RUN)
    assert saved.given == given
    assert (saved.is_correct, saved.item_id, saved.direction, saved.latency_ms) == (True, world.word, "recall", 12_345)
    row = world.connection.execute(text("SELECT activity_type, help_rung, answered_at FROM study_attempt")).one()
    assert tuple(row) == ("cloze", 1, "2026-12-01T09:05:12.345Z")


def test_an_answer_uuid_that_is_saved_already_is_refused_and_nothing_more_is_written(world: World) -> None:
    run = world.start().run
    study.save_attempt(world.connection, world.given(run), world.marks())
    steps = (study.HelpStep(world.word, True),)
    marks = study.AttemptMarks(activity_type="cloze", item_id=world.word, direction="recall", is_correct=True, steps=steps)

    with pytest.raises(study.AttemptUuidTaken):
        study.save_attempt(world.connection, world.given(run, text="other"), marks)

    assert world.connection.execute(text("SELECT count(*) FROM study_attempt")).scalar_one() == 1
    assert world.connection.execute(text("SELECT count(*) FROM study_help_step")).scalar_one() == 0


@pytest.mark.parametrize(
    ("taken", "expected"),
    [
        (timedelta(0), 0),
        (timedelta(seconds=12, milliseconds=345), 12_345),
        (study.MAX_LATENCY, int(study.MAX_LATENCY.total_seconds() * 1000)),
        (study.MAX_LATENCY + timedelta(milliseconds=1), None),
        (timedelta(days=740_000), None),
    ],
)
def test_the_time_an_answer_took_is_known_up_to_a_limit(taken: timedelta, expected: int | None) -> None:
    assert study.latency_ms(STARTED, STARTED + taken) == expected


def test_an_answer_that_took_longer_than_the_limit_is_saved_with_no_time(world: World) -> None:
    run = world.start().run
    given = replace(world.given(run), started_at=datetime(1, 1, 1, tzinfo=UTC))

    study.save_attempt(world.connection, given, world.marks())

    saved = study.find_attempt(world.connection, ATTEMPT)
    assert saved is not None and saved.latency_ms is None


@pytest.mark.parametrize("tolerance", ["strict", "accents_strict", "lenient"])
def test_an_answer_is_saved_with_the_typo_tolerance_it_was_marked_with(world: World, tolerance: checking.Tolerance) -> None:
    run = world.start().run

    study.save_attempt(world.connection, world.given(run), replace(world.marks(), typo_tolerance=tolerance))

    saved = study.find_attempt(world.connection, ATTEMPT)
    assert saved is not None and saved.typo_tolerance == tolerance
    assert study.last_attempts(world.connection, run.session_id)[world.activity].typo_tolerance == tolerance


def test_an_answer_saved_before_the_tolerance_was_kept_has_none(world: World) -> None:
    # Answers saved before migration 0008 (story E06-013) have no typo tolerance.
    run = world.start().run
    study.save_attempt(world.connection, world.given(run), world.marks())
    world.connection.execute(text("UPDATE study_attempt SET typo_tolerance = NULL"))

    saved = study.find_attempt(world.connection, ATTEMPT)

    assert saved is not None and saved.typo_tolerance is None


def test_an_answer_that_is_not_checked_has_no_correctness(world: World) -> None:
    run = world.start().run

    study.save_attempt(world.connection, world.given(run), world.marks(None))

    saved = study.find_attempt(world.connection, ATTEMPT)
    assert saved is not None and saved.is_correct is None


def test_the_steps_of_step_by_step_are_saved_in_order(world: World) -> None:
    run = world.start().run
    steps = (study.HelpStep(world.word, True), study.HelpStep(world.activity, False))
    marks = study.AttemptMarks(activity_type="cloze", item_id=world.word, direction="recall", is_correct=False, steps=steps)

    attempt_id = study.save_attempt(world.connection, world.given(run), marks)

    rows = world.connection.execute(
        text("SELECT position, step_item_id, is_correct FROM study_help_step WHERE attempt_id = :id ORDER BY position"), {"id": attempt_id}
    ).all()
    assert [tuple(row) for row in rows] == [(1, world.word, 1), (2, world.activity, 0)]


def test_a_response_longer_than_the_database_takes_is_refused(world: World) -> None:
    run = world.start().run
    given = world.given(run, text="x" * study.RESPONSE_MAX_LENGTH)

    with pytest.raises(study.ResponseTooLong):
        study.save_attempt(world.connection, given, world.marks())


def test_the_last_attempt_of_each_activity_is_found(world: World) -> None:
    run = world.start().run
    first = world.given(run)
    later = replace(
        world.given(run, "b2c3d4e5-f6a7-4b8c-9d0e-1f2a3b4c5d6e", text="second"), answered_at=first.answered_at + timedelta(seconds=30)
    )
    study.save_attempt(world.connection, first, world.marks(False))
    study.save_attempt(world.connection, later, world.marks(True))
    study.save_attempt(
        world.connection, world.given(run, "c3d4e5f6-a7b8-4c9d-8e0f-1a2b3c4d5e6f", activity=world.other_activity), world.marks()
    )

    last = study.last_attempts(world.connection, run.session_id)

    assert set(last) == {world.activity, world.other_activity}
    assert last[world.activity].given.uuid == "b2c3d4e5-f6a7-4b8c-9d0e-1f2a3b4c5d6e"


def test_an_activity_is_marked_done_once(world: World) -> None:
    run = world.start().run

    study.mark_done(world.connection, run.session_id, world.activity, STARTED + timedelta(minutes=6))
    study.mark_done(world.connection, run.session_id, world.activity, STARTED + timedelta(minutes=9))

    assert study.done_activities(world.connection, run.session_id) == {world.activity}
    done_at = world.connection.execute(text("SELECT done_at FROM study_activity_completion")).scalar_one()
    assert done_at == "2026-12-01T09:06:00.000Z"


def test_a_time_without_a_time_zone_is_refused(world: World) -> None:
    with pytest.raises(ValueError, match="time zone"):
        study.start_or_resume_run(
            world.connection,
            enrolment=world.enrolment,
            lesson_item_id=world.lesson,
            pack_version="0.1.0",
            uuid=RUN,
            mode="learn",
            device_kind="desktop",
            started_at=datetime(2026, 12, 1, 9, 0),  # noqa: DTZ001 - the point of the test
        )


# --- story E07-011: the help rung does not go down within a run

SECOND = "b2c3d4e5-f6a7-4b8c-9d0e-1f2a3b4c5d6e"
THIRD = "c3d4e5f6-a7b8-4c9d-8e0f-1a2b3c4d5e6f"


def answered(world: World, run: study.LessonRun, uuid: str, rung: int, seconds: int, activity: int | None = None) -> study.GivenAnswer:
    """An answer with this rung, given seconds after the answer of world.given."""
    first = world.given(run, uuid, activity=activity, text=uuid)
    return replace(first, help_rung=rung, answered_at=first.answered_at + timedelta(seconds=seconds))


def test_an_answer_sent_with_a_lower_rung_gets_the_highest_rung_reached_before_it(world: World) -> None:
    run = world.start().run
    study.save_attempt(world.connection, answered(world, run, ATTEMPT, 2, 0), world.marks(False))
    study.save_attempt(world.connection, answered(world, run, SECOND, 1, 10), world.marks(False))

    reached = study.with_rung_reached(world.connection, answered(world, run, THIRD, 0, 20))

    assert reached.help_rung == 2
    assert reached == replace(answered(world, run, THIRD, 0, 20), help_rung=2)


def test_an_answer_sent_with_a_higher_rung_keeps_it(world: World) -> None:
    run = world.start().run
    study.save_attempt(world.connection, answered(world, run, ATTEMPT, 1, 0), world.marks(False))

    assert study.with_rung_reached(world.connection, answered(world, run, SECOND, 3, 10)).help_rung == 3


def test_the_rungs_of_another_activity_and_of_another_run_do_not_count(world: World) -> None:
    run = world.start().run
    study.save_attempt(world.connection, answered(world, run, ATTEMPT, 2, 0, world.other_activity), world.marks(False))
    preview = world.start(OTHER_RUN, "preview", enrolment=world.other).run
    study.save_attempt(world.connection, answered(world, preview, SECOND, 3, 0), world.marks(False))

    assert study.with_rung_reached(world.connection, answered(world, run, THIRD, 0, 10)).help_rung == 0


def test_an_answer_given_at_the_same_time_as_a_saved_one_is_raised_by_it(world: World) -> None:
    run = world.start().run
    study.save_attempt(world.connection, answered(world, run, ATTEMPT, 2, 10), world.marks(False))

    assert study.with_rung_reached(world.connection, answered(world, run, SECOND, 0, 10)).help_rung == 2


def test_an_answer_given_before_a_saved_one_is_not_raised_by_it(world: World) -> None:
    # The answers count in the order they were given in, so an answer that reaches the server late, as an answer given
    # offline can, does not take the rung of an answer given after it.
    run = world.start().run
    study.save_attempt(world.connection, answered(world, run, ATTEMPT, 2, 30), world.marks(False))

    assert study.with_rung_reached(world.connection, answered(world, run, SECOND, 0, 10)).help_rung == 0


def test_an_answer_sent_again_counts_the_answers_saved_before_its_first_send_only(world: World) -> None:
    run = world.start().run
    first_send = answered(world, run, SECOND, 0, 20)
    saved_as = study.save_attempt(world.connection, first_send, world.marks(True))
    # An answer given earlier, with step by step, reaches the server after the first send.
    study.save_attempt(world.connection, answered(world, run, THIRD, 2, 10), world.marks(False))

    assert study.with_rung_reached(world.connection, first_send, saved_as=saved_as).help_rung == 0
    assert study.with_rung_reached(world.connection, first_send).help_rung == 2
