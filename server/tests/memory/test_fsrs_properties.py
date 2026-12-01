"""Story E05-002: property tests of FSRS-6 scheduling over generated histories (Hypothesis).

These tests use the scheduling rules without the database. tests/memory/test_scheduling.py covers the rules with the
database, and has a property test of its own that compares the stored card with a replay of its review log.
"""

from datetime import UTC, datetime, timedelta

import pytest
from hypothesis import given
from hypothesis import strategies as st

from franca import memory

START = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)
GRADES = st.sampled_from([memory.AGAIN, memory.HARD, memory.GOOD, memory.EASY])
# The time between two answers: from a few seconds, as in a lesson's learning steps, to most of a year.
GAPS = st.one_of(
    st.integers(min_value=1, max_value=3_600).map(lambda s: timedelta(seconds=s)),
    st.integers(min_value=1, max_value=48).map(lambda h: timedelta(hours=h)),
    st.integers(min_value=1, max_value=300).map(lambda d: timedelta(days=d)),
)
HISTORIES = st.lists(st.tuples(GAPS, GRADES), min_size=1, max_size=25)
RETENTIONS = st.floats(min_value=memory.TARGET_RETENTION_MIN, max_value=memory.TARGET_RETENTION_MAX)


def play(history: list[tuple[timedelta, int]], fsrs: memory.FsrsSettings) -> tuple[memory.CardState, datetime]:
    """Plays a history of answers on a new card. Returns the card and the time of the last answer."""
    card, at = memory.NEW_CARD, START
    for gap, grade in history:
        at += gap
        card = fsrs.next_state(card, grade, at)
    return card, at


@given(history=HISTORIES, retention=RETENTIONS)
def test_the_card_after_an_answer_fits_the_database_constraints(history: list[tuple[timedelta, int]], retention: float) -> None:
    fsrs = memory.FsrsSettings(target_retention=retention)
    card, at, lapses = memory.NEW_CARD, START, 0
    for reps, (gap, grade) in enumerate(history, start=1):
        at += gap
        before = card
        card = fsrs.next_state(card, grade, at)
        lapses += grade == memory.AGAIN and before.state == "review"
        assert card.state in {"learning", "review", "relearning"}
        assert card.due_at is not None and card.due_at > at
        assert card.last_review_at == at
        assert card.stability is not None and card.stability > 0
        assert card.difficulty is not None and 1 <= card.difficulty <= 10
        assert card.reps == reps
        assert card.lapses == lapses
        if card.state == "review":
            assert card.learning_step == 0


@given(history=HISTORIES, gap=GAPS, retention=RETENTIONS)
def test_with_a_better_grade_the_card_comes_back_no_sooner(history: list[tuple[timedelta, int]], gap: timedelta, retention: float) -> None:
    fsrs = memory.FsrsSettings(target_retention=retention)
    card, at = play(history, fsrs)
    dues = [fsrs.next_state(card, grade, at + gap).due_at for grade in (memory.AGAIN, memory.HARD, memory.GOOD, memory.EASY)]
    assert dues == sorted(dues)  # type: ignore[type-var]


@given(history=HISTORIES, gap=GAPS, grade=GRADES, low=RETENTIONS, high=RETENTIONS)
def test_with_a_higher_target_retention_the_card_comes_back_no_later(
    history: list[tuple[timedelta, int]], gap: timedelta, grade: int, low: float, high: float
) -> None:
    low, high = sorted((low, high))
    card, at = play(history, memory.FsrsSettings())
    sooner = memory.FsrsSettings(target_retention=high).next_state(card, grade, at + gap)
    later = memory.FsrsSettings(target_retention=low).next_state(card, grade, at + gap)
    assert sooner.due_at is not None and later.due_at is not None
    assert sooner.due_at <= later.due_at
    # The target retention changes when the card comes back, not what FSRS knows about the memory.
    assert (sooner.stability, sooner.difficulty) == (later.stability, later.difficulty)


@given(history=HISTORIES, gap=GAPS, grade=st.sampled_from([memory.HARD, memory.GOOD, memory.EASY]), retention=RETENTIONS)
def test_a_card_in_review_comes_back_when_its_predicted_recall_has_fallen_to_the_target(
    history: list[tuple[timedelta, int]], gap: timedelta, grade: int, retention: float
) -> None:
    """The user story: each card returns just before the learner would forget it.

    In FSRS-6 the predicted recall falls to the target after stability / factor * (target ** (1 / decay) - 1) days, with
    decay = -w20 and factor = 0.9 ** (1 / decay) - 1. The interval is that time rounded to whole days, and at least one
    day and at most the maximum interval, so it is within half a day of that time. For an interval of three days or
    more, half a day moves the predicted recall at the due time by at most 0.018 with the py-fsrs weights, for targets
    from 0.70 to 0.97, so the test allows 0.02. Shorter intervals are left out of that check, because the rounding
    counts for more there."""
    fsrs = memory.FsrsSettings(target_retention=retention)
    card, at = play(history, fsrs)
    answered = at + gap
    card = fsrs.next_state(card, grade, answered)
    assert card.due_at is not None and card.stability is not None
    days = (card.due_at - answered) / timedelta(days=1)
    if card.state != "review":
        return
    decay = -memory.DEFAULT_WEIGHTS[20]
    exact = card.stability / (0.9 ** (1 / decay) - 1) * (retention ** (1 / decay) - 1)
    assert days == days // 1
    assert abs(days - exact) <= 0.5 or (days == 1 and exact < 1) or days == memory.MAXIMUM_INTERVAL_DAYS
    if 3 <= days < memory.MAXIMUM_INTERVAL_DAYS:
        assert abs(fsrs.recall_probability(card, card.due_at) - retention) < 0.02
        assert fsrs.recall_probability(card, answered) > fsrs.recall_probability(card, card.due_at)


@given(
    history=HISTORIES,
    early=st.integers(min_value=1, max_value=200),
    extra=st.integers(min_value=1, max_value=200),
    grade=st.sampled_from([memory.HARD, memory.GOOD, memory.EASY]),
)
def test_a_right_answer_after_a_longer_gap_makes_the_memory_more_stable(
    history: list[tuple[timedelta, int]], early: int, extra: int, grade: int
) -> None:
    """The spacing effect in FSRS: the lower the predicted recall when a card in review is answered right, the more its
    stability grows. At a later answer, the predicted recall is lower."""
    fsrs = memory.FsrsSettings()
    card, at = play(history + [(timedelta(minutes=1), memory.EASY)], fsrs)
    assert card.state == "review"
    sooner = fsrs.next_state(card, grade, at + timedelta(days=early))
    later = fsrs.next_state(card, grade, at + timedelta(days=early + extra))
    assert sooner.stability is not None and later.stability is not None
    assert later.stability > sooner.stability


@given(history=HISTORIES)
def test_a_history_is_scheduled_the_same_way_each_time(history: list[tuple[timedelta, int]]) -> None:
    """There is no random fuzz, so that a card's schedule can be worked out again from its review log."""
    assert play(history, memory.FsrsSettings()) == play(history, memory.FsrsSettings())


def test_a_new_card_has_no_predicted_recall() -> None:
    assert memory.FsrsSettings().recall_probability(memory.NEW_CARD, START) == 0.0


def test_after_a_wrong_answer_in_a_lesson_the_card_comes_back_the_same_day() -> None:
    fsrs = memory.FsrsSettings()
    card = fsrs.next_state(memory.NEW_CARD, memory.AGAIN, START)
    assert card.state == "learning"
    assert card.due_at == START + timedelta(minutes=1)


def test_after_an_easy_first_answer_the_card_is_in_review_for_days() -> None:
    card = memory.FsrsSettings().next_state(memory.NEW_CARD, memory.EASY, START)
    assert card.state == "review"
    assert card.due_at is not None and card.due_at - START >= timedelta(days=1)


def test_a_grade_outside_one_to_four_is_refused() -> None:
    with pytest.raises(ValueError, match="grade"):
        memory.FsrsSettings().next_state(memory.NEW_CARD, 5, START)


def test_a_target_retention_outside_the_allowed_range_is_refused() -> None:
    for retention in (0.69, 0.98):
        with pytest.raises(ValueError, match="target retention"):
            memory.FsrsSettings(target_retention=retention)
