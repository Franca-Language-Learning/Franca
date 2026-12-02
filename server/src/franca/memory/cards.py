"""Cards for each item type (story E05-001).

A learner has one card per item, direction and, for conjugation, form type, in each course they are enrolled in
(memory_card). The cards are made when the learner first meets the item, for example in the lesson that teaches it,
and are new until their first answer, which schedules them (franca.memory.schedule_answer).

The directions that an item gets when it is first met depend on its kind:

| Kind | Directions | How the card is reviewed |
|---|---|---|
| lexeme, sense, chunk | recognise, recall | from the word to its meaning, and from the meaning to the word |
| grammar_point | recall | a sentence with a gap, as in the lesson it comes from |
| sound | recognise, say | hearing the sound, and saying it |
| sound_contrast | recognise | telling the two sounds apart |

A rule and its steps are reviewed through their grammar point, so they get no card of their own unless the activity
that practises them asks for one. A spelling card (spell) is made when a word is first met in an activity that asks
for its spelling, such as a dictation, and a conjugation card (conjugate, with its form type) when a verb form is first
met in a conjugation activity. These cards are asked for in the also argument of meet_item.
"""

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Final, Literal

from sqlalchemy import Connection, text

from franca.memory.fsrs_rules import check_moment
from franca.platform import iso

Direction = Literal["recognise", "recall", "say", "spell", "conjugate"]

# The directions of the cards made when an item of each kind is first met.
FIRST_DIRECTIONS: Final[Mapping[str, tuple[Direction, ...]]] = {
    "lexeme": ("recognise", "recall"),
    "sense": ("recognise", "recall"),
    "chunk": ("recognise", "recall"),
    "grammar_point": ("recall",),
    "rule": (),
    "rule_step": (),
    "sound": ("recognise", "say"),
    "sound_contrast": ("recognise",),
}
# The kinds that can have cards. The trigger memory_card_item_insert refuses cards for other kinds.
LEARNABLE_KINDS: Final = frozenset(FIRST_DIRECTIONS)
_FORM_TYPE: Final = re.compile(r"[a-z_]+")


class UnknownItem(LookupError):
    """The item does not exist, or belongs to another pack than the enrolment's."""


class NotLearnable(ValueError):
    """A card was asked for an item of a kind that has no cards, such as a can-do or a lesson."""


@dataclass(frozen=True, slots=True)
class CardKey:
    """A card of an item: its direction and, for a conjugation card, the form type it practises."""

    direction: Direction
    form_type: str = ""

    def check(self) -> None:
        if self.direction == "conjugate" and not _FORM_TYPE.fullmatch(self.form_type):
            raise ValueError("A conjugation card needs a form type in lower-case letters and underscores")
        if self.direction != "conjugate" and self.form_type:
            raise ValueError("Only a conjugation card has a form type")


def meet_item(connection: Connection, *, enrolment_id: int, item_id: int, met_at: datetime, also: Iterable[CardKey] = ()) -> list[int]:
    """Makes the cards a learner gets when they meet an item: the directions of its kind, and the cards in also.
    A card the learner has already is left as it is. Returns the ids of the cards made now, which is an empty list
    when the learner has met the item before in the same way."""
    created_at = iso(check_moment(met_at, "meeting time"))
    extra = list(also)
    for key in extra:
        key.check()
    kind = connection.execute(
        text(
            "SELECT i.kind FROM catalogue_item i JOIN study_enrolment e ON e.pack_id = i.pack_id "
            "WHERE i.item_id = :item AND e.enrolment_id = :enrolment"
        ),
        {"item": item_id, "enrolment": enrolment_id},
    ).scalar_one_or_none()
    if kind is None:
        raise UnknownItem(item_id)
    if kind not in LEARNABLE_KINDS:
        if extra:
            raise NotLearnable(f"An item of kind {kind} has no cards")
        return []
    keys = dict.fromkeys([CardKey(direction) for direction in FIRST_DIRECTIONS[kind]] + extra)
    made = []
    for key in keys:
        card_id = connection.execute(
            text(
                "INSERT INTO memory_card (enrolment_id, item_id, direction, form_type, created_at) "
                "VALUES (:enrolment, :item, :direction, :form_type, :at) "
                "ON CONFLICT (enrolment_id, item_id, direction, form_type) DO NOTHING RETURNING card_id"
            ),
            {"enrolment": enrolment_id, "item": item_id, "direction": key.direction, "form_type": key.form_type, "at": created_at},
        ).scalar_one_or_none()
        if card_id is not None:
            made.append(int(card_id))
    return made


def find_card(connection: Connection, *, enrolment_id: int, item_id: int, key: CardKey, made_by: datetime | None = None) -> int | None:
    """The id of the learner's card of the item with this direction and form type, or None when there is none. With
    made_by, a card made after that moment counts as not there. That way, when an answer is sent again, the cards are
    found as they were when it was first given."""
    key.check()
    made_by_text = None if made_by is None else iso(check_moment(made_by, "moment"))
    card_id = connection.execute(
        text(
            "SELECT card_id FROM memory_card WHERE enrolment_id = :enrolment AND item_id = :item AND direction = :direction "
            "AND form_type = :form_type AND (:made_by IS NULL OR created_at <= :made_by)"
        ),
        {"enrolment": enrolment_id, "item": item_id, "direction": key.direction, "form_type": key.form_type, "made_by": made_by_text},
    ).scalar_one_or_none()
    return None if card_id is None else int(card_id)
