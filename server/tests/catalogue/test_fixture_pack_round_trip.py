"""The fixture pack fx is loaded into the catalogue tables through the models and read back unchanged (story E04-001).

The loader in catalogue_fixture_pack.py is a test helper, not the importer (story E03-004). Its module docstring says
how the pack files and the rows read back are put in the same shape before they are compared.
"""

from collections.abc import Iterator
from typing import Any

import pytest
from catalogue_fixture_pack import FIXTURE, Loaded, expected_pack, load_pack, read_pack, read_yaml
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from franca.catalogue import Activity, Item, PackVersion

SECTIONS = [
    "pack",
    "course_config",
    "lexemes",
    "chunks",
    "grammar",
    "sounds",
    "scenarios",
    "nodes",
    "lessons",
    "can_dos",
    "media",
    "strings",
]


@pytest.fixture
def loaded(engine: Engine) -> Iterator[tuple[Engine, Loaded]]:
    with Session(engine) as session, session.begin():
        result = load_pack(session)
    yield engine, result


@pytest.fixture
def read_back(loaded: tuple[Engine, Loaded]) -> dict[str, Any]:
    engine, result = loaded
    with Session(engine) as session:
        return read_pack(session, result)


@pytest.mark.parametrize("section", SECTIONS)
def test_the_fixture_pack_is_read_back_unchanged(read_back: dict[str, Any], section: str) -> None:
    assert read_back[section] == expected_pack()[section]


def test_each_file_of_the_fixture_pack_is_compared() -> None:
    expected = expected_pack()
    counted = sum(len(expected[section]) for section in SECTIONS if section not in ("pack", "course_config", "strings"))
    yaml_files = [
        path for path in FIXTURE.rglob("*.yaml") if path.name not in ("pack.yaml", "course-config.yaml") and path.parent.name != "strings"
    ]
    assert counted == len(yaml_files)


def test_the_placeholder_nodes_are_the_nodes_the_lesson_names_outside_the_pack(loaded: tuple[Engine, Loaded]) -> None:
    _engine, result = loaded
    lesson = read_yaml(FIXTURE / "course" / "u05-l03.lesson.yaml")
    named = {lesson["recap_of"], *lesson["returns_in"], *(entry["taught_in"] for entry in lesson["exposure_only"])}
    assert result.placeholder_nodes == named


def test_the_loaded_version_is_active_and_its_activities_have_stable_item_keys(loaded: tuple[Engine, Loaded]) -> None:
    engine, result = loaded
    with Session(engine) as session:
        assert session.get_one(PackVersion, result.pack_version_id).status == "active"
        keys = session.scalars(select(Item.item_key).join(Activity, Activity.item_id == Item.item_id).order_by(Activity.position)).all()
        assert keys[0] == "fx:lesson:a1-u05-l03#listen-fixture"
        assert session.scalar(select(func.count()).select_from(Activity)) == len(keys) == 7


def test_a_change_to_the_tables_is_found_by_the_comparison(engine: Engine) -> None:
    # The comparison has to be able to fail. Rows can be changed while their version is importing.
    with Session(engine) as session, session.begin():
        result = load_pack(session, activate=False)
        activity = session.scalars(select(Activity).order_by(Activity.position)).first()
        assert activity is not None
        activity.prompt_en = "Changed"
    with Session(engine) as session:
        assert read_pack(session, result)["lessons"] != expected_pack()["lessons"]
