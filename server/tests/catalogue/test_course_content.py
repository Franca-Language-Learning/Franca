"""Reading the active version of a pack for the course routes (story E04-002): the course of a language and the labels
of items of each kind."""

from collections.abc import Iterator

import pytest
from catalogue_fixture_pack import load_pack
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from franca.catalogue import Item, ItemLabel, open_course


@pytest.fixture
def session(engine: Engine) -> Iterator[Session]:
    with Session(engine) as loading, loading.begin():
        load_pack(loading)
    with Session(engine) as session:
        yield session


def label_of(session: Session, key: str) -> ItemLabel | None:
    course = open_course(session, "fx")
    assert course is not None
    item_id = course.item_id(key)
    assert item_id is not None, key
    return course.labels([item_id]).get(item_id)


@pytest.mark.parametrize(
    ("key", "kind", "tl", "en"),
    [
        ("fx:lexeme:zakje", "lexeme", "zakje", "small bag"),
        ("fx:lexeme:zakje#1", "sense", "zakje", "small bag"),
        ("fx:chunk:nodig-hebben", "chunk", None, None),
        ("fx:grammar:niet-geen", "grammar_point", None, None),
        ("fx:grammar:niet-geen-rule", "rule", "Fixture beslisregel", "Fixture decision rule"),
        ("fx:grammar:niet-geen-rule#ng-1", "rule_step", "Fixture vraag?", "Is there a noun with no article or with een?"),
        ("fx:grammar:niet-geen-rule#ng-2", "rule_step", "Fixture second question?", "Fixture second question?"),
        ("fx:sound:ui", "sound", "œy", "the fixture ui sound"),
        ("fx:contrast:ui-uu", "sound_contrast", "œy / y", "the fixture ui sound / the fixture uu sound"),
        ("fx:can-do:a1-shop", "can_do", "Fixture descriptor.", "Can ask for things in a shop and say how many."),
        ("fx:unit:a1-u05", "course_node", "Fixture boodschappen", "Fixture shopping"),
        ("fx:scenario:at-the-fixture-shop", "scenario", "Fixture in de winkel", "At the fixture shop"),
    ],
)
def test_each_kind_of_item_has_a_label(session: Session, key: str, kind: str, tl: str | None, en: str | None) -> None:
    label = label_of(session, key)
    assert label is not None
    assert (label.key, label.kind) == (key, kind)
    if tl is not None:
        assert (label.tl, label.en) == (tl, en)


def test_an_activity_and_an_item_the_pack_does_not_describe_have_no_label(session: Session) -> None:
    assert label_of(session, "fx:lesson:a1-u05-l03#fill-gap") is None
    assert label_of(session, "fx:lexeme:boterham") is None


def test_a_language_with_no_active_version_has_no_course(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        load_pack(session, activate=False)
    with Session(engine) as session:
        assert open_course(session, "fx") is None
        assert open_course(session, "xx") is None
        assert session.scalar(select(Item.item_id).limit(1)) is not None


def activity_id(session: Session, name: str) -> int:
    course = open_course(session, "fx")
    assert course is not None
    found = course.item_id(f"fx:lesson:a1-u05-l03#{name}")
    assert found is not None
    return found


def test_the_other_forms_of_an_activity_are_the_lemmas_texts_and_forms_of_its_words_and_chunks(session: Session) -> None:
    """Story E06-012: the forms that the answer checker is given in a lesson run, as the pack builder gives them in the
    answer tests. fill-gap uses the noun zakje, with its plural, and items the pack does not describe. market-role-play
    uses the chunk nodig-hebben. A form that does not exist (hebben has no imperative) is not a form."""
    course = open_course(session, "fx")
    assert course is not None

    assert course.other_forms(activity_id(session, "fill-gap")) == {"zakje", "zakjes"}
    assert course.other_forms(activity_id(session, "market-role-play")) == {"iets nodig hebben"}
    assert course.other_forms(activity_id(session, "rule-card")) == set()


def test_the_other_forms_of_a_verb_include_each_variant_and_each_variety(session: Session) -> None:
    course = open_course(session, "fx")
    assert course is not None
    hebben = course.item_id("fx:lexeme:hebben")
    assert hebben is not None

    assert course.forms_of([hebben]) == {"hebben", "had", "hadde"}
    assert course.forms_of([]) == set()
