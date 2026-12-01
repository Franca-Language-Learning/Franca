"""The fixture pack fx is loaded into the catalogue tables through the models and read back unchanged (story E04-001).

The loader in catalogue_fixture_pack.py is a test helper, not the importer (story E03-004). Its module docstring says
how the pack files and the rows read back are put in the same shape before they are compared.
"""

import shutil
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import catalogue_fixture_pack
import pytest
import yaml
from catalogue_fixture_pack import FIXTURE, Loaded, expected_pack, load_pack, pack_file, read_pack, read_yaml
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


def test_the_rule_card_html_from_the_pack_file_is_read_back(read_back: dict[str, Any]) -> None:
    # The HTML is not in the YAML files. It is written by the pack builder (decision record 0009), so it can be read
    # back only when the loader takes the documents from the pack file.
    point = read_back["grammar"]["fx:grammar:niet-geen"]
    assert point["explanations"][0]["body_en_html"] == "<p>Fixture explanation in <strong>Markdown</strong>.</p>\n"
    assert "body_tl_html" not in point["explanations"][0]
    assert point["explanations"][1]["body_tl_html"] == "<p>Fixture list in the target language.</p>\n"
    assert point["rules"][0]["why_en_html"] == "<p>Fixture reason.</p>\n"


def without_html(node: Any) -> Any:
    """The document without the _html fields that the pack builder adds beside the Markdown fields."""
    if isinstance(node, dict):
        return {key: without_html(value) for key, value in node.items() if not key.endswith("_html")}
    if isinstance(node, list):
        return [without_html(value) for value in node]
    return node


def test_the_pack_file_has_the_yaml_files_with_the_html_added_and_the_answer_tests_left_out() -> None:
    # The round trip compares the tables with the pack file, so a field that the pack builder lost would not be found
    # there. It is found here, by comparing the pack file with the YAML files.
    documents = pack_file(FIXTURE)
    paths = sorted(path.relative_to(FIXTURE).as_posix() for path in FIXTURE.rglob("*.yaml"))
    assert sorted(documents.documents) == paths
    for path in paths:
        source = read_yaml(FIXTURE / path)
        if path.endswith(".lesson.yaml"):
            source["activities"] = [{k: v for k, v in activity.items() if k != "answer_tests"} for activity in source["activities"]]
        assert without_html(documents.file(path)) == source, path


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


def test_the_placeholder_items_are_named_in_the_fixture_lesson_and_nowhere_else(loaded: tuple[Engine, Loaded]) -> None:
    # A key that a fixture file names and the pack does not define gets a placeholder item. The fixture lesson is the
    # one file allowed to name such keys (packs/CLAUDE.md), so a dangling key in another file fails here.
    _engine, result = loaded
    lesson = FIXTURE / "course" / "u05-l03.lesson.yaml"
    others = [path.read_text(encoding="utf-8") for path in FIXTURE.rglob("*.yaml") if path != lesson]
    assert result.placeholder_items
    for key in result.placeholder_items:
        assert key in lesson.read_text(encoding="utf-8"), key
        assert not any(key in text for text in others), key


def test_a_field_with_a_column_of_its_own_is_not_accepted_into_the_payload(engine: Engine, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(catalogue_fixture_pack, "ACTIVITY_COLUMNS", catalogue_fixture_pack.ACTIVITY_COLUMNS - {"prompt"})
    with Session(engine) as session, pytest.raises(AssertionError, match="prompt"):
        load_pack(session)


def edit_yaml(path: Path, change: Any) -> None:
    document = read_yaml(path)
    change(document)
    path.write_text(yaml.safe_dump(document, allow_unicode=True, sort_keys=False), encoding="utf-8")


@pytest.fixture
def pack_with_other_values(tmp_path: Path) -> Path:
    """A copy of the fixture pack with a value other than the default in the fields that the fixture holds at their
    default only, so that a loader that leaves one of them out fails the round trip."""
    folder = tmp_path / "fixture"
    shutil.copytree(FIXTURE, folder)

    def listening(config: dict[str, Any]) -> None:
        config["listening"]["a1"] |= {"slower_speed": False, "transliteration_listen": True}

    def verb(lexeme: dict[str, Any]) -> None:
        lexeme["verb"]["subject"] = "third_person"

    def course_word(lexeme: dict[str, Any]) -> None:
        lexeme["added_for_course"] = True

    def second_gap(lesson: dict[str, Any]) -> None:
        activity = next(a for a in lesson["activities"] if a["id"] == "fill-gap")
        activity["segments"] += [{"slot": 1}, {"text": " fixture text after the second gap."}]
        activity["answers"].append({"slot": 1, "accepted": [{"text": "fixture second answer", "preferred": True}]})

    edit_yaml(folder / "course-config.yaml", listening)
    edit_yaml(folder / "lexicon" / "hebben.yaml", verb)
    edit_yaml(folder / "lexicon" / "hallo.yaml", course_word)
    edit_yaml(folder / "course" / "u05-l03.lesson.yaml", second_gap)
    return folder


def test_values_other_than_the_defaults_are_read_back_unchanged(engine: Engine, pack_with_other_values: Path) -> None:
    with Session(engine) as session, session.begin():
        result = load_pack(session, pack_with_other_values)
    with Session(engine) as session:
        read_back = read_pack(session, result)
    assert read_back == expected_pack(pack_with_other_values)
    assert read_back["course_config"]["listening"]["a1"]["slower_speed"] is False
    assert read_back["course_config"]["listening"]["a1"]["transliteration_listen"] is True
    assert read_back["lexemes"]["fx:lexeme:hebben"]["verb"]["subject"] == "third_person"
    assert read_back["lexemes"]["fx:lexeme:hallo"]["added_for_course"] is True
    gaps = next(a for a in read_back["lessons"]["fx:lesson:a1-u05-l03"]["activities"] if a["id"] == "fill-gap")["answers"]
    assert [gap.get("slot", 0) for gap in gaps] == [0, 1]
