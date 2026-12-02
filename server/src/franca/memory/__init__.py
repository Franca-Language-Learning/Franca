"""Spaced-repetition scheduling of items with FSRS, and the review log.

Cards for each item type are made when the learner first meets the item (cards.py, story E05-001). Answers are
scheduled with FSRS-6 through py-fsrs, with a target retention per learner and course (fsrs_rules.py and
scheduling.py, story E05-002). The grade of an answer is inferred from whether it is right and the help the learner
opened. For a right answer with no help, the time is compared with the learner's usual time for the card kind
(grading.py, story E05-003). The learner's day, which starts at day_starts_hour in their time zone, is in
learner_day.py.

Other modules import this module's package root only (franca.memory), never its submodules.
"""

from franca.memory.cards import FIRST_DIRECTIONS, LEARNABLE_KINDS, CardKey, Direction, NotLearnable, UnknownItem, find_card, meet_item
from franca.memory.fsrs_rules import (
    AGAIN,
    DEFAULT_WEIGHTS,
    EASY,
    GOOD,
    HARD,
    LEARNING_STEPS,
    MAXIMUM_INTERVAL_DAYS,
    NEW_CARD,
    RELEARNING_STEPS,
    TARGET_RETENTION_DEFAULT,
    TARGET_RETENTION_MAX,
    TARGET_RETENTION_MIN,
    CardState,
    CardStateName,
    FsrsSettings,
)
from franca.memory.grading import (
    FASTEST_TYPED_ANSWER_MS,
    SLOW_FACTOR,
    USUAL_TIME_ATTEMPTS,
    USUAL_TIME_MIN_ATTEMPTS,
    USUAL_TIME_START_MS,
    AutoGradeSource,
    CardKind,
    GradeRule,
    InferredGrade,
    InputMode,
    infer_grade,
    usual_time_ms,
)
from franca.memory.learner_day import LearnerDay, UnknownEnrolment, learner_day
from franca.memory.scheduling import (
    Answer,
    AnswerOutOfOrder,
    AttemptReview,
    GradeSource,
    ReviewContext,
    Scheduled,
    UnknownCard,
    attempt_reviews,
    fsrs_settings,
    replay_card,
    schedule_answer,
    set_target_retention,
    stored_card,
    target_retention,
)

__all__ = [
    "AGAIN",
    "DEFAULT_WEIGHTS",
    "EASY",
    "FASTEST_TYPED_ANSWER_MS",
    "FIRST_DIRECTIONS",
    "GOOD",
    "HARD",
    "LEARNABLE_KINDS",
    "LEARNING_STEPS",
    "MAXIMUM_INTERVAL_DAYS",
    "NEW_CARD",
    "RELEARNING_STEPS",
    "SLOW_FACTOR",
    "TARGET_RETENTION_DEFAULT",
    "TARGET_RETENTION_MAX",
    "TARGET_RETENTION_MIN",
    "USUAL_TIME_ATTEMPTS",
    "USUAL_TIME_MIN_ATTEMPTS",
    "USUAL_TIME_START_MS",
    "Answer",
    "AnswerOutOfOrder",
    "AttemptReview",
    "AutoGradeSource",
    "CardKey",
    "CardKind",
    "CardState",
    "CardStateName",
    "Direction",
    "FsrsSettings",
    "GradeRule",
    "GradeSource",
    "InferredGrade",
    "InputMode",
    "LearnerDay",
    "NotLearnable",
    "ReviewContext",
    "Scheduled",
    "UnknownCard",
    "UnknownEnrolment",
    "UnknownItem",
    "attempt_reviews",
    "find_card",
    "fsrs_settings",
    "infer_grade",
    "learner_day",
    "meet_item",
    "replay_card",
    "schedule_answer",
    "set_target_retention",
    "stored_card",
    "target_retention",
    "usual_time_ms",
]
