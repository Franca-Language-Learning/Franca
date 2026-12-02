"""Tests for the pack schemas (story E03-001).

Each file type in a language pack has a JSON Schema in contracts/pack. The made-up pack in packs/fixture has an example
of every file type, and every example has to pass its schema. The lists of allowed values in the schemas have to match
the CHECK constraints in contracts/db/schema.sql and the reference data in contracts/db/seed.sql, so that a file that
passes its schema can also be imported.
"""

import importlib.util
import re
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
import yaml
from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[3]
SCHEMAS = ROOT / "contracts" / "pack"
FIXTURE = ROOT / "packs" / "fixture"
DATABASE = (ROOT / "contracts" / "db" / "schema.sql").read_text(encoding="utf-8")
SEED = (ROOT / "contracts" / "db" / "seed.sql").read_text(encoding="utf-8")


def load_tool() -> ModuleType:
    """tools/validate_pack.py, which has the file types, the schema registry and the validator."""
    spec = importlib.util.spec_from_file_location("validate_pack", ROOT / "tools" / "validate_pack.py")
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    # Registered in sys.modules because dataclasses look up the module of a class. The two test files each load their
    # own copy.
    sys.modules["validate_pack"] = module
    spec.loader.exec_module(module)
    return module


validate_pack = load_tool()
FILE_TYPES = validate_pack.FILE_TYPES
load_schema = validate_pack.load_schema
validator = validate_pack.validator
schema_for = validate_pack.schema_for


def fixture_files() -> list[Path]:
    return sorted(path for path in FIXTURE.rglob("*.yaml"))


def errors(name: str, document: Any) -> set[tuple[str, str]]:
    """The place and the failed keyword of each error, for example ("pronunciations/0", "dependentRequired")."""
    found = set()
    for error in validator(name).iter_errors(document):
        for leaf in error.context or [error]:
            found.add(("/".join(map(str, leaf.absolute_path)), str(leaf.validator)))
        found.add(("/".join(map(str, error.absolute_path)), str(error.validator)))
    return found


def check_values(table: str, column: str) -> set[str]:
    """The values that a CHECK (column IN (...)) constraint of a table allows."""
    body = re.search(rf"CREATE TABLE {table} \((.*?)\n\) STRICT", DATABASE, re.DOTALL)
    assert body, f"table {table} is not in schema.sql"
    found = re.search(rf"\b{column}\s+TEXT[^\n]*?CHECK \((?:{column} IS NULL OR )?{column} IN \(([^)]*)\)", body.group(1), re.DOTALL)
    assert found, f"{table}.{column} has no CHECK ... IN (...) list"
    return set(re.findall(r"'([^']*)'", found.group(1)))


def seed_values(table: str) -> set[str]:
    """The keys (first column) of the reference data that contracts/db/seed.sql inserts into a table, from each of its
    INSERT statements for the table."""
    blocks = re.findall(rf"INSERT INTO {table} \([^)]*\) VALUES\n(.*?);\n", SEED, re.DOTALL)
    assert blocks, f"seed.sql inserts nothing into {table}"
    return {key for rows in blocks for key in re.findall(r"^\s*\('([^']*)'", rows, re.MULTILINE)}


def enum_at(schema: dict[str, Any], pointer: str) -> set[str]:
    node: Any = schema
    for part in pointer.strip("/").split("/"):
        node = node[part]
    values: list[str] = node["enum"]
    return set(values)


# --- the schemas themselves


@pytest.mark.parametrize("path", sorted(SCHEMAS.glob("*.schema.json")), ids=lambda path: path.name)
def test_each_schema_is_a_valid_json_schema_with_an_id(path: Path) -> None:
    schema = load_schema(path.name)
    Draft202012Validator.check_schema(schema)
    assert schema["$id"] == f"https://franca.local/spec/{path.name}"


# The file types that the acceptance criteria of E03-001 name, and the schema for each.
ACCEPTANCE = {
    "pack.yaml": "pack.schema.json",
    "lexicon": "lexeme.schema.json",
    "chunks": "chunk.schema.json",
    "grammar": "grammar-point.schema.json",
    "sounds": "sound.schema.json",
    "scenarios": "scenario.schema.json",
    "course": "course-node.schema.json",
    "media refs": "media.schema.json",
    "strings": "strings.schema.json",
}


@pytest.mark.parametrize(("file_type", "schema"), ACCEPTANCE.items())
def test_each_file_type_in_the_acceptance_criteria_has_a_schema_that_is_used(file_type: str, schema: str) -> None:
    assert (SCHEMAS / schema).is_file(), file_type
    assert schema in {used for _pattern, used in FILE_TYPES}, file_type


# --- the fixture pack


@pytest.mark.parametrize("path", fixture_files(), ids=lambda path: str(path.relative_to(FIXTURE)))
def test_each_fixture_file_passes_its_schema(path: Path) -> None:
    relative = str(path.relative_to(FIXTURE))
    schema = schema_for(relative)
    assert schema, f"{relative} is not a known pack file type"
    assert errors(schema, yaml.safe_load(path.read_text(encoding="utf-8"))) == set()


def test_the_fixture_pack_has_an_example_of_every_file_type() -> None:
    used = {schema_for(str(path.relative_to(FIXTURE))) for path in fixture_files()}
    assert used == {schema for _pattern, schema in FILE_TYPES}


# --- mistakes the schemas catch


def fixture(relative: str) -> Any:
    return yaml.safe_load((FIXTURE / relative).read_text(encoding="utf-8"))


def without(document: dict[str, Any], key: str) -> dict[str, Any]:
    return {name: value for name, value in document.items() if name != key}


def test_an_unknown_field_is_refused() -> None:
    lexeme = fixture("lexicon/zakje.yaml") | {"colour": "blue"}
    assert ("", "additionalProperties") in errors("lexeme.schema.json", lexeme)


def test_a_key_with_capital_letters_is_refused() -> None:
    chunk = fixture("chunks/nodig-hebben.yaml") | {"key": "fx:chunk:Nodig-Hebben"}
    assert ("key", "pattern") in errors("chunk.schema.json", chunk)


def test_a_key_too_long_for_a_suffix_is_refused() -> None:
    lexeme = fixture("lexicon/zakje.yaml") | {"key": "fx:lexeme:" + "a" * 130}
    assert ("key", "maxLength") in errors("lexeme.schema.json", lexeme)


def test_a_level_that_does_not_exist_is_refused() -> None:
    grammar = fixture("grammar/niet-geen.yaml") | {"level": "a3"}
    assert ("level", "enum") in errors("grammar-point.schema.json", grammar)


def test_a_pack_needs_a_version_of_three_numbers() -> None:
    pack = fixture("pack.yaml")
    assert ("", "required") in errors("pack.schema.json", without(pack, "version"))
    assert ("version", "pattern") in errors("pack.schema.json", pack | {"version": "1.0"})


def test_a_goal_that_the_app_does_not_have_is_refused() -> None:
    pack = fixture("pack.yaml")
    pack["goals"][0]["key"] = "daily_life"
    assert ("goals/0/key", "enum") in errors("pack.schema.json", pack)
    node = fixture("course/a1-u05.node.yaml") | {"goals": {"daily_life": 1}}
    assert ("goals", "enum") in errors("course-node.schema.json", node)


def test_an_exam_date_that_is_not_a_date_is_refused() -> None:
    pack = fixture("pack.yaml")
    pack["exams"][0]["checked_on"] = "last tuesday"
    assert ("exams/0/checked_on", "pattern") in errors("pack.schema.json", pack)


def test_an_exam_date_that_is_not_on_the_calendar_is_refused() -> None:
    pack = fixture("pack.yaml")
    pack["exams"][0]["checked_on"] = "2026-13-45"
    assert ("exams/0/checked_on", "format") in errors("pack.schema.json", pack)


def test_an_exam_address_that_is_not_a_web_address_is_refused() -> None:
    pack = fixture("pack.yaml")
    pack["exams"][0]["url"] = "https://exa mple.org/"
    assert ("exams/0/url", "pattern") in errors("pack.schema.json", pack)


def test_the_definite_articles_are_one_word_for_each_gender_of_the_lexicon() -> None:
    # Story E03-009. The genders are written as the Gender values of lexicon files.
    pack = fixture("pack.yaml")
    assert pack["definite_articles"] == {"by_gender": {"Com": "fa", "Neut": "fo"}, "plural": "fa"}
    assert errors("pack.schema.json", pack | {"definite_articles": {"by_gender": {"Com": "fa"}}}) == set()
    assert ("definite_articles/by_gender/Com", "pattern") in errors(
        "pack.schema.json", pack | {"definite_articles": {"by_gender": {"Com": "f a"}}}
    )
    assert ("definite_articles/plural", "minLength") in errors(
        "pack.schema.json", pack | {"definite_articles": {"by_gender": {"Com": "fa"}, "plural": ""}}
    )
    assert ("definite_articles/by_gender", "pattern") in errors(
        "pack.schema.json", pack | {"definite_articles": {"by_gender": {"com": "fa"}}}
    )
    assert ("definite_articles", "required") in errors("pack.schema.json", pack | {"definite_articles": {"plural": "fa"}})
    assert ("definite_articles/by_gender", "minProperties") in errors("pack.schema.json", pack | {"definite_articles": {"by_gender": {}}})


def test_the_same_confusable_pair_twice_is_refused() -> None:
    pack = fixture("pack.yaml")
    pack["confusable_pairs"].append(pack["confusable_pairs"][0])
    assert ("confusable_pairs", "uniqueItems") in errors("pack.schema.json", pack)


def test_a_media_file_needs_a_full_sha256_and_a_licence_from_the_list() -> None:
    media = fixture("media/fixture-greeting.yaml")
    assert ("sha256", "pattern") in errors("media.schema.json", media | {"sha256": "abc123"})
    assert ("", "required") in errors("media.schema.json", without(media, "licence"))
    assert ("licence", "enum") in errors("media.schema.json", media | {"licence": "all-rights-mine"})


def test_a_file_under_a_private_licence_is_kept_private() -> None:
    media = fixture("media/fixture-greeting.yaml") | {"licence": "owned-copy", "rights_scope": "shareable"}
    assert ("rights_scope", "const") in errors("media.schema.json", media)


def test_the_private_licences_are_the_ones_the_database_does_not_share() -> None:
    rows = re.search(r"INSERT INTO catalogue_licence \([^)]*\) VALUES\n(.*?);\n", SEED, re.DOTALL)
    assert rows
    not_shareable = set(re.findall(r"^\s*\('([^']*)'.*, 0\),?$", rows.group(1), re.MULTILINE))
    rule = load_schema("media.schema.json")["allOf"][1]
    assert set(rule["if"]["properties"]["licence"]["enum"]) == not_shareable


def test_a_picture_can_have_a_content_note_from_the_list() -> None:
    # The pack builder leaves pictures with this note out of builds until story E16-018 (decision record 0009).
    picture = fixture("media/fixture-bag-picture.yaml")
    assert errors("media.schema.json", picture | {"content_note": "nudity"}) == set()
    assert ("content_note", "enum") in errors("media.schema.json", picture | {"content_note": "something-else"})
    assert ("content_note", "enum") in errors("media.schema.json", picture | {"content_note": ""})


def test_a_rule_example_can_have_a_focus_with_a_start_and_an_end() -> None:
    # The focus is in Unicode code points of the example's tl text (story E03-008). That it lies inside the text, with
    # the start before the end, is checked by the pack builder, because a schema cannot compare two values.
    point = fixture("grammar/niet-geen.yaml")
    assert point["rules"][0]["examples"][0]["focus"] == {"start": 21, "end": 25}
    assert errors("grammar-point.schema.json", point) == set()
    example = point["rules"][0]["examples"][0]
    place = "rules/0/examples/0/focus"
    for focus, keyword in [
        ({"start": 21}, "required"),
        ({"start": -1, "end": 25}, "minimum"),
        ({"start": 0, "end": 0}, "minimum"),
        ({"start": 1.5, "end": 25}, "type"),
        ({"start": 21, "end": 25, "length": 4}, "additionalProperties"),
    ]:
        example["focus"] = focus
        assert any(found[0].startswith(place) and found[1] == keyword for found in errors("grammar-point.schema.json", point)), focus


def test_a_picture_has_no_transcript() -> None:
    picture = fixture("media/fixture-bag-picture.yaml") | {"transcript": [{"start_ms": 0, "end_ms": 1, "text_tl": "x"}]}
    assert ("", "not") in errors("media.schema.json", picture)


def test_a_negative_start_time_is_refused() -> None:
    media = fixture("media/fixture-greeting.yaml")
    media["transcript"][0]["start_ms"] = -1
    assert ("transcript/0/start_ms", "minimum") in errors("media.schema.json", media)


def test_a_recorded_pronunciation_names_its_speaker() -> None:
    lexeme = fixture("lexicon/zakje.yaml") | {"pronunciations": [{"variety": "fx-north", "media": "a" * 64}]}
    assert ("pronunciations/0", "dependentRequired") in errors("lexeme.schema.json", lexeme)


def test_a_pronunciation_has_a_transcription_or_a_recording() -> None:
    lexeme = fixture("lexicon/zakje.yaml") | {"pronunciations": [{"variety": "fx-north"}]}
    assert ("pronunciations/0", "anyOf") in errors("lexeme.schema.json", lexeme)


def test_a_form_that_does_not_exist_has_no_spelling() -> None:
    verb = fixture("lexicon/hebben.yaml") | {"forms": [{"cell": "imperative", "nonexistent": True, "form": "fixture"}]}
    assert ("forms/0", "not") in errors("lexeme.schema.json", verb)


def test_verb_details_are_for_verbs_only() -> None:
    noun = fixture("lexicon/zakje.yaml") | {"verb": fixture("lexicon/hebben.yaml")["verb"]}
    assert ("", "not") in errors("lexeme.schema.json", noun)


def test_a_checker_rule_with_a_misspelt_field_is_refused() -> None:
    grammar = fixture("grammar/niet-geen.yaml")
    grammar["checker_rules"][0]["stpe"] = "ng-1"
    assert ("checker_rules/0", "additionalProperties") in errors("grammar-point.schema.json", grammar)


def test_a_checker_rule_names_an_error_type_from_the_list() -> None:
    grammar = fixture("grammar/niet-geen.yaml")
    grammar["checker_rules"][0]["error_type"] = "negation_choice"
    assert ("checker_rules/0/error_type", "enum") in errors("grammar-point.schema.json", grammar)


def test_a_sound_has_its_transcription_and_a_contrast_has_its_pairs() -> None:
    sound = fixture("sounds/ui.yaml")
    assert ("", "required") in errors("sound.schema.json", without(sound, "ipa"))
    contrast = fixture("sounds/ui-uu.yaml")
    assert ("", "required") in errors("sound.schema.json", without(contrast, "minimal_pairs"))
    assert ("", "unevaluatedProperties") in errors("sound.schema.json", contrast | {"ipa": "y"})


def test_a_lesson_node_is_written_as_a_lesson_file_not_a_node_file() -> None:
    node = fixture("course/a1-u05.node.yaml") | {"type": "lesson"}
    assert ("type", "enum") in errors("course-node.schema.json", node)


def test_a_node_key_names_the_type_of_the_node() -> None:
    node = fixture("course/a1-u05.node.yaml") | {"key": "fx:level:a1-u05"}
    assert ("key", "pattern") in errors("course-node.schema.json", node)


def test_a_level_has_no_parent_and_other_nodes_have_one() -> None:
    level = fixture("course/a1.node.yaml") | {"parent": "fx:level:a2"}
    assert ("", "not") in errors("course-node.schema.json", level)
    unit = without(fixture("course/a1-u05.node.yaml"), "parent")
    assert ("", "required") in errors("course-node.schema.json", unit)


def test_module_fields_are_for_domain_modules_only() -> None:
    unit = fixture("course/a1-u05.node.yaml") | {"module": {"terminology_from": "a2", "tasks_from": "b1"}}
    assert ("", "not") in errors("course-node.schema.json", unit)
    module = fixture("course/a1-u05.node.yaml") | {"key": "fx:module:health", "type": "module"}
    assert ("", "required") in errors("course-node.schema.json", module)


def test_a_can_do_component_that_does_not_exist_is_refused() -> None:
    can_do = fixture("course/a1-shop.can-do.yaml")
    can_do["components"]["charm"] = [{"item": "fx:lexeme:zakje"}]
    assert ("components", "enum") in errors("can-do.schema.json", can_do)


def test_a_scenario_slot_needs_both_its_node_and_its_number() -> None:
    scenario = fixture("scenarios/at-the-fixture-shop.yaml") | {"slot": {"node": "fx:unit:a1-u05"}}
    assert ("slot", "required") in errors("scenario.schema.json", scenario)


def test_a_scenario_is_not_written_in_a_vulgar_register() -> None:
    scenario = fixture("scenarios/at-the-fixture-shop.yaml") | {"register": "vulgar"}
    assert ("register", "enum") in errors("scenario.schema.json", scenario)


def test_an_interface_string_key_has_the_database_form() -> None:
    strings = fixture("strings/ui.yaml")
    strings["strings"]["Not A Key"] = "Fixture"
    assert ("strings", "pattern") in errors("strings.schema.json", strings)


def test_an_element_name_is_for_an_element_the_app_has() -> None:
    strings = fixture("strings/ui.yaml")
    strings["element_names"]["warm_up"] = "Fixture"
    assert ("element_names", "enum") in errors("strings.schema.json", strings)


def test_an_empty_strings_file_is_refused() -> None:
    assert ("", "minProperties") in errors("strings.schema.json", {})


# --- the schemas and the database agree


COMMON = load_schema("common.schema.json")["$defs"]


@pytest.mark.parametrize(
    ("definition", "table", "column"),
    [
        ("level", "catalogue_lexeme_v", "level"),
        ("register", "catalogue_sense_v", "register"),
        ("review_status", "catalogue_lexeme_v", "review_status"),
        ("upos", "catalogue_lexeme_v", "upos"),
        ("mime", "catalogue_media_asset", "mime"),
        ("rights_scope", "catalogue_media_asset", "rights_scope"),
    ],
)
def test_shared_lists_match_the_database(definition: str, table: str, column: str) -> None:
    assert set(COMMON[definition]["enum"]) == check_values(table, column)


@pytest.mark.parametrize(
    ("definition", "table"),
    [
        ("licence", "catalogue_licence"),
        ("goal_key", "study_goal"),
        ("ui_element", "catalogue_ui_element"),
        ("error_type", "catalogue_error_type"),
    ],
)
def test_shared_lists_match_the_reference_data(definition: str, table: str) -> None:
    assert set(COMMON[definition]["enum"]) == seed_values(table)


@pytest.mark.parametrize(
    ("schema", "pointer", "table", "column"),
    [
        ("grammar-point.schema.json", "/$defs/explanation/properties/depth", "catalogue_explanation_v", "depth"),
        ("grammar-point.schema.json", "/$defs/explanation/properties/section", "catalogue_explanation_v", "section"),
        ("grammar-point.schema.json", "/$defs/rule/properties/type", "catalogue_rule_v", "rule_type"),
        ("course-node.schema.json", "/properties/type", "catalogue_course_node_v", "node_type"),
        ("can-do.schema.json", "/properties/activity", "catalogue_can_do_v", "activity"),
        ("can-do.schema.json", "/$defs/component", "catalogue_can_do_component_v", "component"),
        ("scenario.schema.json", "/properties/register", "catalogue_scenario_v", "register"),
        ("pack.schema.json", "/properties/direction", "catalogue_pack", "direction"),
        ("pack.schema.json", "/$defs/speaker/properties/voice", "catalogue_speaker_v", "voice_kind"),
        ("lexeme.schema.json", "/$defs/verb/properties/subject", "catalogue_verb_v", "subject"),
        ("sound.schema.json", "/$defs/recording/properties/side", "catalogue_minimal_pair_audio_v", "side"),
        ("lesson.schema.json", "/properties/role", "catalogue_course_node_v", "lesson_role"),
        ("lesson.schema.json", "/$defs/activity/properties/step", "catalogue_activity_v", "step"),
    ],
)
def test_lists_in_the_file_schemas_match_the_database(schema: str, pointer: str, table: str, column: str) -> None:
    # The course-node schema has no lesson: lessons are lesson files.
    allowed = check_values(table, column) - ({"lesson"} if column == "node_type" else set())
    assert enum_at(load_schema(schema), pointer) == allowed


# --- the lesson file for M1 (decision record 0004): activities, accepted answers, help rungs and answer tests

LESSON = "course/u05-l03.lesson.yaml"


def lesson_with_activity(**fields: Any) -> dict[str, Any]:
    """The fixture lesson with fields changed in its practise activity (fill-gap)."""
    lesson = fixture(LESSON)
    activity = next(a for a in lesson["activities"] if a["id"] == "fill-gap")
    activity.update(fields)
    return lesson


def test_lesson_lists_match_the_reference_data() -> None:
    schema = load_schema("lesson.schema.json")
    assert enum_at(schema, "/$defs/activity/properties/type") == seed_values("catalogue_activity_type")
    assert enum_at(schema, "/$defs/answer_test/properties/error_type") == seed_values("catalogue_error_type")


def test_the_fixture_lesson_has_an_example_of_each_m1_activity_kind() -> None:
    activities = fixture(LESSON)["activities"]
    kinds = {a["type"] for a in activities}
    assert {"rule_card", "cloze", "structured_input", "retrieval_card"} <= kinds
    assert any("answers" in a and "answer_tests" in a for a in activities)


def test_a_lesson_title_is_bilingual_or_in_the_target_language() -> None:
    assert errors("lesson.schema.json", fixture(LESSON) | {"title": "Fixture title"}) == set()
    assert ("title", "oneOf") in errors("lesson.schema.json", fixture(LESSON) | {"title": {"tl": "Fixture title"}})


def test_a_lesson_belongs_to_a_unit_not_to_another_lesson() -> None:
    assert ("unit", "pattern") in errors("lesson.schema.json", fixture(LESSON) | {"unit": "fx:lesson:a1-u05-l02"})


def test_an_activity_type_that_the_app_does_not_have_is_refused() -> None:
    assert ("activities/2/type", "enum") in errors("lesson.schema.json", lesson_with_activity(type="karaoke"))


def test_an_accepted_answer_has_text() -> None:
    lesson = lesson_with_activity(answers=[{"slot": 0, "accepted": [{"text": ""}]}])
    assert ("activities/2/answers/0/accepted/0/text", "minLength") in errors("lesson.schema.json", lesson)


def test_a_gap_has_at_least_one_accepted_answer() -> None:
    lesson = lesson_with_activity(answers=[{"slot": 0, "accepted": []}])
    assert ("activities/2/answers/0/accepted", "minItems") in errors("lesson.schema.json", lesson)


def test_a_step_on_the_help_path_names_its_outcome() -> None:
    lesson = lesson_with_activity(answers=[{"slot": 0, "accepted": [{"text": "fixture"}], "steps": [{"step": "ng-1"}]}])
    assert ("activities/2/answers/0/steps/0", "required") in errors("lesson.schema.json", lesson)


def test_a_hint_is_written_in_english() -> None:
    lesson = lesson_with_activity(answers=[{"slot": 0, "accepted": [{"text": "fixture"}], "hint": {"tl": "Fixture tip"}}])
    assert ("activities/2/answers/0/hint", "required") in errors("lesson.schema.json", lesson)


def test_a_choice_has_two_options_at_least() -> None:
    lesson = lesson_with_activity(options=[{"tl": "Fixture option.", "correct": True}])
    assert ("activities/2/options", "minItems") in errors("lesson.schema.json", lesson)


def test_a_segment_is_text_or_a_gap() -> None:
    lesson = lesson_with_activity(segments=[{"text": "Fixture", "slot": 0}])
    assert ("activities/2/segments/0", "oneOf") in errors("lesson.schema.json", lesson)


def test_an_answer_test_expects_a_known_verdict() -> None:
    lesson = lesson_with_activity(answer_tests=[{"text": "fixture", "expect": "maybe"}])
    assert ("activities/2/answer_tests/0/expect", "enum") in errors("lesson.schema.json", lesson)


def test_a_rule_card_names_its_grammar_point() -> None:
    lesson = fixture(LESSON)
    card = next(a for a in lesson["activities"] if a["type"] == "rule_card")
    del card["grammar"]
    index = lesson["activities"].index(card)
    assert (f"activities/{index}", "required") in errors("lesson.schema.json", lesson)


def test_an_unknown_activity_field_is_refused() -> None:
    assert ("activities/2", "additionalProperties") in errors("lesson.schema.json", lesson_with_activity(colour="blue"))


def test_a_recording_names_its_variant_and_speakers() -> None:
    lesson = fixture(LESSON)
    listening = next(a for a in lesson["activities"] if a["step"] == "input")
    assert listening["variant"] == "recording" and listening["speakers"]
    listening["variant"] = "podcast"
    listening["speakers"] = ["Speaker One"]
    found = errors("lesson.schema.json", lesson)
    assert ("activities/0/variant", "enum") in found
    assert ("activities/0/speakers/0", "pattern") in found


def test_a_typed_sentence_has_its_english_and_a_choice_has_its_help() -> None:
    activities = {a["id"]: a for a in fixture(LESSON)["activities"]}
    assert activities["fill-gap"]["en"] and activities["choose-sentence"]["help"]["hint"]
    lesson = lesson_with_activity(help={"hint": {"tl": "Fixture tip"}})
    assert ("activities/2/help/hint", "required") in errors("lesson.schema.json", lesson)


def test_an_activity_id_is_a_slug_that_fits_in_a_path() -> None:
    for bad in ("-x", "x" * 61):
        assert ("activities/2/id", "pattern") in errors("lesson.schema.json", lesson_with_activity(id=bad)) or (
            "activities/2/id",
            "maxLength",
        ) in errors("lesson.schema.json", lesson_with_activity(id=bad))
