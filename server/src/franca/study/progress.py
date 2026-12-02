"""The learner's progress through a course: which course nodes they have started, completed or skipped
(study_node_progress, story E04-002), which lessons they have completed, and the lesson that is up next (story E06-002).

Progress is kept per enrolment. A learner who is not enrolled in the course has no progress in it.

A lesson is completed for an enrolment when one of these is true:

- the learner has a run of the lesson in learn or redo mode that has ended (study_session.ended_at is filled in);
- study_node_progress has the status completed for the lesson.

A lesson is not completed by a run in preview mode, whether the run has ended or not. A lesson that
study_node_progress has as skipped is not completed, so learn fits it, but it is passed over for Up next.

Up next is chosen from the lessons of the course in unit order, in this order of preference:

1. resume: the first lesson in unit order with an unfinished run in learn or redo mode, with that run. An unfinished
   preview is not given as resume, so a preview does not change Up next. The unfinished preview is ended when a
   learn or redo run of the lesson is started (lesson_runs.py).
2. next: the first lesson in unit order that is not completed and not skipped.
3. finished: there is no such lesson, and no lesson is given.

No lesson is locked. Up next is a suggestion, and the learner can open any lesson in a mode that fits it.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Literal

from sqlalchemy import Connection, text

NodeProgress = Literal["started", "completed", "skipped"]
UpNextReason = Literal["resume", "next", "finished"]

_COMPLETED: str = (
    "SELECT node_item_id FROM study_session WHERE enrolment_id = :enrolment AND kind = 'lesson' AND lesson_mode IN ('learn', 'redo')"
    " AND ended_at IS NOT NULL"
    " UNION SELECT node_item_id FROM study_node_progress WHERE enrolment_id = :enrolment AND status = 'completed'"
)
# The unfinished learn and redo runs, oldest first, so that the latest run of each lesson is kept. It is the run that
# is resumed when learn or redo is asked for (lesson_runs.py).
_UNFINISHED: str = (
    "SELECT node_item_id, uuid FROM study_session WHERE enrolment_id = :enrolment AND kind = 'lesson' AND ended_at IS NULL"
    " AND lesson_mode IN ('learn', 'redo') ORDER BY started_at, session_id"
)


@dataclass(frozen=True, slots=True)
class LessonProgress:
    """An enrolment's lessons by state, as item ids. unfinished has the run UUID of the unfinished learn or redo run of
    each lesson that has one."""

    completed: frozenset[int] = frozenset()
    skipped: frozenset[int] = frozenset()
    unfinished: Mapping[int, str] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class UpNextChoice:
    """The lesson that is up next, why, and the run to resume. lesson_item_id is None when the course is finished."""

    lesson_item_id: int | None
    reason: UpNextReason
    run_uuid: str | None


def node_progress(connection: Connection, learner_id: int, pack_id: int) -> dict[int, NodeProgress]:
    """The progress of the learner on each course node of the pack that has some, by the node's item id."""
    rows = connection.execute(
        text(
            "SELECT p.node_item_id, p.status FROM study_node_progress p"
            " JOIN study_enrolment e ON e.enrolment_id = p.enrolment_id"
            " WHERE e.learner_id = :learner_id AND e.pack_id = :pack_id"
        ),
        {"learner_id": learner_id, "pack_id": pack_id},
    )
    return {node_id: status for node_id, status in rows}


def lesson_completed(connection: Connection, enrolment_id: int, lesson_item_id: int) -> bool:
    """Whether the lesson is completed for the enrolment, as this module's description defines it."""
    return lesson_item_id in _completed(connection, enrolment_id)


def _completed(connection: Connection, enrolment_id: int) -> frozenset[int]:
    return frozenset(int(node_id) for (node_id,) in connection.execute(text(_COMPLETED), {"enrolment": enrolment_id}))


def lesson_progress(connection: Connection, enrolment_id: int) -> LessonProgress:
    """The enrolment's completed and skipped lessons, and its unfinished learn and redo runs."""
    values = {"enrolment": enrolment_id}
    completed = _completed(connection, enrolment_id)
    skipped = frozenset(
        int(node_id)
        for (node_id,) in connection.execute(
            text("SELECT node_item_id FROM study_node_progress WHERE enrolment_id = :enrolment AND status = 'skipped'"), values
        )
    )
    unfinished = {int(node_id): str(uuid) for node_id, uuid in connection.execute(text(_UNFINISHED), values)}
    return LessonProgress(completed, skipped, unfinished)


def up_next(lessons: Sequence[int], progress: LessonProgress) -> UpNextChoice:
    """The lesson that is up next among the lessons, which are item ids in unit order, as this module's description
    says. A run of a lesson that is not among them is not looked at."""
    resume = next((lesson for lesson in lessons if lesson in progress.unfinished), None)
    if resume is not None:
        return UpNextChoice(resume, "resume", progress.unfinished[resume])
    done = progress.completed | progress.skipped
    following = next((lesson for lesson in lessons if lesson not in done), None)
    if following is not None:
        return UpNextChoice(following, "next", None)
    return UpNextChoice(None, "finished", None)
