"""A small loader for the round-trip test of the fixture pack (story E04-001). It is not the importer (story E03-004).

The documents are taken from the pack file that the pack builder (story E03-002) writes for packs/fixture, so that
the sanitised HTML beside each Markdown field (decision record 0009) is loaded as well. pack_file() builds it with the
provisional answer checker and reads it back. load_pack() writes the documents of the pack file into the catalogue
tables through the models, read_pack() reads them back into the shape of the pack files, and expected_pack() gives
the documents of the same pack file in that shape. The shape is the pack files with these changes, so that two equal
packs compare equal:

- a value that is the default of its column or schema is left out, because the tables hold the default either way;
- lists that the tables hold as sets (the items of an activity, the lessons a lesson returns in, the pictures of a
  sense, feature values, prerequisites and the like) are sorted, because the tables keep no order for them;
- data that contracts/pack/README.md lists as not imported is left out: typology, fonts and reading_aids in
  pack.yaml, the checker rules in grammar files, and the answer tests in lesson files. The goals, library and games
  sections of course-config.yaml have no tables either, and are left out as well.

The fixture lesson refers to lessons and units outside the fixture pack (packs/CLAUDE.md). A course node row is
needed for each of them, because the tables refer to course nodes by foreign key, so the loader adds a placeholder
node for each and returns their keys. read_pack() leaves them out. The keys the lesson names that are defined nowhere
get a placeholder item, and their keys are returned as well.
"""

from __future__ import annotations

import copy
import fnmatch
import functools
import hashlib
import json
import tempfile
import zipfile
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml
from sqlalchemy import select
from sqlalchemy.orm import Session

from franca.catalogue import (
    AcceptedAnswer,
    Activity,
    ActivityUse,
    AlignmentToken,
    CanDo,
    CanDoComponent,
    CanDoEvidence,
    Chunk,
    ChunkPart,
    ConfusablePair,
    CourseConfig,
    CourseNode,
    Deck,
    DeckItem,
    DefiniteArticle,
    DefiniteArticles,
    ElementName,
    Exam,
    Explanation,
    Form,
    Glossary,
    Goal,
    GoalLink,
    GrammarPoint,
    GrammarPrerequisite,
    Item,
    Lesson,
    LessonItem,
    LessonReturn,
    Lexeme,
    LexemeFeature,
    ListeningRule,
    MediaAsset,
    MinimalPair,
    MinimalPairAudio,
    Module,
    NodeCanDo,
    Pack,
    PackVersion,
    ParadigmCell,
    Picture,
    PredictionOption,
    PreteachLimit,
    Pronunciation,
    Rule,
    RuleExample,
    RuleException,
    RuleStep,
    RuleStepOutcome,
    Scenario,
    Sense,
    SenseExample,
    Sound,
    SoundContrast,
    Speaker,
    TranscriptLine,
    UiString,
    Variety,
    Verb,
    VerbAuxiliary,
    VerbClass,
    VerbRule,
    build_pack,
)

FIXTURE = Path(__file__).resolve().parents[3] / "packs" / "fixture"
LOADED_AT = "2026-11-29T08:00:00.000Z"
BUILT_AT = datetime(2026, 11, 29, 8, 0, tzinfo=UTC)

# The item kind of a key that is referred to but not defined in the pack, from the middle part of the key.
KIND_OF_TYPE = {"lexeme": "lexeme", "chunk": "chunk", "grammar": "grammar_point", "level": "course_node", "unit": "course_node"}
KIND_OF_TYPE |= {"lesson": "course_node", "sound": "sound", "contrast": "sound_contrast", "can-do": "can_do", "scenario": "scenario"}
DEPTHS = ("short", "full", "technical")
SECTIONS = ("concept", "elements", "how_it_works", "variations", "exceptions", "common_errors", "contrast_and_varieties")
LESSON_RELATIONS = {"teaches": "teaches", "preteach": "preteach", "builds_on": "builds_on", "exposure_only": "exposure_only"}
# Activity fields that have columns or tables of their own. The answer tests are not in the pack file, because the pack
# builder leaves them out.
ACTIVITY_COLUMNS = {"id", "step", "type", "prompt", "media", "grammar", "items", "production_targets"}
# The fields kept in catalogue_activity_v.payload, from "Data that is not imported into the database" in
# contracts/pack/README.md: the help of each gap or choice (answers without their accepted answers, and help), the
# segments and the English of a typed sentence, the options, the direction of a retrieval card, and the variant,
# photos and speakers of a recording. The README does not name the activity's rule or the multiple flag of a choice,
# which the loader keeps in the payload as well, so they are added here.
PAYLOAD_FIELDS = {"answers", "help", "segments", "en", "options", "direction", "variant", "photos", "speakers", "rule", "multiple"}


def read_yaml(path: Path) -> Any:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


@dataclass(frozen=True)
class PackFile:
    """The documents of a pack file, by the path of the YAML file it was built from (grammar/niet-geen.yaml).
    A document is copied when it is read, so a caller can change it."""

    documents: dict[str, Any]

    def file(self, path: str) -> Any:
        return copy.deepcopy(self.documents[path])

    def files(self, pattern: str) -> list[Any]:
        return [copy.deepcopy(self.documents[path]) for path in sorted(self.documents) if fnmatch.fnmatchcase(path, pattern)]


def pack_file(folder: Path) -> PackFile:
    """The pack file that the pack builder writes for the pack folder, read back. The pack file is built once for the
    same files with the same contents."""
    contents = hashlib.sha256()
    for path in sorted(path for path in folder.rglob("*") if path.is_file()):
        contents.update(path.relative_to(folder).as_posix().encode("utf-8") + b"\0" + path.read_bytes() + b"\0")
    return _built_pack_file(folder, contents.hexdigest())


@functools.cache
def _built_pack_file(folder: Path, contents_sha256: str) -> PackFile:
    # contents_sha256 is part of the cache key only, so that a folder that has been changed is built again.
    with tempfile.TemporaryDirectory() as out_dir:
        built = build_pack(folder, Path(out_dir), now=BUILT_AT)
        with zipfile.ZipFile(built.pack_file) as archive:
            return PackFile(
                {
                    name.removeprefix("content/").removesuffix(".json") + ".yaml": json.loads(archive.read(name))
                    for name in archive.namelist()
                    if name.startswith("content/")
                }
            )


def without_none(values: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in values.items() if value is not None}


def without_defaults(values: dict[str, Any], defaults: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in values.items() if value is not None and not (key in defaults and value == defaults[key])}


def bilingual(tl: str | None, en: str | None) -> dict[str, str] | None:
    """A {tl, en} or {en, tl} object, or None when both are missing."""
    return without_none({"tl": tl, "en": en}) or None


@dataclass
class Loaded:
    pack_version_id: int
    placeholder_nodes: set[str] = field(default_factory=set)
    placeholder_items: set[str] = field(default_factory=set)


@dataclass
class _Loader:
    session: Session
    pack: Pack
    version: PackVersion
    items: dict[str, int] = field(default_factory=dict)
    varieties: dict[str, int] = field(default_factory=dict)
    placeholder_nodes: set[str] = field(default_factory=set)
    placeholder_items: set[str] = field(default_factory=set)
    pronunciation_no: int = 0

    @property
    def pv(self) -> int:
        return self.version.pack_version_id

    def define(self, key: str, kind: str) -> None:
        if key in self.items:
            return
        item = Item(pack_id=self.pack.pack_id, item_key=key, kind=kind)
        self.session.add(item)
        self.session.flush()
        self.items[key] = item.item_id

    def item(self, key: str | None) -> int | None:
        """The id of an item, made as a placeholder item when the pack refers to a key it does not define."""
        if key is None:
            return None
        if key not in self.items:
            self.define(key, KIND_OF_TYPE[key.split(":")[1]])
            self.placeholder_items.add(key)
        return self.items[key]

    def node(self, key: str | None) -> int | None:
        """The id of a course node, with a placeholder node for a lesson or unit outside the fixture pack."""
        item_id = self.item(key)
        if key is None or item_id is None:
            return None
        if self.session.get(CourseNode, (self.pv, item_id)) is None:
            node_type = key.split(":")[1]
            self.session.add(
                CourseNode(
                    pack_version_id=self.pv,
                    item_id=item_id,
                    node_type=node_type,
                    position=1000 + len(self.placeholder_nodes),
                    title_tl=key,
                    title_en=key,
                    lesson_role="core" if node_type == "lesson" else None,
                )
            )
            self.session.flush()
            self.placeholder_nodes.add(key)
        return item_id

    def variety(self, code: str | None) -> int | None:
        return None if code is None else self.varieties[code]

    def add(self, *rows: object) -> None:
        self.session.add_all(rows)
        self.session.flush()

    def pronunciations(self, key: str, entries: list[dict[str, Any]] | None) -> None:
        for entry in entries or []:
            self.pronunciation_no += 1
            self.add(
                Pronunciation(
                    pack_version_id=self.pv,
                    pronunciation_no=self.pronunciation_no,
                    item_id=self.item(key),
                    variety_id=self.variety(entry["variety"]),
                    speaker_key=entry.get("speaker"),
                    ipa=entry.get("ipa"),
                    audio_sha256=entry.get("media"),
                )
            )

    def goal_links(self, key: str, goals: dict[str, float] | None) -> None:
        for goal_key, weight in (goals or {}).items():
            self.add(GoalLink(pack_version_id=self.pv, goal_key=goal_key, item_id=self.item(key), weight=weight))


def load_pack(session: Session, folder: Path = FIXTURE, *, activate: bool = True) -> Loaded:
    """Writes the pack folder into the tables, as one pack version. The version is made active at the end, unless
    activate is false, in which case it stays importing and its rows can still be changed."""
    documents = pack_file(folder)
    manifest = documents.file("pack.yaml")
    pack = Pack(
        language=manifest["language"],
        name_en=manifest["name_en"],
        script=manifest["script"],
        direction=manifest["direction"],
        created_at=LOADED_AT,
    )
    session.add(pack)
    session.flush()
    media = documents.files("media/*.yaml")
    # The pack builder works the distribution out from the rights of the media files (contracts/pack/README.md).
    private = any(record["rights_scope"] == "private" for record in media)
    version = PackVersion(
        pack_id=pack.pack_id,
        version=manifest["version"],
        content_sha256="0" * 64,
        signature=b"fixture",
        distribution="private" if private else "shareable",
        built_at=LOADED_AT,
        imported_at=LOADED_AT,
    )
    session.add(version)
    session.flush()
    loader = _Loader(session, pack, version)
    lexemes = documents.files("lexicon/*.yaml")
    chunks = documents.files("chunks/*.yaml")
    grammar = documents.files("grammar/*.yaml")
    sounds = documents.files("sounds/*.yaml")
    scenarios = documents.files("scenarios/*.yaml")
    nodes = documents.files("course/*.node.yaml")
    lessons = documents.files("course/*.lesson.yaml")
    can_dos = documents.files("course/*.can-do.yaml")
    strings = documents.files("strings/*.yaml")

    _define_items(loader, lexemes, chunks, grammar, sounds, scenarios, nodes, lessons, can_dos)
    _load_manifest(loader, manifest)
    for record in media:
        _load_media_asset(loader, record)
    _load_nodes(loader, nodes)
    for lexeme in lexemes:
        _load_lexeme(loader, lexeme, manifest)
    for chunk in chunks:
        _load_chunk(loader, chunk)
    _load_grammar(loader, grammar)
    for lexeme in lexemes:
        _load_verb(loader, lexeme)
    for document in sorted(sounds, key=lambda d: d["kind"] != "sound"):
        _load_sound(loader, document)
    for can_do in can_dos:
        _load_can_do(loader, can_do)
    for node in nodes:
        for can_do_key in node.get("can_dos", []):
            loader.add(NodeCanDo(pack_version_id=loader.pv, node_item_id=loader.item(node["key"]), can_do_item_id=loader.item(can_do_key)))
        loader.goal_links(node["key"], node.get("goals"))
    for scenario in scenarios:
        _load_scenario(loader, scenario)
    for lesson in lessons:
        _load_lesson(loader, lesson)
    _load_manifest_links(loader, manifest)
    for record in media:
        _load_transcript(loader, record)
    for document in strings:
        _load_strings(loader, document)
    _load_course_config(loader, documents.file("course-config.yaml"))

    if activate:
        version.status = "active"
        version.activated_at = LOADED_AT
        session.flush()
    return Loaded(version.pack_version_id, loader.placeholder_nodes, loader.placeholder_items)


def _define_items(
    loader: _Loader,
    lexemes: list[Any],
    chunks: list[Any],
    grammar: list[Any],
    sounds: list[Any],
    scenarios: list[Any],
    nodes: list[Any],
    lessons: list[Any],
    can_dos: list[Any],
) -> None:
    """Makes an item for each key the pack defines, with the kind of the file it is defined in."""
    for lexeme in lexemes:
        loader.define(lexeme["key"], "lexeme")
        for number, _sense in enumerate(lexeme["senses"], start=1):
            loader.define(f"{lexeme['key']}#{number}", "sense")
    for chunk in chunks:
        loader.define(chunk["key"], "chunk")
    for point in grammar:
        loader.define(point["key"], "grammar_point")
        for rule in point.get("rules", []):
            loader.define(rule["key"], "rule")
            for step in rule["steps"]:
                loader.define(f"{rule['key']}#{step['id']}", "rule_step")
    for document in sounds:
        loader.define(document["key"], "sound" if document["kind"] == "sound" else "sound_contrast")
    for scenario in scenarios:
        loader.define(scenario["key"], "scenario")
    for node in nodes:
        loader.define(node["key"], "course_node")
    for lesson in lessons:
        loader.define(lesson["id"], "course_node")
        for activity in lesson["activities"]:
            loader.define(f"{lesson['id']}#{activity['id']}", "activity")
    for can_do in can_dos:
        loader.define(can_do["key"], "can_do")


def _load_manifest(loader: _Loader, manifest: dict[str, Any]) -> None:
    pv = loader.pv
    for entry in manifest["varieties"]:
        variety = Variety(
            pack_id=loader.pack.pack_id,
            code=entry["code"],
            name_en=entry["name_en"],
            productive=entry["productive"],
            receptive_from=entry.get("receptive_from"),
        )
        loader.add(variety)
        loader.varieties[entry["code"]] = variety.variety_id
    for entry in manifest.get("speakers", []):
        loader.add(
            Speaker(
                pack_version_id=pv,
                speaker_key=entry["key"],
                display_name=entry["display_name"],
                variety_id=loader.variety(entry["variety"]),
                voice_kind=entry["voice"],
            )
        )
    for position, entry in enumerate(manifest.get("paradigm_cells", [])):
        loader.add(
            ParadigmCell(
                pack_version_id=pv,
                cell_key=entry["key"],
                upos=entry["upos"],
                form_type=entry["form_type"],
                ud_feats=entry.get("ud_feats"),
                label_tl=entry["label"]["tl"],
                label_en=entry["label"]["en"],
                position=position,
            )
        )
    articles = DefiniteArticles.from_pack(manifest)
    if articles is not None:
        for gender, article in articles.by_gender.items():
            loader.add(DefiniteArticle(pack_version_id=pv, feature="Gender", value=gender, article=article))
        if articles.plural is not None:
            loader.add(DefiniteArticle(pack_version_id=pv, feature="Number", value="Plur", article=articles.plural))
    for entry in manifest.get("verb_classes", []):
        loader.add(VerbClass(pack_version_id=pv, class_key=entry["key"], label_tl=entry["label"]["tl"], label_en=entry["label"]["en"]))
    for position, entry in enumerate(manifest.get("goals", []), start=1):
        loader.add(
            Goal(
                pack_version_id=pv,
                goal_key=entry["key"],
                name_tl=entry["name"]["tl"],
                name_en=entry["name"]["en"],
                position=position,
                offered=entry.get("offered", True),
            )
        )


def _load_manifest_links(loader: _Loader, manifest: dict[str, Any]) -> None:
    """The parts of pack.yaml that refer to items and course nodes, loaded once those are in."""
    pv = loader.pv
    for deck in manifest.get("decks", []):
        loader.add(Deck(pack_version_id=pv, deck_key=deck["key"], title_tl=deck["title"]["tl"], title_en=deck["title"]["en"]))
        for position, key in enumerate(deck["items"]):
            loader.add(DeckItem(pack_version_id=pv, deck_key=deck["key"], item_id=loader.item(key), position=position))
    for exam in manifest.get("exams", []):
        loader.add(
            Exam(
                pack_version_id=pv,
                exam_key=exam["key"],
                name_tl=exam["name"]["tl"],
                name_en=exam["name"]["en"],
                issuer=exam["issuer"],
                level=exam["level"],
                skills=exam["skills"],
                url=exam.get("url"),
                checked_on=exam["checked_on"],
                level_exam_item_id=loader.node(exam.get("level_exam")),
                available=exam.get("available", True),
            )
        )
    for pair in manifest.get("confusable_pairs", []):
        first, second = sorted(loader.item(key) or 0 for key in pair)
        loader.add(ConfusablePair(pack_version_id=pv, item_a_id=first, item_b_id=second))


def _load_media_asset(loader: _Loader, record: dict[str, Any]) -> None:
    if loader.session.get(MediaAsset, record["sha256"]) is not None:
        return  # an asset row is shared by pack versions
    loader.add(
        MediaAsset(
            sha256=record["sha256"],
            mime=record["mime"],
            byte_size=record["byte_size"],
            duration_ms=record.get("duration_ms"),
            width=record.get("width"),
            height=record.get("height"),
            licence_code=record["licence"],
            rights_scope=record["rights_scope"],
            attribution=record.get("attribution"),
            source_url=record.get("source_url"),
            synthetic_voice=record.get("synthetic_voice", False),
            added_at=LOADED_AT,
        )
    )


def _load_transcript(loader: _Loader, record: dict[str, Any]) -> None:
    for line_no, line in enumerate(record.get("transcript", []), start=1):
        loader.add(
            TranscriptLine(
                pack_version_id=loader.pv,
                media_sha256=record["sha256"],
                line_no=line_no,
                speaker_label=line.get("speaker_label"),
                start_ms=line["start_ms"],
                end_ms=line["end_ms"],
                text_tl=line["text_tl"],
                text_en=line.get("text_en"),
                transliteration=line.get("transliteration"),
            )
        )
        for token_no, token in enumerate(line.get("tokens", []), start=1):
            loader.add(
                AlignmentToken(
                    pack_version_id=loader.pv,
                    media_sha256=record["sha256"],
                    line_no=line_no,
                    token_no=token_no,
                    surface=token["surface"],
                    start_ms=token["start_ms"],
                    end_ms=token["end_ms"],
                    item_id=loader.item(token.get("item")),
                    grammar_item_id=loader.item(token.get("grammar")),
                )
            )


def _load_nodes(loader: _Loader, nodes: list[dict[str, Any]]) -> None:
    depth = {"level": 0, "stage": 1, "module": 1, "unit": 2}
    for node in sorted(nodes, key=lambda n: depth[n["type"]]):
        loader.add(
            CourseNode(
                pack_version_id=loader.pv,
                item_id=loader.item(node["key"]),
                parent_item_id=loader.item(node.get("parent")),
                node_type=node["type"],
                position=node["position"],
                level=node.get("level"),
                title_tl=node["title"]["tl"],
                title_en=node["title"]["en"],
                estimated_minutes=node.get("estimated_minutes"),
            )
        )
        if "module" in node:
            module = node["module"]
            loader.add(
                Module(
                    pack_version_id=loader.pv,
                    item_id=loader.item(node["key"]),
                    terminology_from=module["terminology_from"],
                    tasks_from=module["tasks_from"],
                )
            )


def _load_lexeme(loader: _Loader, lexeme: dict[str, Any], manifest: dict[str, Any]) -> None:
    pv, key = loader.pv, lexeme["key"]
    loader.add(
        Lexeme(
            pack_version_id=pv,
            item_id=loader.item(key),
            lemma=lexeme["lemma"],
            upos=lexeme["upos"],
            frequency_rank=lexeme.get("frequency_rank"),
            level=lexeme.get("level"),
            added_for_course=lexeme.get("added_for_course", False),
            review_status=lexeme.get("review_status", "draft"),
        )
    )
    for feature, values in lexeme.get("features", {}).items():
        for value in values:
            loader.add(LexemeFeature(pack_version_id=pv, lexeme_item_id=loader.item(key), feature=feature, value=value))
    for sense_no, sense in enumerate(lexeme["senses"], start=1):
        sense_key = f"{key}#{sense_no}"
        loader.add(
            Sense(
                pack_version_id=pv,
                item_id=loader.item(sense_key),
                lexeme_item_id=loader.item(key),
                sense_no=sense_no,
                gloss_en=sense["gloss_en"],
                definition_tl=sense.get("definition_tl"),
                register=sense.get("register", "neutral"),
                variety_id=loader.variety(sense.get("variety")),
                level=sense.get("level"),
            )
        )
        for example_no, example in enumerate(sense.get("examples", []), start=1):
            loader.add(
                SenseExample(
                    pack_version_id=pv,
                    sense_item_id=loader.item(sense_key),
                    example_no=example_no,
                    text_tl=example["tl"],
                    text_en=example["en"],
                    audio_sha256=example.get("media"),
                )
            )
        for picture in sense.get("pictures", []):
            loader.add(
                Picture(
                    pack_version_id=pv,
                    sense_item_id=loader.item(sense_key),
                    image_sha256=picture["media"],
                    alt_en=picture["alt"]["en"],
                    alt_tl=picture["alt"].get("tl"),
                )
            )
    variants: dict[str, int] = {}
    for form in lexeme.get("forms", []):
        variants[form["cell"]] = variants.get(form["cell"], 0) + 1
        loader.add(
            Form(
                pack_version_id=pv,
                lexeme_item_id=loader.item(key),
                cell_key=form["cell"],
                variant_no=variants[form["cell"]],
                form=form.get("form"),
                variety_id=loader.variety(form.get("variety")),
                nonexistent=form.get("nonexistent", False),
            )
        )
    loader.pronunciations(key, lexeme.get("pronunciations"))


def _load_verb(loader: _Loader, lexeme: dict[str, Any]) -> None:
    """The verb details, loaded after the grammar files, because a verb refers to the rules shown beside its chart."""
    if "verb" not in lexeme:
        return
    pv, verb, key = loader.pv, lexeme["verb"], lexeme["key"]
    loader.add(
        Verb(
            pack_version_id=pv,
            lexeme_item_id=loader.item(key),
            class_key=verb["class"],
            stem=verb["stem"],
            vowel_pattern=verb.get("vowel_pattern"),
            separable_particle=verb.get("separable_particle"),
            subject=verb.get("subject", "any"),
            chart_rank=verb.get("chart_rank"),
            review_status=verb.get("review_status", "draft"),
        )
    )
    for auxiliary in verb.get("auxiliaries", []):
        example = auxiliary.get("example", {})
        loader.add(
            VerbAuxiliary(
                pack_version_id=pv,
                verb_item_id=loader.item(key),
                auxiliary_item_id=loader.item(auxiliary["auxiliary"]),
                condition_en=auxiliary.get("condition_en"),
                example_tl=example.get("tl"),
                example_en=example.get("en"),
            )
        )
    for rule_key in verb.get("rules", []):
        loader.add(VerbRule(pack_version_id=pv, verb_item_id=loader.item(key), rule_item_id=loader.item(rule_key)))


def _load_chunk(loader: _Loader, chunk: dict[str, Any]) -> None:
    pv, key = loader.pv, chunk["key"]
    loader.add(
        Chunk(
            pack_version_id=pv,
            item_id=loader.item(key),
            text_tl=chunk["text_tl"],
            gloss_en=chunk["gloss_en"],
            literal_en=chunk.get("literal_en"),
            function_en=chunk.get("function_en"),
            register=chunk.get("register", "neutral"),
            level=chunk.get("level"),
        )
    )
    for position, part in enumerate(chunk.get("parts", [])):
        loader.add(
            ChunkPart(
                pack_version_id=pv,
                chunk_item_id=loader.item(key),
                position=position,
                surface=part["surface"],
                lexeme_item_id=loader.item(part.get("lexeme")),
            )
        )
    loader.pronunciations(key, chunk.get("pronunciations"))


def _load_grammar(loader: _Loader, points: list[dict[str, Any]]) -> None:
    pv = loader.pv
    for point in points:
        loader.add(
            GrammarPoint(
                pack_version_id=pv,
                item_id=loader.item(point["key"]),
                title_tl=point["title"]["tl"],
                title_en=point["title"]["en"],
                level=point.get("level"),
                review_status=point.get("review_status", "draft"),
            )
        )
    for point in points:
        for required in point.get("requires", []):
            loader.add(
                GrammarPrerequisite(pack_version_id=pv, grammar_item_id=loader.item(point["key"]), requires_item_id=loader.item(required))
            )
        for explanation in point.get("explanations", []):
            loader.add(
                Explanation(
                    pack_version_id=pv,
                    grammar_item_id=loader.item(point["key"]),
                    depth=explanation["depth"],
                    section=explanation["section"],
                    body_en_md=explanation["body_en_md"],
                    body_tl_md=explanation.get("body_tl_md"),
                    body_en_html=explanation["body_en_html"],
                    body_tl_html=explanation.get("body_tl_html"),
                )
            )
        for rule in point.get("rules", []):
            _load_rule(loader, point["key"], rule)


def _load_rule(loader: _Loader, point_key: str, rule: dict[str, Any]) -> None:
    pv, key = loader.pv, rule["key"]

    def step_id(step: str | None) -> int | None:
        return None if step is None else loader.item(f"{key}#{step}")

    loader.add(
        Rule(
            pack_version_id=pv,
            item_id=loader.item(key),
            grammar_item_id=loader.item(point_key),
            rule_type=rule["type"],
            title_tl=rule["title"]["tl"],
            title_en=rule["title"]["en"],
            why_en_md=rule.get("why_en_md"),
            why_en_html=rule.get("why_en_html"),
            review_status=rule.get("review_status", "draft"),
        )
    )
    for position, step in enumerate(rule["steps"], start=1):
        loader.add(
            RuleStep(
                pack_version_id=pv,
                item_id=step_id(step["id"]),
                rule_item_id=loader.item(key),
                position=position,
                question_en=step["question"]["en"],
                question_tl=step["question"].get("tl"),
            )
        )
    for step in rule["steps"]:
        for outcome_no, outcome in enumerate(step["outcomes"], start=1):
            loader.add(
                RuleStepOutcome(
                    pack_version_id=pv,
                    step_item_id=step_id(step["id"]),
                    outcome_no=outcome_no,
                    answer_en=outcome["answer"]["en"],
                    answer_tl=outcome["answer"].get("tl"),
                    action_en=outcome["action_en"],
                    next_step_item_id=step_id(outcome.get("next_step")),
                )
            )
    for example_no, example in enumerate(rule.get("examples", []), start=1):
        loader.add(
            RuleExample(
                pack_version_id=pv,
                rule_item_id=loader.item(key),
                example_no=example_no,
                text_tl=example["tl"],
                text_en=example["en"],
                step_item_id=step_id(example.get("step")),
                worked=example.get("worked", False),
                focus_start=example.get("focus", {}).get("start"),
                focus_end=example.get("focus", {}).get("end"),
            )
        )
    for exception_no, exception in enumerate(rule.get("exceptions", []), start=1):
        loader.add(
            RuleException(
                pack_version_id=pv,
                rule_item_id=loader.item(key),
                exception_no=exception_no,
                lexeme_item_id=loader.item(exception.get("lexeme")),
                note_en=exception["note_en"],
                example_tl=exception.get("example_tl"),
            )
        )


def _load_sound(loader: _Loader, document: dict[str, Any]) -> None:
    pv, key = loader.pv, document["key"]
    if document["kind"] == "sound":
        loader.add(
            Sound(
                pack_version_id=pv,
                item_id=loader.item(key),
                ipa=document["ipa"],
                name_en=document["name_en"],
                description_en=document.get("description_en"),
            )
        )
        loader.pronunciations(key, document.get("pronunciations"))
        return
    first, second = document["sounds"]
    loader.add(
        SoundContrast(
            pack_version_id=pv,
            item_id=loader.item(key),
            sound_a_item_id=loader.item(first),
            sound_b_item_id=loader.item(second),
            priority=document.get("priority"),
            note_en=document.get("note_en"),
        )
    )
    for pair_no, pair in enumerate(document["minimal_pairs"], start=1):
        loader.add(MinimalPair(pack_version_id=pv, contrast_item_id=loader.item(key), pair_no=pair_no, word_a=pair["a"], word_b=pair["b"]))
        for recording in pair.get("recordings", []):
            loader.add(
                MinimalPairAudio(
                    pack_version_id=pv,
                    contrast_item_id=loader.item(key),
                    pair_no=pair_no,
                    side=recording["side"],
                    speaker_key=recording["speaker"],
                    audio_sha256=recording["media"],
                )
            )


def _load_can_do(loader: _Loader, can_do: dict[str, Any]) -> None:
    pv, key = loader.pv, can_do["key"]
    loader.add(
        CanDo(
            pack_version_id=pv,
            item_id=loader.item(key),
            level=can_do["level"],
            activity=can_do["activity"],
            descriptor_en=can_do["descriptor"]["en"],
            descriptor_tl=can_do["descriptor"].get("tl"),
        )
    )
    for component, evidence in can_do["components"].items():
        loader.add(CanDoComponent(pack_version_id=pv, can_do_item_id=loader.item(key), component=component))
        for entry in evidence:
            loader.add(
                CanDoEvidence(
                    pack_version_id=pv,
                    can_do_item_id=loader.item(key),
                    component=component,
                    item_id=loader.item(entry["item"]),
                    weight=entry.get("weight", 1.0),
                )
            )
    loader.goal_links(key, can_do.get("goals"))


def _load_scenario(loader: _Loader, scenario: dict[str, Any]) -> None:
    slot = scenario.get("slot", {})
    loader.add(
        Scenario(
            pack_version_id=loader.pv,
            item_id=loader.item(scenario["key"]),
            title_tl=scenario["title"]["tl"],
            title_en=scenario["title"]["en"],
            setting_en=scenario["setting_en"],
            goal_en=scenario["goal_en"],
            role_a_en=scenario["roles_en"]["a"],
            role_b_en=scenario["roles_en"]["b"],
            register=scenario.get("register", "neutral"),
            level=scenario["level"],
            can_do_item_id=loader.item(scenario.get("can_do")),
            variety_id=loader.variety(scenario.get("variety")),
            slot_node_item_id=loader.node(slot.get("node")),
            slot_no=slot.get("number"),
        )
    )
    loader.goal_links(scenario["key"], scenario.get("goals"))


def _load_lesson(loader: _Loader, lesson: dict[str, Any]) -> None:
    pv, key = loader.pv, lesson["id"]
    lesson_id = loader.item(key)
    loader.add(
        CourseNode(
            pack_version_id=pv,
            item_id=lesson_id,
            parent_item_id=loader.node(lesson.get("unit")),
            node_type="lesson",
            position=lesson["position"],
            level=lesson["level"],
            title_tl=lesson["title"]["tl"],
            title_en=lesson["title"]["en"],
            estimated_minutes=lesson.get("estimated_minutes"),
            lesson_role=lesson["role"],
        )
    )
    prediction = lesson.get("prediction")
    loader.add(
        Lesson(
            pack_version_id=pv,
            item_id=lesson_id,
            recap_of_item_id=loader.node(lesson.get("recap_of")),
            prediction_tl=prediction["question"] if prediction else None,
            prediction_multiple=prediction["multiple"] if prediction else None,
        )
    )
    if prediction:
        feedback = prediction.get("feedback", [])
        for option_no, text in enumerate(prediction["options"]):
            loader.add(
                PredictionOption(
                    pack_version_id=pv,
                    lesson_item_id=lesson_id,
                    option_no=option_no,
                    text_tl=text,
                    is_answer=option_no in prediction["answers"],
                    feedback_tl=feedback[option_no] if option_no < len(feedback) else None,
                )
            )
    for node_key in lesson.get("returns_in", []):
        loader.add(LessonReturn(pack_version_id=pv, lesson_item_id=lesson_id, node_item_id=loader.node(node_key)))
    for field_name, relation in LESSON_RELATIONS.items():
        for position, entry in enumerate(lesson.get(field_name, [])):
            entry = entry if isinstance(entry, dict) else {"item": entry}
            prompt = entry.get("prompt")
            prompt = {"target": prompt} if isinstance(prompt, str) else (prompt or {})
            loader.add(
                LessonItem(
                    pack_version_id=pv,
                    lesson_item_id=lesson_id,
                    item_id=loader.item(entry["item"]),
                    relation=relation,
                    weight=entry.get("weight"),
                    position=position,
                    taught_in_item_id=loader.node(entry.get("taught_in")),
                    prompt_target=prompt.get("target"),
                    prompt_transliteration=prompt.get("transliteration"),
                    prompt_cue_en=prompt.get("cue", {}).get("en"),
                )
            )
    for position, activity in enumerate(lesson["activities"]):
        _load_activity(loader, key, position, activity)


def _load_activity(loader: _Loader, lesson_key: str, position: int, activity: dict[str, Any]) -> None:
    pv = loader.pv
    activity_id = loader.item(f"{lesson_key}#{activity['id']}")
    payload = {name: copy.deepcopy(value) for name, value in activity.items() if name not in ACTIVITY_COLUMNS}
    assert set(payload) <= PAYLOAD_FIELDS, f"activity fields that are not payload fields: {set(payload) - PAYLOAD_FIELDS}"
    if "answers" in payload:
        payload["answers"] = [
            {"slot": 0} | {name: value for name, value in answer.items() if name != "accepted"} for answer in payload["answers"]
        ]
    prompt = activity.get("prompt", {})
    loader.add(
        Activity(
            pack_version_id=pv,
            item_id=activity_id,
            lesson_item_id=loader.item(lesson_key),
            step=activity["step"],
            position=position,
            activity_type=activity["type"],
            purpose="lesson",
            grammar_item_id=loader.item(activity.get("grammar")),
            media_sha256=activity.get("media"),
            prompt_tl=prompt.get("tl"),
            prompt_en=prompt.get("en"),
            payload=payload or None,
        )
    )
    targets = set(activity.get("production_targets", []))
    for key in dict.fromkeys(activity["items"] + sorted(targets)):
        loader.add(
            ActivityUse(pack_version_id=pv, activity_item_id=activity_id, item_id=loader.item(key), production_target=key in targets)
        )
    for answer in activity.get("answers", []):
        for answer_no, accepted in enumerate(answer["accepted"]):
            loader.add(
                AcceptedAnswer(
                    pack_version_id=pv,
                    activity_item_id=activity_id,
                    slot=answer.get("slot", 0),
                    answer_no=answer_no,
                    answer_text=accepted["text"],
                    variety_id=loader.variety(accepted.get("variety")),
                    preferred=accepted.get("preferred", False),
                )
            )


def _load_strings(loader: _Loader, document: dict[str, Any]) -> None:
    pv = loader.pv
    for element_key, name in document.get("element_names", {}).items():
        loader.add(ElementName(pack_version_id=pv, element_key=element_key, name_tl=name))
    for string_key, message in document.get("strings", {}).items():
        loader.add(UiString(pack_version_id=pv, string_key=string_key, message_icu=message))
    for term in document.get("glossary", []):
        loader.add(
            Glossary(
                pack_version_id=pv,
                term_key=term["key"],
                term_tl=term["term"]["tl"],
                term_en=term["term"]["en"],
                explanation_en=term["explanation"]["en"],
                explanation_tl=term["explanation"].get("tl"),
            )
        )


def _load_course_config(loader: _Loader, config: dict[str, Any]) -> None:
    pv, warmup, plan, mixed = loader.pv, config["warmup"], config["daily_plan"], config["mixed_run"]
    loader.add(
        CourseConfig(
            pack_version_id=pv,
            bridge_min=warmup["bridge_min"],
            bridge_max=warmup["bridge_max"],
            bridge_max_seconds=warmup["bridge_max_seconds"],
            recall_below=warmup["recall_below"],
            lapses_in_30_days=warmup["lapses_in_30_days"],
            warmup_skip_within_hours=warmup["skip_if_reviewed_within_hours"],
            offer_review_first_above=warmup["offer_review_first_above"],
            warmup_target_seconds=warmup["target_seconds"],
            warmup_limit_seconds=warmup["limit_seconds"],
            reminders_max=warmup["reminders_max"],
            reminder_seconds=warmup["reminder_seconds"],
            fewer_new_above=plan["fewer_new_above"],
            no_new_lesson_above=plan["no_new_lesson_above"],
            new_items_factor_when_reduced=plan["new_items_factor_when_reduced"],
            mix_recall_low=mixed["recall_band"][0],
            mix_recall_high=mixed["recall_band"][1],
            mix_skip_above=mixed["skip_above"],
            mix_skip_within_hours=mixed["skip_if_reviewed_within_hours"],
            mix_updates_per_item_per_day=mixed["updates_per_item_per_day"],
            mix_recognition_only_on_failure=mixed["recognition_updates_only_on_failure"],
        )
    )
    for level, max_items in warmup.get("preteach_max", {}).items():
        loader.add(PreteachLimit(pack_version_id=pv, level=level, max_items=max_items))
    for level, rule in config.get("listening", {}).items():
        loader.add(
            ListeningRule(
                pack_version_id=pv,
                level=level,
                listens_without_text=rule["listens_without_text"],
                extra_listen_offered=rule.get("extra_listen_without_text_offered", False),
                transliteration_listen=rule.get("transliteration_listen", False),
                transcript_from=rule["transcript_from"],
                highlight_words=rule.get("highlight_words", False),
                english_from=rule["english"]["from"],
                english_mode=rule["english"]["mode"],
                slower_speed=rule.get("slower_speed", True),
            )
        )


# ---------------------------------------------------------------------------------------------------------------------
# Reading back


@dataclass
class _Reader:
    session: Session
    pv: int
    placeholder_nodes: set[str]
    keys: dict[int, str] = field(default_factory=dict)
    codes: dict[int, str] = field(default_factory=dict)

    def key(self, item_id: int | None) -> str | None:
        return None if item_id is None else self.keys[item_id]

    def code(self, variety_id: int | None) -> str | None:
        return None if variety_id is None else self.codes[variety_id]

    def rows[T](self, model: type[T], *order: Any, **where: Any) -> list[T]:
        query = select(model).filter_by(pack_version_id=self.pv, **where).order_by(*order)
        return list(self.session.scalars(query))

    def pronunciations(self, item_id: int) -> list[dict[str, Any]]:
        rows = self.rows(Pronunciation, Pronunciation.pronunciation_no, item_id=item_id)
        return [
            without_none({"variety": self.code(row.variety_id), "speaker": row.speaker_key, "ipa": row.ipa, "media": row.audio_sha256})
            for row in rows
        ]

    def goals(self, item_id: int) -> dict[str, float]:
        return {row.goal_key: row.weight for row in self.rows(GoalLink, item_id=item_id)}


def read_pack(session: Session, loaded: Loaded) -> dict[str, Any]:
    """Reads one pack version back into the shape that expected_pack() gives."""
    version = session.get_one(PackVersion, loaded.pack_version_id)
    pack = session.get_one(Pack, version.pack_id)
    reader = _Reader(session, version.pack_version_id, loaded.placeholder_nodes)
    reader.keys = {item.item_id: item.item_key for item in session.scalars(select(Item).filter_by(pack_id=pack.pack_id))}
    reader.codes = {v.variety_id: v.code for v in session.scalars(select(Variety).filter_by(pack_id=pack.pack_id))}
    cell_position = {cell.cell_key: cell.position for cell in reader.rows(ParadigmCell)}
    return {
        "pack": _read_manifest(reader, pack, version),
        "course_config": _read_course_config(reader, pack.language),
        "lexemes": {reader.keys[row.item_id]: _read_lexeme(reader, row, cell_position) for row in reader.rows(Lexeme)},
        "chunks": {reader.keys[row.item_id]: _read_chunk(reader, row) for row in reader.rows(Chunk)},
        "grammar": {reader.keys[row.item_id]: _read_grammar(reader, row) for row in reader.rows(GrammarPoint)},
        "sounds": {reader.keys[row.item_id]: _read_sound(reader, row) for row in reader.rows(Sound)}
        | {reader.keys[row.item_id]: _read_contrast(reader, row) for row in reader.rows(SoundContrast)},
        "scenarios": {reader.keys[row.item_id]: _read_scenario(reader, row) for row in reader.rows(Scenario)},
        "nodes": {
            reader.keys[row.item_id]: _read_node(reader, row)
            for row in reader.rows(CourseNode)
            if row.node_type != "lesson" and reader.keys[row.item_id] not in loaded.placeholder_nodes
        },
        "lessons": {reader.keys[row.item_id]: _read_lesson(reader, row) for row in reader.rows(Lesson)},
        "can_dos": {reader.keys[row.item_id]: _read_can_do(reader, row) for row in reader.rows(CanDo)},
        "media": {asset: _read_media(reader, asset) for asset in _media_of_version(reader)},
        "strings": _read_strings(reader),
    }


def _read_manifest(reader: _Reader, pack: Pack, version: PackVersion) -> dict[str, Any]:
    session = reader.session
    varieties = session.scalars(select(Variety).filter_by(pack_id=pack.pack_id).order_by(Variety.variety_id))
    return without_none(
        {
            "language": pack.language,
            "version": version.version,
            "name_en": pack.name_en,
            "script": pack.script,
            "direction": pack.direction,
            "varieties": [
                without_none({"code": v.code, "name_en": v.name_en, "productive": v.productive, "receptive_from": v.receptive_from})
                for v in varieties
            ],
            "speakers": [
                {"key": s.speaker_key, "display_name": s.display_name, "variety": reader.code(s.variety_id), "voice": s.voice_kind}
                for s in reader.rows(Speaker, Speaker.speaker_key)
            ],
            "paradigm_cells": [
                without_none(
                    {
                        "key": c.cell_key,
                        "upos": c.upos,
                        "form_type": c.form_type,
                        "ud_feats": c.ud_feats,
                        "label": {"tl": c.label_tl, "en": c.label_en},
                    }
                )
                for c in reader.rows(ParadigmCell, ParadigmCell.position)
            ],
            "verb_classes": [{"key": c.class_key, "label": {"tl": c.label_tl, "en": c.label_en}} for c in reader.rows(VerbClass)],
            "definite_articles": _read_definite_articles(reader),
            "decks": [
                {
                    "key": d.deck_key,
                    "title": {"tl": d.title_tl, "en": d.title_en},
                    "items": [reader.key(i.item_id) for i in reader.rows(DeckItem, DeckItem.position, deck_key=d.deck_key)],
                }
                for d in reader.rows(Deck)
            ],
            "goals": [
                without_defaults({"key": g.goal_key, "name": {"tl": g.name_tl, "en": g.name_en}, "offered": g.offered}, {"offered": True})
                for g in reader.rows(Goal, Goal.position)
            ],
            "exams": [
                without_defaults(
                    {
                        "key": e.exam_key,
                        "name": {"tl": e.name_tl, "en": e.name_en},
                        "issuer": e.issuer,
                        "level": e.level,
                        "skills": e.skills,
                        "url": e.url,
                        "checked_on": e.checked_on,
                        "level_exam": reader.key(e.level_exam_item_id),
                        "available": e.available,
                    },
                    {"available": True},
                )
                for e in reader.rows(Exam)
            ],
            "confusable_pairs": [sorted([reader.keys[p.item_a_id], reader.keys[p.item_b_id]]) for p in reader.rows(ConfusablePair)],
        }
    )


def _read_definite_articles(reader: _Reader) -> dict[str, Any] | None:
    rows = reader.rows(DefiniteArticle, DefiniteArticle.feature, DefiniteArticle.value)
    articles = DefiniteArticles.from_rows((row.feature, row.value, row.article) for row in rows)
    if articles is None:
        return None
    return without_none({"by_gender": dict(articles.by_gender), "plural": articles.plural})


def _read_course_config(reader: _Reader, language: str) -> dict[str, Any]:
    config = reader.session.get_one(CourseConfig, reader.pv)
    listening = {
        rule.level: without_defaults(
            {
                "listens_without_text": rule.listens_without_text,
                "extra_listen_without_text_offered": rule.extra_listen_offered,
                "transliteration_listen": rule.transliteration_listen,
                "transcript_from": rule.transcript_from,
                "highlight_words": rule.highlight_words,
                "english": {"from": rule.english_from, "mode": rule.english_mode},
                "slower_speed": rule.slower_speed,
            },
            LISTENING_DEFAULTS,
        )
        for rule in reader.rows(ListeningRule)
    }
    return {
        "language": language,
        "warmup": {
            "bridge_min": config.bridge_min,
            "bridge_max": config.bridge_max,
            "bridge_max_seconds": config.bridge_max_seconds,
            "recall_below": config.recall_below,
            "lapses_in_30_days": config.lapses_in_30_days,
            "skip_if_reviewed_within_hours": config.warmup_skip_within_hours,
            "reminders_max": config.reminders_max,
            "reminder_seconds": config.reminder_seconds,
            "offer_review_first_above": config.offer_review_first_above,
            "target_seconds": config.warmup_target_seconds,
            "limit_seconds": config.warmup_limit_seconds,
            "preteach_max": {limit.level: limit.max_items for limit in reader.rows(PreteachLimit)},
        },
        "daily_plan": {
            "fewer_new_above": config.fewer_new_above,
            "no_new_lesson_above": config.no_new_lesson_above,
            "new_items_factor_when_reduced": config.new_items_factor_when_reduced,
        },
        "mixed_run": {
            "recall_band": [config.mix_recall_low, config.mix_recall_high],
            "skip_above": config.mix_skip_above,
            "skip_if_reviewed_within_hours": config.mix_skip_within_hours,
            "updates_per_item_per_day": config.mix_updates_per_item_per_day,
            "recognition_updates_only_on_failure": config.mix_recognition_only_on_failure,
        },
        "listening": listening,
    }


def _read_lexeme(reader: _Reader, row: Lexeme, cell_position: dict[str, int]) -> dict[str, Any]:
    features: dict[str, list[str]] = {}
    for feature in reader.rows(LexemeFeature, LexemeFeature.feature, LexemeFeature.value, lexeme_item_id=row.item_id):
        features.setdefault(feature.feature, []).append(feature.value)
    senses = []
    for sense in reader.rows(Sense, Sense.sense_no, lexeme_item_id=row.item_id):
        examples = [
            without_none({"tl": e.text_tl, "en": e.text_en, "media": e.audio_sha256})
            for e in reader.rows(SenseExample, SenseExample.example_no, sense_item_id=sense.item_id)
        ]
        pictures = [
            {"media": p.image_sha256, "alt": bilingual(p.alt_tl, p.alt_en)}
            for p in reader.rows(Picture, Picture.image_sha256, sense_item_id=sense.item_id)
        ]
        senses.append(
            without_defaults(
                {
                    "gloss_en": sense.gloss_en,
                    "definition_tl": sense.definition_tl,
                    "register": sense.register,
                    "variety": reader.code(sense.variety_id),
                    "level": sense.level,
                    "examples": examples or None,
                    "pictures": pictures or None,
                },
                SENSE_DEFAULTS,
            )
        )
    forms = sorted(reader.rows(Form, lexeme_item_id=row.item_id), key=lambda f: (cell_position[f.cell_key], f.variant_no))
    verb = reader.session.get(Verb, (reader.pv, row.item_id))
    return without_defaults(
        {
            "key": reader.keys[row.item_id],
            "lemma": row.lemma,
            "upos": row.upos,
            "frequency_rank": row.frequency_rank,
            "level": row.level,
            "added_for_course": row.added_for_course,
            "review_status": row.review_status,
            "features": features or None,
            "senses": senses,
            "forms": [
                without_defaults(
                    {"cell": f.cell_key, "form": f.form, "variety": reader.code(f.variety_id), "nonexistent": f.nonexistent},
                    {"nonexistent": False},
                )
                for f in forms
            ]
            or None,
            "verb": None if verb is None else _read_verb(reader, verb),
            "pronunciations": reader.pronunciations(row.item_id) or None,
        },
        LEXEME_DEFAULTS,
    )


def _read_verb(reader: _Reader, verb: Verb) -> dict[str, Any]:
    auxiliaries = [
        without_none(
            {
                "auxiliary": reader.key(a.auxiliary_item_id),
                "condition_en": a.condition_en,
                "example": bilingual(a.example_tl, a.example_en),
            }
        )
        for a in reader.rows(VerbAuxiliary, verb_item_id=verb.lexeme_item_id)
    ]
    rules = sorted(reader.keys[r.rule_item_id] for r in reader.rows(VerbRule, verb_item_id=verb.lexeme_item_id))
    return without_defaults(
        {
            "class": verb.class_key,
            "stem": verb.stem,
            "vowel_pattern": verb.vowel_pattern,
            "separable_particle": verb.separable_particle,
            "subject": verb.subject,
            "chart_rank": verb.chart_rank,
            "review_status": verb.review_status,
            "auxiliaries": sorted(auxiliaries, key=lambda a: a["auxiliary"]) or None,
            "rules": rules or None,
        },
        VERB_DEFAULTS,
    )


def _read_chunk(reader: _Reader, row: Chunk) -> dict[str, Any]:
    parts = [
        without_none({"surface": p.surface, "lexeme": reader.key(p.lexeme_item_id)})
        for p in reader.rows(ChunkPart, ChunkPart.position, chunk_item_id=row.item_id)
    ]
    return without_defaults(
        {
            "key": reader.keys[row.item_id],
            "text_tl": row.text_tl,
            "gloss_en": row.gloss_en,
            "literal_en": row.literal_en,
            "function_en": row.function_en,
            "register": row.register,
            "level": row.level,
            "parts": parts or None,
            "pronunciations": reader.pronunciations(row.item_id) or None,
        },
        {"register": "neutral"},
    )


def _read_grammar(reader: _Reader, row: GrammarPoint) -> dict[str, Any]:
    explanations = sorted(
        reader.rows(Explanation, grammar_item_id=row.item_id), key=lambda e: (DEPTHS.index(e.depth), SECTIONS.index(e.section))
    )
    rules = sorted(reader.rows(Rule, grammar_item_id=row.item_id), key=lambda r: reader.keys[r.item_id])
    requires = sorted(reader.keys[p.requires_item_id] for p in reader.rows(GrammarPrerequisite, grammar_item_id=row.item_id))
    return without_defaults(
        {
            "key": reader.keys[row.item_id],
            "title": {"tl": row.title_tl, "en": row.title_en},
            "level": row.level,
            "review_status": row.review_status,
            "requires": requires or None,
            "explanations": [
                without_none(
                    {
                        "depth": e.depth,
                        "section": e.section,
                        "body_en_md": e.body_en_md,
                        "body_tl_md": e.body_tl_md,
                        "body_en_html": e.body_en_html,
                        "body_tl_html": e.body_tl_html,
                    }
                )
                for e in explanations
            ]
            or None,
            "rules": [_read_rule(reader, rule) for rule in rules] or None,
        },
        {"review_status": "draft"},
    )


def _read_rule(reader: _Reader, rule: Rule) -> dict[str, Any]:
    key = reader.keys[rule.item_id]

    def step_id(item_id: int | None) -> str | None:
        return None if item_id is None else reader.keys[item_id].removeprefix(f"{key}#")

    steps = []
    for step in reader.rows(RuleStep, RuleStep.position, rule_item_id=rule.item_id):
        outcomes = [
            without_none(
                {"answer": bilingual(o.answer_tl, o.answer_en), "action_en": o.action_en, "next_step": step_id(o.next_step_item_id)}
            )
            for o in reader.rows(RuleStepOutcome, RuleStepOutcome.outcome_no, step_item_id=step.item_id)
        ]
        steps.append({"id": step_id(step.item_id), "question": bilingual(step.question_tl, step.question_en), "outcomes": outcomes})
    examples = [
        without_defaults(
            {
                "tl": e.text_tl,
                "en": e.text_en,
                "step": step_id(e.step_item_id),
                "worked": e.worked,
                "focus": None if e.focus_start is None else {"start": e.focus_start, "end": e.focus_end},
            },
            {"worked": False},
        )
        for e in reader.rows(RuleExample, RuleExample.example_no, rule_item_id=rule.item_id)
    ]
    exceptions = [
        without_none({"lexeme": reader.key(e.lexeme_item_id), "note_en": e.note_en, "example_tl": e.example_tl})
        for e in reader.rows(RuleException, RuleException.exception_no, rule_item_id=rule.item_id)
    ]
    return without_defaults(
        {
            "key": key,
            "type": rule.rule_type,
            "title": {"tl": rule.title_tl, "en": rule.title_en},
            "why_en_md": rule.why_en_md,
            "why_en_html": rule.why_en_html,
            "review_status": rule.review_status,
            "steps": steps,
            "examples": examples or None,
            "exceptions": exceptions or None,
        },
        {"review_status": "draft"},
    )


def _read_sound(reader: _Reader, row: Sound) -> dict[str, Any]:
    return without_none(
        {
            "kind": "sound",
            "key": reader.keys[row.item_id],
            "ipa": row.ipa,
            "name_en": row.name_en,
            "description_en": row.description_en,
            "pronunciations": reader.pronunciations(row.item_id) or None,
        }
    )


def _read_contrast(reader: _Reader, row: SoundContrast) -> dict[str, Any]:
    pairs = []
    for pair in reader.rows(MinimalPair, MinimalPair.pair_no, contrast_item_id=row.item_id):
        recordings = [
            {"side": a.side, "speaker": a.speaker_key, "media": a.audio_sha256}
            for a in reader.rows(
                MinimalPairAudio, MinimalPairAudio.side, MinimalPairAudio.speaker_key, contrast_item_id=row.item_id, pair_no=pair.pair_no
            )
        ]
        pairs.append(without_none({"a": pair.word_a, "b": pair.word_b, "recordings": recordings or None}))
    return without_none(
        {
            "kind": "contrast",
            "key": reader.keys[row.item_id],
            "sounds": [reader.keys[row.sound_a_item_id], reader.keys[row.sound_b_item_id]],
            "priority": row.priority,
            "note_en": row.note_en,
            "minimal_pairs": pairs,
        }
    )


def _read_scenario(reader: _Reader, row: Scenario) -> dict[str, Any]:
    slot = None if row.slot_node_item_id is None else {"node": reader.key(row.slot_node_item_id), "number": row.slot_no}
    return without_defaults(
        {
            "key": reader.keys[row.item_id],
            "title": {"tl": row.title_tl, "en": row.title_en},
            "setting_en": row.setting_en,
            "goal_en": row.goal_en,
            "roles_en": {"a": row.role_a_en, "b": row.role_b_en},
            "register": row.register,
            "level": row.level,
            "can_do": reader.key(row.can_do_item_id),
            "variety": reader.code(row.variety_id),
            "slot": slot,
            "goals": reader.goals(row.item_id) or None,
        },
        {"register": "neutral"},
    )


def _read_node(reader: _Reader, row: CourseNode) -> dict[str, Any]:
    module = reader.session.get(Module, (reader.pv, row.item_id))
    can_dos = sorted(reader.keys[link.can_do_item_id] for link in reader.rows(NodeCanDo, node_item_id=row.item_id))
    return without_none(
        {
            "key": reader.keys[row.item_id],
            "type": row.node_type,
            "parent": reader.key(row.parent_item_id),
            "position": row.position,
            "level": row.level,
            "title": {"tl": row.title_tl, "en": row.title_en},
            "estimated_minutes": row.estimated_minutes,
            "can_dos": can_dos or None,
            "goals": reader.goals(row.item_id) or None,
            "module": None if module is None else {"terminology_from": module.terminology_from, "tasks_from": module.tasks_from},
        }
    )


def _read_lesson(reader: _Reader, lesson: Lesson) -> dict[str, Any]:
    node = reader.session.get_one(CourseNode, (reader.pv, lesson.item_id))
    document: dict[str, Any] = {
        "id": reader.keys[lesson.item_id],
        "title": {"tl": node.title_tl, "en": node.title_en},
        "unit": reader.key(node.parent_item_id),
        "position": node.position,
        "role": node.lesson_role,
        "estimated_minutes": node.estimated_minutes,
        "level": node.level,
    }
    for field_name, relation in LESSON_RELATIONS.items():
        entries = []
        for entry in reader.rows(LessonItem, LessonItem.position, lesson_item_id=lesson.item_id, relation=relation):
            key = reader.keys[entry.item_id]
            if relation in ("teaches", "preteach"):
                entries.append(key)
            elif relation == "exposure_only":
                entries.append({"item": key, "taught_in": reader.key(entry.taught_in_item_id)})
            else:
                prompt: Any = without_none(
                    {
                        "target": entry.prompt_target,
                        "transliteration": entry.prompt_transliteration,
                        "cue": None if entry.prompt_cue_en is None else {"en": entry.prompt_cue_en},
                    }
                )
                if set(prompt) == {"target"}:
                    prompt = prompt["target"]
                entries.append(without_none({"item": key, "weight": entry.weight, "prompt": prompt or None}))
        document[field_name] = entries
    document["recap_of"] = reader.key(lesson.recap_of_item_id)
    document["returns_in"] = sorted(reader.keys[r.node_item_id] for r in reader.rows(LessonReturn, lesson_item_id=lesson.item_id)) or None
    options = reader.rows(PredictionOption, PredictionOption.option_no, lesson_item_id=lesson.item_id)
    if lesson.prediction_tl is not None:
        feedback = [o.feedback_tl for o in options]
        document["prediction"] = without_none(
            {
                "question": lesson.prediction_tl,
                "options": [o.text_tl for o in options],
                "answers": [o.option_no for o in options if o.is_answer],
                "multiple": lesson.prediction_multiple,
                "feedback": feedback if any(text is not None for text in feedback) else None,
            }
        )
    document["activities"] = [_read_activity(reader, a) for a in reader.rows(Activity, Activity.position, lesson_item_id=lesson.item_id)]
    return without_none(document)


def _read_activity(reader: _Reader, activity: Activity) -> dict[str, Any]:
    uses = reader.rows(ActivityUse, activity_item_id=activity.item_id)
    payload = copy.deepcopy(activity.payload or {})
    accepted: dict[int, list[dict[str, Any]]] = {}
    for answer in reader.rows(AcceptedAnswer, AcceptedAnswer.slot, AcceptedAnswer.answer_no, activity_item_id=activity.item_id):
        accepted.setdefault(answer.slot, []).append(
            without_defaults(
                {"text": answer.answer_text, "variety": reader.code(answer.variety_id), "preferred": answer.preferred}, {"preferred": False}
            )
        )
    if "answers" in payload:
        payload["answers"] = [
            without_defaults(answer | {"accepted": accepted.pop(answer["slot"])}, {"slot": 0}) for answer in payload["answers"]
        ]
    assert accepted == {}, f"accepted answers for a gap with no help in the payload: {accepted}"
    return without_none(
        {
            "id": reader.keys[activity.item_id].split("#", 1)[1],
            "step": activity.step,
            "type": activity.activity_type,
            "prompt": bilingual(activity.prompt_tl, activity.prompt_en),
            "media": activity.media_sha256,
            "grammar": reader.key(activity.grammar_item_id),
            "items": sorted(reader.keys[use.item_id] for use in uses),
            "production_targets": sorted(reader.keys[use.item_id] for use in uses if use.production_target) or None,
        }
        | payload
    )


def _read_can_do(reader: _Reader, row: CanDo) -> dict[str, Any]:
    components: dict[str, list[dict[str, Any]]] = {}
    for component in reader.rows(CanDoComponent, can_do_item_id=row.item_id):
        evidence = reader.rows(CanDoEvidence, can_do_item_id=row.item_id, component=component.component)
        components[component.component] = sorted(
            (without_defaults({"item": reader.keys[e.item_id], "weight": e.weight}, {"weight": 1.0}) for e in evidence),
            key=lambda e: e["item"],
        )
    return without_none(
        {
            "key": reader.keys[row.item_id],
            "level": row.level,
            "activity": row.activity,
            "descriptor": bilingual(row.descriptor_tl, row.descriptor_en),
            "components": components,
            "goals": reader.goals(row.item_id) or None,
        }
    )


def _media_of_version(reader: _Reader) -> list[str]:
    """The media assets the pack version uses: the ones its content refers to, the photos of its activities and the ones
    with a transcript in it."""
    from sqlalchemy import text

    used = reader.session.execute(
        text(
            "SELECT sha256 FROM catalogue_version_media WHERE pack_version_id = :pv UNION SELECT sha256 FROM catalogue_version_photo WHERE pack_version_id = :pv"
        ),
        {"pv": reader.pv},
    )
    return sorted({sha for (sha,) in used} | {line.media_sha256 for line in reader.rows(TranscriptLine)})


def _read_media(reader: _Reader, sha256: str) -> dict[str, Any]:
    asset = reader.session.get_one(MediaAsset, sha256)
    lines = []
    for line in reader.rows(TranscriptLine, TranscriptLine.line_no, media_sha256=sha256):
        tokens = [
            without_none(
                {
                    "surface": t.surface,
                    "start_ms": t.start_ms,
                    "end_ms": t.end_ms,
                    "item": reader.key(t.item_id),
                    "grammar": reader.key(t.grammar_item_id),
                }
            )
            for t in reader.rows(AlignmentToken, AlignmentToken.token_no, media_sha256=sha256, line_no=line.line_no)
        ]
        lines.append(
            without_none(
                {
                    "speaker_label": line.speaker_label,
                    "start_ms": line.start_ms,
                    "end_ms": line.end_ms,
                    "text_tl": line.text_tl,
                    "text_en": line.text_en,
                    "transliteration": line.transliteration,
                    "tokens": tokens or None,
                }
            )
        )
    return without_defaults(
        {
            "sha256": asset.sha256,
            "mime": asset.mime,
            "byte_size": asset.byte_size,
            "duration_ms": asset.duration_ms,
            "width": asset.width,
            "height": asset.height,
            "licence": asset.licence_code,
            "rights_scope": asset.rights_scope,
            "attribution": asset.attribution,
            "source_url": asset.source_url,
            "synthetic_voice": asset.synthetic_voice,
            "transcript": lines or None,
        },
        {"synthetic_voice": False},
    )


def _read_strings(reader: _Reader) -> dict[str, Any]:
    return {
        "element_names": {row.element_key: row.name_tl for row in reader.rows(ElementName)},
        "strings": {row.string_key: row.message_icu for row in reader.rows(UiString)},
        "glossary": [
            {"key": g.term_key, "term": {"tl": g.term_tl, "en": g.term_en}, "explanation": bilingual(g.explanation_tl, g.explanation_en)}
            for g in reader.rows(Glossary, Glossary.term_key)
        ],
    }


# ---------------------------------------------------------------------------------------------------------------------
# The pack files in the same shape

LEXEME_DEFAULTS = {"added_for_course": False, "review_status": "draft"}
SENSE_DEFAULTS = {"register": "neutral"}
VERB_DEFAULTS = {"subject": "any", "review_status": "draft"}
LISTENING_DEFAULTS = {
    "extra_listen_without_text_offered": False,
    "transliteration_listen": False,
    "highlight_words": False,
    "slower_speed": True,
}


def expected_pack(folder: Path = FIXTURE) -> dict[str, Any]:
    """The documents of the folder's pack file, in the shape that read_pack() gives (see the module docstring)."""
    documents = pack_file(folder)
    manifest = documents.file("pack.yaml")
    cell_position = {cell["key"]: position for position, cell in enumerate(manifest.get("paradigm_cells", []))}
    manifest = {key: value for key, value in manifest.items() if key not in ("typology", "fonts", "reading_aids")}
    manifest["goals"] = [without_defaults(goal, {"offered": True}) for goal in manifest.get("goals", [])]
    manifest["exams"] = [without_defaults(exam, {"available": True}) for exam in manifest.get("exams", [])]
    manifest["confusable_pairs"] = [sorted(pair) for pair in manifest.get("confusable_pairs", [])]

    config = documents.file("course-config.yaml")
    config = {key: value for key, value in config.items() if key not in ("goals", "library", "games")}
    config["listening"] = {level: without_defaults(rule, LISTENING_DEFAULTS) for level, rule in config.get("listening", {}).items()}

    strings: dict[str, Any] = {"element_names": {}, "strings": {}, "glossary": []}
    for document in documents.files("strings/*.yaml"):
        strings["element_names"] |= document.get("element_names", {})
        strings["strings"] |= document.get("strings", {})
        strings["glossary"] += document.get("glossary", [])
    strings["glossary"].sort(key=lambda term: term["key"])

    return {
        "pack": manifest,
        "course_config": config,
        "lexemes": {d["key"]: _expected_lexeme(d, cell_position) for d in documents.files("lexicon/*.yaml")},
        "chunks": {d["key"]: without_defaults(d, {"register": "neutral"}) for d in documents.files("chunks/*.yaml")},
        "grammar": {d["key"]: _expected_grammar(d) for d in documents.files("grammar/*.yaml")},
        "sounds": {d["key"]: _expected_sound(d) for d in documents.files("sounds/*.yaml")},
        "scenarios": {d["key"]: without_defaults(d, {"register": "neutral"}) for d in documents.files("scenarios/*.yaml")},
        "nodes": {
            d["key"]: d | ({"can_dos": sorted(d["can_dos"])} if "can_dos" in d else {}) for d in documents.files("course/*.node.yaml")
        },
        "lessons": {d["id"]: _expected_lesson(d) for d in documents.files("course/*.lesson.yaml")},
        "can_dos": {d["key"]: _expected_can_do(d) for d in documents.files("course/*.can-do.yaml")},
        "media": {d["sha256"]: without_defaults(d, {"synthetic_voice": False}) for d in documents.files("media/*.yaml")},
        "strings": strings,
    }


def _expected_lexeme(lexeme: dict[str, Any], cell_position: dict[str, int]) -> dict[str, Any]:
    lexeme = without_defaults(lexeme, LEXEME_DEFAULTS)
    if "features" in lexeme:
        lexeme["features"] = {feature: sorted(values) for feature, values in lexeme["features"].items()}
    lexeme["senses"] = [
        without_defaults(sense, SENSE_DEFAULTS)
        | ({"pictures": sorted(sense["pictures"], key=lambda p: p["media"])} if "pictures" in sense else {})
        for sense in lexeme["senses"]
    ]
    if "forms" in lexeme:
        forms = [without_defaults(form, {"nonexistent": False}) for form in lexeme["forms"]]
        lexeme["forms"] = sorted(forms, key=lambda form: cell_position[form["cell"]])
    if "verb" in lexeme:
        verb = without_defaults(lexeme["verb"], VERB_DEFAULTS)
        if "auxiliaries" in verb:
            verb["auxiliaries"] = sorted(verb["auxiliaries"], key=lambda a: a["auxiliary"])
        if "rules" in verb:
            verb["rules"] = sorted(verb["rules"])
        lexeme["verb"] = verb
    return lexeme


def _expected_grammar(point: dict[str, Any]) -> dict[str, Any]:
    point = without_defaults({key: value for key, value in point.items() if key != "checker_rules"}, {"review_status": "draft"})
    if "requires" in point:
        point["requires"] = sorted(point["requires"])
    if "explanations" in point:
        point["explanations"] = sorted(point["explanations"], key=lambda e: (DEPTHS.index(e["depth"]), SECTIONS.index(e["section"])))
    if "rules" in point:
        rules = []
        for rule in sorted(point["rules"], key=lambda r: r["key"]):
            rule = without_defaults(rule, {"review_status": "draft"})
            if "examples" in rule:
                rule["examples"] = [without_defaults(example, {"worked": False}) for example in rule["examples"]]
            rules.append(rule)
        point["rules"] = rules
    return point


def _expected_sound(document: dict[str, Any]) -> dict[str, Any]:
    if document["kind"] == "contrast":
        for pair in document["minimal_pairs"]:
            if "recordings" in pair:
                pair["recordings"] = sorted(pair["recordings"], key=lambda r: (r["side"], r["speaker"]))
    return document


def _expected_can_do(can_do: dict[str, Any]) -> dict[str, Any]:
    can_do["components"] = {
        component: sorted((without_defaults(e, {"weight": 1.0}) for e in evidence), key=lambda e: e["item"])
        for component, evidence in can_do["components"].items()
    }
    return can_do


def _expected_lesson(lesson: dict[str, Any]) -> dict[str, Any]:
    if "returns_in" in lesson:
        lesson["returns_in"] = sorted(lesson["returns_in"])
    for entry in lesson.get("builds_on", []):
        prompt = entry.get("prompt")
        if isinstance(prompt, dict) and set(prompt) == {"target"}:
            entry["prompt"] = prompt["target"]
    activities = []
    for activity in lesson["activities"]:
        activity["items"] = sorted(set(activity["items"]) | set(activity.get("production_targets", [])))
        if "production_targets" in activity:
            activity["production_targets"] = sorted(activity["production_targets"])
        if "answers" in activity:
            activity["answers"] = [
                without_defaults(answer, {"slot": 0})
                | {"accepted": [without_defaults(accepted, {"preferred": False}) for accepted in answer["accepted"]]}
                for answer in activity["answers"]
            ]
        activities.append(activity)
    lesson["activities"] = activities
    return lesson
