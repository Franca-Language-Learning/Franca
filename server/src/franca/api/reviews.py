"""Routes for review (M1 contract, decision record 0004): the queue of due cards, an answer to a card with the
inferred grade and the next due date, the help ladder for a card, and the summary at the end of a review session.

A review card has the same exercise shapes as a lesson activity, with the same three-rung help ladder (story E07-008).
A grammar card is reviewed as a sentence with a gap. A review session is a study_session of kind review. Its UUID is
made by the device, and the first answer with a new UUID starts the session. A request sent again is matched on the
learner and the UUID together, and a UUID that belongs to another learner is answered with 409 and no content. Each
route answers 501 until the story named in its docstring is done.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Path, Query
from pydantic import BaseModel, ConfigDict, Field

from franca import catalogue
from franca.api import examples
from franca.api.catalogue import lesson_content
from franca.api.course_types import (
    NOT_FOUND,
    REPLAY_CONFLICT,
    STUB,
    CardState,
    DeviceKind,
    Direction,
    ItemKind,
    Language,
    Prompt,
    SessionUuid,
    Timestamp,
    Uuid,
    not_built,
)
from franca.api.dependencies import NOT_SIGNED_IN, SignedIn
from franca.api.exercises import (
    STEP_KEY_PATTERN,
    AnswerFields,
    ChoiceContent,
    ExerciseContent,
    Help,
    ResultFields,
    RetrievalContent,
    TypedContent,
)
from franca.api.media_links import MediaLinks
from franca.api.recall_keys import RecallKeys

GradeName = Literal["again", "hard", "good", "easy"]
# The item key of the lesson activity an exercise comes from: <lesson key>#<activity id>. It has the form of a step key.
ExerciseKey = Annotated[str, Field(pattern=STEP_KEY_PATTERN, max_length=200, description="The exercise: <lesson key>#<activity id>")]
# Card ids are SQLite integers.
CardId = Annotated[int, Path(ge=1, le=2**63 - 1, description="The review card's id")]


class ReviewCard(BaseModel):
    cardId: int
    itemKey: str = Field(
        description="The item key. For an item hidden in the lesson of the exercise, the opaque key of the item in that lesson, as in "
        "the lesson's content (decision record 0010). That is the word of a recall card, and a word or chunk typed in a gap, so a card "
        "whose exercise is a cloze has the opaque key when its item is the gap's answer. A grammar card keeps the key of its grammar point"
    )
    kind: ItemKind
    direction: Direction
    state: CardState
    dueAt: Timestamp | None
    exerciseKey: str = Field(
        description="The lesson activity the exercise comes from, <lesson key>#<activity id>. A card can have more than one, so the "
        "client sends it back with the answer and the help request"
    )
    prompt: Prompt | None = Field(description="The instruction for the card")
    content: ExerciseContent = Field(description="The exercise, in the same shape as a lesson activity, with its help rungs")


@dataclass(frozen=True, slots=True)
class ReviewExercise:
    """The parts of a review card that come from the lesson: the key of its item, the instruction and the exercise."""

    item_key: str
    prompt: Prompt | None
    content: TypedContent | ChoiceContent | RetrievalContent


def review_exercise(
    course: catalogue.Course,
    exercise_key: str,
    item_key: str,
    signer: MediaLinks,
    now: datetime,
    keys: RecallKeys,
    learner_id: int,
) -> ReviewExercise | None:
    """The exercise of the learner's review card for the item, from the activity named by the exercise key. The
    exercise is taken from the lesson as getLesson gives it to the learner, so that the same words are hidden on the card as
    in the lesson (decision record 0010). An item hidden in the lesson, such as the word of a recall card or a word typed
    in a gap, has its opaque key in that lesson, and other items keep their item key. None when the active pack version
    has no such lesson or activity, when the activity does not use the item, or when it is not an exercise with an
    answer. The review queue is built on this in story E14-006."""
    lesson_key, _, activity_id = exercise_key.partition("#")
    node = course.node(lesson_key, ("lesson",))
    if node is None:
        return None
    lesson = lesson_content(course, node, signer, now, lambda key: keys.key_for(learner_id, lesson_key, key))
    found = next((activity for step in lesson.steps for activity in step.activities if activity.id == activity_id), None)
    if found is None or not isinstance(found.content, TypedContent | ChoiceContent | RetrievalContent):
        return None
    opaque = keys.key_for(learner_id, lesson_key, item_key)
    shown = item_key if item_key in found.items else opaque if opaque in found.items else None
    if shown is None:
        return None
    return ReviewExercise(item_key=shown, prompt=found.prompt, content=found.content)


class ReviewQueue(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "dueCount": 12,
                    "nextDueAt": "2026-12-03T03:00:00.000Z",
                    "dayEndsAt": "2026-12-03T03:00:00.000Z",
                    "cards": [
                        {
                            "cardId": 41,
                            "itemKey": examples.RECALL_KEY,
                            "kind": "lexeme",
                            "direction": "recall",
                            "state": "review",
                            "dueAt": "2026-12-02T08:00:00.000Z",
                            "exerciseKey": "fx:lesson:a1-u05-l03#recall-word",
                            "prompt": None,
                            "content": examples.RECALL,
                        },
                        {
                            "cardId": 42,
                            "itemKey": "fx:grammar:niet-geen",
                            "kind": "grammar_point",
                            "direction": "recall",
                            "state": "learning",
                            "dueAt": "2026-12-02T08:00:00.000Z",
                            "exerciseKey": "fx:lesson:a1-u05-l03#fill-gap",
                            "prompt": {"tl": "Fixture instruction.", "en": "Fixture instruction in English."},
                            "content": examples.TYPED,
                        },
                    ],
                }
            ]
        }
    )

    dueCount: int = Field(description="How many cards are due before the end of the learner's day, in total")
    nextDueAt: Timestamp | None = Field(description="When the next card after the end of the learner's day falls due, or null")
    dayEndsAt: Timestamp = Field(
        description="The end of the learner's day: the next day_starts_hour (04:00 by default) in the learner's time zone"
    )
    cards: list[ReviewCard] = Field(description="Due cards, oldest due first, with item types mixed")


class ReviewAnswerIn(AnswerFields):
    attemptUuid: Uuid
    cardId: int = Field(ge=1, le=2**63 - 1)
    exerciseKey: ExerciseKey
    deviceKind: DeviceKind = Field(description="The device, used when this answer starts the session")


class ReviewResult(ResultFields):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "attemptUuid": "c3d4e5f6-a7b8-4c9d-8e0f-1a2b3c4d5e6f",
                    "cardId": 41,
                    "verdict": "correct",
                    "slots": [{"slot": 0, "verdict": "correct", "expected": "fixture word", "expectedAudio": examples.AUDIO}],
                    "choices": [],
                    "steps": [],
                    "feedback": [],
                    "ladder": {"rung": 0, "next": None},
                    "grade": 3,
                    "gradeName": "good",
                    "gradeSource": "auto",
                    "gradeChangeable": True,
                    "state": "review",
                    "scheduleUpdated": True,
                    "nextDueAt": "2026-12-06T08:00:00.000Z",
                    "dueCount": 11,
                }
            ]
        }
    )

    cardId: int
    grade: int = Field(
        ge=1,
        le=4,
        description="Inferred from correctness, help and time (story E05-003). The learner does not rate the card. Time can change "
        "a Good to an Easy or an Easy to a Good, and no other grade",
    )
    gradeName: GradeName
    gradeSource: Literal["auto", "step_by_step"] = Field(description="step_by_step: a right answer after step by step, graded Hard")
    gradeChangeable: bool = Field(description="Whether the learner may change the grade (story E05-011, M2). False after step by step")
    state: CardState
    scheduleUpdated: bool = Field(
        description="True when the answer changed the card's schedule. An answer to a card that is due changes it, also when the item "
        "was answered earlier in the learner's day"
    )
    nextDueAt: Timestamp = Field(description="When FSRS schedules the card next (story E05-002)")
    dueCount: int = Field(description="How many cards are still due before the end of the learner's day")


class ReviewSessionFinish(BaseModel):
    endedAt: Timestamp


class KindCount(BaseModel):
    kind: ItemKind
    answered: int
    correct: int


class ReviewSummary(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "sessionUuid": examples.SESSION_UUID,
                    "startedAt": "2026-12-02T08:00:00.000Z",
                    "endedAt": "2026-12-02T08:10:00.000Z",
                    "answered": 12,
                    "correct": 10,
                    "again": 2,
                    "byKind": [{"kind": "lexeme", "answered": 8, "correct": 7}, {"kind": "grammar_point", "answered": 4, "correct": 3}],
                    "dueCount": 0,
                    "nextDueAt": "2026-12-03T08:00:00.000Z",
                }
            ]
        }
    )

    sessionUuid: str
    startedAt: Timestamp
    endedAt: Timestamp
    answered: int
    correct: int
    again: int = Field(description="Cards graded Again, which come back soon")
    byKind: list[KindCount]
    dueCount: int
    nextDueAt: Timestamp | None


def review_router() -> APIRouter:
    router = APIRouter(tags=["memory"])

    @router.get(
        "/courses/{language}/reviews",
        operation_id="getReviewQueue",
        openapi_extra=STUB,
        summary="The review cards that are due before the end of the learner's day",
        response_model=ReviewQueue,
        responses={**NOT_SIGNED_IN, **NOT_FOUND},
    )
    def review_queue(
        language: Language, learner: SignedIn, limit: Annotated[int, Query(ge=1, le=100, description="How many cards to give")] = 20
    ) -> ReviewQueue:
        """Cards of the course that are due before the end of the learner's day, oldest due first, for items in the
        active pack version, and how many there are (query due_reviews in contracts/db/queries.sql, with the end of
        the day as :now). The learner's day ends at day_starts_hour (04:00 by default) in their time zone
        (identity_learner), as in Anki, so that a lesson done in the evening comes back the next morning. A card
        answered earlier in the day and due again, such as one answered wrong in the morning's lesson, is in the queue,
        and its review answer changes its schedule. The course home uses dueCount. Stories E05-001 and E14-006."""
        not_built("E14-006")

    @router.get(
        "/review-sessions/{sessionUuid}/cards/{cardId}/help/{rung}",
        operation_id="getReviewHelp",
        openapi_extra=STUB,
        summary="A rung of the help ladder for a review card",
        response_model=Help,
        responses={**NOT_SIGNED_IN, 404: {"description": "The learner has no such card"}},
    )
    def review_help(
        sessionUuid: SessionUuid,  # noqa: N803 - the name in the URL
        cardId: CardId,  # noqa: N803 - the name in the URL
        rung: Annotated[int, Path(ge=1, le=3, description="1 hint, 2 step by step, 3 answer")],
        exerciseKey: Annotated[str, Query(pattern=STEP_KEY_PATTERN, max_length=200, description="The card's exerciseKey")],
        learner: SignedIn,
        slot: Annotated[int, Query(ge=0, le=19, description="The gap, from 0")] = 0,
    ) -> Help:
        """The content of one rung of the help ladder for a card's exercise, as for a lesson activity (story E07-008).
        The session UUID can be one that no answer has started yet, so that help can be asked for on the first card.
        Nothing is saved here: the device sends the rung the learner opened with the answer (helpRung in
        answerReview)."""
        not_built("E07-008")

    @router.post(
        "/review-sessions/{sessionUuid}/answers",
        operation_id="answerReview",
        openapi_extra=STUB,
        summary="Saves and checks an answer to a review card, and schedules the card",
        response_model=ReviewResult,
        responses={
            **NOT_SIGNED_IN,
            **REPLAY_CONFLICT,
            404: {"description": "The learner has no such card"},
        },
    )
    def answer_review(sessionUuid: SessionUuid, body: ReviewAnswerIn, learner: SignedIn) -> ReviewResult:  # noqa: N803 - the name in the URL
        """Saves the answer as an attempt, checks it against the exercise named by exerciseKey, infers the grade from
        correctness, help and time, and schedules the card with FSRS-6. The card is due, so the answer changes its
        schedule, also when the item was answered earlier in the learner's day: a card answered wrong in the morning's
        lesson and due again in the evening is moved by its review answer. A right answer after step by step is graded
        Hard, and that grade cannot be changed. An
        answer sent again by the same learner with the same UUID gives the same result. A session or answer UUID that
        belongs to another learner, an answer UUID saved with different content, or a session that has ended, is
        answered with 409 and no content. Stories E05-002, E05-003 and E14-006."""
        not_built("E05-003")

    @router.post(
        "/review-sessions/{sessionUuid}/finish",
        operation_id="finishReviewSession",
        openapi_extra=STUB,
        summary="Ends a review session and gives its summary",
        response_model=ReviewSummary,
        responses={**NOT_SIGNED_IN, 404: {"description": "The learner has no review session with this UUID"}},
    )
    def finish_review(sessionUuid: SessionUuid, body: ReviewSessionFinish, learner: SignedIn) -> ReviewSummary:  # noqa: N803 - the name in the URL
        """Ends the session and gives how the answers went, by item type. Finishing again gives the same summary.
        Story E14-006."""
        not_built("E14-006")

    return router
