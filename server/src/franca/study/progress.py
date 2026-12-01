"""The learner's progress through a course: which course nodes they have started, completed or skipped
(study_node_progress, story E04-002).

Progress is kept per enrolment. A learner who is not enrolled in the course has no progress in it.
"""

from typing import Literal

from sqlalchemy import Connection, text

NodeProgress = Literal["started", "completed", "skipped"]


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
