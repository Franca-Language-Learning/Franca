"""The rows of checking_feedback: the remarks on a saved answer (story E07-002).

save_feedback writes the findings of an answer once the attempt is saved, numbered from 1 in the order given.
saved_feedback reads them back, so that an answer sent again gets the remarks it got the first time, whatever the
pack's rules or the parser give now. The rule and the step of a remark are kept as catalogue items (rule_item_id and
step_item_id), and a key that is not an item of the pack is kept as no item.

other_variety_note is the remark on an answer that matched an accepted answer of another variety than the learner's
(layer accepted_answer, no error type). The pack has no interface string for it yet, so the message is in English only.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import cast

from sqlalchemy import Connection, text

from franca.checking.error_classes import Finding, Layer

_INSERT = text(
    "INSERT INTO checking_feedback (attempt_id, position, layer, error_type, code, rule_item_id, step_item_id, span_start, "
    "span_end, message_en, message_tl, suggestion, slot) VALUES (:attempt, :position, :layer, :error_type, :code, :rule, :step, "
    ":span_start, :span_end, :message_en, :message_tl, :suggestion, :slot)"
)
_SELECT = text(
    "SELECT f.slot, f.layer, f.error_type, f.code, rule.item_key, step.item_key, f.span_start, f.span_end, f.message_en, "
    "f.message_tl, f.suggestion FROM checking_feedback f "
    "LEFT JOIN catalogue_item rule ON rule.item_id = f.rule_item_id "
    "LEFT JOIN catalogue_item step ON step.item_id = f.step_item_id "
    "WHERE f.attempt_id = :attempt ORDER BY f.position"
)


def save_feedback(connection: Connection, attempt_id: int, findings: Iterable[Finding], item_ids: Mapping[str, int]) -> None:
    """Writes the findings of a saved attempt. item_ids are the item ids of the rule and step keys of the findings."""
    for position, finding in enumerate(findings, start=1):
        start, end = finding.span if finding.span is not None else (None, None)
        connection.execute(
            _INSERT,
            {
                "attempt": attempt_id,
                "position": position,
                "layer": finding.layer,
                "error_type": finding.error_type,
                "code": finding.code,
                "rule": item_ids.get(finding.rule_key) if finding.rule_key is not None else None,
                "step": item_ids.get(finding.step_key) if finding.step_key is not None else None,
                "span_start": start,
                "span_end": end,
                "message_en": finding.message_en,
                "message_tl": finding.message_tl,
                "suggestion": finding.suggestion,
                "slot": finding.slot,
            },
        )


def saved_feedback(connection: Connection, attempt_id: int) -> list[Finding]:
    """The findings saved with an attempt, in their order."""
    return [
        Finding(
            layer=cast(Layer, layer),
            error_type=error_type,
            message_en=message_en,
            span=(start, end) if start is not None else None,
            message_tl=message_tl,
            suggestion=suggestion,
            rule_key=rule_key,
            step_key=step_key,
            code=code,
            slot=slot,
        )
        for slot, layer, error_type, code, rule_key, step_key, start, end, message_en, message_tl, suggestion in connection.execute(
            _SELECT, {"attempt": attempt_id}
        )
    ]


def other_variety_note(slot: int, variety_name: str) -> Finding:
    """The remark on an answer that is right in another variety than the learner's, named by its English name."""
    return Finding("accepted_answer", None, f"This is the usual form in {variety_name}.", slot=slot, code="other_variety")
