"""Story E05-001: cards for each item type.

Acceptance criterion: a card per learner, item and direction, created when an item is first met.
"""

from datetime import UTC, datetime, timedelta

import pytest
from memory_world import card_rows, enrol_learner, make_world
from sqlalchemy import Connection

from franca import memory

MET_AT = datetime(2026, 12, 1, 9, 30, tzinfo=UTC)


def directions(rows: list[dict[str, object]]) -> list[tuple[object, object]]:
    return [(row["direction"], row["form_type"]) for row in rows]


@pytest.mark.parametrize(
    ("kind", "expected"),
    [
        ("lexeme", [("recall", ""), ("recognise", "")]),
        ("sense", [("recall", ""), ("recognise", "")]),
        ("chunk", [("recall", ""), ("recognise", "")]),
        ("grammar_point", [("recall", "")]),
        ("sound", [("recognise", ""), ("say", "")]),
        ("sound_contrast", [("recognise", "")]),
    ],
)
def test_on_a_first_meeting_a_new_card_is_made_for_each_direction_of_the_item_kind(
    connection: Connection, kind: str, expected: list[tuple[str, str]]
) -> None:
    world = make_world(connection)
    enrolment = enrol_learner(connection, world)

    made = memory.meet_item(connection, enrolment_id=enrolment, item_id=world.items[kind], met_at=MET_AT)

    rows = card_rows(connection, enrolment, world.items[kind])
    assert directions(rows) == expected
    assert sorted(made) == sorted(int(str(row["card_id"])) for row in rows)
    for row in rows:
        assert row["state"] == "new"
        assert row["due_at"] is None
        assert row["created_at"] == "2026-12-01T09:30:00.000Z"


def test_a_word_met_in_a_spelling_activity_also_gets_a_spelling_card(connection: Connection) -> None:
    world = make_world(connection)
    enrolment = enrol_learner(connection, world)
    word = world.items["lexeme"]

    memory.meet_item(connection, enrolment_id=enrolment, item_id=word, met_at=MET_AT, also=[memory.CardKey("spell")])

    assert directions(card_rows(connection, enrolment, word)) == [("recall", ""), ("recognise", ""), ("spell", "")]


def test_a_spelling_card_is_added_when_a_word_met_before_is_first_met_in_a_spelling_activity(connection: Connection) -> None:
    world = make_world(connection)
    enrolment = enrol_learner(connection, world)
    word = world.items["lexeme"]
    memory.meet_item(connection, enrolment_id=enrolment, item_id=word, met_at=MET_AT)

    made = memory.meet_item(
        connection, enrolment_id=enrolment, item_id=word, met_at=MET_AT + timedelta(days=3), also=[memory.CardKey("spell")]
    )

    rows = card_rows(connection, enrolment, word)
    spell = [row for row in rows if row["direction"] == "spell"]
    assert made == [spell[0]["card_id"]]
    assert spell[0]["created_at"] == "2026-12-04T09:30:00.000Z"


def test_a_verb_form_met_in_a_conjugation_activity_gets_a_card_for_its_form_type(connection: Connection) -> None:
    world = make_world(connection)
    enrolment = enrol_learner(connection, world)
    verb = world.items["lexeme"]

    memory.meet_item(connection, enrolment_id=enrolment, item_id=verb, met_at=MET_AT, also=[memory.CardKey("conjugate", "past_singular")])

    assert ("conjugate", "past_singular") in directions(card_rows(connection, enrolment, verb))


def test_no_card_is_made_when_an_item_is_met_again(connection: Connection) -> None:
    world = make_world(connection)
    enrolment = enrol_learner(connection, world)
    word = world.items["lexeme"]
    memory.meet_item(connection, enrolment_id=enrolment, item_id=word, met_at=MET_AT)

    made = memory.meet_item(connection, enrolment_id=enrolment, item_id=word, met_at=MET_AT + timedelta(days=1))

    assert made == []
    rows = card_rows(connection, enrolment, word)
    assert len(rows) == 2
    assert {row["created_at"] for row in rows} == {"2026-12-01T09:30:00.000Z"}


def test_each_learner_has_their_own_cards_for_the_same_item(connection: Connection) -> None:
    world = make_world(connection)
    first = enrol_learner(connection, world, "First")
    second = enrol_learner(connection, world, "Second")
    word = world.items["lexeme"]

    memory.meet_item(connection, enrolment_id=first, item_id=word, met_at=MET_AT)
    memory.meet_item(connection, enrolment_id=second, item_id=word, met_at=MET_AT)

    assert len(card_rows(connection, first, word)) == 2
    assert len(card_rows(connection, second, word)) == 2
    first_ids = {row["card_id"] for row in card_rows(connection, first)}
    second_ids = {row["card_id"] for row in card_rows(connection, second)}
    assert first_ids.isdisjoint(second_ids)


@pytest.mark.parametrize("kind", ["can_do", "course_node", "activity", "scenario", "rule", "rule_step"])
def test_items_that_are_not_reviewed_on_their_own_get_no_card(connection: Connection, kind: str) -> None:
    world = make_world(connection)
    enrolment = enrol_learner(connection, world)

    assert memory.meet_item(connection, enrolment_id=enrolment, item_id=world.items[kind], met_at=MET_AT) == []
    assert card_rows(connection, enrolment, world.items[kind]) == []


def test_a_rule_step_can_be_given_a_card_by_the_activity_that_practises_it(connection: Connection) -> None:
    world = make_world(connection)
    enrolment = enrol_learner(connection, world)
    step = world.items["rule_step"]

    memory.meet_item(connection, enrolment_id=enrolment, item_id=step, met_at=MET_AT, also=[memory.CardKey("recall")])

    assert directions(card_rows(connection, enrolment, step)) == [("recall", "")]


@pytest.mark.parametrize("kind", ["can_do", "course_node", "activity", "scenario"])
def test_a_card_for_an_item_that_cannot_be_learned_is_refused(connection: Connection, kind: str) -> None:
    world = make_world(connection)
    enrolment = enrol_learner(connection, world)

    with pytest.raises(memory.NotLearnable):
        memory.meet_item(connection, enrolment_id=enrolment, item_id=world.items[kind], met_at=MET_AT, also=[memory.CardKey("recall")])


def test_an_item_of_another_pack_is_refused(connection: Connection) -> None:
    world = make_world(connection)
    other = make_world(connection, language="fy")
    enrolment = enrol_learner(connection, world)

    with pytest.raises(memory.UnknownItem):
        memory.meet_item(connection, enrolment_id=enrolment, item_id=other.items["lexeme"], met_at=MET_AT)


def test_an_item_that_does_not_exist_is_refused(connection: Connection) -> None:
    world = make_world(connection)
    enrolment = enrol_learner(connection, world)

    with pytest.raises(memory.UnknownItem):
        memory.meet_item(connection, enrolment_id=enrolment, item_id=10_000, met_at=MET_AT)


@pytest.mark.parametrize(
    "key",
    [
        memory.CardKey("conjugate"),
        memory.CardKey("conjugate", "Past"),
        memory.CardKey("recall", "past_singular"),
    ],
)
def test_a_form_type_goes_with_a_conjugation_card_and_no_other(key: memory.CardKey) -> None:
    with pytest.raises(ValueError, match="form type"):
        key.check()


def test_a_meeting_time_without_a_time_zone_is_refused(connection: Connection) -> None:
    world = make_world(connection)
    enrolment = enrol_learner(connection, world)

    with pytest.raises(ValueError, match="time zone"):
        memory.meet_item(connection, enrolment_id=enrolment, item_id=world.items["lexeme"], met_at=datetime(2026, 12, 1, 9, 30))


def test_a_card_is_found_by_its_item_and_direction(connection: Connection) -> None:
    world = make_world(connection)
    enrolment = enrol_learner(connection, world)
    word = world.items["lexeme"]
    assert memory.find_card(connection, enrolment_id=enrolment, item_id=word, key=memory.CardKey("recall")) is None

    memory.meet_item(connection, enrolment_id=enrolment, item_id=word, met_at=MET_AT)

    rows = {row["direction"]: row["card_id"] for row in card_rows(connection, enrolment, word)}
    assert memory.find_card(connection, enrolment_id=enrolment, item_id=word, key=memory.CardKey("recall")) == rows["recall"]
    assert memory.find_card(connection, enrolment_id=enrolment, item_id=word, key=memory.CardKey("spell")) is None


def test_a_card_made_after_a_moment_is_not_found_for_that_moment(connection: Connection) -> None:
    # An answer that is sent again finds the cards that were there when it was first given.
    world = make_world(connection)
    enrolment = enrol_learner(connection, world)
    word = world.items["lexeme"]
    memory.meet_item(connection, enrolment_id=enrolment, item_id=word, met_at=MET_AT)
    recall = memory.CardKey("recall")

    assert memory.find_card(connection, enrolment_id=enrolment, item_id=word, key=recall, made_by=MET_AT - timedelta(seconds=1)) is None
    assert memory.find_card(connection, enrolment_id=enrolment, item_id=word, key=recall, made_by=MET_AT) is not None
