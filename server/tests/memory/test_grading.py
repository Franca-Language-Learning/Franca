"""Story E05-003: the grade of an answer is inferred from correctness, help and time, and the learner does not rate
the card.

The rule table and the decisions of 1 December 2026 are in the description of franca/memory/grading.py. There is a
test for each row of the table, property tests for the time threshold, and tests of the learner's usual time for each
card kind, which is worked out from their earlier attempts.
"""

import statistics
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from memory_world import enrol_learner, make_world
from sqlalchemy import Connection, Engine, text

from franca import memory
from franca.platform import iso

NOW = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)
USUAL = 10_000.0  # a usual time of ten seconds, so the threshold for Easy is fifteen seconds
TYPED = memory.CardKind("recall", "typed")


def grade(correct: bool = True, help_rung: int = 0, latency_ms: int | None = 9_000, input_mode: str = "typed") -> memory.InferredGrade:
    return memory.infer_grade(correct=correct, help_rung=help_rung, input_mode=input_mode, latency_ms=latency_ms, usual_time_ms=USUAL)  # type: ignore[arg-type]


# --- The rule table -----------------------------------------------------------------------------------------------


@pytest.mark.parametrize("help_rung", [0, 1])
def test_a_wrong_answer_is_again(help_rung: int) -> None:
    result = grade(correct=False, help_rung=help_rung)

    assert (result.grade, result.grade_source, result.rule) == (memory.AGAIN, "auto", "wrong")


@pytest.mark.parametrize("correct", [True, False])
def test_an_answer_after_the_model_answer_was_shown_is_again_even_when_it_is_right(correct: bool) -> None:
    result = grade(correct=correct, help_rung=3)

    assert (result.grade, result.grade_source, result.rule) == (memory.AGAIN, "auto", "model_answer_shown")


def test_a_right_answer_after_the_hint_is_hard() -> None:
    result = grade(help_rung=1)

    assert (result.grade, result.grade_source, result.rule) == (memory.HARD, "auto", "after_hint")
    assert result.grade_changeable


def test_a_right_answer_after_step_by_step_is_hard_and_its_grade_cannot_be_changed() -> None:
    result = grade(help_rung=2)

    assert (result.grade, result.grade_source, result.rule) == (memory.HARD, "step_by_step", "after_step_by_step")
    assert not result.grade_changeable


def test_a_wrong_answer_after_step_by_step_is_again_with_step_by_step_as_its_source() -> None:
    result = grade(correct=False, help_rung=2)

    assert (result.grade, result.grade_source, result.rule) == (memory.AGAIN, "step_by_step", "wrong_after_step_by_step")
    assert not result.grade_changeable


def test_a_right_first_time_answer_slower_than_one_and_a_half_times_the_usual_time_is_good() -> None:
    result = grade(latency_ms=15_001)

    assert (result.grade, result.grade_source, result.rule) == (memory.GOOD, "auto", "slow")


@pytest.mark.parametrize("latency_ms", [300, 9_000, 15_000])
def test_a_quick_right_first_time_answer_is_easy(latency_ms: int) -> None:
    result = grade(latency_ms=latency_ms)

    assert (result.grade, result.grade_source, result.rule) == (memory.EASY, "auto", "quick")


def test_a_right_first_time_answer_without_a_time_is_good() -> None:
    result = grade(latency_ms=None)

    assert (result.grade, result.grade_source, result.rule) == (memory.GOOD, "auto", "no_time")


@pytest.mark.parametrize("latency_ms", [0, 1, 150, 299])
def test_a_right_first_time_answer_quicker_than_a_person_can_type_is_graded_as_one_without_a_time(latency_ms: int) -> None:
    """Story E06-012: a typed answer timed under FASTEST_TYPED_ANSWER_MS says nothing about how quickly the learner
    remembered, so it is Good, as an answer with no time is."""
    result = grade(latency_ms=latency_ms)

    assert memory.FASTEST_TYPED_ANSWER_MS == 300
    assert (result.grade, result.grade_source, result.rule) == (memory.GOOD, "auto", "no_time")


def test_the_factor_for_a_slow_answer_is_one_and_a_half() -> None:
    assert memory.SLOW_FACTOR == 1.5


@pytest.mark.parametrize("input_mode", ["tapped", "spoken", "handwritten"])
@pytest.mark.parametrize("help_rung", [0, 1, 3])
@pytest.mark.parametrize("correct", [True, False])
def test_an_answer_that_was_not_typed_needs_a_manual_grade(input_mode: str, help_rung: int, correct: bool) -> None:
    result = grade(correct=correct, help_rung=help_rung, input_mode=input_mode)

    assert result.manual_grade_needed
    assert (result.grade, result.grade_source, result.rule) == (None, None, "manual_grade_needed")
    assert not result.grade_changeable


@pytest.mark.parametrize("input_mode", ["typed", "tapped", "spoken", "handwritten"])
@pytest.mark.parametrize(
    ("correct", "expected"),
    [(True, (memory.HARD, "step_by_step", "after_step_by_step")), (False, (memory.AGAIN, "step_by_step", "wrong_after_step_by_step"))],
)
def test_an_answer_after_step_by_step_is_graded_in_any_input_mode(input_mode: str, correct: bool, expected: tuple[int, str, str]) -> None:
    """Decision record 0004: the help ladder is the same in every exercise, choices included, and a right answer reached
    with step by step is Hard. The lead session decided on 1 December 2026 that this applies to every input mode."""
    result = grade(correct=correct, help_rung=2, input_mode=input_mode)

    assert (result.grade, result.grade_source, result.rule) == expected
    assert not result.manual_grade_needed
    assert not result.grade_changeable


def test_a_typed_answer_does_not_need_a_manual_grade() -> None:
    assert not grade().manual_grade_needed


@pytest.mark.parametrize(
    ("arguments", "message"),
    [
        ({"help_rung": -1}, "help rung"),
        ({"help_rung": 4}, "help rung"),
        ({"latency_ms": -1}, "time"),
        ({"usual_time_ms": -0.5}, "usual time"),
        ({"input_mode": "sung"}, "input mode"),
    ],
)
def test_values_outside_the_contract_are_refused(arguments: dict[str, object], message: str) -> None:
    values: dict[str, object] = {"correct": True, "help_rung": 0, "input_mode": "typed", "latency_ms": 9_000, "usual_time_ms": USUAL}
    with pytest.raises(ValueError, match=message):
        memory.infer_grade(**(values | arguments))  # type: ignore[arg-type]


def test_an_inferred_grade_is_accepted_by_the_scheduler(connection: Connection) -> None:
    world = make_world(connection)
    enrolment = enrol_learner(connection, world)
    memory.meet_item(connection, enrolment_id=enrolment, item_id=world.items["lexeme"], met_at=NOW - timedelta(minutes=5))
    card = connection.execute(
        text("SELECT card_id FROM memory_card WHERE enrolment_id = :e AND direction = 'recall'"), {"e": enrolment}
    ).scalar_one()
    inferred = grade(help_rung=2)
    assert inferred.grade is not None and inferred.grade_source is not None

    answer = memory.Answer(enrolment, card, inferred.grade, inferred.grade_source, "review", NOW)
    scheduled = memory.schedule_answer(connection, answer, now=NOW)

    assert scheduled.schedule_updated
    assert scheduled.grade_changeable == inferred.grade_changeable


# --- Property tests of the time threshold -------------------------------------------------------------------------

# Times a person can type in. A time under FASTEST_TYPED_ANSWER_MS is graded as no time, which has its own tests.
LATENCIES = st.integers(min_value=memory.FASTEST_TYPED_ANSWER_MS, max_value=600_000)
TOO_QUICK = st.integers(min_value=0, max_value=memory.FASTEST_TYPED_ANSWER_MS - 1)
USUAL_TIMES = st.one_of(
    st.integers(min_value=0, max_value=120_000).map(float), st.integers(min_value=1, max_value=240_000).map(lambda n: n / 2)
)


@given(latency=LATENCIES, usual=USUAL_TIMES)
def test_a_right_first_time_typed_answer_is_easy_exactly_when_it_is_no_slower_than_the_threshold(latency: int, usual: float) -> None:
    result = memory.infer_grade(correct=True, help_rung=0, input_mode="typed", latency_ms=latency, usual_time_ms=usual)

    assert result.grade == (memory.EASY if latency <= memory.SLOW_FACTOR * usual else memory.GOOD)


@given(faster=LATENCIES, slower=LATENCIES, usual=USUAL_TIMES)
def test_a_slower_answer_never_gets_a_better_grade(faster: int, slower: int, usual: float) -> None:
    faster, slower = sorted((faster, slower))
    quick = memory.infer_grade(correct=True, help_rung=0, input_mode="typed", latency_ms=faster, usual_time_ms=usual)
    slow = memory.infer_grade(correct=True, help_rung=0, input_mode="typed", latency_ms=slower, usual_time_ms=usual)

    assert quick.grade is not None and slow.grade is not None
    assert slow.grade <= quick.grade


@given(correct=st.booleans(), help_rung=st.integers(min_value=0, max_value=3), latency=TOO_QUICK, usual=USUAL_TIMES)
def test_an_answer_quicker_than_a_person_can_type_is_graded_as_one_without_a_time(
    correct: bool, help_rung: int, latency: int, usual: float
) -> None:
    timed = memory.infer_grade(correct=correct, help_rung=help_rung, input_mode="typed", latency_ms=latency, usual_time_ms=usual)
    untimed = memory.infer_grade(correct=correct, help_rung=help_rung, input_mode="typed", latency_ms=None, usual_time_ms=usual)

    assert timed == untimed


@given(correct=st.booleans(), help_rung=st.integers(min_value=0, max_value=3), latency=st.none() | TOO_QUICK | LATENCIES, usual=USUAL_TIMES)
def test_time_only_moves_an_answer_between_good_and_easy(correct: bool, help_rung: int, latency: int | None, usual: float) -> None:
    timed = memory.infer_grade(correct=correct, help_rung=help_rung, input_mode="typed", latency_ms=latency, usual_time_ms=usual)
    untimed = memory.infer_grade(correct=correct, help_rung=help_rung, input_mode="typed", latency_ms=None, usual_time_ms=usual)

    if timed.grade != untimed.grade:
        assert {timed.grade, untimed.grade} == {memory.GOOD, memory.EASY}
    if not correct or help_rung > 0:
        assert timed == untimed


# --- The learner's usual time for each card kind ------------------------------------------------------------------


class History:
    """One learner in the fx pack, with a session to which attempts are added one minute apart."""

    def __init__(self, connection: Connection, world: object = None, name: str = "Learner") -> None:
        self.connection = connection
        self.world = world or make_world(connection)
        self.enrolment = enrol_learner(connection, self.world, name)  # type: ignore[arg-type]
        self.item = self.world.items["lexeme"]  # type: ignore[attr-defined]
        self.session = connection.execute(
            text(
                "INSERT INTO study_session (uuid, enrolment_id, kind, pack_version, device_kind, started_at) "
                "VALUES (:uuid, :enrolment, 'review', '0.1.0', 'desktop', :at) RETURNING session_id"
            ),
            {"uuid": str(uuid.uuid4()), "enrolment": self.enrolment, "at": iso(NOW - timedelta(days=30))},
        ).scalar_one()
        self.at = NOW - timedelta(days=20)

    def attempt(
        self,
        latency_ms: int | None,
        *,
        correct: bool | None = True,
        help_rung: int = 0,
        direction: str = "recall",
        input_mode: str = "typed",
    ) -> datetime:
        """Adds an attempt one minute after the one before and returns the time it was answered."""
        self.at += timedelta(minutes=1)
        self.connection.execute(
            text(
                "INSERT INTO study_attempt (uuid, session_id, activity_type, item_id, direction, input_mode, is_correct, help_rung, "
                "latency_ms, started_at, answered_at) VALUES (:uuid, :session, 'cloze', :item, :direction, :mode, :correct, :rung, "
                ":latency, :at, :at)"
            ),
            {
                "uuid": str(uuid.uuid4()),
                "session": self.session,
                "item": self.item,
                "direction": direction,
                "mode": input_mode,
                "correct": None if correct is None else int(correct),
                "rung": help_rung,
                "latency": latency_ms,
                "at": iso(self.at),
            },
        )
        return self.at

    def usual(self, kind: memory.CardKind = TYPED, before: datetime = NOW) -> float:
        return memory.usual_time_ms(self.connection, self.enrolment, kind, answered_before=before)


def test_before_ten_attempts_the_usual_time_is_fifteen_seconds(connection: Connection) -> None:
    history = History(connection)
    assert history.usual() == memory.USUAL_TIME_START_MS == 15_000
    for _ in range(memory.USUAL_TIME_MIN_ATTEMPTS - 1):
        history.attempt(4_000)

    assert history.usual() == 15_000


def test_from_ten_attempts_the_usual_time_is_their_median(connection: Connection) -> None:
    history = History(connection)
    for latency in (1_000, 2_000, 3_000, 4_000, 5_000, 6_000, 7_000, 8_000, 9_000, 30_000):
        history.attempt(latency)

    assert memory.USUAL_TIME_MIN_ATTEMPTS == 10
    assert history.usual() == 5_500


def test_the_usual_time_is_the_median_of_the_latest_fifty_attempts(connection: Connection) -> None:
    history = History(connection)
    for _ in range(30):
        history.attempt(100_000)
    for _ in range(memory.USUAL_TIME_ATTEMPTS):
        history.attempt(2_000)

    assert memory.USUAL_TIME_ATTEMPTS == 50
    assert history.usual() == 2_000


def test_only_right_first_time_attempts_with_a_time_count_towards_the_usual_time(connection: Connection) -> None:
    history = History(connection)
    for _ in range(10):
        history.attempt(3_000)
    for _ in range(20):
        history.attempt(90_000, correct=False)
        history.attempt(90_000, correct=None)
        history.attempt(90_000, help_rung=1)
        history.attempt(90_000, help_rung=2)
        history.attempt(90_000, help_rung=3)
        history.attempt(None)
        history.attempt(memory.FASTEST_TYPED_ANSWER_MS - 1)

    assert history.usual() == 3_000


def test_an_answer_quicker_than_a_person_can_type_does_not_count_towards_the_usual_time(connection: Connection) -> None:
    history = History(connection)
    for _ in range(10):
        history.attempt(memory.FASTEST_TYPED_ANSWER_MS)
    for _ in range(40):
        history.attempt(memory.FASTEST_TYPED_ANSWER_MS - 1)

    assert history.usual() == memory.FASTEST_TYPED_ANSWER_MS


def test_each_card_kind_has_its_own_usual_time(connection: Connection) -> None:
    history = History(connection)
    for _ in range(10):
        history.attempt(3_000, direction="recall", input_mode="typed")
        history.attempt(8_000, direction="recognise", input_mode="typed")
        history.attempt(20_000, direction="recall", input_mode="spoken")

    assert history.usual(memory.CardKind("recall", "typed")) == 3_000
    assert history.usual(memory.CardKind("recognise", "typed")) == 8_000
    assert history.usual(memory.CardKind("recall", "spoken")) == 20_000
    assert history.usual(memory.CardKind("spell", "typed")) == 15_000


def test_each_learner_has_their_own_usual_time(connection: Connection) -> None:
    quick = History(connection, name="Quick")
    slow = History(connection, quick.world, name="Slow")
    for _ in range(10):
        quick.attempt(2_000)
        slow.attempt(12_000)

    assert (quick.usual(), slow.usual()) == (2_000, 12_000)


def test_the_usual_time_counts_attempts_answered_before_the_answer_being_graded(connection: Connection) -> None:
    history = History(connection)
    for _ in range(9):
        history.attempt(3_000)
    graded = history.attempt(3_000)
    for _ in range(10):
        history.attempt(60_000)

    assert history.usual(before=graded) == 15_000
    assert history.usual(before=graded + timedelta(milliseconds=1)) == 3_000


def test_the_moment_before_which_attempts_count_needs_a_time_zone(connection: Connection) -> None:
    history = History(connection)
    with pytest.raises(ValueError, match="time zone"):
        history.usual(before=datetime(2026, 12, 1, 9, 0))


@pytest.fixture
def savepoints(engine: Engine) -> Iterator[Connection]:
    """A connection whose work is rolled back, so that each Hypothesis example starts from the same database."""
    with engine.connect() as connection:
        yield connection


ATTEMPTS = st.lists(
    st.tuples(st.booleans(), st.sampled_from([0, 0, 0, 1, 2, 3]), st.none() | TOO_QUICK | st.integers(min_value=0, max_value=120_000)),
    max_size=80,
)


@settings(max_examples=40, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(attempts=ATTEMPTS)
def test_the_usual_time_is_the_median_of_the_latest_fifty_right_first_time_attempts(
    savepoints: Connection, attempts: list[tuple[bool, int, int | None]]
) -> None:
    transaction = savepoints.begin()
    try:
        history = History(savepoints)
        for correct, help_rung, latency in attempts:
            history.attempt(latency, correct=correct, help_rung=help_rung)
        counted = [
            latency
            for correct, rung, latency in attempts
            if correct and rung == 0 and latency is not None and latency >= memory.FASTEST_TYPED_ANSWER_MS
        ][-50:]

        expected = statistics.median(counted) if len(counted) >= 10 else 15_000
        assert history.usual() == expected
    finally:
        transaction.rollback()
