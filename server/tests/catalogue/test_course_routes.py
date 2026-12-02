"""The course tree, the unit overview and the lesson, served from the active pack version (story E04-002).

The fixture pack fx is built with the pack builder (story E03-002), and the documents of the pack file are loaded into
the catalogue tables through the models with the loader in catalogue_fixture_pack.py. That loader is a test helper. The
importer is story E03-004.
"""

import json
import shutil
import statistics
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
import yaml
from catalogue_fixture_pack import FIXTURE, Loaded, load_pack
from fastapi.testclient import TestClient
from jsonschema import Draft202012Validator
from referencing import Registry, Resource
from sqlalchemy import Engine, select, text
from sqlalchemy.orm import Session

from api_calls import LEARNER_EMAIL, client_for, sign_in, signed_in_client
from franca import catalogue
from franca.api import create_app
from franca.api.media_links import MediaLinks
from franca.api.recall_keys import RecallKeys
from franca.api.reviews import ReviewCard, review_exercise
from franca.catalogue import CourseNode, Item, PackVersion
from franca.platform import load_settings

SPEC = create_app().openapi()
TREE = "/api/v1/courses/fx/tree"
UNIT = "/api/v1/courses/fx/units/fx:unit:a1-u05"
LESSON = "/api/v1/courses/fx/lessons/fx:lesson:a1-u05-l03"
LESSON_KEY = "fx:lesson:a1-u05-l03"
LESSON_TWO = "fx:lesson:a1-u05-l02"
ZAKJE = "fx:lexeme:zakje"
GREETING = "fcde2b2edba56bf408601fb721fe9b5c338d10ee429ea04fae5511b68fbf8fb9"
BAG_PICTURE = "2c26b46b68ffc68ff99b453c1d30413413422d706483bfa0f98a5e886266e7ae"
BAG_WORD = "9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08"
# The time budget of a route for a unit on the home server, in seconds (story E04-002).
BUDGET = 0.100


def load_built(engine: Engine, pack: Path, *, activate: bool = True) -> Loaded:
    """Loads the pack. The loader builds the pack file with the pack builder and reads the built documents."""
    with Session(engine) as session, session.begin():
        return load_pack(session, pack, activate=activate)


@pytest.fixture
def course(engine: Engine) -> Loaded:
    """The built fixture pack, loaded and active."""
    return load_built(engine, FIXTURE)


@pytest.fixture
def client(database_path: Path, course: Loaded) -> TestClient:
    return signed_in_client(database_path)


def edited_pack(tmp_path: Path, relative: str, change: Callable[[Any], Any]) -> Path:
    folder = tmp_path / "pack"
    if not folder.exists():
        shutil.copytree(FIXTURE, folder)
    path = folder / relative
    document = yaml.safe_load(path.read_text(encoding="utf-8")) if path.exists() else None
    path.write_text(yaml.safe_dump(change(document), allow_unicode=True, sort_keys=False), encoding="utf-8")
    return folder


def matches_schema(body: Any, schema: str) -> list[str]:
    """The ways in which an answer does not fit its schema in the API description."""
    registry: Registry[Any] = Registry().with_resource(
        "urn:franca-api", Resource.from_contents(SPEC | {"$schema": "https://json-schema.org/draft/2020-12/schema"})
    )
    validator = Draft202012Validator({"$ref": f"urn:franca-api#/components/schemas/{schema}"}, registry=registry)
    return [f"{error.message} at {list(error.absolute_path)}" for error in validator.iter_errors(body)]


def keys(refs: list[dict[str, Any]]) -> list[str]:
    return [ref["key"] for ref in refs]


def activity(lesson: dict[str, Any], activity_id: str) -> dict[str, Any]:
    found: dict[str, Any] = next(a for step in lesson["steps"] for a in step["activities"] if a["id"] == activity_id)
    return found


def recall_key(learner_id: int, item_key: str = ZAKJE) -> str:
    """The opaque key of a recall card's item for the learner in the fixture lesson, with the test client's secret."""
    keys = RecallKeys.for_settings(load_settings({"FRANCA_SESSION_SECRET": "x" * 32}))
    return keys.key_for(learner_id, LESSON_KEY, item_key)


def hides_words(card: dict[str, Any]) -> bool:
    """Whether a card of the pack hides a word until the learner answers: a recall card, or an activity with gaps."""
    recall = card["type"] == "retrieval_card" and card.get("direction") == "recall"
    return recall or any("slot" in segment for segment in card.get("segments", []))


def hidden_answers(pack: Path = FIXTURE) -> dict[str, set[str]]:
    """For each card of the fixture lesson that hides a word, the text that gives its answer away, read from the pack
    files and not from the server. That is the accepted answers, and for each production target that is a word or a
    chunk its item key, lemma or text, forms, picture descriptions in the course language and the content hashes of its
    recordings. A grammar point is left out: its key names the rule that the rule card shows (decision record 0010)."""
    entries = {}
    for path in [*pack.glob("lexicon/*.yaml"), *pack.glob("chunks/*.yaml")]:
        document = yaml.safe_load(path.read_text(encoding="utf-8"))
        entries[document["key"]] = document
    lesson = yaml.safe_load((pack / "course/u05-l03.lesson.yaml").read_text(encoding="utf-8"))
    answers: dict[str, set[str]] = {}
    for card in lesson["activities"]:
        if not hides_words(card):
            continue
        words = {accepted["text"] for answer in card.get("answers", []) for accepted in answer["accepted"]}
        for target in card.get("production_targets", []):
            if target not in entries:
                continue
            entry = entries[target]
            words |= {target, *(entry[name] for name in ("lemma", "text_tl") if name in entry)}
            words |= {form["form"] for form in entry.get("forms", [])}
            pictures = [picture for sense in entry.get("senses", []) for picture in sense.get("pictures", [])]
            words |= {picture["alt"]["tl"] for picture in pictures if picture.get("alt", {}).get("tl")}
            words |= {recording["media"] for recording in entry.get("pronunciations", []) if "media" in recording}
        answers[card["id"]] = words
    return answers


def leaks(body: Any, answers: dict[str, set[str]]) -> list[str]:
    """The hidden answers that are in a response, as <card>: <text>."""
    text = json.dumps(body, ensure_ascii=False).casefold()
    return [f"{card}: {word}" for card, words in answers.items() for word in sorted(words) if word.casefold() in text]


def without_recall_card(document: Any) -> Any:
    """The fixture lesson without its recall card, so that the word is hidden by the cloze alone."""
    document["activities"] = [a for a in document["activities"] if a["id"] != "recall-word"]
    return document


# --- the contract


@pytest.mark.parametrize(("path", "schema"), [(TREE, "CourseTree"), (UNIT, "UnitOverview"), (LESSON, "Lesson")])
def test_the_answer_fits_its_schema_in_the_contract(client: TestClient, path: str, schema: str) -> None:
    answer = client.get(path)
    assert answer.status_code == 200, answer.text
    assert matches_schema(answer.json(), schema) == []


@pytest.mark.parametrize("path", [TREE, UNIT, LESSON])
def test_a_language_with_no_course_is_answered_404(client: TestClient, path: str) -> None:
    assert client.get(path.replace("/courses/fx/", "/courses/xx/")).status_code == 404


@pytest.mark.parametrize("path", [TREE, UNIT, LESSON])
def test_a_pack_version_that_is_not_active_is_not_served(engine: Engine, database_path: Path, path: str) -> None:
    load_built(engine, FIXTURE, activate=False)
    assert signed_in_client(database_path).get(path).status_code == 404


def add_version_with_a_unit(engine: Engine, status: str) -> None:
    """Adds a second version of the fx pack, next to the active one, with level a1 under another title and a unit that
    the active version does not have. A retired version is made by activating it and then going back to the fixture
    version, as a rollback would."""
    with Session(engine) as session, session.begin():
        level = session.scalars(
            select(CourseNode).join(Item, Item.item_id == CourseNode.item_id).where(Item.item_key == "fx:level:a1")
        ).one()
        active = session.scalars(select(PackVersion).where(PackVersion.status == "active")).one()
        version = PackVersion(
            pack_id=active.pack_id,
            version="0.2.0",
            content_sha256="1" * 64,
            signature=b"fixture",
            distribution="shareable",
            built_at="2026-12-01T09:00:00.000Z",
            imported_at="2026-12-01T09:00:00.000Z",
        )
        unit = Item(pack_id=active.pack_id, item_key="fx:unit:a1-u99", kind="course_node")
        session.add_all([version, unit])
        session.flush()
        other = {"title_tl": "Fixture node in another version", "title_en": "Fixture node in another version", "level": "a1", "position": 0}
        session.add(
            CourseNode(pack_version_id=version.pack_version_id, item_id=level.item_id, parent_item_id=None, node_type="level", **other)
        )
        session.flush()
        session.add(
            CourseNode(
                pack_version_id=version.pack_version_id, item_id=unit.item_id, parent_item_id=level.item_id, node_type="unit", **other
            )
        )
        session.flush()
        later = "2026-12-01T10:00:00.000Z"
        if status == "failed":
            version.status = "failed"
        elif status == "retired":
            for changed, values in [
                (active, {"status": "retired", "retired_at": later}),
                (version, {"status": "active", "activated_at": later}),
                (version, {"status": "retired", "retired_at": later}),
                (active, {"status": "active", "retired_at": None}),
            ]:
                for name, value in values.items():
                    setattr(changed, name, value)
                session.flush()


@pytest.mark.parametrize("status", ["importing", "failed", "retired"])
def test_rows_of_a_version_that_is_not_active_stay_out_of_the_answers(engine: Engine, client: TestClient, status: str) -> None:
    add_version_with_a_unit(engine, status)
    tree = client.get(TREE)
    assert tree.status_code == 200
    assert "another version" not in tree.text
    assert "fx:unit:a1-u99" not in tree.text
    assert client.get("/api/v1/courses/fx/units/fx:unit:a1-u99").status_code == 404
    assert "another version" not in client.get(UNIT).text + client.get(LESSON).text


@pytest.mark.parametrize("path", [TREE, UNIT, LESSON])
def test_the_routes_need_a_signed_in_learner(database_path: Path, course: Loaded, path: str) -> None:
    assert client_for(database_path).get(path).status_code == 401


# --- the course tree


def test_the_tree_has_the_levels_units_and_lessons_in_order(client: TestClient) -> None:
    tree = client.get(TREE).json()
    assert (tree["language"], tree["packVersion"]) == ("fx", "0.1.0")
    a1, a2 = tree["levels"][:2]
    assert (a1["key"], a1["type"], a1["level"], a1["position"]) == ("fx:level:a1", "level", "a1", 0)
    assert a2["key"] == "fx:level:a2"
    [unit] = a1["children"]
    assert (unit["key"], unit["title"], unit["estimatedMinutes"]) == (
        "fx:unit:a1-u05",
        {"tl": "Fixture boodschappen", "en": "Fixture shopping"},
        240,
    )
    [lesson] = unit["children"]
    assert (lesson["key"], lesson["role"], lesson["position"], lesson["children"]) == ("fx:lesson:a1-u05-l03", "core", 2, [])
    assert {node["status"] for node in (a1, unit, lesson)} == {"not_started"}


def enrol_with_progress(engine: Engine, learner_id: int, node_key: str, status: str) -> None:
    with engine.begin() as connection:
        pack_id, variety_id = connection.execute(text("SELECT pack_id, variety_id FROM catalogue_variety WHERE code = 'fx-north'")).one()
        enrolment_id = connection.execute(
            text(
                "INSERT INTO study_enrolment (learner_id, pack_id, variety_id, started_at)"
                " VALUES (:learner, :pack, :variety, '2026-12-01T08:00:00.000Z') RETURNING enrolment_id"
            ),
            {"learner": learner_id, "pack": pack_id, "variety": variety_id},
        ).scalar_one()
        connection.execute(
            text(
                "INSERT INTO study_node_progress (enrolment_id, node_item_id, status, started_at, completed_at)"
                " SELECT :enrolment, item_id, :status, '2026-12-01T08:05:00.000Z',"
                " CASE WHEN :status = 'completed' THEN '2026-12-01T08:35:00.000Z' END FROM catalogue_item WHERE item_key = :key"
            ),
            {"enrolment": enrolment_id, "status": status, "key": node_key},
        )


def lesson_status(tree: dict[str, Any]) -> str:
    status: str = tree["levels"][0]["children"][0]["children"][0]["status"]
    return status


def test_a_learner_sees_their_own_progress_and_not_another_learners(engine: Engine, database_path: Path, course: Loaded) -> None:
    owner = client_for(database_path)
    owner_id = sign_in(owner, database_path).learner_id
    learner = client_for(database_path)
    sign_in(learner, database_path, "learner@example.org")
    enrol_with_progress(engine, owner_id, "fx:lesson:a1-u05-l03", "completed")
    assert lesson_status(owner.get(TREE).json()) == "completed"
    assert lesson_status(learner.get(TREE).json()) == "not_started"
    assert learner.get(UNIT).json()["lessons"][0]["status"] == "not_started"
    assert owner.get(UNIT).json()["lessons"][0]["status"] == "completed"


# --- the unit overview


def test_the_unit_overview_has_the_units_lessons_and_how_they_connect(client: TestClient) -> None:
    unit = client.get(UNIT).json()
    assert (unit["key"], unit["level"], unit["estimatedMinutes"]) == ("fx:unit:a1-u05", "a1", 240)
    assert unit["canDos"] == [
        {"key": "fx:can-do:a1-shop", "text": {"en": "Can ask for things in a shop and say how many.", "tl": "Fixture descriptor."}}
    ]
    [lesson] = unit["lessons"]
    assert (lesson["key"], lesson["role"], lesson["position"], lesson["estimatedMinutes"]) == ("fx:lesson:a1-u05-l03", "core", 2, 30)
    assert keys(lesson["teaches"]) == ["fx:grammar:niet-geen", "fx:lexeme:zakje", "fx:chunk:nodig-hebben"]
    assert lesson["teaches"][1] == {"key": "fx:lexeme:zakje", "kind": "lexeme", "label": {"tl": "zakje", "en": "small bag"}}
    built_on = {entry["item"]["key"]: entry for entry in lesson["buildsOn"]}
    assert set(built_on) == {"fx:grammar:article-indefinite", "fx:grammar:word-order-v2"}
    assert built_on["fx:grammar:article-indefinite"]["weight"] == "core"
    assert built_on["fx:grammar:article-indefinite"]["taughtIn"] is None
    assert keys(lesson["returnsIn"]) == ["fx:lesson:a1-u05-l04", "fx:lesson:a1-u05-l08", "fx:unit:a1-u06", "fx:unit:a1-u12"]


def second_lesson(_document: Any) -> dict[str, Any]:
    """A lesson before the fixture lesson that teaches a grammar point the fixture lesson builds on."""
    return {
        "id": LESSON_TWO,
        "title": {"tl": "Fixture lesson two", "en": "Fixture lesson two in English"},
        "unit": "fx:unit:a1-u05",
        "position": 1,
        "role": "core",
        "level": "a1",
        "teaches": ["fx:grammar:article-indefinite"],
        "builds_on": [],
        "preteach": [],
        "activities": [{"id": "rule-card", "step": "notice", "type": "rule_card", "grammar": "fx:grammar:article-indefinite", "items": []}],
    }


def test_a_built_on_item_is_taught_in_the_lesson_that_teaches_it(engine: Engine, database_path: Path, tmp_path: Path) -> None:
    pack = edited_pack(tmp_path, "course/u05-l02.lesson.yaml", second_lesson)
    load_built(engine, pack)
    unit = signed_in_client(database_path).get(UNIT).json()
    assert keys(unit["lessons"]) == [LESSON_TWO, "fx:lesson:a1-u05-l03"]
    built_on = {entry["item"]["key"]: entry["taughtIn"] for entry in unit["lessons"][1]["buildsOn"]}
    assert built_on["fx:grammar:article-indefinite"] == {
        "key": LESSON_TWO,
        "type": "lesson",
        "title": {"tl": "Fixture lesson two", "en": "Fixture lesson two in English"},
    }


@pytest.mark.parametrize("key", ["fx:level:a1", "fx:unit:a9-u99"])
def test_a_key_that_is_not_a_unit_of_the_course_is_answered_404(client: TestClient, key: str) -> None:
    assert client.get(f"/api/v1/courses/fx/units/{key}").status_code == 404


# --- the lesson


def test_the_lesson_has_its_unit_and_the_items_it_links_to(client: TestClient) -> None:
    lesson = client.get(LESSON).json()
    assert (lesson["key"], lesson["level"], lesson["role"], lesson["estimatedMinutes"]) == ("fx:lesson:a1-u05-l03", "a1", "core", 30)
    assert lesson["unit"] == {"key": "fx:unit:a1-u05", "type": "unit", "title": {"tl": "Fixture boodschappen", "en": "Fixture shopping"}}
    # The lesson teaches fx:lexeme:zakje as well. A recall card asks for it, so it is left out (decision record 0010).
    assert keys(lesson["teaches"]) == ["fx:grammar:niet-geen", "fx:chunk:nodig-hebben"]
    assert lesson["recapOf"] == "fx:lesson:a1-u05-l02"
    assert keys(lesson["returnsIn"]) == ["fx:lesson:a1-u05-l04", "fx:lesson:a1-u05-l08", "fx:unit:a1-u06", "fx:unit:a1-u12"]
    assert [step["step"] for step in lesson["steps"]] == ["input", "notice", "practise", "your-turn", "wrap-up"]
    assert [a["id"] for step in lesson["steps"] for a in step["activities"]] == [
        "listen-fixture",
        "rule-card",
        "fill-gap",
        "choose-sentence",
        "recall-word",
        "market-role-play",
        "wrap-up-story",
    ]


def test_items_the_pack_does_not_describe_are_left_out(client: TestClient) -> None:
    # The fixture lesson names words and lessons that are not in the fixture pack (packs/CLAUDE.md). There is no label
    # to show for them.
    lesson = client.get(LESSON).json()
    assert lesson["preteach"] == []
    assert "fx:lexeme:boterham" not in json.dumps(lesson["preteach"] + lesson["teaches"] + lesson["buildsOn"])
    exposure = {entry["item"]["key"] for entry in lesson["exposureOnly"]}
    assert exposure == set()


def test_a_recording_has_its_variant_speakers_transcript_and_words(client: TestClient) -> None:
    listen = activity(client.get(LESSON).json(), "listen-fixture")
    assert (listen["type"], listen["prompt"]) == ("graded_story", {"tl": "Fixture instruction.", "en": "Fixture instruction in English."})
    content = listen["content"]
    assert (content["kind"], content["variant"], content["photos"]) == ("media", "recording", [])
    speaker = {"name": "Speaker one", "variety": "fx-north", "varietyName": "Northern fixture", "voice": "recorded"}
    assert content["speakers"] == [speaker]
    assert (content["media"]["sha256"], content["media"]["mime"], content["media"]["durationMs"]) == (GREETING, "audio/ogg", 2400)
    assert content["media"]["speaker"] == speaker
    [line] = content["transcript"]
    assert (line["no"], line["speaker"], line["tl"], line["en"]) == (1, "A", "Fixture hallo.", "Fixture hello.")
    assert [(t["surface"], t["start"], t["end"], t["startMs"], t["endMs"], t["itemKey"]) for t in line["tokens"]] == [
        ("Fixture", 0, 7, 0, 500, None),
        ("hallo", 8, 13, 500, 1200, "fx:lexeme:hallo"),
    ]
    assert sorted(listen["items"]) == listen["items"]
    assert "fx:grammar:niet-geen" in listen["items"]


def test_the_media_links_are_signed(client: TestClient) -> None:
    media = activity(client.get(LESSON).json(), "listen-fixture")["content"]["media"]
    path, _, query = media["url"].partition("?")
    values = dict(part.split("=", 1) for part in query.split("&"))
    assert path == f"/api/v1/media/{GREETING}"
    signer = MediaLinks.for_settings(load_settings({"FRANCA_SESSION_SECRET": "x" * 32}))
    now = datetime.now(UTC)
    assert signer.verify(GREETING, int(values["expires"]), values["signature"], now)
    assert not signer.verify(BAG_WORD, int(values["expires"]), values["signature"], now)
    assert media["expiresAt"] == datetime.fromtimestamp(int(values["expires"]), UTC).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def test_the_rule_card_activity_names_its_grammar_point(client: TestClient) -> None:
    assert activity(client.get(LESSON).json(), "rule-card")["content"] == {"kind": "rule_card", "grammarKey": "fx:grammar:niet-geen"}


def test_a_typed_exercise_has_its_gaps_and_help_rungs(client: TestClient) -> None:
    fill_gap = activity(client.get(LESSON).json(), "fill-gap")
    assert fill_gap["productionTargets"][0] == "fx:grammar:niet-geen"
    assert fill_gap["content"] == {
        "kind": "typed",
        "segments": [
            {"text": "Fixture text before the gap ", "slot": None},
            {"text": None, "slot": 0},
            {"text": " fixture text after the gap.", "slot": None},
        ],
        "en": "Fixture sentence in English.",
        "slots": [{"slot": 0, "rungs": [1, 2, 3]}],
    }


def test_a_choice_has_its_options_without_saying_which_is_right(client: TestClient) -> None:
    choose = activity(client.get(LESSON).json(), "choose-sentence")
    assert choose["content"] == {
        "kind": "choice",
        "options": [
            {"no": 0, "text": {"tl": "Fixture option one.", "en": None}},
            {"no": 1, "text": {"tl": "Fixture option two.", "en": None}},
        ],
        "multiple": False,
        "rungs": [1, 3],
    }


def test_a_retrieval_card_gives_the_cue_and_not_the_word(client: TestClient) -> None:
    recall = activity(client.get(LESSON).json(), "recall-word")["content"]
    assert (recall["kind"], recall["direction"]) == ("retrieval", "recall")
    assert recall["cue"] == {"tl": None, "en": "small bag"}
    # The description of the picture in the course language could name the word, so it is left out. The recording of
    # the word is the answer, so it comes with the result of the answer (decision record 0010).
    assert (recall["picture"]["sha256"], recall["picture"]["alt"]) == (BAG_PICTURE, {"tl": None, "en": "A small paper bag"})
    assert recall["audio"] is None
    assert recall["slots"] == [{"slot": 0, "rungs": [1, 3]}]


def test_no_recall_card_has_its_answer_in_the_lesson(client: TestClient) -> None:
    answers = hidden_answers()
    assert answers["recall-word"] == {ZAKJE, "zakje", "zakjes", "fixture word", "Fixture alt text", BAG_WORD}
    assert leaks(client.get(LESSON).json(), answers) == []


ZAKJE_TEXTS = {ZAKJE, "zakje", "zakjes", "Fixture alt text", BAG_WORD}
CLOZE_ANSWERS = {"fixture answer", "fixture northern answer"} | ZAKJE_TEXTS


@pytest.mark.parametrize("recall_card", [True, False], ids=["with the recall card", "without the recall card"])
def test_no_cloze_has_its_answer_in_the_lesson(engine: Engine, database_path: Path, tmp_path: Path, recall_card: bool) -> None:
    # The cloze has fx:lexeme:zakje as a production target, so the word is typed in its gap. Without the recall card
    # the cloze is the card that hides the word. The gap is a segment with its number alone, so the lesson does not
    # give the length of the answer either.
    pack = FIXTURE if recall_card else edited_pack(tmp_path, "course/u05-l03.lesson.yaml", without_recall_card)
    load_built(engine, pack)
    answers = hidden_answers(pack)
    assert answers["fill-gap"] == CLOZE_ANSWERS
    lesson = signed_in_client(database_path).get(LESSON).json()
    assert leaks(lesson, answers) == []
    assert matches_schema(lesson, "Lesson") == []
    assert activity(lesson, "fill-gap")["content"]["segments"][1] == {"text": None, "slot": 0}


def test_a_word_typed_in_a_gap_has_the_opaque_key(engine: Engine, database_path: Path, tmp_path: Path) -> None:
    load_built(engine, edited_pack(tmp_path, "course/u05-l03.lesson.yaml", without_recall_card))
    client = client_for(database_path)
    learner = sign_in(client, database_path)
    lesson = client.get(LESSON).json()
    opaque = recall_key(learner.learner_id)
    fill_gap = activity(lesson, "fill-gap")
    # The key of the grammar point stays: it names the rule, which the rule card of the lesson shows. The lists are
    # sorted again, so that the place of the opaque key does not show where the word comes in the alphabet.
    assert fill_gap["productionTargets"] == sorted(["fx:grammar:niet-geen", opaque])
    assert opaque in fill_gap["items"] and ZAKJE not in fill_gap["items"] and fill_gap["items"] == sorted(fill_gap["items"])
    assert ZAKJE not in keys(lesson["teaches"])
    assert "fx:grammar:niet-geen" in keys(lesson["teaches"])


def test_a_recall_card_has_an_opaque_key_for_its_word(database_path: Path, course: Loaded) -> None:
    client = client_for(database_path)
    learner = sign_in(client, database_path)
    lesson = client.get(LESSON).json()
    opaque = recall_key(learner.learner_id)
    recall = activity(lesson, "recall-word")
    assert (recall["content"]["itemKey"], recall["items"], recall["productionTargets"]) == (opaque, [opaque], [opaque])
    # The word is practised in the cloze too, under the same key. The list is sorted again, so that the place of the key
    # in the list does not show where the word comes in the alphabet.
    fill_gap = activity(lesson, "fill-gap")
    assert fill_gap["productionTargets"] == sorted(["fx:grammar:niet-geen", opaque])
    assert opaque in fill_gap["items"] and fill_gap["items"] == sorted(fill_gap["items"])
    # The key stays the same when the learner opens the lesson again, so a lesson saved on the device for offline use
    # keeps its keys.
    assert client.get(LESSON).json() == lesson


def test_another_learner_gets_another_opaque_key(database_path: Path, course: Loaded) -> None:
    owner = client_for(database_path)
    sign_in(owner, database_path)
    other = client_for(database_path)
    learner = sign_in(other, database_path, LEARNER_EMAIL)
    owners_key = activity(owner.get(LESSON).json(), "recall-word")["content"]["itemKey"]
    learners_key = activity(other.get(LESSON).json(), "recall-word")["content"]["itemKey"]
    assert learners_key == recall_key(learner.learner_id)
    assert owners_key != learners_key


def recognise(document: Any) -> Any:
    """The fixture lesson with its retrieval card turned round, so that the learner is shown the word, and with the
    word taken out of the cloze, so that no card of the lesson hides it."""
    next(a for a in document["activities"] if a["id"] == "recall-word")["direction"] = "recognise"
    cloze = next(a for a in document["activities"] if a["id"] == "fill-gap")
    cloze["items"].remove(ZAKJE)
    cloze["production_targets"].remove(ZAKJE)
    return document


def test_a_recognition_card_shows_the_word_and_keeps_its_item_key(engine: Engine, database_path: Path, tmp_path: Path) -> None:
    load_built(engine, edited_pack(tmp_path, "course/u05-l03.lesson.yaml", recognise))
    lesson = signed_in_client(database_path).get(LESSON).json()
    card = activity(lesson, "recall-word")
    content = card["content"]
    assert (content["itemKey"], content["direction"], content["cue"]) == (ZAKJE, "recognise", {"tl": "zakje", "en": None})
    assert content["picture"]["alt"] == {"tl": "Fixture alt text", "en": "A small paper bag"}
    assert content["audio"]["sha256"] == BAG_WORD
    assert content["audio"]["speaker"]["name"] == "Speaker one"
    assert (card["items"], card["productionTargets"]) == ([ZAKJE], [ZAKJE])
    assert ZAKJE in keys(lesson["teaches"])
    assert activity(lesson, "fill-gap")["productionTargets"] == ["fx:grammar:niet-geen"]


def recognise_after_the_gap(document: Any) -> Any:
    """The fixture lesson with its retrieval card turned round. The cloze still has the word in its gap."""
    next(a for a in document["activities"] if a["id"] == "recall-word")["direction"] = "recognise"
    return document


def test_a_recognition_card_for_a_word_typed_in_a_gap_has_the_opaque_key(engine: Engine, database_path: Path, tmp_path: Path) -> None:
    # As with a recall card, the recognition card shows the word and has the same opaque key as the cloze.
    load_built(engine, edited_pack(tmp_path, "course/u05-l03.lesson.yaml", recognise_after_the_gap))
    client = client_for(database_path)
    learner = sign_in(client, database_path)
    lesson = client.get(LESSON).json()
    opaque = recall_key(learner.learner_id)
    assert activity(lesson, "recall-word")["content"]["itemKey"] == opaque
    assert opaque in activity(lesson, "fill-gap")["productionTargets"]


def recognise_and_recall(document: Any) -> Any:
    """The fixture lesson with a recognition card for the word of its recall card, before the recall card."""
    card = next(a for a in document["activities"] if a["id"] == "recall-word")
    document["activities"].insert(document["activities"].index(card), card | {"id": "recognise-word", "direction": "recognise"})
    return document


def test_a_recognition_card_for_the_word_of_a_recall_card_has_the_opaque_key(engine: Engine, database_path: Path, tmp_path: Path) -> None:
    # The recognition card shows the word, so its cue gives the answer of the recall card. It has the same opaque key,
    # so the client can see that the two cards are for the same word. Which card comes first is up to the pack author.
    load_built(engine, edited_pack(tmp_path, "course/u05-l03.lesson.yaml", recognise_and_recall))
    client = client_for(database_path)
    learner = sign_in(client, database_path)
    lesson = client.get(LESSON).json()
    opaque = recall_key(learner.learner_id)
    recognition = activity(lesson, "recognise-word")["content"]
    assert (recognition["itemKey"], recognition["direction"], recognition["cue"]) == (opaque, "recognise", {"tl": "zakje", "en": None})
    assert activity(lesson, "recall-word")["content"]["itemKey"] == opaque


def grammar_target_first(document: Any) -> Any:
    """The fixture lesson with a recall card whose production targets have a grammar point before the word."""
    card = next(a for a in document["activities"] if a["id"] == "recall-word")
    card["items"] = ["fx:grammar:niet-geen", "fx:lexeme:zakje"]
    card["production_targets"] = ["fx:grammar:niet-geen", "fx:lexeme:zakje"]
    return document


def test_a_retrieval_card_is_for_the_first_target_that_is_a_word(engine: Engine, database_path: Path, tmp_path: Path) -> None:
    pack = edited_pack(tmp_path, "course/u05-l03.lesson.yaml", grammar_target_first)
    load_built(engine, pack)
    client = client_for(database_path)
    learner = sign_in(client, database_path)
    recall = activity(client.get(LESSON).json(), "recall-word")["content"]
    assert (recall["kind"], recall["itemKey"], recall["cue"]) == (
        "retrieval",
        recall_key(learner.learner_id),
        {"tl": None, "en": "small bag"},
    )


def test_activities_the_player_does_not_show_yet_come_later(client: TestClient) -> None:
    lesson = client.get(LESSON).json()
    assert activity(lesson, "market-role-play")["content"] == {"kind": "later"}
    # A story without a recording cannot be played.
    assert activity(lesson, "wrap-up-story")["content"] == {"kind": "later"}


def test_the_lesson_has_no_answers_hints_or_notes(client: TestClient) -> None:
    # The answers, and the help that leads to them, are given by submitAttempt and getHelp, not with the lesson.
    body = client.get(LESSON).text
    for hidden in (
        "fixture answer",
        "fixture northern answer",
        "fixture word",
        "Fixture hint",
        "Fixture note",
        "Fixture feedback",
        "correct",
    ):
        assert hidden not in body, hidden


@pytest.mark.parametrize("key", ["fx:lesson:a1-u05-l04", "fx:lesson:a9-u99-l99"])
def test_a_lesson_that_the_course_does_not_have_is_answered_404(client: TestClient, key: str) -> None:
    # fx:lesson:a1-u05-l04 is a placeholder node for a lesson outside the fixture pack, with no unit and no content.
    assert client.get(f"/api/v1/courses/fx/lessons/{key}").status_code == 404


# --- review cards (story E04-008)
#
# The review queue is not built yet (story E14-006). These tests cover review_exercise in franca.api.reviews, which
# gives the item key, the instruction and the exercise of a review card from the lesson the exercise comes from.

SIGNER = MediaLinks.for_settings(load_settings({"FRANCA_SESSION_SECRET": "x" * 32}))
RECALL_KEYS = RecallKeys.for_settings(load_settings({"FRANCA_SESSION_SECRET": "x" * 32}))
LEARNER_ID = 7


def review_card(engine: Engine, exercise_key: str, item_key: str) -> dict[str, Any] | None:
    """The review card of the learner for the item, as the review queue would give it, or None."""
    with Session(engine) as session:
        course = catalogue.open_course(session, "fx")
        assert course is not None
        found = review_exercise(course, exercise_key, item_key, SIGNER, datetime.now(UTC), RECALL_KEYS, LEARNER_ID)
        if found is None:
            return None
        card = ReviewCard(
            cardId=1,
            itemKey=found.item_key,
            kind="lexeme",
            direction="recall",
            state="review",
            dueAt=None,
            exerciseKey=exercise_key,
            prompt=found.prompt,
            content=found.content,
        )
        return card.model_dump(mode="json")


@pytest.mark.parametrize("recall_card", [True, False], ids=["with the recall card", "without the recall card"])
def test_no_review_card_has_its_answer(engine: Engine, tmp_path: Path, recall_card: bool) -> None:
    pack = FIXTURE if recall_card else edited_pack(tmp_path, "course/u05-l03.lesson.yaml", without_recall_card)
    load_built(engine, pack)
    answers = hidden_answers(pack)
    for card_id in answers:
        card = review_card(engine, f"{LESSON_KEY}#{card_id}", ZAKJE)
        assert card is not None
        assert matches_schema(card, "ReviewCard") == []
        assert leaks(card, answers) == [], card_id


def test_a_review_card_whose_exercise_is_a_cloze_has_the_opaque_key_of_the_gaps_word(engine: Engine, tmp_path: Path) -> None:
    load_built(engine, edited_pack(tmp_path, "course/u05-l03.lesson.yaml", without_recall_card))
    opaque = RECALL_KEYS.key_for(LEARNER_ID, LESSON_KEY, ZAKJE)
    word = review_card(engine, f"{LESSON_KEY}#fill-gap", ZAKJE)
    assert word is not None
    assert (word["itemKey"], word["content"]["kind"]) == (opaque, "typed")
    # A grammar card reviewed as the same cloze keeps the key of its grammar point.
    grammar = review_card(engine, f"{LESSON_KEY}#fill-gap", "fx:grammar:niet-geen")
    assert grammar is not None
    assert grammar["itemKey"] == "fx:grammar:niet-geen"
    assert grammar["content"] == word["content"]


def test_a_review_card_has_the_key_that_getlesson_gives_the_same_learner(engine: Engine, database_path: Path, course: Loaded) -> None:
    # The keys of review_exercise are made in the same way as those of getLesson, with the service's secret, so the
    # learner's device can match a review card to the lesson. Another learner gets another key for the same card.
    client = client_for(database_path)
    learner = sign_in(client, database_path)
    in_lesson = activity(client.get(LESSON).json(), "recall-word")["content"]["itemKey"]
    with Session(engine) as session:
        found = catalogue.open_course(session, "fx")
        assert found is not None
        mine = review_exercise(found, f"{LESSON_KEY}#recall-word", ZAKJE, SIGNER, datetime.now(UTC), RECALL_KEYS, learner.learner_id)
        other = review_exercise(found, f"{LESSON_KEY}#recall-word", ZAKJE, SIGNER, datetime.now(UTC), RECALL_KEYS, learner.learner_id + 1)
    assert mine is not None and other is not None
    assert in_lesson.startswith("fx:recall:")
    assert mine.item_key == in_lesson
    assert other.item_key != in_lesson


def test_a_review_card_whose_exercise_is_a_recall_card_has_the_opaque_key(engine: Engine, course: Loaded) -> None:
    card = review_card(engine, f"{LESSON_KEY}#recall-word", ZAKJE)
    assert card is not None
    opaque = RECALL_KEYS.key_for(LEARNER_ID, LESSON_KEY, ZAKJE)
    assert (card["itemKey"], card["content"]["itemKey"], card["content"]["audio"]) == (opaque, opaque, None)


@pytest.mark.parametrize(
    ("exercise_key", "item_key"),
    [
        (f"{LESSON_KEY}#no-such-activity", ZAKJE),
        (f"{LESSON_KEY}#choose-sentence", ZAKJE),
        (f"{LESSON_KEY}#rule-card", "fx:grammar:niet-geen"),
        (f"{LESSON_KEY}#market-role-play", "fx:chunk:nodig-hebben"),
        ("fx:lesson:a9-u99-l99#fill-gap", ZAKJE),
    ],
    ids=["no such activity", "item not used", "rule card", "not shown yet", "no such lesson"],
)
def test_a_review_card_needs_an_exercise_of_the_lesson_that_uses_its_item(
    engine: Engine, course: Loaded, exercise_key: str, item_key: str
) -> None:
    assert review_card(engine, exercise_key, item_key) is None


# --- the time budget


@pytest.mark.parametrize("path", [TREE, UNIT, LESSON])
def test_the_answer_comes_within_the_time_budget(client: TestClient, path: str) -> None:
    # The median of several requests, after one to warm up, so that one slow request on a busy test machine does not
    # fail the test. The requests go through the app, including the session check.
    assert client.get(path).status_code == 200
    times = []
    for _ in range(7):
        start = time.perf_counter()
        client.get(path)
        times.append(time.perf_counter() - start)
    assert statistics.median(times) < BUDGET, f"median {statistics.median(times) * 1000:.1f} ms"
