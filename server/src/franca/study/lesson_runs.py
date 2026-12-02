"""Lesson runs and the answers given in them (story E06-001).

A lesson run is a study_session of kind lesson. Each answer is saved as one attempt (study_attempt) when it is sent,
with the steps answered in step by step (study_help_step), so the learner can stop at any point without losing work.
Activities that are finished are kept in study_activity_completion, including those with no answer, such as a rule
card. A run that is resumed is opened at the first activity that is not done.

The UUIDs of a run and of an answer are made by the device. A run or an answer that is sent again is found by its UUID
and is not saved a second time. The caller compares the learner and the content, and refuses a UUID that belongs to
another learner. The UUID columns are UNIQUE, so when two requests with the same UUID arrive at the same time, the
second row is refused by the database (RunUuidTaken, AttemptUuidTaken) and nothing of it is kept.

The learner's typo and accent setting that an answer was marked with is saved with it (study_attempt.typo_tolerance,
story E06-013), so that an answer sent again can be marked the same way after the setting is changed. Answers saved
before the column was added have none.

The time an answer took (study_attempt.latency_ms) is worked out from the two times the device sends. A time over
MAX_LATENCY is kept as not known. The learner has most likely left the exercise, and a time that long is not used for
the learner's usual time.

The help rung of an answer does not go down within a run (story E07-011, decided by the lead session on 2 December 2026
and written in decision record 0004). An answer is saved, and graded, with the higher of the rung the device sends and
the highest rung of the answers to the same activity in the same run that were given before it (with_rung_reached).
The rung is one number for the answer, with no rung for each gap, so the rule is for the activity. getHelp saves
nothing, so the rungs come from the saved answers.

The rules for starting a run are in decision record 0004:

- A start sent again with the same run UUID gives the same run. A run UUID of another learner, of another lesson or
  of a session of another kind is refused (RunUuidTaken).
- When learn or redo is asked for, an unfinished learn or redo run of the lesson is resumed in its own mode.
- When preview is asked for, an unfinished run of the lesson in any mode is resumed in its own mode. A preview does
  not end the learner's unfinished learn or redo run.
- Otherwise a new run is started. learn is for a lesson that is not completed and redo is for a completed one. preview
  is for any lesson. A mode that does not fit the lesson is refused (ModeDoesNotFit), and nothing is changed. What
  counts as completed is written in progress.py (story E06-002).
- Before a new learn or redo run is started, the unfinished preview of the lesson is ended, at the time the new run
  was started (or at the preview's start, if that is later). A preview does not complete a lesson, so if the preview
  were resumed, the learner could work through the lesson and still not have it completed.
"""

from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from typing import Any, Final, Literal, cast

from sqlalchemy import Connection, Row, text
from sqlalchemy.exc import IntegrityError

from franca import checking
from franca.platform import iso
from franca.study.progress import lesson_completed

LessonMode = Literal["learn", "redo", "preview"]
DeviceKind = Literal["desktop", "tablet", "phone"]
RunOutcome = Literal["started", "resumed", "sent_again"]
RESPONSE_MAX_LENGTH: Final = 4000
"""The longest response that study_attempt.response takes, in characters."""
MAX_LATENCY: Final = timedelta(minutes=10)
"""The longest answer time that is kept. A longer time is saved as not known (None)."""

_RUN_BY_UUID: Final = text(
    "SELECT s.session_id, s.uuid, e.learner_id, s.enrolment_id, e.pack_id, e.variety_id, s.node_item_id, s.pack_version, "
    "s.lesson_mode, s.device_kind, s.started_at, s.ended_at "
    "FROM study_session s JOIN study_enrolment e ON e.enrolment_id = s.enrolment_id WHERE s.uuid = :uuid AND s.kind = 'lesson'"
)
_UNFINISHED_RUN: Final = text(
    "SELECT s.session_id, s.uuid, e.learner_id, s.enrolment_id, e.pack_id, e.variety_id, s.node_item_id, s.pack_version, "
    "s.lesson_mode, s.device_kind, s.started_at, s.ended_at "
    "FROM study_session s JOIN study_enrolment e ON e.enrolment_id = s.enrolment_id "
    "WHERE s.enrolment_id = :enrolment AND s.node_item_id = :lesson AND s.kind = 'lesson' AND s.ended_at IS NULL "
    "ORDER BY s.started_at DESC, s.session_id DESC LIMIT 1"
)
_UNFINISHED_LEARN_OR_REDO_RUN: Final = text(
    "SELECT s.session_id, s.uuid, e.learner_id, s.enrolment_id, e.pack_id, e.variety_id, s.node_item_id, s.pack_version, "
    "s.lesson_mode, s.device_kind, s.started_at, s.ended_at "
    "FROM study_session s JOIN study_enrolment e ON e.enrolment_id = s.enrolment_id "
    "WHERE s.enrolment_id = :enrolment AND s.node_item_id = :lesson AND s.kind = 'lesson' AND s.ended_at IS NULL "
    "AND s.lesson_mode IN ('learn', 'redo') "
    "ORDER BY s.started_at DESC, s.session_id DESC LIMIT 1"
)
_END_UNFINISHED_PREVIEWS: Final = text(
    "UPDATE study_session SET ended_at = max(started_at, :ended_at) "
    "WHERE enrolment_id = :enrolment AND node_item_id = :lesson AND kind = 'lesson' AND lesson_mode = 'preview' AND ended_at IS NULL"
)
_ATTEMPT_BY_UUID: Final = text(
    "SELECT a.attempt_id, a.uuid, a.session_id, a.activity_item_id, a.item_id, a.direction, a.input_mode, a.response, a.is_correct, "
    "a.help_rung, a.latency_ms, a.typo_tolerance, a.started_at, a.answered_at, s.uuid AS run_uuid, e.learner_id "
    "FROM study_attempt a JOIN study_session s ON s.session_id = a.session_id JOIN study_enrolment e ON e.enrolment_id = s.enrolment_id "
    "WHERE a.uuid = :uuid"
)
_ATTEMPTS_OF_RUN: Final = text(
    "SELECT a.attempt_id, a.uuid, a.session_id, a.activity_item_id, a.item_id, a.direction, a.input_mode, a.response, a.is_correct, "
    "a.help_rung, a.latency_ms, a.typo_tolerance, a.started_at, a.answered_at, s.uuid AS run_uuid, e.learner_id "
    "FROM study_attempt a JOIN study_session s ON s.session_id = a.session_id JOIN study_enrolment e ON e.enrolment_id = s.enrolment_id "
    "WHERE a.session_id = :session ORDER BY a.answered_at, a.attempt_id"
)

_HIGHEST_RUNG_BEFORE: Final = text(
    "SELECT max(help_rung) FROM study_attempt WHERE session_id = :session AND activity_item_id = :activity "
    "AND answered_at <= :answered_at AND uuid != :uuid AND (:saved_as IS NULL OR attempt_id < :saved_as)"
)


class RunUuidTaken(Exception):
    """The run UUID belongs to another learner, to a run of another lesson, or to a session of another kind."""


class AttemptUuidTaken(Exception):
    """The answer UUID was saved already, by this request's learner or by another one."""


class ModeDoesNotFit(Exception):
    """learn was asked for a completed lesson, or redo for a lesson that is not completed."""


class ResponseTooLong(ValueError):
    """The response is longer than study_attempt.response takes."""


@dataclass(frozen=True, slots=True)
class Enrolment:
    """A learner's enrolment in the course of a pack, with the variety they learn."""

    enrolment_id: int
    learner_id: int
    pack_id: int
    variety_id: int


@dataclass(frozen=True, slots=True)
class LessonRun:
    """A run of a lesson. pack_version is the version the run was started with, which it keeps after an update."""

    session_id: int
    uuid: str
    learner_id: int
    enrolment_id: int
    pack_id: int
    variety_id: int
    lesson_item_id: int
    pack_version: str
    mode: LessonMode
    device_kind: DeviceKind
    started_at: datetime
    ended_at: datetime | None


@dataclass(frozen=True, slots=True)
class RunStart:
    """The run that was found or started, and how (RunOutcome)."""

    run: LessonRun
    outcome: RunOutcome


@dataclass(frozen=True, slots=True)
class GivenAnswer:
    """An answer as the device sent it. response is the learner's answer as text, in the form the caller chooses. Two
    answers with the same UUID and different values here are different answers."""

    uuid: str
    session_id: int
    activity_item_id: int
    response: str
    input_mode: str
    help_rung: int
    started_at: datetime
    answered_at: datetime


@dataclass(frozen=True, slots=True)
class HelpStep:
    """A step answered in step by step: the rule step's item, and whether the outcome chosen was the right one."""

    step_item_id: int
    is_correct: bool


@dataclass(frozen=True, slots=True)
class AttemptMarks:
    """The marks of an answer that are saved with it. item_id and direction are the card that the answer practises.
    is_correct is None for an activity that is not checked automatically. steps has the steps of step by step in the
    order they were answered. typo_tolerance is the typo and accent setting the answer was marked with."""

    activity_type: str
    item_id: int
    direction: str
    is_correct: bool | None
    steps: tuple[HelpStep, ...]
    typo_tolerance: checking.Tolerance | None = None


@dataclass(frozen=True, slots=True)
class SavedAttempt:
    """An attempt in the database, with the learner and the run it belongs to. typo_tolerance is None for an answer
    saved before the setting was kept with it (migration 0008)."""

    attempt_id: int
    learner_id: int
    run_uuid: str
    given: GivenAnswer
    item_id: int
    direction: str
    is_correct: bool | None
    latency_ms: int | None
    typo_tolerance: checking.Tolerance | None


def enrolment(connection: Connection, learner_id: int, pack_id: int) -> Enrolment | None:
    """The learner's enrolment in the course of the pack, or None when they are not enrolled in it."""
    row = connection.execute(
        text("SELECT enrolment_id, learner_id, pack_id, variety_id FROM study_enrolment WHERE learner_id = :learner AND pack_id = :pack"),
        {"learner": learner_id, "pack": pack_id},
    ).first()
    return None if row is None else Enrolment(int(row.enrolment_id), int(row.learner_id), int(row.pack_id), int(row.variety_id))


def find_run(connection: Connection, uuid: str) -> LessonRun | None:
    """The lesson run with this UUID, whoever it belongs to, or None."""
    row = connection.execute(_RUN_BY_UUID, {"uuid": uuid}).first()
    return None if row is None else _run(row)


def start_or_resume_run(
    connection: Connection,
    *,
    enrolment: Enrolment,
    lesson_item_id: int,
    pack_version: str,
    uuid: str,
    mode: LessonMode,
    device_kind: DeviceKind,
    started_at: datetime,
) -> RunStart:
    """Starts a run of the lesson, or gives the run the learner has, following the rules in this module's description."""
    started = _utc(started_at)
    existing = find_run(connection, uuid)
    if existing is not None:
        if existing.learner_id != enrolment.learner_id or existing.lesson_item_id != lesson_item_id:
            raise RunUuidTaken(uuid)
        return RunStart(existing, "sent_again")
    lesson = {"enrolment": enrolment.enrolment_id, "lesson": lesson_item_id}
    unfinished = connection.execute(_UNFINISHED_RUN if mode == "preview" else _UNFINISHED_LEARN_OR_REDO_RUN, lesson).first()
    if unfinished is not None:
        return RunStart(_run(unfinished), "resumed")
    completed = lesson_completed(connection, enrolment.enrolment_id, lesson_item_id)
    if (mode == "learn" and completed) or (mode == "redo" and not completed):
        raise ModeDoesNotFit(mode)
    try:
        with connection.begin_nested():
            if mode != "preview":
                connection.execute(_END_UNFINISHED_PREVIEWS, {**lesson, "ended_at": iso(started)})
            connection.execute(
                text(
                    "INSERT INTO study_session (uuid, enrolment_id, kind, node_item_id, pack_version, device_kind, started_at, lesson_mode) "
                    "VALUES (:uuid, :enrolment, 'lesson', :lesson, :version, :device, :started_at, :mode)"
                ),
                {
                    "uuid": uuid,
                    "enrolment": enrolment.enrolment_id,
                    "lesson": lesson_item_id,
                    "version": pack_version,
                    "device": device_kind,
                    "started_at": iso(started),
                    "mode": mode,
                },
            )
    except IntegrityError as error:
        if _session_uuid_used(connection, uuid):
            raise RunUuidTaken(uuid) from error
        raise
    run = find_run(connection, uuid)
    assert run is not None  # noqa: S101 - it was written in this transaction
    return RunStart(run, "started")


def find_attempt(connection: Connection, uuid: str) -> SavedAttempt | None:
    """The attempt with this UUID, whoever it belongs to, or None."""
    row = connection.execute(_ATTEMPT_BY_UUID, {"uuid": uuid}).first()
    return None if row is None else _attempt(row)


def latency_ms(started_at: datetime, answered_at: datetime) -> int | None:
    """The time from started_at to answered_at in milliseconds, or None when it is longer than MAX_LATENCY."""
    taken = _utc(answered_at) - _utc(started_at)
    if taken < timedelta(0):
        raise ValueError("An answer cannot be given before it was started")
    return None if taken > MAX_LATENCY else _milliseconds(taken)


def with_rung_reached(connection: Connection, sent: GivenAnswer, *, saved_as: int | None = None) -> GivenAnswer:
    """The answer with the help rung it is saved and graded with: the higher of the rung the device sent and the
    highest rung of the earlier answers to the same activity in the same run (story E07-011).

    An earlier answer is one given at the same time or before (answered_at), whatever order the answers reached the
    server in. So answers given offline and replayed in the order they were given get the rungs they would have had if
    they had been sent online (story E05-004). An answer that arrives after an answer given later is not raised by it,
    and the later answer keeps the rung it was saved with.

    For an answer that is sent again, saved_as is the attempt id of its first send. Then only the answers saved before
    the first send count, so the answer gets the rung it was first saved with, even when an answer given earlier has
    arrived since. A second send whose own rung is lower than the saved one, but is raised to it, counts as the same
    answer."""
    reached = connection.execute(
        _HIGHEST_RUNG_BEFORE,
        {
            "session": sent.session_id,
            "activity": sent.activity_item_id,
            "answered_at": iso(_utc(sent.answered_at)),
            "uuid": sent.uuid,
            "saved_as": saved_as,
        },
    ).scalar_one()
    if reached is None or int(reached) <= sent.help_rung:
        return sent
    return replace(sent, help_rung=int(reached))


def save_attempt(connection: Connection, given: GivenAnswer, marks: AttemptMarks) -> int:
    """Saves an answer as one attempt, with the steps of step by step, and returns the attempt's id. The time the
    learner took is latency_ms(started_at, answered_at). An answer UUID that is saved already raises AttemptUuidTaken,
    and nothing of this answer is kept."""
    if len(given.response) > RESPONSE_MAX_LENGTH:
        raise ResponseTooLong(f"A response has at most {RESPONSE_MAX_LENGTH} characters")
    started, answered = _utc(given.started_at), _utc(given.answered_at)
    latency = latency_ms(started, answered)
    try:
        with connection.begin_nested():
            return _insert_attempt(connection, given, marks, latency)
    except IntegrityError as error:
        if find_attempt(connection, given.uuid) is not None:
            raise AttemptUuidTaken(given.uuid) from error
        raise


def _insert_attempt(connection: Connection, given: GivenAnswer, marks: AttemptMarks, latency: int | None) -> int:
    attempt_id = connection.execute(
        text(
            "INSERT INTO study_attempt (uuid, session_id, activity_item_id, activity_type, item_id, direction, input_mode, response, "
            "is_correct, help_rung, latency_ms, typo_tolerance, started_at, answered_at) VALUES (:uuid, :session, :activity, :type, :item, "
            ":direction, :input_mode, :response, :correct, :rung, :latency, :tolerance, :started_at, :answered_at) RETURNING attempt_id"
        ),
        {
            "uuid": given.uuid,
            "session": given.session_id,
            "activity": given.activity_item_id,
            "type": marks.activity_type,
            "item": marks.item_id,
            "direction": marks.direction,
            "input_mode": given.input_mode,
            "response": given.response,
            "correct": None if marks.is_correct is None else int(marks.is_correct),
            "rung": given.help_rung,
            "latency": latency,
            "tolerance": marks.typo_tolerance,
            "started_at": iso(_utc(given.started_at)),
            "answered_at": iso(_utc(given.answered_at)),
        },
    ).scalar_one()
    for position, step in enumerate(marks.steps, start=1):
        connection.execute(
            text(
                "INSERT INTO study_help_step (attempt_id, position, step_item_id, is_correct) VALUES (:attempt, :position, :step, :correct)"
            ),
            {"attempt": attempt_id, "position": position, "step": step.step_item_id, "correct": int(step.is_correct)},
        )
    return int(attempt_id)


def last_attempts(connection: Connection, session_id: int) -> dict[int, SavedAttempt]:
    """The last answer to each activity of the run, by the activity's item id."""
    return {
        attempt.given.activity_item_id: attempt for attempt in map(_attempt, connection.execute(_ATTEMPTS_OF_RUN, {"session": session_id}))
    }


def mark_done(connection: Connection, session_id: int, activity_item_id: int, done_at: datetime) -> None:
    """Marks the activity done in the run. An activity that is done already keeps the time it was first done."""
    connection.execute(
        text(
            "INSERT INTO study_activity_completion (session_id, activity_item_id, done_at) VALUES (:session, :activity, :done_at) "
            "ON CONFLICT (session_id, activity_item_id) DO NOTHING"
        ),
        {"session": session_id, "activity": activity_item_id, "done_at": iso(_utc(done_at))},
    )


def done_activities(connection: Connection, session_id: int) -> set[int]:
    """The item ids of the activities done in the run."""
    rows = connection.execute(
        text("SELECT activity_item_id FROM study_activity_completion WHERE session_id = :session"), {"session": session_id}
    )
    return {int(activity_id) for (activity_id,) in rows}


def _session_uuid_used(connection: Connection, uuid: str) -> bool:
    return connection.execute(text("SELECT 1 FROM study_session WHERE uuid = :uuid"), {"uuid": uuid}).first() is not None


def _utc(moment: datetime) -> datetime:
    if moment.tzinfo is None or moment.utcoffset() is None:
        raise ValueError("A time without a time zone cannot be saved")
    return moment.astimezone(UTC)


def _milliseconds(duration: timedelta) -> int:
    return int(duration.total_seconds() * 1000 + 0.5)


def _moment(value: str | None) -> datetime | None:
    return None if value is None else datetime.fromisoformat(value)


def _run(row: Row[Any]) -> LessonRun:
    started_at = _moment(row.started_at)
    assert started_at is not None  # noqa: S101 - the column is NOT NULL
    return LessonRun(
        session_id=int(row.session_id),
        uuid=row.uuid,
        learner_id=int(row.learner_id),
        enrolment_id=int(row.enrolment_id),
        pack_id=int(row.pack_id),
        variety_id=int(row.variety_id),
        lesson_item_id=int(row.node_item_id),
        pack_version=row.pack_version,
        mode=row.lesson_mode,
        device_kind=row.device_kind,
        started_at=started_at,
        ended_at=_moment(row.ended_at),
    )


def _attempt(row: Row[Any]) -> SavedAttempt:
    started_at, answered_at = _moment(row.started_at), _moment(row.answered_at)
    assert started_at is not None and answered_at is not None  # noqa: S101 - the columns are NOT NULL
    return SavedAttempt(
        attempt_id=int(row.attempt_id),
        learner_id=int(row.learner_id),
        run_uuid=row.run_uuid,
        given=GivenAnswer(
            uuid=row.uuid,
            session_id=int(row.session_id),
            activity_item_id=int(row.activity_item_id),
            response=row.response,
            input_mode=row.input_mode,
            help_rung=int(row.help_rung),
            started_at=started_at,
            answered_at=answered_at,
        ),
        item_id=int(row.item_id),
        direction=row.direction,
        is_correct=None if row.is_correct is None else bool(row.is_correct),
        latency_ms=row.latency_ms,
        # The column's CHECK constraint holds the values of checking.Tolerance.
        typo_tolerance=cast(checking.Tolerance | None, row.typo_tolerance),
    )
