"""The grade of an answer (story E05-003). The learner does not rate the card. The grade depends on whether the answer
is right and on the help the learner opened. The time the learner took is used when a right answer was given with no
help.

The rule table is from the design ("The grade is inferred, never asked for", in backend-and-technology-decisions.md
in the design notes, which are kept outside this repository):

| What happened                                                                         | Grade |
|---------------------------------------------------------------------------------------|-------|
| Wrong, or right only after the model answer                                           | Again |
| Right after a prompt or a hint                                                        | Hard  |
| Right first time, slower than 1.5 times the learner's usual time for that kind of card | Good  |
| Right first time and quick                                                            | Easy  |

The design says the factor of 1.5 is a starting value, to be tuned on the review data. The owner decided on 11 November
(whole-app-review.md in the design notes) that a right answer reached with step by step (Stap voor stap) counts as
Hard. Time is a rough signal, so it is used to choose between Good and Easy and for nothing else. The learner chooses
the grade of a handwritten or spoken answer until the recognisers for them are tested. The same is true of a choice
where nothing is typed. The manual grade buttons and the link to change a grade are story E05-011.

The lead session decided the following points on 1 December 2026, where the design does not say:

- The help rung is the one saved with the answer (study_attempt.help_rung): 0 no help, 1 the hint, 2 step by step, 3
  the model answer shown. In a lesson run it is the higher of the rung the device sends and the highest rung reached
  before in the same activity (franca.study, story E07-011, decided on 2 December).
- A right answer after step by step is Hard with source step_by_step, and a wrong one is Again with source
  step_by_step. This is the case in any input mode, because decision record 0004 says that the help ladder is the same
  in every exercise, choices included. A grade with source step_by_step cannot be changed.
- After the model answer was shown, the answer is Again with source auto, also when it is right. A wrong answer with
  rung 0 or 1 is Again with source auto.
- A right answer after the hint is Hard with source auto.
- A right answer with no help is Good when its time is more than SLOW_FACTOR times the learner's usual time, and Easy
  otherwise, so an answer at exactly the threshold is Easy. An answer with no time is Good.
- A time under FASTEST_TYPED_ANSWER_MS is treated as no time, so a right answer with no help and such a time is Good
  (story E06-012). Such a time is not used for the usual time either. An answer that took more than 10 minutes is kept
  with no time by franca.study (MAX_LATENCY).
- The grade is inferred from is_correct alone. Whether an answer the checker calls "almost" counts as right is the
  answer checker's decision.
- Apart from step by step, grades are inferred for typed answers. For a tapped, spoken or handwritten answer at rung
  0, 1 or 3 there is no grade, and the result says that a manual grade is needed.
- The usual time for a card kind is the median time of the learner's latest USUAL_TIME_ATTEMPTS answers in the same
  enrolment with the same direction and input mode that were right with no help and have a time of at least
  FASTEST_TYPED_ANSWER_MS. With fewer than
  USUAL_TIME_MIN_ATTEMPTS such answers, the usual time is USUAL_TIME_START_MS, the same 15 seconds as the default
  usual time of a card in franca.study.planner_rules.
"""

import statistics
from dataclasses import dataclass
from datetime import datetime
from typing import Final, Literal, get_args

from sqlalchemy import Connection, text

from franca.memory.cards import Direction
from franca.memory.fsrs_rules import AGAIN, EASY, GOOD, HARD, check_moment
from franca.platform import iso

SLOW_FACTOR: Final = 1.5
"""A right first-time answer slower than this many times the usual time is Good, not Easy. It is a starting value."""
USUAL_TIME_ATTEMPTS: Final = 50
"""The usual time is worked out from at most this many of the learner's latest answers of the card kind."""
USUAL_TIME_MIN_ATTEMPTS: Final = 10
"""With fewer answers than this, there is no history, and the starting value is used."""
USUAL_TIME_START_MS: Final = 15_000
"""The usual time before there is a history, in milliseconds."""
FASTEST_TYPED_ANSWER_MS: Final = 300
"""A typed answer timed under this many milliseconds is graded as an answer with no time (story E06-012).

A person's simple reaction time, the time to press one key when a light comes on, is about 200 to 250 ms. A typed
answer takes longer, because the learner has to read the prompt and type the answer before pressing Enter. A time under
300 ms comes from a fault, for example a device clock that jumped, and is no measure of how quickly the learner
remembered the answer."""

HELP_RUNGS: Final = range(4)
InputMode = Literal["typed", "tapped", "spoken", "handwritten"]
AutoGradeSource = Literal["auto", "step_by_step"]
GradeRule = Literal[
    "wrong",
    "model_answer_shown",
    "after_hint",
    "after_step_by_step",
    "wrong_after_step_by_step",
    "slow",
    "quick",
    "no_time",
    "manual_grade_needed",
]

_HINT, _STEP_BY_STEP, _MODEL_ANSWER = 1, 2, 3

# The times of the learner's latest right first-time answers of one card kind, before a moment. The attempts of a
# learner's course are found through their sessions.
_USUAL_TIME_ATTEMPTS: Final = text(
    "SELECT a.latency_ms FROM study_attempt a JOIN study_session s ON s.session_id = a.session_id "
    "WHERE s.enrolment_id = :enrolment AND a.direction = :direction AND a.input_mode = :input_mode "
    "AND a.is_correct = 1 AND a.help_rung = 0 AND a.latency_ms >= :fastest AND a.answered_at < :before "
    "ORDER BY a.answered_at DESC, a.attempt_id DESC LIMIT :limit"
)


@dataclass(frozen=True, slots=True)
class CardKind:
    """The kind of card that a usual time belongs to: the direction of the card and how the answer was given."""

    direction: Direction
    input_mode: InputMode


@dataclass(frozen=True, slots=True)
class InferredGrade:
    """The grade of an answer, with the row of the rule table it comes from. grade is 1 Again, 2 Hard, 3 Good or 4 Easy,
    and grade and grade_source are None when a manual grade is needed."""

    grade: int | None
    grade_source: AutoGradeSource | None
    rule: GradeRule

    @property
    def manual_grade_needed(self) -> bool:
        return self.grade is None

    @property
    def grade_changeable(self) -> bool:
        """Whether the learner may change the grade later (story E05-011). A grade from step by step is final."""
        return self.grade is not None and self.grade_source != "step_by_step"


def infer_grade(*, correct: bool, help_rung: int, input_mode: InputMode, latency_ms: int | None, usual_time_ms: float) -> InferredGrade:
    """The grade of one answer, following the rule table in this module's description.

    correct is the checker's verdict (study_attempt.is_correct), help_rung the highest rung of the help ladder opened
    before the answer, latency_ms the time the learner took, or None when it is not known, and usual_time_ms the
    learner's usual time for the card kind (usual_time_ms()). A time under FASTEST_TYPED_ANSWER_MS is graded as no
    time."""
    if help_rung not in HELP_RUNGS:
        raise ValueError(f"A help rung is from 0 to 3, not {help_rung}")
    if input_mode not in get_args(InputMode):
        raise ValueError(f"Unknown input mode: {input_mode}")
    if latency_ms is not None and latency_ms < 0:
        raise ValueError("The time of an answer cannot be below 0")
    if usual_time_ms < 0:
        raise ValueError("The usual time cannot be below 0")

    if help_rung == _STEP_BY_STEP:
        return (
            InferredGrade(HARD, "step_by_step", "after_step_by_step")
            if correct
            else InferredGrade(AGAIN, "step_by_step", "wrong_after_step_by_step")
        )
    if input_mode != "typed":
        return InferredGrade(None, None, "manual_grade_needed")
    if help_rung == _MODEL_ANSWER:
        return InferredGrade(AGAIN, "auto", "model_answer_shown")
    if not correct:
        return InferredGrade(AGAIN, "auto", "wrong")
    if help_rung == _HINT:
        return InferredGrade(HARD, "auto", "after_hint")
    if latency_ms is None or latency_ms < FASTEST_TYPED_ANSWER_MS:
        return InferredGrade(GOOD, "auto", "no_time")
    if latency_ms > SLOW_FACTOR * usual_time_ms:
        return InferredGrade(GOOD, "auto", "slow")
    return InferredGrade(EASY, "auto", "quick")


def usual_time_ms(connection: Connection, enrolment_id: int, kind: CardKind, *, answered_before: datetime) -> float:
    """The learner's usual time in milliseconds for a card kind in one course, from the answers given before
    answered_before. Pass the time of the answer being graded, so that the answer does not count towards its own
    threshold."""
    before = check_moment(answered_before, "moment before which answers count")
    times = (
        connection.execute(
            _USUAL_TIME_ATTEMPTS,
            {
                "enrolment": enrolment_id,
                "direction": kind.direction,
                "input_mode": kind.input_mode,
                "fastest": FASTEST_TYPED_ANSWER_MS,
                "before": iso(before),
                "limit": USUAL_TIME_ATTEMPTS,
            },
        )
        .scalars()
        .all()
    )
    if len(times) < USUAL_TIME_MIN_ATTEMPTS:
        return float(USUAL_TIME_START_MS)
    return float(statistics.median(times))
