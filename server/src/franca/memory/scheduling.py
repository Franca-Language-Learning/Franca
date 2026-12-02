"""Scheduling a learner's answers with FSRS-6, and the review log (story E05-002, decision record 0004).

An answer is scheduled with the learner's FSRS weights and target retention (memory_fsrs_parameters, with the py-fsrs
weights and 0.90 until the learner has a row). When the answer changes the schedule, a row is added to
memory_review_log and the card's FSRS columns in memory_card are written. When it does not, nothing is written here,
and the answer is kept as an attempt only.

Whether an answer changes the schedule:

- The schedule of a card that is due is changed, in a review or in a lesson, also when the item was answered earlier
  in the learner's day. A new card is due. In a review, a card is due when it falls due before the end of the
  learner's day, because the review queue has those cards. In a lesson or in practice, a card is due when its due time
  has come. The FSRS learning steps work within one day: a card answered wrong in the morning's lesson and due again
  in the evening is moved by its review answer.
- The schedule of a card that is not due is changed by practice (a redo, a preview or a mixed run) when no answer has
  changed the schedule of any card of the same item in the learner's day (query schedule_updates_today in
  contracts/db/queries.sql). A card in its learning steps is not due until its step has passed, so a redo straight
  after a lesson does not move it. Early practice does not keep pushing a card back.

A right answer reached with step by step is graded Hard, with grade source step_by_step. That grade cannot be changed.
The trigger memory_review_log_step_by_step_final refuses a correction, and Scheduled.grade_changeable is false, so the
change-grade link of story E05-011 is not shown.

The FSRS columns of a card are the result of replaying its review log (replay_card), leaving out a row that a later
row corrects. Answers are scheduled in the order they were given, so an answer older than the card's last answer is
refused. Replaying answers given offline belongs to a later story.
"""

import json
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, Final, Literal
from uuid import uuid4

from sqlalchemy import Connection, Row, text

from franca.memory.fsrs_rules import (
    AGAIN,
    DEFAULT_WEIGHTS,
    EASY,
    GOOD,
    HARD,
    NEW_CARD,
    TARGET_RETENTION_DEFAULT,
    TARGET_RETENTION_MAX,
    TARGET_RETENTION_MIN,
    CardState,
    FsrsSettings,
    check_moment,
)
from franca.memory.learner_day import learner_day
from franca.platform import iso

GradeSource = Literal["auto", "self", "step_by_step"]
ReviewContext = Literal["review", "lesson", "warmup", "practice_mixed", "practice_single", "placement", "checkpoint", "import"]

# From contracts/db/queries.sql: how many answers changed the schedule of any card of the item in the learner's day.
_SCHEDULE_UPDATES_TODAY: Final = text(
    "SELECT count(*) AS updates_today FROM memory_review_log r JOIN memory_card c ON c.card_id = r.card_id "
    "WHERE c.enrolment_id = :enrolment_id AND c.item_id = :item_id AND r.review_day = :today AND r.grade_source <> 'override'"
)
_CARD: Final = text(
    "SELECT item_id, state, due_at, stability, difficulty, learning_step, reps, lapses, last_review_at "
    "FROM memory_card WHERE card_id = :card AND enrolment_id = :enrolment"
)


class UnknownCard(LookupError):
    """The card does not exist, or belongs to another learner or course."""


class AnswerOutOfOrder(ValueError):
    """The answer was given before the card's last answer."""


@dataclass(frozen=True, slots=True)
class Answer:
    """A graded answer to one card. grade is 1 Again, 2 Hard, 3 Good or 4 Easy. attempt_id links the review row to
    the attempt in study_attempt, when there is one."""

    enrolment_id: int
    card_id: int
    grade: int
    grade_source: GradeSource
    context: ReviewContext
    reviewed_at: datetime
    attempt_id: int | None = None


@dataclass(frozen=True, slots=True)
class Scheduled:
    """The result of scheduling an answer. review_id is None when the schedule was not changed, and the card's state
    and due time are then the ones it had."""

    card_id: int
    review_id: int | None
    schedule_updated: bool
    grade_changeable: bool
    state: str
    due_at: datetime | None
    review_day: date


def target_retention(connection: Connection, enrolment_id: int) -> float:
    """The learner's target retention in a course: the predicted recall at which a card in review falls due."""
    retention = connection.execute(
        text("SELECT desired_retention FROM memory_fsrs_parameters WHERE enrolment_id = :enrolment"), {"enrolment": enrolment_id}
    ).scalar_one_or_none()
    return TARGET_RETENTION_DEFAULT if retention is None else float(retention)


def set_target_retention(connection: Connection, enrolment_id: int, retention: float) -> None:
    """Changes the learner's target retention in a course, from 0.70 to 0.97. Due times already given are kept, and the
    new target is used from the next answer to each card."""
    if not TARGET_RETENTION_MIN <= retention <= TARGET_RETENTION_MAX:
        raise ValueError(f"The target retention is between {TARGET_RETENTION_MIN} and {TARGET_RETENTION_MAX}")
    connection.execute(
        text(
            "INSERT INTO memory_fsrs_parameters (enrolment_id, weights, desired_retention) VALUES (:enrolment, :weights, :retention) "
            "ON CONFLICT (enrolment_id) DO UPDATE SET desired_retention = excluded.desired_retention"
        ),
        {"enrolment": enrolment_id, "weights": json.dumps(list(DEFAULT_WEIGHTS)), "retention": retention},
    )


def fsrs_settings(connection: Connection, enrolment_id: int) -> FsrsSettings:
    """The learner's FSRS weights and target retention in a course."""
    row = connection.execute(
        text("SELECT weights, desired_retention FROM memory_fsrs_parameters WHERE enrolment_id = :enrolment"), {"enrolment": enrolment_id}
    ).first()
    if row is None:
        return FsrsSettings()
    return FsrsSettings(target_retention=float(row.desired_retention), weights=tuple(float(w) for w in json.loads(row.weights)))


def stored_card(connection: Connection, enrolment_id: int, card_id: int) -> CardState:
    """The card's schedule as memory_card holds it."""
    return _card_state(_card_row(connection, enrolment_id, card_id))


def replay_card(connection: Connection, enrolment_id: int, card_id: int, *, reviewed_until: datetime | None = None) -> CardState:
    """The card's schedule worked out again from its review log, with the learner's present FSRS settings. A row that
    a later row corrects is left out, and the correcting row takes its place. With reviewed_until, the answers given
    after that moment are left out, which gives the schedule the card had at that moment."""
    _card_row(connection, enrolment_id, card_id)
    fsrs = fsrs_settings(connection, enrolment_id)
    until = None if reviewed_until is None else iso(check_moment(reviewed_until, "moment"))
    reviews = connection.execute(
        text(
            "SELECT grade, reviewed_at FROM memory_review_log r WHERE r.card_id = :card "
            "AND NOT EXISTS (SELECT 1 FROM memory_review_log o WHERE o.corrects_review_id = r.review_id) "
            "AND (:until IS NULL OR r.reviewed_at <= :until) "
            "ORDER BY r.reviewed_at, r.review_id"
        ),
        {"card": card_id, "until": until},
    )
    card = NEW_CARD
    for review in reviews:
        card = fsrs.next_state(card, review.grade, datetime.fromisoformat(review.reviewed_at))
    return card


@dataclass(frozen=True, slots=True)
class AttemptReview:
    """A row of the review log that an attempt wrote: the card, its grade and when the answer was given."""

    card_id: int
    grade: int
    grade_source: GradeSource
    reviewed_at: datetime


def attempt_reviews(connection: Connection, attempt_id: int) -> dict[int, AttemptReview]:
    """The review log rows that the attempt wrote, by card id. A changed grade (an override row) is left out, so that
    an answer sent again gets the grade it was first given."""
    rows = connection.execute(
        text(
            "SELECT card_id, grade, grade_source, reviewed_at FROM memory_review_log "
            "WHERE attempt_id = :attempt AND grade_source <> 'override'"
        ),
        {"attempt": attempt_id},
    )
    return {
        int(row.card_id): AttemptReview(int(row.card_id), int(row.grade), row.grade_source, datetime.fromisoformat(row.reviewed_at))
        for row in rows
    }


def schedule_answer(connection: Connection, answer: Answer, *, now: datetime) -> Scheduled:
    """Schedules a graded answer to a card with FSRS-6, following the rules in this module's description. now is the
    time the answer is saved, which cannot be before the time it was given."""
    reviewed_at = _to_milliseconds(check_moment(answer.reviewed_at, "answer time"))
    recorded_at = check_moment(now, "present moment")
    if reviewed_at > recorded_at:
        raise ValueError("The answer time is after the present moment")
    if answer.grade not in (AGAIN, HARD, GOOD, EASY):
        raise ValueError("A grade is 1 (Again), 2 (Hard), 3 (Good) or 4 (Easy)")
    if answer.grade_source == "step_by_step" and answer.grade > HARD:
        raise ValueError("A right answer after step by step is graded Hard, and a wrong one Again")

    row = _card_row(connection, answer.enrolment_id, answer.card_id)
    card = _card_state(row)
    if card.last_review_at is not None and reviewed_at < card.last_review_at:
        raise AnswerOutOfOrder(answer.card_id)
    day = learner_day(connection, answer.enrolment_id)
    review_day = day.day_of(reviewed_at)

    if not _is_due(card, answer.context, reviewed_at, day.end_of_day(reviewed_at)):
        updates_today = connection.execute(
            _SCHEDULE_UPDATES_TODAY, {"enrolment_id": answer.enrolment_id, "item_id": row.item_id, "today": review_day.isoformat()}
        ).scalar_one()
        if updates_today > 0:
            return Scheduled(answer.card_id, None, False, False, card.state, card.due_at, review_day)

    after = fsrs_settings(connection, answer.enrolment_id).next_state(card, answer.grade, reviewed_at)
    review_id = connection.execute(
        text(
            "INSERT INTO memory_review_log (uuid, card_id, attempt_id, context, grade, grade_source, state_before, reviewed_at, "
            "review_day, recorded_at) VALUES (:uuid, :card, :attempt, :context, :grade, :source, :before, :reviewed_at, :day, :recorded_at) "
            "RETURNING review_id"
        ),
        {
            "uuid": str(uuid4()),
            "card": answer.card_id,
            "attempt": answer.attempt_id,
            "context": answer.context,
            "grade": answer.grade,
            "source": answer.grade_source,
            "before": card.state,
            "reviewed_at": iso(reviewed_at),
            "day": review_day.isoformat(),
            "recorded_at": iso(recorded_at),
        },
    ).scalar_one()
    _write_card(connection, answer.card_id, after)
    return Scheduled(answer.card_id, int(review_id), True, answer.grade_source != "step_by_step", after.state, after.due_at, review_day)


def _is_due(card: CardState, context: ReviewContext, reviewed_at: datetime, end_of_day: datetime) -> bool:
    """Whether the card is due for this answer. A new card is due. In a review, a card is due when it falls due before
    the end of the learner's day, as in the review queue. Elsewhere it is due when its due time has come."""
    if card.due_at is None:
        return True
    return card.due_at <= (end_of_day if context == "review" else reviewed_at)


def _to_milliseconds(moment: datetime) -> datetime:
    """The moment as the database stores it, so that a replay of the review log gives the same schedule."""
    return moment.replace(microsecond=moment.microsecond // 1000 * 1000)


def _card_row(connection: Connection, enrolment_id: int, card_id: int) -> Row[Any]:
    row = connection.execute(_CARD, {"card": card_id, "enrolment": enrolment_id}).first()
    if row is None:
        raise UnknownCard(card_id)
    return row


def _moment(value: object) -> datetime | None:
    return None if value is None else datetime.fromisoformat(str(value))


def _iso(moment: datetime | None) -> str | None:
    return None if moment is None else iso(moment)


def _card_state(row: Row[Any]) -> CardState:
    values = row._mapping
    return CardState(
        state=values["state"],
        due_at=_moment(values["due_at"]),
        stability=values["stability"],
        difficulty=values["difficulty"],
        learning_step=values["learning_step"],
        reps=values["reps"],
        lapses=values["lapses"],
        last_review_at=_moment(values["last_review_at"]),
    )


def _write_card(connection: Connection, card_id: int, card: CardState) -> None:
    connection.execute(
        text(
            "UPDATE memory_card SET state = :state, due_at = :due_at, stability = :stability, difficulty = :difficulty, "
            "learning_step = :step, reps = :reps, lapses = :lapses, last_review_at = :last_review_at WHERE card_id = :card"
        ),
        {
            "state": card.state,
            "due_at": _iso(card.due_at),
            "stability": card.stability,
            "difficulty": card.difficulty,
            "step": card.learning_step,
            "reps": card.reps,
            "lapses": card.lapses,
            "last_review_at": _iso(card.last_review_at),
            "card": card_id,
        },
    )
