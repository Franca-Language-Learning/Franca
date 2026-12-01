"""Routes for doing a lesson (M1 contract, decision record 0004): starting or resuming a run, marking an activity
done, saving and checking an answer, the help ladder, and the end-of-lesson summary.

A lesson run is a study_session of kind lesson. Its UUID and the UUID of each answer are made by the device, so that a
request that is sent again after a lost connection is saved once. A request sent again is matched on the learner and
the UUID together. A UUID that belongs to another learner is answered with 409 and no content, and nothing of the other
learner's run or answer is given. Each route answers 501 until the story named in its docstring is done.
"""

from typing import Annotated, Literal

from fastapi import APIRouter, Path, Query, Response, status
from pydantic import BaseModel, ConfigDict, Field

from franca.api import examples
from franca.api.course_types import (
    NOT_FOUND,
    REPLAY_CONFLICT,
    SLUG_PATTERN,
    STUB,
    ActivityId,
    Bilingual,
    CanDo,
    DeviceKind,
    ItemRef,
    Language,
    LessonKey,
    NodeRef,
    RunUuid,
    ScheduledCard,
    Timestamp,
    Uuid,
    Verdict,
    not_built,
)
from franca.api.dependencies import NOT_SIGNED_IN, SignedIn
from franca.api.exercises import AnswerFields, Help, ResultFields

ANSWERS = {**NOT_SIGNED_IN, **NOT_FOUND}
RUN_NOT_FOUND: dict[int | str, dict[str, str]] = {
    404: {"description": "The learner has no lesson run with this UUID, or its lesson has no such activity"}
}
RUN_ANSWERS = {**NOT_SIGNED_IN, **RUN_NOT_FOUND}
RUN_UUID = examples.RUN_UUID

# learn: the first time, or a lesson not completed yet. redo: a completed lesson done again. preview: a lesson looked at
# ahead of Up next; answers are checked, and no new card is made. In a redo or a preview, an answer to a card that is
# not due is practice, and changes the schedule once in the learner's day at most.
LessonMode = Literal["learn", "redo", "preview"]
Difficulty = Literal["too_easy", "about_right", "too_hard"]

# --- starting and resuming


class LessonRunStart(BaseModel):
    runUuid: Uuid
    mode: LessonMode = Field(
        description="learn for a lesson not completed, redo for a completed one, preview for any lesson (story E06-002). No lesson is "
        "locked. A mode that does not fit the lesson is refused with 409"
    )
    deviceKind: DeviceKind
    startedAt: Timestamp


class ActivityState(BaseModel):
    activityId: str
    done: bool = Field(description="Whether the learner has finished the activity in this run")
    lastAttemptUuid: str | None
    verdict: Verdict | None = Field(description="The verdict of the last answer, or null when there is none")
    helpRung: int = Field(
        ge=0, le=3, description="The highest help ladder rung shown for the last answer: 0 none, 1 hint, 2 step by step, 3 answer"
    )


class LessonRun(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "runUuid": RUN_UUID,
                    "lessonKey": "fx:lesson:a1-u05-l03",
                    "mode": "learn",
                    "packVersion": "0.1.0",
                    "startedAt": "2026-12-01T09:00:00.000Z",
                    "endedAt": None,
                    "resumed": True,
                    "currentActivityId": "fill-gap",
                    "activities": [
                        {"activityId": "listen-fixture", "done": True, "lastAttemptUuid": None, "verdict": None, "helpRung": 0},
                        {"activityId": "rule-card", "done": True, "lastAttemptUuid": None, "verdict": None, "helpRung": 0},
                        {
                            "activityId": "fill-gap",
                            "done": False,
                            "lastAttemptUuid": "a1b2c3d4-e5f6-4a7b-8c9d-0e1f2a3b4c5d",
                            "verdict": "wrong",
                            "helpRung": 1,
                        },
                    ],
                }
            ]
        }
    )

    runUuid: str
    lessonKey: str
    mode: LessonMode
    packVersion: str = Field(description="The pack version the run uses. A run started before an update keeps its version")
    startedAt: Timestamp
    endedAt: Timestamp | None
    resumed: bool = Field(description="True when an unfinished run of the lesson was picked up again")
    currentActivityId: str | None = Field(description="The first activity that is not done, where the player opens; null when all are done")
    activities: list[ActivityState] = Field(description="The activities the learner has started, in lesson order")


class ActivityDone(BaseModel):
    doneAt: Timestamp


# --- answers


class AttemptIn(AnswerFields):
    attemptUuid: Uuid
    activityId: str = Field(pattern=SLUG_PATTERN, max_length=60)


class AttemptResult(ResultFields):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {"attemptUuid": "a1b2c3d4-e5f6-4a7b-8c9d-0e1f2a3b4c5d", **examples.WRONG_ANSWER, "scheduled": [examples.SCHEDULED]},
                # A redo in the evening: the card is not due, and the morning's answer changed it already, so the answer is
                # saved and the card's schedule is not changed. The card is for the word of the lesson's recall card, so it
                # has the opaque key (decision record 0010).
                {
                    "attemptUuid": "b2c3d4e5-f6a7-4b8c-9d0e-1f2a3b4c5d6e",
                    "verdict": "correct",
                    "slots": [{"slot": 0, "verdict": "correct", "expected": "fixture answer", "expectedAudio": None}],
                    "choices": [],
                    "steps": [],
                    "feedback": [],
                    "ladder": {"rung": 0, "next": None},
                    "scheduled": [
                        examples.SCHEDULED
                        | {"itemKey": examples.RECALL_KEY, "grade": 3, "scheduleUpdated": False, "nextDueAt": "2026-12-04T09:00:00.000Z"}
                    ],
                },
            ]
        }
    )

    scheduled: list[ScheduledCard] = Field(
        description="The review cards of the activity's production targets, with whether this answer changed each one. In preview, no new card is made"
    )


# --- the end of the lesson


class LessonRunFinish(BaseModel):
    endedAt: Timestamp
    difficulty: Difficulty | None = Field(
        default=None, description="How the lesson felt to the learner. The planner uses it (story E14-003)"
    )
    ownSentence: str | None = Field(
        default=None, min_length=1, max_length=500, description="A sentence the learner wrote with what the lesson taught"
    )


class AnswerCounts(BaseModel):
    total: int = Field(description="Activities answered")
    rightFirstTime: int = Field(description="Answered right with no help")
    withHelp: int = Field(description="Answered right after help")


class LessonSummary(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "runUuid": RUN_UUID,
                    "lessonKey": "fx:lesson:a1-u05-l03",
                    "title": examples.LESSON_TITLE,
                    "mode": "learn",
                    "startedAt": "2026-12-01T09:00:00.000Z",
                    "endedAt": "2026-12-01T09:30:00.000Z",
                    "newItems": [
                        examples.GRAMMAR_POINT,
                        examples.WORD,
                    ],
                    "canDos": [{"key": "fx:can-do:a1-shop", "text": {"en": "Fixture can-do in English.", "tl": None}}],
                    "answers": {"total": 4, "rightFirstTime": 2, "withHelp": 1},
                    "cardsScheduled": 3,
                    "firstReviewAt": "2026-12-02T09:30:00.000Z",
                    "difficulty": "about_right",
                    "ownSentence": "Fixture own sentence.",
                    "next": {
                        "key": "fx:lesson:a1-u05-l04",
                        "type": "lesson",
                        "title": {"tl": "Fixture lesson four", "en": "Fixture lesson four in English"},
                    },
                }
            ]
        }
    )

    runUuid: str
    lessonKey: str
    title: Bilingual
    mode: LessonMode
    startedAt: Timestamp
    endedAt: Timestamp | None
    newItems: list[ItemRef] = Field(description="What the lesson taught")
    canDos: list[CanDo]
    answers: AnswerCounts
    cardsScheduled: int = Field(description="Review cards made or scheduled in the run")
    firstReviewAt: Timestamp | None = Field(description="When the first of those cards is due")
    difficulty: Difficulty | None
    ownSentence: str | None
    next: NodeRef | None = Field(description="The lesson that comes next in the unit order, or null at the end of the course")


def lesson_router() -> APIRouter:
    router = APIRouter(tags=["study"])

    @router.post(
        "/courses/{language}/lessons/{lessonKey}/runs",
        operation_id="startLessonRun",
        openapi_extra=STUB,
        summary="Starts a lesson run, or resumes the unfinished one",
        status_code=status.HTTP_201_CREATED,
        response_model=LessonRun,
        responses={
            **ANSWERS,
            **REPLAY_CONFLICT,
            200: {"description": "An unfinished run of the lesson was resumed", "model": LessonRun},
        },
    )
    def start_run(language: Language, lessonKey: LessonKey, body: LessonRunStart, learner: SignedIn) -> LessonRun:  # noqa: N803 - the name in the URL
        """Starts a run of the lesson (201), or picks up the learner's unfinished run of it (200), so that the learner
        can stop at any point and go on later. An unfinished run is resumed in its own mode, whatever mode is asked
        for. learn for a completed lesson, or redo for one that is not completed, is refused with 409. A start sent
        again by the same learner with the same run UUID gives the same run. A run UUID that belongs to another
        learner is answered with 409 and no content. Stories E06-001 and E06-002."""
        not_built("E06-001")

    @router.get(
        "/lesson-runs/{runUuid}",
        operation_id="getLessonRun",
        openapi_extra=STUB,
        summary="A lesson run and where the learner is in it",
        response_model=LessonRun,
        responses=RUN_ANSWERS,
    )
    def get_run(runUuid: RunUuid, learner: SignedIn) -> LessonRun:  # noqa: N803 - the name in the URL
        """The run with the state of each activity the learner has started. Stories E06-001 and E15-001."""
        not_built("E06-001")

    @router.put(
        "/lesson-runs/{runUuid}/activities/{activityId}/done",
        operation_id="completeActivity",
        openapi_extra=STUB,
        summary="Marks an activity done in a run",
        status_code=status.HTTP_204_NO_CONTENT,
        response_class=Response,
        responses=RUN_ANSWERS,
    )
    def complete_activity(runUuid: RunUuid, activityId: ActivityId, body: ActivityDone, learner: SignedIn) -> Response:  # noqa: N803 - the names in the URL
        """Marks an activity done (study_activity_completion). The client calls it for an activity with no answer, such
        as a rule card or a recording, and when the learner goes on from an activity without a right answer. An answer
        that is right, or an answer after the answer rung, marks its activity done in submitAttempt. Marking it again
        changes nothing. Story E06-001."""
        not_built("E06-001")

    @router.post(
        "/lesson-runs/{runUuid}/attempts",
        operation_id="submitAttempt",
        openapi_extra=STUB,
        summary="Saves an answer, checks it and schedules its review cards",
        response_model=AttemptResult,
        responses={**RUN_ANSWERS, **REPLAY_CONFLICT},
    )
    def submit_attempt(runUuid: RunUuid, body: AttemptIn, learner: SignedIn) -> AttemptResult:  # noqa: N803 - the name in the URL
        """Saves the answer as an attempt (study_attempt) with the help ladder rung, checks it against the accepted
        answers for the learner's variety and the pack's checker rules (checking_feedback), and makes or schedules the
        review cards of the activity's production targets (memory_card, memory_review_log). Each card of the answer is
        graded by the help rung. An answer to a card that is due, or to a card made by this answer, changes its schedule.
        In a redo or a preview, an answer to a card that is not due changes it only if no answer has changed the item's
        schedule earlier in the learner's day (query schedule_updates_today). An answer that is right, or an answer after the answer rung, marks the activity done. An
        answer sent again by the same learner with the same UUID gives the same result. An answer UUID that belongs to
        another learner, or that was saved with different content, is answered with 409 and no content. Stories
        E07-001, E07-002, E07-008, E06-001, E05-001 and E05-003."""
        not_built("E07-001")

    @router.get(
        "/lesson-runs/{runUuid}/activities/{activityId}/help/{rung}",
        operation_id="getHelp",
        openapi_extra=STUB,
        summary="A rung of the help ladder for a gap",
        response_model=Help,
        responses=RUN_ANSWERS,
    )
    def get_help(
        runUuid: RunUuid,  # noqa: N803 - the name in the URL
        activityId: ActivityId,  # noqa: N803 - the name in the URL
        rung: Annotated[int, Path(ge=1, le=3, description="1 hint, 2 step by step, 3 answer")],
        learner: SignedIn,
        slot: Annotated[int, Query(ge=0, le=19, description="The gap, from 0")] = 0,
    ) -> Help:
        """The content of one rung of the three-rung help ladder (story E07-008, which replaces the ladder of E07-003):
        a hint, the steps of the rule for this exercise, or the answer with a link to the rule card. Nothing is saved
        here: the device sends the rung the learner opened with the next answer (helpRung in submitAttempt)."""
        not_built("E07-008")

    @router.post(
        "/lesson-runs/{runUuid}/finish",
        operation_id="finishLessonRun",
        openapi_extra=STUB,
        summary="Ends a lesson run and gives the end-of-lesson summary",
        response_model=LessonSummary,
        responses=RUN_ANSWERS,
    )
    def finish_run(runUuid: RunUuid, body: LessonRunFinish, learner: SignedIn) -> LessonSummary:  # noqa: N803 - the name in the URL
        """Ends the run, marks the lesson completed (except in preview), saves the learner's difficulty rating for the
        planner and their own sentence (as a notebook entry), and gives the summary. Activities that are not done do
        not stop the run from ending. Finishing again gives the same summary. Story E14-003."""
        not_built("E14-003")

    @router.get(
        "/lesson-runs/{runUuid}/summary",
        operation_id="getLessonSummary",
        openapi_extra=STUB,
        summary="The end-of-lesson summary of a run",
        response_model=LessonSummary,
        responses=RUN_ANSWERS,
    )
    def summary(runUuid: RunUuid, learner: SignedIn) -> LessonSummary:  # noqa: N803 - the name in the URL
        """What the lesson taught, how the answers went, when the first review is due and which lesson is next. Story
        E14-003."""
        not_built("E14-003")

    return router
