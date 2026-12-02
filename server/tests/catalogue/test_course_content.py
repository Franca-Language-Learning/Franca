"""Reading the active version of a pack for the course routes (story E04-002): the course of a language and the labels
of items of each kind, and the other forms of an activity, with the other article of a noun (stories E06-012 and
E03-009)."""

import shutil
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
import yaml
from catalogue_fixture_pack import FIXTURE, load_pack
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

    assert {"zakje", "zakjes"} <= course.other_forms(activity_id(session, "fill-gap"))
    assert course.other_forms(activity_id(session, "market-role-play")) == {"iets nodig hebben"}
    assert course.other_forms(activity_id(session, "rule-card")) == set()


def test_the_other_forms_of_a_noun_have_the_article_of_the_other_gender(session: Session) -> None:
    """Story E03-009: zakje is neuter (fo zakje) and its plural takes the plural article (fa zakjes), in the articles of
    the fx pack. The other article is a form on its own, for a gap with the article alone, and with the noun, for a gap
    with the article and the noun. fo is not a form on its own, because it is the article of zakje."""
    course = open_course(session, "fx")
    assert course is not None

    assert course.other_forms(activity_id(session, "fill-gap")) == {"zakje", "zakjes", "fa", "fa zakje", "fo zakjes"}
    assert course.gender_articles() == {"fa", "fo"}


def load_copy(engine: Engine, tmp_path: Path, change: Callable[[Path], None]) -> Session:
    """A session on a copy of the fixture pack with one change, loaded as the active version."""
    folder = tmp_path / "pack"
    shutil.copytree(FIXTURE, folder)
    change(folder)
    with Session(engine) as loading, loading.begin():
        load_pack(loading, folder)
    return Session(engine)


def edit_yaml(path: Path, change: Callable[[dict[str, Any]], None]) -> None:
    document = yaml.safe_load(path.read_text(encoding="utf-8"))
    change(document)
    path.write_text(yaml.safe_dump(document, allow_unicode=True, sort_keys=False), encoding="utf-8")


def test_a_noun_of_both_genders_has_no_other_article_in_the_singular(engine: Engine, tmp_path: Path) -> None:
    def both(folder: Path) -> None:
        edit_yaml(folder / "lexicon" / "zakje.yaml", lambda lexeme: lexeme["features"].update(Gender=["Com", "Neut"]))

    with load_copy(engine, tmp_path, both) as session:
        course = open_course(session, "fx")
        assert course is not None
        # Neither article is a wrong form on its own or with the lemma. fo zakjes is wrong, because the plural takes fa.
        assert course.other_forms(activity_id(session, "fill-gap")) == {"zakje", "zakjes", "fo zakjes"}


def test_a_noun_with_no_gender_has_no_article_forms(engine: Engine, tmp_path: Path) -> None:
    def no_gender(folder: Path) -> None:
        edit_yaml(folder / "lexicon" / "zakje.yaml", lambda lexeme: lexeme.pop("features"))

    with load_copy(engine, tmp_path, no_gender) as session:
        course = open_course(session, "fx")
        assert course is not None
        assert course.other_forms(activity_id(session, "fill-gap")) == {"zakje", "zakjes"}


def test_a_pack_with_no_articles_has_no_article_forms(engine: Engine, tmp_path: Path) -> None:
    def no_articles(folder: Path) -> None:
        edit_yaml(folder / "pack.yaml", lambda manifest: manifest.pop("definite_articles"))

    with load_copy(engine, tmp_path, no_articles) as session:
        course = open_course(session, "fx")
        assert course is not None
        assert course.other_forms(activity_id(session, "fill-gap")) == {"zakje", "zakjes"}
        assert course.gender_articles() == frozenset()


def test_the_other_forms_of_a_verb_include_each_variant_and_each_variety(session: Session) -> None:
    course = open_course(session, "fx")
    assert course is not None
    hebben = course.item_id("fx:lexeme:hebben")
    assert hebben is not None

    assert course.forms_of([hebben]) == {"hebben", "had", "hadde"}
    assert course.forms_of([]) == set()
