"""FSRS-6 scheduling of one card, with py-fsrs (story E05-002). Nothing here reads or writes the database.

A card's state is what memory_card holds: new, learning, review or relearning, with the FSRS stability (in days),
difficulty (1 to 10), the learning step and the next due time. py-fsrs has no state for a card that has never been
answered, so a new card is given to it as a card at the first learning step with no stability.

The learning steps are py-fsrs's own: 1 and 10 minutes, and 10 minutes after a lapse. After a wrong answer in a lesson,
the card comes back in the same lesson. py-fsrs counts the time since the last answer in whole periods of 24 hours, and
for an answer given less than 24 hours after the last one it uses the FSRS short-term stability.

py-fsrs can add a small random change ("fuzz") to an interval. It is left out here, because the schedule of a card
is worked out again by replaying its review log (see the data model in contracts/db/tables.sql), and a replay with
fuzz would give other due times.
"""

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Final, Literal

from fsrs import Card, Rating, Scheduler, State
from fsrs.scheduler import DEFAULT_PARAMETERS

CardStateName = Literal["new", "learning", "review", "relearning"]

AGAIN: Final = 1
HARD: Final = 2
GOOD: Final = 3
EASY: Final = 4

# The range that memory_fsrs_parameters.desired_retention allows. 0.90 is the FSRS default.
TARGET_RETENTION_MIN: Final = 0.70
TARGET_RETENTION_MAX: Final = 0.97
TARGET_RETENTION_DEFAULT: Final = 0.90
# The 21 FSRS-6 weights that py-fsrs uses until weights are fitted to the learner's own reviews.
DEFAULT_WEIGHTS: Final[tuple[float, ...]] = tuple(DEFAULT_PARAMETERS)
LEARNING_STEPS: Final = (timedelta(minutes=1), timedelta(minutes=10))
RELEARNING_STEPS: Final = (timedelta(minutes=10),)
MAXIMUM_INTERVAL_DAYS: Final = 36_500

_TO_FSRS: Final = {"learning": State.Learning, "review": State.Review, "relearning": State.Relearning}
_FROM_FSRS: Final[dict[State, CardStateName]] = {State.Learning: "learning", State.Review: "review", State.Relearning: "relearning"}


@dataclass(frozen=True, slots=True)
class CardState:
    """The schedule of one card, with the columns of memory_card that FSRS works out. Times are in UTC."""

    state: CardStateName
    due_at: datetime | None
    stability: float | None
    difficulty: float | None
    learning_step: int
    reps: int
    lapses: int
    last_review_at: datetime | None


NEW_CARD: Final = CardState("new", None, None, None, 0, 0, 0, None)


def check_moment(moment: datetime, what: str) -> datetime:
    """The moment in UTC. A moment without a time zone is refused, because it cannot be placed in the learner's day."""
    if moment.tzinfo is None or moment.utcoffset() is None:
        raise ValueError(f"The {what} has no time zone")
    return moment.astimezone(UTC)


@dataclass(frozen=True, slots=True)
class FsrsSettings:
    """The FSRS weights and the target retention of one learner in one course.

    The target retention is the predicted recall at which a card in review falls due. With a higher target, cards come
    back sooner, so there are more reviews and fewer cards are forgotten."""

    target_retention: float = TARGET_RETENTION_DEFAULT
    weights: tuple[float, ...] = DEFAULT_WEIGHTS
    _scheduler: Scheduler = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        if not TARGET_RETENTION_MIN <= self.target_retention <= TARGET_RETENTION_MAX:
            raise ValueError(f"The target retention is between {TARGET_RETENTION_MIN} and {TARGET_RETENTION_MAX}")
        scheduler = Scheduler(
            parameters=self.weights,
            desired_retention=self.target_retention,
            learning_steps=LEARNING_STEPS,
            relearning_steps=RELEARNING_STEPS,
            maximum_interval=MAXIMUM_INTERVAL_DAYS,
            enable_fuzzing=False,
        )
        object.__setattr__(self, "_scheduler", scheduler)

    def next_state(self, card: CardState, grade: int, reviewed_at: datetime) -> CardState:
        """The card's schedule after an answer with this grade (1 Again, 2 Hard, 3 Good, 4 Easy) at this time."""
        if grade not in (AGAIN, HARD, GOOD, EASY):
            raise ValueError("A grade is 1 (Again), 2 (Hard), 3 (Good) or 4 (Easy)")
        reviewed_at = check_moment(reviewed_at, "answer time")
        reviewed, _ = self._scheduler.review_card(_to_fsrs(card, reviewed_at), Rating(grade), reviewed_at)
        return CardState(
            state=_FROM_FSRS[reviewed.state],
            due_at=reviewed.due,
            stability=reviewed.stability,
            difficulty=reviewed.difficulty,
            learning_step=reviewed.step or 0,
            reps=card.reps + 1,
            lapses=card.lapses + (grade == AGAIN and card.state == "review"),
            last_review_at=reviewed_at,
        )

    def recall_probability(self, card: CardState, at: datetime) -> float:
        """The predicted chance that the learner recalls the card at this time (the FSRS retrievability), from 0 to 1.
        A card that has never been answered has 0. Unlike py-fsrs, the time since the last answer is not rounded down
        to whole days."""
        if card.stability is None or card.last_review_at is None:
            return 0.0
        decay = -self.weights[20]
        factor = 0.9 ** (1 / decay) - 1
        elapsed_days = max(0.0, (check_moment(at, "time") - card.last_review_at).total_seconds() / 86_400)
        return float((1 + factor * elapsed_days / card.stability) ** decay)


def _to_fsrs(card: CardState, reviewed_at: datetime) -> Card:
    if card.state == "new":
        # card_id is given, so that py-fsrs does not make one from the clock. Franca does not use it.
        return Card(card_id=0, state=State.Learning, step=0, due=reviewed_at)
    return Card(
        card_id=0,
        state=_TO_FSRS[card.state],
        step=None if card.state == "review" else card.learning_step,
        stability=card.stability,
        difficulty=card.difficulty,
        due=card.due_at,
        last_review=card.last_review_at,
    )
