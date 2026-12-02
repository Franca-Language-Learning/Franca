"""Story E05-002: FSRS-6 scheduling of a learner's cards, with the rules of decision record 0004.

- An answer to a card that is due changes its schedule, also when the item was answered earlier in the learner's day,
  so the FSRS learning steps work on the same day.
- Practice on a card that is not due changes the schedule once in the learner's day at most, counted per item.
- A right answer after step by step is graded Hard, and that grade cannot be changed.
- The target retention is a setting per learner and course.
"""

from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from memory_world import card_rows, enrol_learner, make_world
from sqlalchemy import Connection, Engine, exc, text

from franca import memory
from franca.platform import iso

# 09:00 in Brussels on Tuesday 1 December 2026.
MORNING = datetime(2026, 12, 1, 8, 0, tzinfo=UTC)
EVENING = datetime(2026, 12, 1, 20, 0, tzinfo=UTC)


class Learner:
    """One learner enrolled in the fx pack, with the cards of one word."""

    def __init__(self, connection: Connection, world: Any = None, name: str = "Learner") -> None:
        self.connection = connection
        self.world = world or make_world(connection)
        self.enrolment = enrol_learner(connection, self.world, name)
        self.word = self.world.items["lexeme"]
        memory.meet_item(connection, enrolment_id=self.enrolment, item_id=self.word, met_at=MORNING - timedelta(minutes=5))
        cards = {row["direction"]: int(str(row["card_id"])) for row in card_rows(connection, self.enrolment, self.word)}
        self.recall, self.recognise = cards["recall"], cards["recognise"]

    def answer(
        self,
        card_id: int,
        grade: int,
        at: datetime,
        *,
        source: memory.GradeSource = "auto",
        context: memory.ReviewContext = "lesson",
        now: datetime | None = None,
    ) -> memory.Scheduled:
        answer = memory.Answer(
            enrolment_id=self.enrolment, card_id=card_id, grade=grade, grade_source=source, context=context, reviewed_at=at
        )
        return memory.schedule_answer(self.connection, answer, now=now or at + timedelta(seconds=1))

    def card(self, card_id: int) -> dict[str, object]:
        return next(row for row in card_rows(self.connection, self.enrolment) if row["card_id"] == card_id)

    def log(self, card_id: int) -> list[dict[str, object]]:
        rows = self.connection.execute(
            text("SELECT * FROM memory_review_log WHERE card_id = :card ORDER BY reviewed_at, review_id"), {"card": card_id}
        ).mappings()
        return [dict(row) for row in rows]

    def graduate(self, card_id: int) -> datetime:
        """Answers the card Easy, which puts it in review some days later, and returns its due time."""
        self.answer(card_id, memory.EASY, MORNING)
        return datetime.fromisoformat(str(self.card(card_id)["due_at"]))


def test_a_new_card_is_scheduled_by_its_first_answer_and_the_answer_is_in_the_review_log(connection: Connection) -> None:
    learner = Learner(connection)

    result = learner.answer(learner.recall, memory.GOOD, MORNING)

    assert result.schedule_updated
    assert result.state == "learning"
    assert result.due_at == MORNING + timedelta(minutes=10)
    assert result.review_day == date(2026, 12, 1)
    card = learner.card(learner.recall)
    assert card["state"] == "learning"
    assert card["due_at"] == iso(MORNING + timedelta(minutes=10))
    assert card["last_review_at"] == iso(MORNING)
    assert card["reps"] == 1
    [row] = learner.log(learner.recall)
    assert result.review_id == row["review_id"]
    assert (row["grade"], row["grade_source"], row["state_before"], row["context"]) == (3, "auto", "new", "lesson")
    assert (row["reviewed_at"], row["review_day"]) == (iso(MORNING), "2026-12-01")


def test_a_card_answered_wrong_in_the_morning_lesson_is_moved_by_its_review_answer_in_the_evening(connection: Connection) -> None:
    learner = Learner(connection)
    learner.answer(learner.recall, memory.AGAIN, MORNING)

    result = learner.answer(learner.recall, memory.GOOD, EVENING, context="review")

    assert result.schedule_updated
    assert learner.card(learner.recall)["reps"] == 2
    assert [row["state_before"] for row in learner.log(learner.recall)] == ["new", "learning"]


def test_the_learning_steps_run_within_one_lesson(connection: Connection) -> None:
    learner = Learner(connection)
    learner.answer(learner.recall, memory.AGAIN, MORNING)
    learner.answer(learner.recall, memory.GOOD, MORNING + timedelta(minutes=2))

    result = learner.answer(learner.recall, memory.GOOD, MORNING + timedelta(minutes=15))

    assert result.schedule_updated
    assert result.state == "review"
    assert result.due_at is not None and result.due_at >= MORNING + timedelta(days=1)


def test_practice_on_a_card_that_is_not_due_changes_the_schedule_once_in_the_learner_day(connection: Connection) -> None:
    learner = Learner(connection)
    due = learner.graduate(learner.recall)
    tomorrow = MORNING + timedelta(days=1)
    assert due > tomorrow + timedelta(days=1)

    first = learner.answer(learner.recall, memory.GOOD, tomorrow, context="practice_single")
    after_first = learner.card(learner.recall)
    second = learner.answer(learner.recall, memory.AGAIN, tomorrow + timedelta(hours=2), context="practice_single")

    assert first.schedule_updated
    assert not second.schedule_updated
    assert second.review_id is None
    assert learner.card(learner.recall) == after_first
    assert len(learner.log(learner.recall)) == 2
    assert second.due_at == datetime.fromisoformat(str(after_first["due_at"]))


def test_for_the_once_a_day_limit_the_cards_of_an_item_count_together(connection: Connection) -> None:
    learner = Learner(connection)
    learner.graduate(learner.recall)
    tomorrow = MORNING + timedelta(days=1)
    learner.answer(learner.recognise, memory.GOOD, tomorrow)  # a new card, so this answer changes its schedule

    result = learner.answer(learner.recall, memory.GOOD, tomorrow + timedelta(minutes=5), context="practice_single")

    assert not result.schedule_updated


def test_practice_after_the_end_of_the_learner_day_counts_for_the_next_day(connection: Connection) -> None:
    learner = Learner(connection)
    learner.graduate(learner.recall)
    # 03:30 and 04:30 in Brussels on 3 December: one answer before the day starts and one after.
    before_four = datetime(2026, 12, 3, 2, 30, tzinfo=UTC)
    after_four = datetime(2026, 12, 3, 3, 30, tzinfo=UTC)

    late = learner.answer(learner.recall, memory.GOOD, before_four, context="practice_single")
    next_day = learner.answer(learner.recall, memory.GOOD, after_four, context="practice_single")

    assert late.schedule_updated and late.review_day == date(2026, 12, 2)
    assert next_day.schedule_updated and next_day.review_day == date(2026, 12, 3)


def test_after_a_change_of_time_zone_the_learner_day_is_in_the_new_time_zone(connection: Connection) -> None:
    learner = Learner(connection)
    learner.graduate(learner.recall)
    # 01:00 UTC on 3 December is 02:00 in Brussels, so still 2 December there, and 10:00 on 3 December in Tokyo.
    connection.execute(
        text(
            "UPDATE identity_learner SET timezone = 'Asia/Tokyo' WHERE learner_id = "
            "(SELECT learner_id FROM study_enrolment WHERE enrolment_id = :enrolment)"
        ),
        {"enrolment": learner.enrolment},
    )

    result = learner.answer(learner.recall, memory.GOOD, datetime(2026, 12, 3, 1, 0, tzinfo=UTC), context="practice_single")

    assert result.review_day == date(2026, 12, 3)
    assert learner.log(learner.recall)[-1]["review_day"] == "2026-12-03"


def test_a_due_card_is_scheduled_although_the_item_was_answered_earlier_in_the_day(connection: Connection) -> None:
    learner = Learner(connection)
    learner.answer(learner.recognise, memory.GOOD, MORNING)
    learner.answer(learner.recall, memory.AGAIN, MORNING + timedelta(minutes=1))

    result = learner.answer(learner.recall, memory.GOOD, EVENING, context="review")

    assert result.schedule_updated


def test_a_card_due_later_in_the_learner_day_counts_as_due(connection: Connection) -> None:
    """The review queue has the cards that are due before the end of the learner's day, so an answer to one of them is
    an answer to a due card."""
    learner = Learner(connection)
    learner.answer(learner.recall, memory.GOOD, MORNING)  # due again ten minutes later
    learner.answer(learner.recognise, memory.GOOD, MORNING + timedelta(minutes=1))

    result = learner.answer(learner.recall, memory.GOOD, MORNING + timedelta(minutes=2), context="review")

    assert result.schedule_updated


@pytest.mark.parametrize("context", ["lesson", "practice_single", "practice_mixed"])
def test_a_redo_straight_after_the_lesson_leaves_the_learning_cards_as_they_are(
    connection: Connection, context: memory.ReviewContext
) -> None:
    """As in test_practice_on_a_card_that_is_not_due_moves_it_once_in_the_day in tests/test_m1_contract.py. Outside a
    review, a card is due when its due time has come, so a card in its learning steps is not moved by a redo a few
    seconds after the lesson."""
    learner = Learner(connection)
    first = learner.answer(learner.recall, memory.GOOD, MORNING)  # due again ten minutes later

    redo = learner.answer(learner.recall, memory.GOOD, MORNING + timedelta(seconds=30), context=context)

    assert not redo.schedule_updated
    assert redo.due_at == first.due_at
    assert len(learner.log(learner.recall)) == 1


def test_outside_a_review_a_card_in_its_learning_steps_is_moved_once_its_step_has_passed(connection: Connection) -> None:
    learner = Learner(connection)
    learner.answer(learner.recall, memory.GOOD, MORNING)  # due again ten minutes later

    later = learner.answer(learner.recall, memory.GOOD, MORNING + timedelta(minutes=10), context="lesson")

    assert later.schedule_updated
    assert later.state == "review"


def test_a_right_answer_after_step_by_step_is_hard_and_its_grade_cannot_be_changed(connection: Connection) -> None:
    learner = Learner(connection)

    result = learner.answer(learner.recall, memory.HARD, MORNING, source="step_by_step")

    assert result.schedule_updated
    assert not result.grade_changeable
    [row] = learner.log(learner.recall)
    assert (row["grade"], row["grade_source"]) == (2, "step_by_step")
    with pytest.raises(exc.IntegrityError, match="Stap voor stap"):
        connection.execute(
            text(
                "INSERT INTO memory_review_log (uuid, card_id, context, grade, grade_source, state_before, reviewed_at, review_day, "
                "recorded_at, corrects_review_id) VALUES ('0b9f4c1e-8d2a-4f6b-9c3e-1a2b3c4d5e6f', :card, 'lesson', 3, 'override', "
                "'new', :at, '2026-12-01', :at, :corrects)"
            ),
            {"card": learner.recall, "at": iso(MORNING), "corrects": row["review_id"]},
        )


def test_an_automatic_grade_can_be_changed_later(connection: Connection) -> None:
    learner = Learner(connection)
    assert learner.answer(learner.recall, memory.GOOD, MORNING).grade_changeable
    assert learner.answer(learner.recognise, memory.GOOD, MORNING, source="self").grade_changeable


def test_an_answer_that_did_not_change_the_schedule_has_no_grade_to_change(connection: Connection) -> None:
    learner = Learner(connection)
    learner.graduate(learner.recall)
    tomorrow = MORNING + timedelta(days=1)
    learner.answer(learner.recall, memory.GOOD, tomorrow, context="practice_single")

    assert not learner.answer(learner.recall, memory.GOOD, tomorrow + timedelta(hours=1), context="practice_single").grade_changeable


def test_step_by_step_with_a_grade_above_hard_is_refused(connection: Connection) -> None:
    learner = Learner(connection)
    with pytest.raises(ValueError, match="step by step"):
        learner.answer(learner.recall, memory.GOOD, MORNING, source="step_by_step")


@pytest.mark.parametrize("grade", [0, 5])
def test_a_grade_outside_one_to_four_is_refused_before_anything_is_read(connection: Connection, grade: int) -> None:
    learner = Learner(connection)
    with pytest.raises(ValueError, match="grade"):
        learner.answer(learner.recall, grade, MORNING)


def test_a_wrong_answer_after_step_by_step_is_again(connection: Connection) -> None:
    learner = Learner(connection)
    result = learner.answer(learner.recall, memory.AGAIN, MORNING, source="step_by_step")
    assert result.state == "learning"
    assert not result.grade_changeable


def test_a_lapse_is_an_again_on_a_card_in_review(connection: Connection) -> None:
    learner = Learner(connection)
    due = learner.graduate(learner.recall)

    result = learner.answer(learner.recall, memory.AGAIN, due + timedelta(hours=1), context="review")

    assert result.state == "relearning"
    card = learner.card(learner.recall)
    assert (card["reps"], card["lapses"]) == (2, 1)


def test_the_target_retention_is_ninety_percent_until_the_learner_changes_it(connection: Connection) -> None:
    learner = Learner(connection)
    assert memory.target_retention(connection, learner.enrolment) == 0.90

    memory.set_target_retention(connection, learner.enrolment, 0.85)
    assert memory.target_retention(connection, learner.enrolment) == 0.85
    memory.set_target_retention(connection, learner.enrolment, 0.95)
    assert memory.target_retention(connection, learner.enrolment) == 0.95


@pytest.mark.parametrize("retention", [0.69, 0.971, 1.0])
def test_a_target_retention_outside_seventy_to_ninety_seven_percent_is_refused(connection: Connection, retention: float) -> None:
    learner = Learner(connection)
    with pytest.raises(ValueError, match="target retention"):
        memory.set_target_retention(connection, learner.enrolment, retention)


def test_with_a_higher_target_retention_cards_come_back_sooner(connection: Connection) -> None:
    world = make_world(connection)
    careful = Learner(connection, world, "Careful")
    relaxed = Learner(connection, world, "Relaxed")
    memory.set_target_retention(connection, careful.enrolment, 0.95)
    memory.set_target_retention(connection, relaxed.enrolment, 0.80)

    soon = careful.graduate(careful.recall)
    late = relaxed.graduate(relaxed.recall)

    assert soon < late


def test_fitted_weights_are_used_when_the_learner_has_them(connection: Connection) -> None:
    learner = Learner(connection)
    memory.set_target_retention(connection, learner.enrolment, 0.90)
    weights = list(memory.DEFAULT_WEIGHTS)
    weights[3] = 30.0  # the first stability after Easy, in days
    connection.execute(
        text("UPDATE memory_fsrs_parameters SET weights = json(:weights) WHERE enrolment_id = :enrolment"),
        {"weights": str(weights), "enrolment": learner.enrolment},
    )

    due = learner.graduate(learner.recall)

    assert due - MORNING == timedelta(days=30)


def test_a_card_of_another_learner_is_refused(connection: Connection) -> None:
    world = make_world(connection)
    owner = Learner(connection, world, "Owner")
    other = Learner(connection, world, "Other")

    with pytest.raises(memory.UnknownCard):
        owner.answer(other.recall, memory.GOOD, MORNING)
    assert other.card(other.recall)["state"] == "new"


def test_a_card_that_does_not_exist_is_refused(connection: Connection) -> None:
    learner = Learner(connection)
    with pytest.raises(memory.UnknownCard):
        learner.answer(10_000, memory.GOOD, MORNING)
    with pytest.raises(memory.UnknownCard):
        memory.replay_card(connection, learner.enrolment, 10_000)


def test_an_answer_older_than_the_card_last_review_is_refused(connection: Connection) -> None:
    learner = Learner(connection)
    learner.answer(learner.recall, memory.GOOD, MORNING)
    with pytest.raises(memory.AnswerOutOfOrder):
        learner.answer(learner.recall, memory.GOOD, MORNING - timedelta(minutes=1))


def test_an_answer_given_after_the_present_moment_is_refused(connection: Connection) -> None:
    learner = Learner(connection)
    with pytest.raises(ValueError, match="after"):
        learner.answer(learner.recall, memory.GOOD, MORNING, now=MORNING - timedelta(seconds=1))


def test_an_answer_time_without_a_time_zone_is_refused(connection: Connection) -> None:
    learner = Learner(connection)
    with pytest.raises(ValueError, match="time zone"):
        learner.answer(learner.recall, memory.GOOD, datetime(2026, 12, 1, 9, 0), now=MORNING)


def test_the_answer_time_is_kept_to_the_millisecond_as_the_database_stores_it(connection: Connection) -> None:
    learner = Learner(connection)
    at = MORNING + timedelta(microseconds=123_456)

    result = learner.answer(learner.recall, memory.GOOD, at)

    assert result.due_at == MORNING + timedelta(minutes=10, milliseconds=123)
    assert memory.replay_card(connection, learner.enrolment, learner.recall) == memory.stored_card(
        connection, learner.enrolment, learner.recall
    )


def test_a_review_that_a_later_row_corrects_is_left_out_of_a_replay(connection: Connection) -> None:
    """A changed grade (story E05-011) is a new row that takes the place of the row it corrects."""
    learner = Learner(connection)
    learner.answer(learner.recall, memory.AGAIN, MORNING)
    [row] = learner.log(learner.recall)
    connection.execute(
        text(
            "INSERT INTO memory_review_log (uuid, card_id, context, grade, grade_source, state_before, reviewed_at, review_day, "
            "recorded_at, corrects_review_id) VALUES ('5c7e2a90-3b1d-4e8f-a6c4-9d0e1f2a3b4c', :card, 'lesson', 4, 'override', "
            "'new', :at, '2026-12-01', :at, :corrects)"
        ),
        {"card": learner.recall, "at": iso(MORNING), "corrects": row["review_id"]},
    )

    replayed = memory.replay_card(connection, learner.enrolment, learner.recall)

    assert replayed == memory.FsrsSettings().next_state(memory.NEW_CARD, memory.EASY, MORNING)


def test_a_replay_can_stop_at_a_moment(connection: Connection) -> None:
    """An answer that is sent again gets the due time the card had after that answer (story E06-001)."""
    learner = Learner(connection)
    learner.answer(learner.recall, memory.GOOD, MORNING)
    after_first = learner.card(learner.recall)
    learner.answer(learner.recall, memory.AGAIN, EVENING)

    replayed = memory.replay_card(connection, learner.enrolment, learner.recall, reviewed_until=MORNING)
    before_any = memory.replay_card(connection, learner.enrolment, learner.recall, reviewed_until=MORNING - timedelta(seconds=1))

    assert replayed.due_at == datetime.fromisoformat(str(after_first["due_at"]))
    assert replayed.reps == 1
    assert before_any == memory.NEW_CARD


# --- property test over generated histories, with the database


@pytest.fixture
def savepoints(engine: Engine) -> Iterator[Connection]:
    """A connection whose work is rolled back, so that each Hypothesis example starts from the same database."""
    with engine.connect() as connection:
        yield connection


ANSWERS = st.lists(
    st.tuples(
        st.sampled_from(["recall", "recognise"]),
        st.integers(min_value=1, max_value=4),
        st.sampled_from(["auto", "self", "step_by_step"]),
        st.sampled_from(["review", "lesson", "practice_single", "practice_mixed"]),
        st.one_of(st.integers(min_value=1, max_value=7_200), st.integers(min_value=3_600, max_value=40 * 86_400)),
    ),
    min_size=1,
    max_size=15,
)


@settings(max_examples=40, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(answers=ANSWERS, retention=st.sampled_from([0.75, 0.90, 0.97]))
def test_the_stored_card_is_the_replay_of_its_review_log(
    savepoints: Connection, answers: list[tuple[str, int, memory.GradeSource, memory.ReviewContext, int]], retention: float
) -> None:
    transaction = savepoints.begin()
    try:
        learner = Learner(savepoints)
        memory.set_target_retention(savepoints, learner.enrolment, retention)
        cards = {"recall": learner.recall, "recognise": learner.recognise}
        at = MORNING
        for direction, grade, source, context, seconds in answers:
            at += timedelta(seconds=seconds)
            if source == "step_by_step":
                grade = min(grade, memory.HARD)
            result = learner.answer(cards[direction], grade, at, source=source, context=context)
            assert result.grade_changeable == (result.schedule_updated and source != "step_by_step")
        for card_id in cards.values():
            stored = memory.stored_card(savepoints, learner.enrolment, card_id)
            assert memory.replay_card(savepoints, learner.enrolment, card_id) == stored
            log = learner.log(card_id)
            assert stored.reps == len(log)
            assert stored.lapses == sum(1 for row in log if row["grade"] == 1 and row["state_before"] == "review")
    finally:
        transaction.rollback()
