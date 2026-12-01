"""A small world for the memory tests: the made-up fx pack with items of each kind, and learners enrolled in it.

The rows are written straight to the tables, because the importer (story E03-004) and enrolment (story E04-002) are
other stories. Item keys follow the fx fixture language, so no course text is used.
"""

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime

from sqlalchemy import Connection, text

from franca.platform import iso

CREATED = datetime(2026, 11, 20, 8, 0, tzinfo=UTC)

# One item of each kind that a learner can meet in a lesson, with its fx item key.
ITEM_KEYS = {
    "lexeme": "fx:lexeme:zakje",
    "sense": "fx:sense:zakje-1",
    "chunk": "fx:chunk:tot-zo",
    "grammar_point": "fx:grammar:niet-geen",
    "rule": "fx:rule:niet-geen",
    "rule_step": "fx:rule:niet-geen#step-1",
    "sound": "fx:sound:ui",
    "sound_contrast": "fx:contrast:ui-ou",
    "can_do": "fx:can-do:greet",
    "course_node": "fx:lesson:a1-u05-l03",
    "activity": "fx:lesson:a1-u05-l03#fill-gap",
    "scenario": "fx:scenario:market",
}


@dataclass
class World:
    pack_id: int
    items: dict[str, int] = field(default_factory=dict)


def make_world(connection: Connection, language: str = "fx") -> World:
    """A pack with one variety and an item of each kind in ITEM_KEYS."""
    pack_id = connection.execute(
        text(
            "INSERT INTO catalogue_pack (language, name_en, script, direction, created_at) "
            "VALUES (:language, 'Fixture', 'Latn', 'ltr', :at) RETURNING pack_id"
        ),
        {"language": language, "at": iso(CREATED)},
    ).scalar_one()
    connection.execute(
        text("INSERT INTO catalogue_variety (pack_id, code, name_en, productive) VALUES (:pack, 'fx-AA', 'Fixture variety', 1)"),
        {"pack": pack_id},
    )
    world = World(pack_id)
    for kind, key in ITEM_KEYS.items():
        world.items[kind] = add_item(connection, pack_id, key.replace("fx:", f"{language}:", 1), kind)
    return world


def add_item(connection: Connection, pack_id: int, key: str, kind: str) -> int:
    return int(
        connection.execute(
            text("INSERT INTO catalogue_item (pack_id, item_key, kind) VALUES (:pack, :key, :kind) RETURNING item_id"),
            {"pack": pack_id, "key": key, "kind": kind},
        ).scalar_one()
    )


def enrol_learner(
    connection: Connection, world: World, name: str = "Learner", *, timezone: str = "Europe/Brussels", day_starts_hour: int = 4
) -> int:
    """Makes a learner with the given time zone and start of the day, enrols them in the world's pack, and returns
    the enrolment id."""
    learner_id = connection.execute(
        text(
            "INSERT INTO identity_learner (uuid, display_name, timezone, day_starts_hour, created_at) "
            "VALUES (:uuid, :name, :tz, :hour, :at) RETURNING learner_id"
        ),
        {"uuid": str(uuid.uuid4()), "name": name, "tz": timezone, "hour": day_starts_hour, "at": iso(CREATED)},
    ).scalar_one()
    variety_id = connection.execute(
        text("SELECT variety_id FROM catalogue_variety WHERE pack_id = :pack"), {"pack": world.pack_id}
    ).scalar_one()
    return int(
        connection.execute(
            text(
                "INSERT INTO study_enrolment (learner_id, pack_id, variety_id, started_at) "
                "VALUES (:learner, :pack, :variety, :at) RETURNING enrolment_id"
            ),
            {"learner": learner_id, "pack": world.pack_id, "variety": variety_id, "at": iso(CREATED)},
        ).scalar_one()
    )


def card_rows(connection: Connection, enrolment_id: int, item_id: int | None = None) -> list[dict[str, object]]:
    """The learner's cards, optionally for one item, ordered by direction and form type."""
    rows = connection.execute(
        text(
            "SELECT card_id, item_id, direction, form_type, state, due_at, stability, difficulty, learning_step, reps, lapses, "
            "last_review_at, created_at FROM memory_card WHERE enrolment_id = :enrolment AND (:item IS NULL OR item_id = :item) "
            "ORDER BY item_id, direction, form_type"
        ),
        {"enrolment": enrolment_id, "item": item_id},
    ).mappings()
    return [dict(row) for row in rows]
