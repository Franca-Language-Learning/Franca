"""Routes for doing a lesson (M1 contract, decision record 0004): starting or resuming a run, marking an activity
done, saving and checking an answer, the help ladder, and the end-of-lesson summary.

A lesson run is a study_session of kind lesson. Its UUID and the UUID of each answer are made by the device, so that a
request that is sent again after a lost connection is saved once. A request sent again is matched on the learner and
the UUID together. A UUID that belongs to another learner is answered with 409 and no content, and nothing of the other
learner's run or answer is given. Each route answers 501 until the story named in its docstring is done.
"""

from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Response, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from franca import checking, study
from franca.api import examples
from franca.api.catalogue import open_course_or_404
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
from franca.api.dependencies import NOT_SIGNED_IN, Db, SignedIn
from franca.api.exercises import AnswerFields, Help, ResultFields
from franca.api.help_ladder import HINT_RUNG, HelpLadder, failed_step
from franca.api.lesson_runs import (
    ANSWER_RUNG,
    CheckingTools,
    Graded,
    Marker,
    RunLesson,
    SavedResponse,
    attempt_item,
    card_targets,
    checking_tools,
    feedback_of,
    open_run_lesson,
    refuse,
    replayed_cards,
    saved_verdict,
    schedule_cards,
)
from franca.api.media_links import MediaLinks, media_links
from franca.api.recall_keys import RecallKeys, recall_keys
from franca.platform import iso, utc_now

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


Signer = Annotated[MediaLinks, Depends(media_links)]
Keys = Annotated[RecallKeys, Depends(recall_keys)]
Checker = Annotated[CheckingTools, Depends(checking_tools)]


def no_content_conflict() -> Response:
    """The 409 answer with no content, for a UUID of another learner or one sent again with different content. Nothing
    of the other learner's run or answer is given."""
    return Response(status_code=status.HTTP_409_CONFLICT)


def moment(value: str) -> datetime:
    """A Timestamp of a request as a time in UTC. A value in the right form that is not a time, such as 30 February, is
    answered with 422."""
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        raise refuse("not-a-time") from None


def same_answer(saved: study.SavedAttempt, learner_id: int, run_uuid: str, given: study.GivenAnswer | None = None) -> bool:
    """Whether a saved answer is the learner's answer in this run, and, with given, whether it has the same content."""
    return saved.learner_id == learner_id and saved.run_uuid == run_uuid and (given is None or saved.given == given)


def learners_run(db: Db, run_uuid: str, learner_id: int) -> study.LessonRun:
    """The learner's run with this UUID. A run that is not there, or that belongs to another learner, is answered with
    404, so that a learner cannot tell the two apart."""
    run = study.find_run(db, run_uuid)
    if run is None or run.learner_id != learner_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "The learner has no lesson run with this UUID")
    return run


def run_state(db: Db, run: study.LessonRun, lesson: RunLesson, *, resumed: bool) -> LessonRun:
    """The run with the state of each activity the learner has started, in the order the player shows them. The
    verdict of the last answer to an activity is the one it was saved with."""
    done = study.done_activities(db, run.session_id)
    last = study.last_attempts(db, run.session_id)
    states = []
    for activity_id in lesson.order:
        activity_item_id = lesson.rows[activity_id].item_id
        attempt = last.get(activity_item_id)
        if attempt is None and activity_item_id not in done:
            continue
        verdict = saved_verdict(attempt.is_correct) if attempt is not None else None
        states.append(
            ActivityState(
                activityId=activity_id,
                done=activity_item_id in done,
                lastAttemptUuid=attempt.given.uuid if attempt is not None else None,
                verdict=verdict,
                helpRung=attempt.given.help_rung if attempt is not None else 0,
            )
        )
    current = next((activity_id for activity_id in lesson.order if lesson.rows[activity_id].item_id not in done), None)
    return LessonRun(
        runUuid=run.uuid,
        lessonKey=lesson.key,
        mode=run.mode,
        packVersion=run.pack_version,
        startedAt=iso(run.started_at),
        endedAt=iso(run.ended_at) if run.ended_at is not None else None,
        resumed=resumed,
        currentActivityId=current,
        activities=states,
    )


def lesson_router() -> APIRouter:
    router = APIRouter(tags=["study"])

    @router.post(
        "/courses/{language}/lessons/{lessonKey}/runs",
        operation_id="startLessonRun",
        summary="Starts a lesson run, or resumes the unfinished one",
        status_code=status.HTTP_201_CREATED,
        response_model=LessonRun,
        responses={
            **ANSWERS,
            **REPLAY_CONFLICT,
            200: {"description": "An unfinished run of the lesson was resumed", "model": LessonRun},
        },
    )
    def start_run(
        language: Language,
        lessonKey: LessonKey,  # noqa: N803 - the name in the URL
        body: LessonRunStart,
        learner: SignedIn,
        db: Db,
        signer: Signer,
        keys: Keys,
        response: Response,
    ) -> LessonRun | Response:
        """Starts a run of the lesson (201), or picks up the learner's unfinished run of it (200), so that the learner
        can stop at any point and go on later. A run that is resumed keeps its own mode. When learn or redo is asked
        for, an unfinished learn or redo run is resumed, and an unfinished preview is ended and a new run is started,
        as a preview does not complete the lesson. When preview is asked for, an unfinished run in any mode is resumed.
        learn for a completed lesson, or redo for one that is not completed, is refused with 409. A start sent again by
        the same learner with the same run UUID gives the same run. A run UUID that belongs to another learner is
        answered with 409 and no content. Stories E06-001 and E06-002."""
        # The run UUID is looked up before the enrolment, so that another learner's UUID is refused in the same way
        # whether or not the learner is enrolled. A learner who is not enrolled in the course gets 404 (enrolInCourse,
        # story E04-002). A mode that does not fit the lesson gets 409 with no content, as the API description says.
        with Session(bind=db) as session:
            course = open_course_or_404(session, language)
            node = course.node(lessonKey, ("lesson",))
            if node is None:
                raise HTTPException(status.HTTP_404_NOT_FOUND, "The course has no such lesson")
            taken = study.find_run(db, body.runUuid)
            if taken is not None and taken.learner_id != learner.learner_id:
                return no_content_conflict()
            enrolment = study.enrolment(db, learner.learner_id, course.pack.pack_id)
            if enrolment is None:
                raise HTTPException(status.HTTP_404_NOT_FOUND, "The learner is not enrolled in the course")
            try:
                start = study.start_or_resume_run(
                    db,
                    enrolment=enrolment,
                    lesson_item_id=node.item_id,
                    pack_version=course.version.version,
                    uuid=body.runUuid,
                    mode=body.mode,
                    device_kind=body.deviceKind,
                    started_at=moment(body.startedAt),
                )
            except study.RunUuidTaken, study.ModeDoesNotFit:
                return no_content_conflict()
            now = utc_now()
            lesson = open_run_lesson(session, start.run, signer, keys, now)
            resumed = start.outcome == "resumed"
            if resumed:
                response.status_code = status.HTTP_200_OK
            return run_state(db, start.run, lesson, resumed=resumed)

    @router.get(
        "/lesson-runs/{runUuid}",
        operation_id="getLessonRun",
        summary="A lesson run and where the learner is in it",
        response_model=LessonRun,
        responses=RUN_ANSWERS,
    )
    def get_run(runUuid: RunUuid, learner: SignedIn, db: Db, signer: Signer, keys: Keys) -> LessonRun:  # noqa: N803 - the name in the URL
        """The run with the state of each activity the learner has started. Stories E06-001 and E15-001."""
        run = learners_run(db, runUuid, learner.learner_id)
        now = utc_now()
        with Session(bind=db) as session:
            lesson = open_run_lesson(session, run, signer, keys, now)
            return run_state(db, run, lesson, resumed=False)

    @router.put(
        "/lesson-runs/{runUuid}/activities/{activityId}/done",
        operation_id="completeActivity",
        summary="Marks an activity done in a run",
        status_code=status.HTTP_204_NO_CONTENT,
        response_class=Response,
        responses=RUN_ANSWERS,
    )
    def complete_activity(
        runUuid: RunUuid,  # noqa: N803 - the name in the URL
        activityId: ActivityId,  # noqa: N803 - the name in the URL
        body: ActivityDone,
        learner: SignedIn,
        db: Db,
        signer: Signer,
        keys: Keys,
    ) -> Response:
        """Marks an activity done (study_activity_completion). The client calls it for an activity with no answer, such
        as a rule card or a recording, and when the learner goes on from an activity without a right answer. An answer
        that is right, or an answer after the answer rung, marks its activity done in submitAttempt. Marking it again
        changes nothing. Story E06-001."""
        run = learners_run(db, runUuid, learner.learner_id)
        with Session(bind=db) as session:
            _shown, row = open_run_lesson(session, run, signer, keys, utc_now()).activity(activityId)
            study.mark_done(db, run.session_id, row.item_id, moment(body.doneAt))
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    @router.post(
        "/lesson-runs/{runUuid}/attempts",
        operation_id="submitAttempt",
        summary="Saves an answer, checks it and schedules its review cards",
        response_model=AttemptResult,
        responses={**RUN_ANSWERS, **REPLAY_CONFLICT},
    )
    def submit_attempt(
        runUuid: RunUuid,  # noqa: N803 - the name in the URL
        body: AttemptIn,
        learner: SignedIn,
        db: Db,
        signer: Signer,
        keys: Keys,
        checker: Checker,
    ) -> AttemptResult | Response:
        """Saves the answer as an attempt (study_attempt) with the help ladder rung, checks it against the accepted
        answers for the learner's variety and the pack's checker rules (checking_feedback), and makes or schedules the
        review cards of the activity's production targets (memory_card, memory_review_log). The help rung does not go
        down within a run: the answer is saved with the higher of the rung the device sends and the highest rung of the
        answers to the same activity in the run that were given before it (by answeredAt), and each card of the answer
        is graded by that rung. An answer to a card that is due, or to a card made by this answer, changes its schedule.
        In a redo or a preview, an answer to a card that is not due changes it only if no answer has changed the item's
        schedule earlier in the learner's day (query schedule_updates_today). An answer that is right, or an answer after the answer rung, marks the activity done. An
        answer sent again by the same learner with the same UUID gives the same result. An answer UUID that belongs to
        another learner, or that was saved with different content, is answered with 409 and no content. Stories
        E07-001, E07-002, E07-008, E07-011, E06-001, E05-001 and E05-003."""
        # Answers are checked by franca.checking (story E07-001), which gives a verdict for each gap and names the
        # errors of a wrong or almost answer (story E07-002). The errors are the feedback, and they are saved as rows of
        # checking_feedback. The checker is given the learner's typo and accent setting and the other forms of the
        # activity's words (story E06-012, Marker).
        # The answer UUID is looked up before the run, so that another learner's UUID gets 409 whichever run it names,
        # and a new answer to another learner's run gets 404. An answer sent again is not saved again: its result is
        # worked out from what was saved when it was first given (Marker.mark_again), with the saved verdict and the
        # typo and accent setting saved with the answer (story E06-013).
        saved = study.find_attempt(db, body.attemptUuid)
        if saved is not None and not same_answer(saved, learner.learner_id, runUuid):
            return no_content_conflict()
        run = learners_run(db, runUuid, learner.learner_id)
        now = utc_now()
        with Session(bind=db) as session:
            lesson = open_run_lesson(session, run, signer, keys, now)
            _shown, row = lesson.activity(body.activityId)
            record = SavedResponse(answers=body.answers, choices=body.choices, steps=body.steps)
            sent = study.GivenAnswer(
                uuid=body.attemptUuid,
                session_id=run.session_id,
                activity_item_id=row.item_id,
                response=record.model_dump_json(),
                input_mode=body.inputMode,
                help_rung=body.helpRung,
                started_at=moment(body.startedAt),
                answered_at=moment(body.answeredAt),
            )
            # The help rung does not go down within a run (story E07-011). The answer is saved and graded with the
            # higher of the rung sent and the highest rung reached before in the activity, and an answer sent again
            # with the rung of its first send.
            given = study.with_rung_reached(db, sent, saved_as=saved.attempt_id if saved is not None else None)
            if saved is not None and not same_answer(saved, learner.learner_id, runUuid, given):
                return no_content_conflict()
            if given.answered_at < given.started_at:
                raise refuse("answered-before-started")
            if len(given.response) > study.RESPONSE_MAX_LENGTH:
                raise refuse("answer-too-long")
            targets = card_targets(lesson, body.activityId, learner.learner_id, keys)
            marker = Marker.for_run(db, lesson, run, checker, signer, now)
            if saved is None:
                marked = marker.mark(body.activityId, record, given.help_rung, targets)
            else:
                marked = marker.mark_again(body.activityId, saved, targets)
            latency_ms = study.latency_ms(given.started_at, given.answered_at)
            scheduled = []
            if saved is None:
                item_id, direction = attempt_item(row, targets)
                marks = study.AttemptMarks(
                    row.activity_type, item_id, direction, marked.is_correct, marked.help_steps, typo_tolerance=marker.tolerance
                )
                try:
                    attempt_id = study.save_attempt(db, given, marks)
                except study.AttemptUuidTaken:
                    # Another request with the same UUID saved the answer after this request looked for it, so the
                    # answer is treated as sent again.
                    saved = study.find_attempt(db, body.attemptUuid)
                    if saved is not None:
                        given = study.with_rung_reached(db, sent, saved_as=saved.attempt_id)
                    if saved is None or not same_answer(saved, learner.learner_id, runUuid, given):
                        return no_content_conflict()
                    marked = marker.mark_again(body.activityId, saved, targets)
                else:
                    rule_keys = {key for finding in marked.feedback for key in (finding.rule_key, finding.step_key) if key is not None}
                    item_ids = {key: found for key in rule_keys if (found := lesson.course.item_id(key)) is not None}
                    checking.save_feedback(db, attempt_id, marked.feedback, item_ids)
                    if marked.is_correct is not None:
                        graded = Graded(marked.is_correct, given.help_rung, body.inputMode, latency_ms, given.answered_at)
                        scheduled = schedule_cards(db, run, targets, attempt_id, graded, now)
                    if marked.verdict == "correct" or given.help_rung >= ANSWER_RUNG:
                        study.mark_done(db, run.session_id, row.item_id, given.answered_at)
            feedback = marked.feedback
            if saved is not None:
                feedback = checking.saved_feedback(db, saved.attempt_id)
            if saved is not None and marked.is_correct is not None:
                graded = Graded(marked.is_correct, given.help_rung, body.inputMode, latency_ms, given.answered_at)
                scheduled = replayed_cards(db, run, targets, saved.attempt_id, graded)
            return AttemptResult(
                attemptUuid=body.attemptUuid,
                verdict=marked.verdict,
                slots=marked.slots,
                choices=marked.choices,
                steps=marked.steps,
                feedback=[feedback_of(finding) for finding in feedback],
                ladder=marked.ladder,
                scheduled=scheduled,
            )

    @router.get(
        "/lesson-runs/{runUuid}/activities/{activityId}/help/{rung}",
        operation_id="getHelp",
        summary="A rung of the help ladder for a gap",
        response_model=Help,
        responses=RUN_ANSWERS,
    )
    def get_help(
        runUuid: RunUuid,  # noqa: N803 - the name in the URL
        activityId: ActivityId,  # noqa: N803 - the name in the URL
        rung: Annotated[int, Path(ge=1, le=3, description="1 hint, 2 step by step, 3 answer")],
        learner: SignedIn,
        db: Db,
        signer: Signer,
        keys: Keys,
        checker: Checker,
        slot: Annotated[int, Query(ge=0, le=19, description="The gap, from 0")] = 0,
    ) -> Help:
        """The content of one rung of the three-rung help ladder (story E07-008, which replaces the ladder of E07-003):
        a hint, the steps of the rule for this exercise, or the answer with a link to the rule card. Nothing is saved
        here: the device sends the rung the learner opened with the next answer (helpRung in submitAttempt)."""
        # This route is built in story E07-003 (franca.api.help_ladder). Another learner's run is answered with 404, as a
        # run that is not there. The hint names the step that the learner's last wrong answer went wrong at, when its
        # feedback names one.
        run = learners_run(db, runUuid, learner.learner_id)
        now = utc_now()
        with Session(bind=db) as session:
            lesson = open_run_lesson(session, run, signer, keys, now)
            _shown, row = lesson.activity(activityId)
            ladder = HelpLadder(Marker.for_run(db, lesson, run, checker, signer, now))
            failed = failed_step(db, run, row.item_id, slot) if rung == HINT_RUNG else None
            return ladder.rung(activityId, rung, slot, failed)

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
