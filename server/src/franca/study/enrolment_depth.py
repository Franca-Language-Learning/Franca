"""The explanation depth that a learner chose for a course (study_enrolment.depth): short, full or technical. It is
the depth at which a rule card opens (story E15-004)."""

from typing import Literal, cast

from sqlalchemy import Connection, text

ExplanationDepth = Literal["short", "full", "technical"]
# The default of study_enrolment.depth, used as well for a learner who is not enrolled in the course.
DEFAULT_DEPTH: ExplanationDepth = "full"


def explanation_depth(connection: Connection, learner_id: int, pack_id: int) -> ExplanationDepth:
    """The depth the learner chose for the course of the pack, or full when the learner is not enrolled in it."""
    depth = connection.execute(
        text("SELECT depth FROM study_enrolment WHERE learner_id = :learner_id AND pack_id = :pack_id"),
        {"learner_id": learner_id, "pack_id": pack_id},
    ).scalar_one_or_none()
    return DEFAULT_DEPTH if depth is None else cast(ExplanationDepth, depth)
