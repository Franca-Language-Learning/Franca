"""Opaque keys for recall cards (franca.api.recall_keys, story E04-006, decision record 0010)."""

import re

from franca.api.course_types import ITEM_KEY_PATTERN
from franca.api.recall_keys import RecallKeys
from franca.platform import load_settings

ZAKJE = "fx:lexeme:zakje"
HALLO = "fx:lexeme:hallo"
LESSON = "fx:lesson:a1-u05-l03"
OTHER_LESSON = "fx:lesson:a1-u05-l02"


def recall_keys(secret: str | None = "s" * 32) -> RecallKeys:
    return RecallKeys.for_settings(load_settings({"FRANCA_SESSION_SECRET": secret} if secret else {}))


def test_a_recall_key_has_the_language_and_no_part_of_the_item_key() -> None:
    key = recall_keys().key_for(7, LESSON, ZAKJE)
    assert re.fullmatch(r"fx:recall:[a-z2-7]{26}", key)
    assert "zakje" not in key and "lexeme" not in key
    # It has the form of an item key, so that it fits where the contract has an item key.
    assert re.fullmatch(ITEM_KEY_PATTERN, key)


def test_a_recall_key_does_not_change_for_the_same_learner_lesson_and_item() -> None:
    assert recall_keys().key_for(7, LESSON, ZAKJE) == recall_keys().key_for(7, LESSON, ZAKJE)


def test_a_recall_key_differs_by_learner_lesson_item_and_secret() -> None:
    key = recall_keys().key_for(7, LESSON, ZAKJE)
    assert key != recall_keys().key_for(8, LESSON, ZAKJE)
    assert key != recall_keys().key_for(7, OTHER_LESSON, ZAKJE)
    assert key != recall_keys().key_for(7, LESSON, HALLO)
    assert key != recall_keys("t" * 32).key_for(7, LESSON, ZAKJE)


def test_the_fields_cannot_be_moved_from_one_to_another_to_give_the_same_key() -> None:
    # The fields are separated, so that a learner id and a lesson key cannot be run together into another pair.
    keys = recall_keys()
    assert keys.key_for(1, "fx:lesson:a1", ZAKJE) != keys.key_for(11, "fx:lesson:a1", ZAKJE)
    assert keys.key_for(7, LESSON, ZAKJE) != keys.key_for(7, ZAKJE, LESSON)


def test_without_a_session_secret_the_keys_are_random_for_the_life_of_the_service() -> None:
    # As with the media links, development without a secret gets a random key when the service starts.
    assert recall_keys(None).key_for(7, LESSON, ZAKJE) != recall_keys(None).key_for(7, LESSON, ZAKJE)


def test_the_server_finds_the_item_of_a_recall_key_among_the_lessons_items() -> None:
    keys = recall_keys()
    key = keys.key_for(7, LESSON, ZAKJE)
    assert keys.item_for(7, LESSON, key, [HALLO, ZAKJE]) == ZAKJE


def test_a_recall_key_of_another_learner_or_lesson_is_not_found() -> None:
    keys = recall_keys()
    assert keys.item_for(8, LESSON, keys.key_for(7, LESSON, ZAKJE), [ZAKJE]) is None
    assert keys.item_for(7, OTHER_LESSON, keys.key_for(7, LESSON, ZAKJE), [ZAKJE]) is None
    assert keys.item_for(7, LESSON, "fx:recall:" + "a" * 26, [ZAKJE]) is None


def test_a_key_that_is_not_a_recall_key_is_not_found() -> None:
    # A route that is given a key from the learner's device answers None with 404, so no key may raise an error here.
    keys = recall_keys()
    for given in ["", ZAKJE, "fx:recall:" + "é" * 26, "fx:recall:" + "a" * 1000]:
        assert keys.item_for(7, LESSON, given, [ZAKJE, HALLO]) is None
