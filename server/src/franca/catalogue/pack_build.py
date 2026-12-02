"""The pack builder (story E03-002). A language pack that passes its checks and answer tests is written as a pack file.

From the server folder of a checkout:

    PYTHONPATH=src uv run python -m franca.catalogue <pack folder> <output folder> [<earlier pack files>]

The pack folder is the folder with pack.yaml. The pack file is written to the output folder as
<language>-<version>.franca-pack.zip, for example fx-0.1.0.franca-pack.zip. After the output folder come the pack files
of the pack's earlier versions, which the word keys are compared with (see "The word keys" below). Exit codes: 0 when
the pack file is written, 1 when the pack has problems and nothing is written, 2 for a usage error.

## The checks

There are two stages. When there are problems at a stage, the build stops there and the problems of that stage are
listed.

1. Each file is checked against its schema in contracts/pack by tools/validate_pack.py, which is loaded from the same
   checkout. A media record without a licence is reported as missing-licence.
2. The files that passed are checked against each other:
   - missing-licence: a media file is used (by its SHA-256 under media or photos) and has no media record, so there is
     no licence for it.
   - missing-translation: a lesson title given as a string, which is the target language alone, a typed sentence (an
     activity with segments) without its English, or a transcript line without its English.
   - required-for-build: a lesson without a unit, a position or a role, or an activity without a type (decision
     record 0004). The schema requires the lesson's English title and the activity's id.
   - missing-answer: a gap in the segments with no entry in answers.
   - preferred-answer: a gap without exactly one preferred answer.
   - unknown-variety: a variety in an accepted answer or an answer test that pack.yaml does not list.
   - answer-test-failed and answer-test-without-gap: an answer test that gets another verdict, or another error type,
     from the answer checker, or that names a gap with no accepted answers. The answer checker is check_answer of
     franca.checking (story E07-001), and build_pack takes another one as an argument for the tests. The answer tests
     are run with the lenient tolerance, because almost in an answer test means a typo or an accent slip
     (contracts/pack/lesson.schema.json). The item's other forms, which make a typo wrong, are the lemmas, texts and
     forms of the words and chunks in the activity's items and production targets, and the other article of the
     nouns among them (story E03-009, franca/catalogue/articles.py). The checker is given a GapContext (story E07-002),
     so that it names the error type of a wrong answer: the parser of the pack's language, the checker rules of the
     grammar points in the activity's grammar and items, the text around the gap, with the other gaps filled in with
     their preferred answers, and the definite articles of a gender in pack.yaml. When the checker names no error
     type, the expected one cannot be compared. The build goes on, and the test is listed as error-type-not-checked.
   - gender-without-article: a gender of a noun (a Gender value in a lexicon file with upos NOUN) that has no article
     under definite_articles in pack.yaml (story E03-009). A pack with no definite_articles is not checked, because a
     language can have gender and no articles. The place is the value in the lexicon file.
   - unreadable-checker-rule: a checker rule in a grammar file whose match cannot be read, or whose step is not a step of
     a rule of the grammar point (franca.checking.pack_rules). The place is the field.
   - not-a-number: a number written as .nan, or as .inf where a schema has no limit. NaN passes the schemas, because no
     comparison with NaN is true. JSON has no NaN and no infinity, so they cannot be written to the pack file.
   - answer-in-recall-card: a recall card (a retrieval_card with direction recall) whose id or prompt in the course
     language (prompt.tl) has its answer in it. The English prompt is not looked at, because the learner reads it as
     English, so "in" in "Fill in the gap" is not the Dutch word in. The answer is an accepted answer, or for a production target in lexicon/ or chunks/ the last part of its
     item key, its lemma or text, or one of its forms. The answer has to be there as whole words, so zakje is found in
     recall-zakje and not in recall-zakjeswinkel. An apostrophe inside a word is part of the word, so 't is not found
     in don't. The id is in the lesson that the server gives the learner's device, and in the paths of the lesson run,
     so the learner could read the answer there before answering (decision record 0010). The detail is "accepted
     answer" or "production target <n>", the number of the target in the card's list, from 0.
   - answer-in-gap-activity: an activity with gaps, such as a cloze, whose id or course-language prompt has the
     answer of one of its gaps in it, found in the same way. The answer is an accepted answer of a gap, or a production target in lexicon/
     or chunks/, because a word or chunk that the learner has to produce in an activity with gaps is typed in a gap
     (story E04-008). The detail is as for answer-in-recall-card.
   - word-hidden-elsewhere: an activity whose id or course-language prompt names a word hidden on another card of
     the same lesson:
     a recall card's answer, or a production target in lexicon/ or chunks/ of an activity with gaps. The accepted
     answers of a gap are not looked for here, because the answer of a grammar gap, such as an article, is a word that
     ordinary prompts have in them. For the same reason a word with a closed part of speech (ADP, AUX, CCONJ, DET, NUM,
     PART, PRON or SCONJ in lexicon/) is not looked for here, but it is looked for on its own card. A recognition card
     may name the word that it shows as its cue. An activity with a recording is given to the learner as media and not
     as gaps, so it hides no word, as on the server. The detail is "hidden by <activity id>, <where the answer comes
     from>".
   - answer-in-help: a gap whose help, before the answer rung, has an answer of its activity in the course language,
     found with the same word rules (story E03-010). The texts are the gap's hint (hint.tl), the question (question.tl)
     and the outcome answers (answer.tl) of each step on the gap's path through the activity's rule, and the question
     of each step named by a checker rule of the activity's grammar points when a gap has a hint, because after a wrong
     answer the hint is the question of the step that the feedback names. The answers are those of
     answer-in-recall-card or answer-in-gap-activity, and for another activity with answers, such as a recognition
     card, its accepted answers. An activity with a recording has no help ladder on the server and is not looked at. A
     step that several gaps reach is checked for each of them. The English of a hint or a step is not looked at, for
     the reason given for the English prompt. The place is the hint, the step on the gap's path, or the activity for a
     checker rule's step that is on no path. The detail is where the answer comes from, as for answer-in-recall-card,
     and for a step ", in the question of <step key>" or ", in an outcome of <step key>" after it.
   - focus-outside-example: the focus of a rule example does not start before it ends ("empty"), ends past the end
     of the example's tl ("past the end"), or starts or ends just before a combining mark, so that the mark would be
     left out of the underline or underlined without its letter ("splits a character"). The focus is counted in Unicode
     code points, which is what len() of a str counts, and the end is the code point after the focus (story E03-008).
     Other grapheme clusters, such as emoji joined with U+200D, are not checked.
   - no-automatic-key, lexeme-key-rule and lexeme-key-changed: a word whose key is not the one that the key rule gives
     it (story E03-007). duplicate-lexeme: a second lexicon file for a word, with the same lemma and part of speech.
     See "The word keys" below.

Between the stages, each file is read again with the limits of tools/validate_pack.py and checked against its schema
again, so that the pack file has the documents that were checked. A file that is now a symlink, is over the size limit,
cannot be read or fails its schema is reported as changed-during-build. Then the pack files of the earlier versions
are read. A pack file that cannot be used stops the build before the checks across files, with the name of the pack
file in place of the path: earlier-pack-unreadable (with the reason as the detail), earlier-pack-other-language, or
earlier-pack-not-earlier for a pack file whose version is not lower than the version in pack.yaml.

The other checks across files in contracts/pack/README.md (keys that refer to other files, unique keys within lists,
the help path through a rule and the media store) are not made yet.

## The output

A problem is printed as one line: `<path> [<item>]: <rule> at <place> (<detail>)`. The path is relative to the pack
folder, the item is the key of the file or of the activity (`<lesson key>#<activity id>`), and the place is a JSON
pointer. The item is printed only when it has the form of a key. The detail has verdicts and error types, and for
the rules about hidden answers it says where the answer comes from.
There is no text from the pack in the output, for the reason given in tools/validate_pack.py: the log of the content
repository's pipeline can then be shared without sharing course text. The lemma of a word with no automatic key is the
one exception, because the person building the pack needs to know which word to give a key to. A lemma is a headword,
as a file name in lexicon/ is, and not course text such as an example sentence. It is printed with the escapes of a
path, so that it is one line.

## The word keys

The key of a word (a lexicon file) is checked against the rule in franca.catalogue.item_keys (story E03-007). The
builder does not write the keys, because other files refer to a word by the key in its lexicon file. It works out the
key that each word should have and stops the build when the lexicon file has another one:

- A word that is in an earlier version keeps the key it had there (lexeme-key-changed, with the previous key as the
  detail). A word is the same word when its lemma, in Unicode form NFC, and its part of speech are the same. A word
  that was in an older version and not in the newest one gets its old key back.
- A new word gets the key that the rule gives it (lexeme-key-rule, with the expected key as the detail). A key that one
  of the earlier versions has used is not given to a new word, even when the word that had it was removed. When two new
  words have the same plain key, the words are numbered in frequency order: by frequency_rank, then the words with no
  rank, and then by the path of the file.
- A new word whose lemma has no automatic key stops the build with no-automatic-key and the lemma as the detail. A
  lemma has no automatic key when characters are left that a key cannot hold, such as the full stops in an
  abbreviation or letters of another script than Latin. It has none either when its key, with the number, would be
  longer than the 139 characters that a pack file can hold. The lexicon schema has no field for a romanised key yet,
  so such a word cannot be added until the contract has one.
- Two lexicon files for the same word (lemma in NFC and part of speech) stop the build with duplicate-lexeme. The
  second file in frequency order is reported, with the path of the first as the detail.

The builder has no record of earlier versions of its own. What it knows about them is in their pack files, which are
named after the output folder: the keys, lemmas and parts of speech of the words in content/lexicon/, checked against
the SHA-256 of their files in the manifest. A key is reserved when one of the named pack files has it, so the pack files
of all earlier versions need to be named. A pack built with no earlier pack files is checked as a first version. The
command prints the earlier versions that it compared, or a line saying that none were named, so that a pack file left
off the command line can be seen in the log.

A word whose lemma had another part of speech in the newest earlier version, which no word of the new version has, is
listed for review as part-of-speech-changed, with the old part of speech as the detail ("was NOUN"). It is not a
problem, and the pack file is written. The word has a new key, so the learner's history of the old word does not move to
it, and the change is worth a look when it comes from the tagger.

## The pack file

The pack file is a zip file with manifest.json and, under content/, each pack file as JSON, at the same path with
.json in place of .yaml. These changes are made to the files:

- each Markdown field (a key that ends in _md) gets a field beside it, ending in _html, with the Markdown rendered to
  sanitised HTML (franca.catalogue.rule_cards);
- the answer tests are left out of the lessons, because they are not imported;
- a picture whose media record has content_note: nudity is left out, with each place that uses it, until story E16-018
  is done. The media schema has no content_note yet, so a pack with one fails the schema check until the contract is
  changed.

The names in the zip file are manifest.json and content/ followed by a path of the file types in tools/validate_pack.py,
which allow lower-case letters, digits and hyphens, so that no name is a path out of the folder the zip file is
extracted to.

manifest.json has the format of the pack file (format), the pack id (the language code in pack.yaml) and the pack
version, the schema version, the build time in UTC, the distribution, the files with the SHA-256 and size of each, the
SHA-256 of the contents (content_sha256), and the media records that were left out. The schema version is the SHA-256 of
the lines `<SHA-256 of the file>  <file name>` for the schema files in contracts/pack, in name order. content_sha256 is
the SHA-256 of the same kind of lines for the files under content/, in the order of the manifest. The distribution is
private when a media record in the pack is private, and shareable otherwise (contracts/pack/README.md).

A pack built twice with the same build time has the same bytes, so a pack file can be built again and compared. The zip
entries have the build time, and the operating system recorded in them is Unix, whatever system the pack is built on.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import math
import os
import re
import stat
import sys
import tempfile
import unicodedata
import zipfile
from collections.abc import Collection, Iterator, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from functools import cache
from pathlib import Path
from types import ModuleType
from typing import Any, Protocol, cast

from franca.catalogue.articles import GENDER, DefiniteArticles, is_plural_cell
from franca.catalogue.item_keys import ITEM_KEY, KeyError_, Lexeme, assign_keys, base_key, identity
from franca.catalogue.rule_cards import render_markdown
from franca.checking import (
    Accepted,
    AnswerChecker,
    CheckerRule,
    CheckerRuleError,
    GapContext,
    Parser,
    Tolerance,
    check_answer,
    checker_rules,
    parser_for,
    text_around,
)
from franca.platform import iso, utc_now

PACK_FORMAT = 1
# The operating system recorded in a zip entry. 3 is Unix. The zipfile module records the system the code runs on.
ZIP_SYSTEM_UNIX = 3
PACK_FILE_SUFFIX = ".franca-pack.zip"

USAGE = """Usage: python -m franca.catalogue <pack folder> <output folder> [<pack file of an earlier version> ...]

Run it from the server folder of a checkout:
    PYTHONPATH=src uv run python -m franca.catalogue <pack folder> <output folder> [<earlier pack files>]

Name the pack file of each earlier version of the pack, so that the words keep their keys."""

# The rule names of tools/validate_pack.py for a file that was not read as YAML or not checked against its schema.
# A file with any other problem was read, so the builder can read its key to name the item.
NOT_READ = frozenset(
    {"missing-pack-file", "duplicate-key", "non-string-key", "yaml-syntax", "yaml-value", "too-deep", "too-large"}
    | {"encoding", "unreadable", "symlink", "not-a-file", "unknown-file-type", "unresolvable-ref"}
)
# The fields of a file that name it, in the order they are looked for.
KEY_FIELDS = ("key", "id", "sha256", "language")
PRINTABLE_ITEM = re.compile(r"[a-z0-9][a-z0-9:#._-]{0,199}")
PRINTABLE_DETAIL = re.compile(r"[a-z_]{1,40}")
SHA256 = re.compile(r"[0-9a-f]{64}")
MEDIA_REQUIRED = ("sha256", "mime", "byte_size", "rights_scope")
LESSON_REQUIRED = ("unit", "position", "role")
ACTIVITY_REQUIRED = ("type",)
MARKED_PICTURE_NOTE = "nudity"
# The answer tests are run with this tolerance (see the module docstring).
ANSWER_TEST_TOLERANCE: Tolerance = "lenient"


@dataclass(frozen=True)
class Problem:
    """One problem in a pack. Apart from the path and the item, none of the fields has text from the pack."""

    path: str
    rule: str
    item: str | None = None
    place: str | None = None
    detail: str | None = None

    def __str__(self) -> str:
        item = f" [{self.item}]" if self.item is not None else ""
        place = f" at {self.place}" if self.place is not None else ""
        detail = f" ({self.detail})" if self.detail is not None else ""
        return f"{validate_pack().shown_path(self.path)}{item}: {self.rule}{place}{detail}"


class BuildFailed(Exception):
    """The pack has problems, and no pack file was written."""

    def __init__(self, problems: list[Problem]) -> None:
        super().__init__(f"{len(problems)} problems in the pack")
        self.problems = problems


@dataclass(frozen=True)
class BuiltPack:
    """A pack file that was written, its manifest, the answer tests whose error type could not be compared, the words
    whose part of speech is not the one they had in the previous version, and the earlier versions that the word keys
    were compared with, from the oldest."""

    pack_file: Path
    manifest: dict[str, Any]
    error_types_not_checked: list[Problem] = field(default_factory=list)
    part_of_speech_changes: list[Problem] = field(default_factory=list)
    earlier_versions: list[str] = field(default_factory=list)


# --- the schema check, by tools/validate_pack.py


class ToolProblem(Protocol):
    path: str
    rule: str
    place: str | None


class ToolReport(Protocol):
    problems: list[ToolProblem]


def checkout() -> Path:
    """The root of the checkout this file is in (server/src/franca/catalogue/pack_build.py).

    It is worked out when the builder runs, not when the module is imported, because the server imports this module and
    is not run from a checkout.
    """
    return Path(__file__).resolve().parents[4]


@cache
def validate_pack() -> ModuleType:
    """tools/validate_pack.py from the same checkout. It is a script, not a package, so it is loaded from its path."""
    name = "franca_validate_pack"
    path = checkout() / "tools" / "validate_pack.py"
    spec = importlib.util.spec_from_file_location(name, path)
    if not path.is_file() or spec is None or spec.loader is None:
        raise RuntimeError(f"{path} was not found. The pack builder is run from a checkout of the repository.")
    module = importlib.util.module_from_spec(spec)
    # Registered in sys.modules because dataclasses look up the module of a class.
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def pack_files(folder: Path) -> list[Path]:
    return cast(list[Path], validate_pack().pack_files(folder))


def schema_problems(folder: Path) -> list[Problem]:
    report = cast(ToolReport, validate_pack().check_pack(folder))
    problems: list[Problem] = []
    for found in report.problems:
        document = None if found.rule in NOT_READ or found.rule.startswith("internal-error-") else document_or_none(folder / found.path)
        item = item_of(document)
        if found.path.startswith("media/") and found.rule == "required" and isinstance(document, dict) and "licence" not in document:
            problems.append(Problem(found.path, "missing-licence", item, "/licence"))
            if all(name in document for name in MEDIA_REQUIRED):
                continue
        problems.append(Problem(found.path, found.rule, item, found.place))
    return list(dict.fromkeys(problems))


class FileChanged(Exception):
    """A pack file that passed the schema check cannot be read again within the limits, or no longer passes."""


def read_document(path: Path) -> Any:
    """The document in a pack file, read with the limits and the YAML loader of tools/validate_pack.py.

    A symlink is not followed, and a named pipe is not waited for. Raises FileChanged when the file cannot be read
    within the limits.
    """
    tool = validate_pack()
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    try:
        descriptor = os.open(path, flags)
    except OSError:
        raise FileChanged from None
    with os.fdopen(descriptor, "rb") as file:
        if not stat.S_ISREG(os.fstat(file.fileno()).st_mode):
            raise FileChanged
        data = file.read(tool.MAX_FILE_BYTES + 1)
    if len(data) > tool.MAX_FILE_BYTES:
        raise FileChanged
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        raise FileChanged from None
    document, found = tool.load(text, tool.schema_names())
    if found:
        raise FileChanged
    return document


def document_or_none(path: Path) -> Any:
    try:
        return read_document(path)
    except FileChanged:
        return None


def checked_documents(folder: Path, sources: Sequence[str]) -> tuple[dict[str, Any], list[Problem]]:
    """The documents of the pack files, each read again and checked against its schema again (see the module docstring)."""
    tool = validate_pack()
    documents: dict[str, Any] = {}
    problems: list[Problem] = []
    for source in sources:
        try:
            document = read_document(folder / source)
            if not tool.validator(tool.schema_for(source)).is_valid(document):
                raise FileChanged
        except FileChanged, RecursionError:
            problems.append(Problem(source, "changed-during-build"))
            continue
        documents[source] = document
    return documents, problems


def item_of(document: Any) -> str | None:
    """The key that names a file, when it has the form of a key."""
    if not isinstance(document, dict):
        return None
    key = next((document[name] for name in KEY_FIELDS if name in document), None)
    return key if isinstance(key, str) and PRINTABLE_ITEM.fullmatch(key) else None


# --- the checks across files


def pointer(segments: Sequence[str | int]) -> str:
    return "".join("/" + str(segment).replace("~", "~0").replace("/", "~1") for segment in segments)


def non_finite_numbers(node: Any, segments: tuple[str | int, ...] = ()) -> Iterator[tuple[str | int, ...]]:
    """The places of the numbers that JSON cannot hold: NaN and the infinities."""
    if isinstance(node, float) and not math.isfinite(node):
        yield segments
    elif isinstance(node, dict):
        for key, value in node.items():
            yield from non_finite_numbers(value, (*segments, key))
    elif isinstance(node, list):
        for index, value in enumerate(node):
            yield from non_finite_numbers(value, (*segments, index))


def is_lesson(path: str) -> bool:
    return path.startswith("course/") and path.endswith(".lesson.yaml")


def item_at(document: dict[str, Any], path: str, segments: Sequence[str | int]) -> str | None:
    """The item a place in a file belongs to: the activity, for a place inside an activity that has an id, or the file."""
    file_item = item_of(document)
    if is_lesson(path) and len(segments) >= 2 and segments[0] == "activities" and isinstance(segments[1], int):
        activity_id = document["activities"][segments[1]].get("id")
        if file_item is not None and isinstance(activity_id, str):
            return f"{file_item}#{activity_id}"
    return file_item


def media_uses(node: Any, segments: tuple[str | int, ...] = ()) -> Iterator[tuple[tuple[str | int, ...], str]]:
    """The places that name a media file by its SHA-256: a value under media, or an entry in a list under photos."""

    def is_sha256(value: object) -> bool:
        return isinstance(value, str) and SHA256.fullmatch(value) is not None

    if isinstance(node, dict):
        for key, value in node.items():
            if key == "media" and is_sha256(value):
                yield (*segments, key), value
            elif key == "photos" and isinstance(value, list):
                yield from (((*segments, key, index), photo) for index, photo in enumerate(value) if is_sha256(photo))
            else:
                yield from media_uses(value, (*segments, key))
    elif isinstance(node, list):
        for index, value in enumerate(node):
            yield from media_uses(value, (*segments, index))


def licence_problems(documents: dict[str, Any]) -> Iterator[Problem]:
    recorded = {document["sha256"] for path, document in documents.items() if path.startswith("media/")}
    for path, document in documents.items():
        if path.startswith("media/"):
            continue
        for segments, sha in media_uses(document):
            if sha not in recorded:
                yield Problem(path, "missing-licence", item_at(document, path, segments), pointer(segments))


def translation_problems(path: str, document: dict[str, Any]) -> Iterator[Problem]:
    if is_lesson(path):
        title = document["title"]
        if not isinstance(title, dict):
            yield Problem(path, "missing-translation", item_of(document), "/title")
        for index, activity in enumerate(document["activities"]):
            if "segments" in activity and "en" not in activity:
                segments = ("activities", index, "en")
                yield Problem(path, "missing-translation", item_at(document, path, segments), pointer(segments))
    if path.startswith("media/"):
        for index, line in enumerate(document.get("transcript", [])):
            if "text_en" not in line:
                yield Problem(path, "missing-translation", item_of(document), pointer(("transcript", index, "text_en")))


def lesson_field_problems(path: str, document: dict[str, Any]) -> Iterator[Problem]:
    for name in LESSON_REQUIRED:
        if name not in document:
            yield Problem(path, "required-for-build", item_of(document), f"/{name}")
    for index, activity in enumerate(document["activities"]):
        for name in ACTIVITY_REQUIRED:
            if name not in activity:
                segments = ("activities", index, name)
                yield Problem(path, "required-for-build", item_at(document, path, segments), pointer(segments))


def gap_problems(path: str, document: dict[str, Any], varieties: set[str]) -> Iterator[Problem]:
    for index, activity in enumerate(document["activities"]):
        item = item_at(document, path, ("activities", index))
        answers = activity.get("answers", [])
        slots = {answer.get("slot", 0) for answer in answers}
        for position, segment in enumerate(activity.get("segments", [])):
            if "slot" in segment and segment["slot"] not in slots:
                yield Problem(path, "missing-answer", item, pointer(("activities", index, "segments", position)))
        for number, answer in enumerate(answers):
            preferred = sum(1 for accepted in answer["accepted"] if accepted.get("preferred", False))
            if preferred != 1:
                place = pointer(("activities", index, "answers", number))
                yield Problem(path, "preferred-answer", item, place, f"{preferred} preferred, 1 needed")
            for position, accepted in enumerate(answer["accepted"]):
                if "variety" in accepted and accepted["variety"] not in varieties:
                    place = pointer(("activities", index, "answers", number, "accepted", position, "variety"))
                    yield Problem(path, "unknown-variety", item, place)


@dataclass
class AnswerTestResults:
    problems: list[Problem] = field(default_factory=list)
    not_checked: list[Problem] = field(default_factory=list)


def shown(value: str | None) -> str:
    """A verdict or an error type from the checker, as it is printed. Anything else is printed as a question mark."""
    return value if value is not None and PRINTABLE_DETAIL.fullmatch(value) else "?"


@dataclass(frozen=True)
class AnswerTestTools:
    """What the answer tests are run with: the checker, the parser of the pack's language, the checker rules of each
    grammar point, the forms of each word and chunk, and the definite articles of a gender."""

    checker: AnswerChecker
    parse: Parser
    rules: dict[str, tuple[CheckerRule, ...]]
    forms: dict[str, list[str]]
    gender_articles: frozenset[str] = frozenset()


def run_answer_tests(path: str, document: dict[str, Any], varieties: set[str], tools: AnswerTestTools, results: AnswerTestResults) -> None:
    for index, activity in enumerate(document["activities"]):
        item = item_at(document, path, ("activities", index))
        answers = {answer.get("slot", 0): answer for answer in activity.get("answers", [])}
        keys = [*activity.get("items", []), *activity.get("production_targets", [])]
        other_forms = {text for key in keys for text in tools.forms.get(key, [])}
        grammar = dict.fromkeys([activity.get("grammar"), *activity.get("items", [])])
        rules = [rule for key in grammar if isinstance(key, str) for rule in tools.rules.get(key, ())]
        preferred = {
            slot: next((entry["text"] for entry in answer["accepted"] if entry.get("preferred")), answer["accepted"][0]["text"])
            for slot, answer in answers.items()
        }
        for number, test in enumerate(activity.get("answer_tests", [])):
            place = pointer(("activities", index, "answer_tests", number))
            variety = test.get("variety")
            if variety is not None and variety not in varieties:
                results.problems.append(Problem(path, "unknown-variety", item, f"{place}/variety"))
                continue
            answer = answers.get(test.get("slot", 0))
            if answer is None:
                results.problems.append(Problem(path, "answer-test-without-gap", item, place))
                continue
            accepted = [Accepted(entry["text"], entry.get("variety")) for entry in answer["accepted"]]
            before, after = text_around(activity.get("segments", []), test.get("slot", 0), preferred)
            context = GapContext(parse=tools.parse, rules=rules, before=before, after=after, gender_articles=tools.gender_articles)
            verdict = tools.checker(
                test["text"], accepted, variety, other_forms=other_forms, tolerance=ANSWER_TEST_TOLERANCE, context=context
            )
            expected_error = test.get("error_type")
            if verdict.verdict != test["expect"]:
                detail = f"expected {test['expect']}, got {shown(verdict.verdict)}"
                results.problems.append(Problem(path, "answer-test-failed", item, place, detail))
            elif expected_error is None or test["expect"] != "wrong":
                continue
            elif verdict.error_type is None:
                results.not_checked.append(Problem(path, "error-type-not-checked", item, place))
            elif verdict.error_type != expected_error:
                detail = f"expected {expected_error}, got {shown(verdict.error_type)}"
                results.problems.append(Problem(path, "answer-test-failed", item, place, detail))


# A word is a run of letters and digits. An apostrophe between two of them is part of the word, as in don't or
# auto's, and an apostrophe at the start or the end is not, so the Dutch short form 't is the word t.
WORD = re.compile(r"[^\W_]+(?:['\u2019][^\W_]+)*")


def words(text: str) -> tuple[str, ...]:
    """The words of a text or an id, in lower case. Anything that is not a letter, a digit or an apostrophe inside a
    word is a break between words."""
    return tuple(WORD.findall(text.casefold()))


def has_words(text: str, phrase: tuple[str, ...]) -> bool:
    found = words(text)
    return bool(phrase) and any(found[start : start + len(phrase)] == phrase for start in range(len(found) - len(phrase) + 1))


# The Universal Dependencies parts of speech of the closed word classes: pronouns, articles, prepositions,
# auxiliaries, conjunctions, numbers and particles. These words are in ordinary prompts.
CLOSED_CLASSES = frozenset({"ADP", "AUX", "CCONJ", "DET", "NUM", "PART", "PRON", "SCONJ"})


def closed_class_words(documents: dict[str, Any]) -> set[str]:
    """The keys of the pack's words that have a closed part of speech."""
    return {
        document["key"] for path, document in documents.items() if path.startswith("lexicon/") and document.get("upos") in CLOSED_CLASSES
    }


def item_forms(documents: dict[str, Any]) -> dict[str, list[str]]:
    """The lemma or the text and the forms of each word and chunk of the pack, by item key, for the answer checker, and
    for a noun the other article (story E03-009), as Course.other_forms gives them."""
    articles = DefiniteArticles.from_pack(documents["pack.yaml"])
    plural_cells = {cell["key"] for cell in documents["pack.yaml"].get("paradigm_cells", []) if is_plural_cell(cell.get("ud_feats"))}
    found: dict[str, list[str]] = {}
    for path, document in documents.items():
        if path.startswith(("lexicon/", "chunks/")):
            # A cell that has no form is written with nonexistent: true and no form.
            forms = document.get("forms", [])
            texts = [document.get("lemma"), document.get("text_tl"), *(form.get("form") for form in forms)]
            if articles is not None and document.get("upos") == "NOUN":
                genders = document.get("features", {}).get(GENDER, [])
                plurals = [form["form"] for form in forms if form.get("form") and form["cell"] in plural_cells]
                texts += sorted(articles.other_forms(genders, document["lemma"], plurals))
            found[document["key"]] = [text for text in texts if text]
    return found


def gender_problems(path: str, document: dict[str, Any], articles: DefiniteArticles | None) -> Iterator[Problem]:
    """A gender of a noun that has no article in a pack that names its definite articles (story E03-009)."""
    if articles is None or not path.startswith("lexicon/") or document.get("upos") != "NOUN":
        return
    for index, gender in enumerate(document.get("features", {}).get(GENDER, [])):
        if gender not in articles.by_gender:
            yield Problem(path, "gender-without-article", item_of(document), pointer(("features", GENDER, index)))


def answer_words(documents: dict[str, Any]) -> dict[str, list[tuple[str, ...]]]:
    """The ways of writing each word and chunk of the pack, by item key: the last part of the key, the lemma or the
    text, and the forms."""
    found: dict[str, list[tuple[str, ...]]] = {}
    for path, document in documents.items():
        if path.startswith(("lexicon/", "chunks/")):
            texts = [document["key"].rpartition(":")[2], document.get("lemma", ""), document.get("text_tl", "")]
            # A cell that has no form is written with nonexistent: true and no form.
            texts += [form.get("form", "") for form in document.get("forms", [])]
            found[document["key"]] = [phrase for text in texts if (phrase := words(text))]
    return found


# A way of writing a hidden answer, with where it comes from: "accepted answer" or "production target <n>".
Answer = tuple[str, tuple[str, ...]]


def is_recall_card(activity: dict[str, Any]) -> bool:
    return activity.get("type") == "retrieval_card" and activity.get("direction") == "recall"


def has_gaps(activity: dict[str, Any]) -> bool:
    """Whether the learner is given the activity as gaps to type in. An activity with a recording is given as media,
    as on the server, so its gaps are not shown and its production targets are not hidden."""
    return "media" not in activity and any("slot" in segment for segment in activity.get("segments", []))


def accepted_answers(activity: dict[str, Any]) -> list[Answer]:
    return [("accepted answer", words(accepted["text"])) for answer in activity.get("answers", []) for accepted in answer["accepted"]]


def target_answers(activity: dict[str, Any], written: dict[str, list[tuple[str, ...]]], leave_out: Collection[str] = ()) -> list[Answer]:
    """The ways of writing the production targets that are words or chunks, apart from those in leave_out. A grammar
    point is not one of them."""
    return [
        (f"production target {number}", phrase)
        for number, target in enumerate(activity.get("production_targets", []))
        if target not in leave_out
        for phrase in written.get(target, [])
    ]


def card_word(activity: dict[str, Any], written: dict[str, list[tuple[str, ...]]]) -> str | None:
    """The key of the word of a retrieval card: its first production target that is a word or a chunk, in the order of
    the keys, as on the server."""
    return next((target for target in sorted(activity.get("production_targets", [])) if target in written), None)


def shown_word(activity: dict[str, Any], written: dict[str, list[tuple[str, ...]]]) -> set[tuple[str, ...]]:
    """The ways of writing the word that a recognition card shows as its cue. Other activities show no word of their
    own."""
    if activity.get("type") != "retrieval_card" or activity.get("direction") != "recognise":
        return set()
    target = card_word(activity, written)
    return set(written[target]) if target is not None else set()


def named_fields(activity: dict[str, Any], index: int) -> list[tuple[tuple[str | int, ...], str]]:
    """The id and the course-language prompt of an activity, which are in the lesson before the learner answers. The
    English prompt is read as English, so a word in it that is spelled like the answer, such as "in" in "Fill in the
    gap", gives nothing away."""
    fields: list[tuple[tuple[str | int, ...], str]] = [(("activities", index, "id"), activity["id"])]
    prompt = activity.get("prompt", {})
    if "tl" in prompt:
        fields.append((("activities", index, "prompt", "tl"), prompt["tl"]))
    return fields


def own_answers(activities: Sequence[dict[str, Any]], written: dict[str, list[tuple[str, ...]]]) -> dict[int, tuple[str, list[Answer]]]:
    """The answers of the cards that hide words, by the index of the card, with the rule for a card that names one of
    them in its id or course-language prompt."""
    own: dict[int, tuple[str, list[Answer]]] = {}
    for index, activity in enumerate(activities):
        if is_recall_card(activity):
            own[index] = ("answer-in-recall-card", accepted_answers(activity) + target_answers(activity, written))
        elif has_gaps(activity):
            own[index] = ("answer-in-gap-activity", accepted_answers(activity) + target_answers(activity, written))
    return own


def hidden_answer_problems(
    path: str, document: dict[str, Any], written: dict[str, list[tuple[str, ...]]], closed: Collection[str]
) -> Iterator[Problem]:
    """The ids and prompts of a lesson's activities that name a word hidden on a card of the lesson (decision record
    0010). A card that names its own answer is answer-in-recall-card or answer-in-gap-activity, and an activity that
    names a word hidden on another card is word-hidden-elsewhere. The pack's text is not put in the problem."""
    activities = document["activities"]
    # A card that names one of its own answers has its own rule.
    own = own_answers(activities, written)
    # The words hidden from the other activities, with the card they are hidden on. The accepted answers of a gap and the
    # words with a closed part of speech are left out: like the answer of a grammar gap, such as an article, they are
    # words that ordinary prompts have in them.
    elsewhere: list[tuple[int, str, list[Answer]]] = []
    for index, (_, answers) in own.items():
        card = activities[index]
        if not is_recall_card(card):
            elsewhere.append((index, card["id"], target_answers(card, written, closed)))
        elif card_word(card, written) not in closed:
            elsewhere.append((index, card["id"], answers))
    for index, activity in enumerate(activities):
        shown = shown_word(activity, written)
        for segments, text in named_fields(activity, index):
            item = item_at(document, path, segments)
            rule, answers = own.get(index, ("", []))
            found = next((source for source, answer in answers if has_words(text, answer)), None)
            if found is not None:
                yield Problem(path, rule, item, pointer(segments), found)
                continue
            hidden = (
                f"hidden by {card}, {source}"
                for other, card, answers in elsewhere
                if other != index
                for source, answer in answers
                if answer not in shown and has_words(text, answer)
            )
            found = next(hidden, None)
            if found is not None:
                yield Problem(path, "word-hidden-elsewhere", item, pointer(segments), found)


@dataclass(frozen=True, slots=True)
class StepTexts:
    """The course-language texts of a rule step: its question, when it has one in the course language, and the answers
    of its outcomes that have one. The steps rung has both, and the hint rung has the question alone."""

    question: str | None
    outcomes: tuple[str, ...]


def step_texts(documents: dict[str, Any]) -> dict[str, StepTexts]:
    """The course-language texts of the rule steps of the pack, by step key (<rule key>#<step id>)."""
    return {
        f"{rule['key']}#{step['id']}": StepTexts(
            question=step["question"].get("tl"),
            outcomes=tuple(outcome["answer"]["tl"] for outcome in step["outcomes"] if "tl" in outcome["answer"]),
        )
        for path, document in documents.items()
        if is_grammar(path)
        for rule in document.get("rules", [])
        for step in rule["steps"]
    }


def help_texts(
    activity: dict[str, Any], index: int, steps: dict[str, StepTexts], checker_steps: dict[str, list[str]]
) -> Iterator[tuple[tuple[str | int, ...], str, str | None]]:
    """The course-language texts of an activity's help ladder that are read before the answer, each with its place and,
    for the text of a step, where in the step it is. These are the hint of each gap, the questions and the outcomes of
    the steps on each gap's path through the activity's rule (story E07-003), and the questions of the steps that the
    checker rules of the activity's grammar points name, when a gap has a hint. After a wrong answer whose feedback
    names a step, the hint is the question of that step, and a gap with no hint has no hint rung (help_rungs in
    franca.api.catalogue). A step on a path is given once for each gap whose path has it, and a checker rule's step that
    is on a path is given at its place on the path."""
    rule = activity.get("rule")
    on_paths: set[str] = set()
    for number, gap in enumerate(activity.get("answers", [])):
        hint = gap.get("hint", {})
        if "tl" in hint:
            yield ("activities", index, "answers", number, "hint", "tl"), hint["tl"], None
        if rule is None:
            continue
        for position, step in enumerate(gap.get("steps", [])):
            key = f"{rule}#{step['step']}"
            on_paths.add(key)
            texts = steps.get(key)
            if texts is None:
                continue
            place = ("activities", index, "answers", number, "steps", position)
            if texts.question is not None:
                yield place, texts.question, f"in the question of {key}"
            for outcome in texts.outcomes:
                yield place, outcome, f"in an outcome of {key}"
    if not any(gap.get("hint") for gap in activity.get("answers", [])):
        return
    grammar = dict.fromkeys([activity.get("grammar"), *activity.get("items", [])])
    named = dict.fromkeys(key for point in grammar if isinstance(point, str) for key in checker_steps.get(point, []))
    for key in named:
        texts = steps.get(key)
        if key not in on_paths and texts is not None and texts.question is not None:
            yield ("activities", index), texts.question, f"in the question of {key}"


def help_problems(
    path: str,
    document: dict[str, Any],
    written: dict[str, list[tuple[str, ...]]],
    steps: dict[str, StepTexts],
    checker_steps: dict[str, list[str]],
) -> Iterator[Problem]:
    """The hints and step texts of a lesson's gaps that have an answer of the activity in them (story E03-010). The
    answers and the word rules are those of answer-in-recall-card and answer-in-gap-activity. An activity with a
    recording is given to the learner as media, with no help ladder, so it is not looked at. The English of a hint or a
    step is not looked at. Two outcomes of one step with an answer in them are one problem. The pack's text is not put
    in the problem."""
    activities = document["activities"]
    own = own_answers(activities, written)
    found_problems: dict[Problem, None] = {}
    for index, activity in enumerate(activities):
        if not activity.get("answers") or "media" in activity:
            continue
        answers = own[index][1] if index in own else accepted_answers(activity)
        for segments, text, where in help_texts(activity, index, steps, checker_steps):
            found = next((source for source, answer in answers if has_words(text, answer)), None)
            if found is not None:
                detail = found if where is None else f"{found}, {where}"
                found_problems[Problem(path, "answer-in-help", item_at(document, path, segments), pointer(segments), detail)] = None
    yield from found_problems


def is_grammar(path: str) -> bool:
    return path.startswith("grammar/")


def is_combining_mark(text: str, position: int) -> bool:
    """True when the code point at position is a combining mark (Unicode category M). False at the end of the text."""
    return position < len(text) and unicodedata.category(text[position]).startswith("M")


def focus_problems(path: str, document: dict[str, Any]) -> Iterator[Problem]:
    """The rule examples whose focus is empty, goes past the end of tl or splits a letter from its combining mark. The
    schema has checked that start and end are whole numbers, with start at least 0 and end at least 1."""
    for rule_index, rule in enumerate(document.get("rules", [])):
        for example_index, example in enumerate(rule.get("examples", [])):
            focus = example.get("focus")
            if focus is None:
                continue
            if focus["start"] >= focus["end"]:
                detail = "empty"
            elif focus["end"] > len(example["tl"]):
                detail = "past the end"
            elif is_combining_mark(example["tl"], focus["start"]) or is_combining_mark(example["tl"], focus["end"]):
                detail = "splits a character"
            else:
                continue
            place = pointer(("rules", rule_index, "examples", example_index, "focus"))
            yield Problem(path, "focus-outside-example", item_of(document), place, detail)


def cross_file_problems(documents: dict[str, Any], checker: AnswerChecker) -> AnswerTestResults:
    varieties = {variety["code"] for variety in documents["pack.yaml"]["varieties"]}
    written = answer_words(documents)
    closed = closed_class_words(documents)
    results = AnswerTestResults(problems=list(licence_problems(documents)))
    rules: dict[str, tuple[CheckerRule, ...]] = {}
    for path, document in documents.items():
        if is_grammar(path):
            try:
                rules[document["key"]] = checker_rules(document)
            except CheckerRuleError as error:
                results.problems.append(Problem(path, "unreadable-checker-rule", item_of(document), error.place))
    articles = DefiniteArticles.from_pack(documents["pack.yaml"])
    gender_articles = frozenset() if articles is None else articles.gender_articles
    tools = AnswerTestTools(checker, parser_for(documents["pack.yaml"]["language"]), rules, item_forms(documents), gender_articles)
    steps = step_texts(documents)
    checker_steps = {key: [rule.step_key for rule in found if rule.step_key is not None] for key, found in rules.items()}
    for path, document in documents.items():
        results.problems.extend(
            Problem(path, "not-a-number", item_at(document, path, segments), pointer(segments)) for segments in non_finite_numbers(document)
        )
        results.problems.extend(translation_problems(path, document))
        results.problems.extend(gender_problems(path, document, articles))
        if is_grammar(path):
            results.problems.extend(focus_problems(path, document))
        if is_lesson(path):
            results.problems.extend(lesson_field_problems(path, document))
            results.problems.extend(gap_problems(path, document, varieties))
            results.problems.extend(hidden_answer_problems(path, document, written, closed))
            results.problems.extend(help_problems(path, document, written, steps, checker_steps))
            run_answer_tests(path, document, varieties, tools, results)
    return results


# --- the keys of the words (story E03-007)

# The longest item key that a pack file can hold (item_key in contracts/pack/common.schema.json).
MAX_ITEM_KEY = 139
VERSION = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+")
UPOS = re.compile(r"[A-Z]{1,10}")
EARLIER_UNREADABLE = "earlier-pack-unreadable"


@dataclass(frozen=True)
class EarlierWord:
    """A word of an earlier version of the pack, with its lemma in Unicode form NFC."""

    key: str
    lemma: str
    upos: str


@dataclass(frozen=True)
class EarlierVersion:
    """The version number and the words of an earlier version of the pack, read from its pack file."""

    version: tuple[int, ...]
    words: tuple[EarlierWord, ...]


@dataclass(frozen=True)
class EarlierWords:
    """What the builder knows about the words of the pack's earlier versions.

    keys has the key of each word (lemma in NFC, part of speech) in the earlier versions, from the newest version that
    has the word. reserved has each word key of the earlier versions. newest has the words of the newest version.
    versions has the version numbers that were read, from the oldest.
    """

    keys: dict[tuple[str, str], str] = field(default_factory=dict)
    reserved: frozenset[str] = frozenset()
    newest: tuple[EarlierWord, ...] = ()
    versions: tuple[str, ...] = ()


class EarlierPackProblem(Exception):
    """A pack file of an earlier version that cannot be used. The detail has no text from the pack."""

    def __init__(self, rule: str, detail: str | None = None) -> None:
        super().__init__(rule if detail is None else f"{rule}: {detail}")
        self.rule = rule
        self.detail = detail


def version_number(version: str) -> tuple[int, ...]:
    """A version in the form MAJOR.MINOR.PATCH as numbers, so that 0.0.10 comes after 0.0.9."""
    return tuple(int(part) for part in version.split("."))


def read_entry(archive: zipfile.ZipFile, name: str) -> bytes:
    """An entry of a pack file, read up to the size limit of tools/validate_pack.py. Raises KeyError when the entry is
    not there."""
    limit: int = validate_pack().MAX_FILE_BYTES
    with archive.open(name) as entry:
        data = entry.read(limit + 1)
    if len(data) > limit:
        raise EarlierPackProblem(EARLIER_UNREADABLE, "a file is too large")
    return data


def is_file_entry(entry: object) -> bool:
    return isinstance(entry, dict) and all(isinstance(entry.get(name), str) for name in ("path", "source", "sha256"))


def earlier_manifest(archive: zipfile.ZipFile) -> dict[str, Any]:
    """The manifest of an earlier pack file, with its format, version and list of files checked."""
    try:
        data = read_entry(archive, "manifest.json")
    except KeyError:
        raise EarlierPackProblem(EARLIER_UNREADABLE, "no manifest") from None
    try:
        manifest = json.loads(data)
    except ValueError, RecursionError:
        manifest = None
    if not isinstance(manifest, dict):
        raise EarlierPackProblem(EARLIER_UNREADABLE, "the manifest cannot be read")
    if manifest.get("format") != PACK_FORMAT:
        raise EarlierPackProblem(EARLIER_UNREADABLE, "another format")
    version = manifest.get("version")
    if not isinstance(version, str) or not VERSION.fullmatch(version):
        raise EarlierPackProblem(EARLIER_UNREADABLE, "no version")
    files = manifest.get("files")
    if not isinstance(files, list) or not all(is_file_entry(entry) for entry in files):
        raise EarlierPackProblem(EARLIER_UNREADABLE, "no list of files")
    return manifest


def earlier_word(data: bytes) -> EarlierWord:
    """The key, the lemma and the part of speech of a lexicon file of an earlier pack file."""
    try:
        word = json.loads(data)
    except ValueError, RecursionError:
        word = None
    if (
        not isinstance(word, dict)
        or not isinstance(key := word.get("key"), str)
        or not ITEM_KEY.fullmatch(key)
        or not isinstance(lemma := word.get("lemma"), str)
        or not isinstance(upos := word.get("upos"), str)
        or not UPOS.fullmatch(upos)
    ):
        raise EarlierPackProblem(EARLIER_UNREADABLE, "a word cannot be read")
    return EarlierWord(key, unicodedata.normalize("NFC", lemma), upos)


def earlier_lexicon(archive: zipfile.ZipFile, files: list[dict[str, str]]) -> Iterator[EarlierWord]:
    """The words of an earlier pack file: its lexicon files that the manifest lists, each checked against its hash."""
    for entry in files:
        if not entry["source"].startswith("lexicon/"):
            continue
        try:
            data = read_entry(archive, entry["path"])
        except KeyError:
            raise EarlierPackProblem(EARLIER_UNREADABLE, "a file is missing") from None
        if hashlib.sha256(data).hexdigest() != entry["sha256"]:
            raise EarlierPackProblem(EARLIER_UNREADABLE, "a file does not match its hash")
        yield earlier_word(data)


def read_earlier_version(pack_file: Path, language: str, version: tuple[int, ...]) -> EarlierVersion:
    """The words of the pack file of an earlier version of the pack being built. Raises EarlierPackProblem when the pack
    file cannot be read, is for another language, or is not for an earlier version."""
    try:
        with zipfile.ZipFile(pack_file) as archive:
            manifest = earlier_manifest(archive)
            if manifest.get("pack") != language:
                raise EarlierPackProblem("earlier-pack-other-language")
            earlier = version_number(manifest["version"])
            if earlier >= version:
                raise EarlierPackProblem("earlier-pack-not-earlier")
            return EarlierVersion(earlier, tuple(earlier_lexicon(archive, manifest["files"])))
    except OSError, EOFError, RuntimeError, NotImplementedError, zipfile.BadZipFile:
        # zipfile raises these for a file that is not a zip file, a damaged entry, an encrypted entry or a compression
        # method that it does not have.
        raise EarlierPackProblem(EARLIER_UNREADABLE, "not a zip file") from None


def read_earlier_versions(pack_files: Sequence[Path], pack: dict[str, Any]) -> tuple[EarlierWords, list[Problem]]:
    """What the pack files of the earlier versions say about their words, and the problems with the pack files. A
    problem has the name of the pack file as its path."""
    versions: list[EarlierVersion] = []
    problems: list[Problem] = []
    for pack_file in pack_files:
        try:
            versions.append(read_earlier_version(pack_file, pack["language"], version_number(pack["version"])))
        except EarlierPackProblem as found:
            problems.append(Problem(pack_file.name, found.rule, detail=found.detail))
    versions.sort(key=lambda earlier: earlier.version)
    words = EarlierWords(
        keys={(word.lemma, word.upos): word.key for earlier in versions for word in earlier.words},
        reserved=frozenset(word.key for earlier in versions for word in earlier.words),
        newest=versions[-1].words if versions else (),
        versions=tuple(".".join(str(part) for part in earlier.version) for earlier in versions),
    )
    return words, problems


def lexicon_in_frequency_order(documents: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    """The lexicon files by frequency rank, with the words that have no rank after the others, and then by path."""
    lexicon = [(path, document) for path, document in documents.items() if path.startswith("lexicon/")]
    return sorted(lexicon, key=lambda entry: (entry[1].get("frequency_rank") is None, entry[1].get("frequency_rank", 0), entry[0]))


def has_automatic_key(language: str, lexeme: Lexeme) -> bool:
    """Whether the key rule gives the lemma a key that a pack file can hold."""
    try:
        return len(base_key(language, lexeme)) <= MAX_ITEM_KEY
    except KeyError_:
        return False


def no_automatic_key(path: str, document: dict[str, Any]) -> Problem:
    """The problem for a word that needs a key given by hand. It names the lemma, with the escapes of a path."""
    lemma = validate_pack().shown_path(document["lemma"])
    return Problem(path, "no-automatic-key", item_of(document), "/lemma", f"lemma {lemma}")


def lexeme_key_problems(documents: dict[str, Any], earlier: EarlierWords) -> Iterator[Problem]:
    """The words whose key is not the one that the key rule in franca.catalogue.item_keys gives them, the words with no
    automatic key, and the words that are in two lexicon files. A word in an earlier version keeps its key, and a new
    word is numbered in frequency order."""
    language = documents["pack.yaml"]["language"]
    numbered: list[tuple[str, dict[str, Any], Lexeme]] = []
    first_file: dict[tuple[str, str], str] = {}
    for path, document in lexicon_in_frequency_order(documents):
        lexeme = Lexeme(document["lemma"], document["upos"])
        if identity(lexeme) in first_file:
            detail = f"same lemma and part of speech as {first_file[identity(lexeme)]}"
            yield Problem(path, "duplicate-lexeme", item_of(document), "/lemma", detail)
            continue
        first_file[identity(lexeme)] = path
        if identity(lexeme) in earlier.keys or has_automatic_key(language, lexeme):
            numbered.append((path, document, lexeme))
        else:
            yield no_automatic_key(path, document)
    keys = assign_keys(language, [lexeme for _, _, lexeme in numbered], earlier.keys, set(earlier.reserved))
    for path, document, lexeme in numbered:
        expected = keys[identity(lexeme)]
        if identity(lexeme) not in earlier.keys and len(expected) > MAX_ITEM_KEY:
            # The plain key fits, but the number makes it too long for a lexicon file.
            yield no_automatic_key(path, document)
            continue
        if document["key"] == expected:
            continue
        if identity(lexeme) in earlier.keys:
            yield Problem(path, "lexeme-key-changed", item_of(document), "/key", f"previous key {expected}")
        else:
            yield Problem(path, "lexeme-key-rule", item_of(document), "/key", f"expected {expected}")


def part_of_speech_changes(documents: dict[str, Any], earlier: EarlierWords) -> list[Problem]:
    """The words whose lemma had another part of speech in the newest earlier version, which the new version no longer
    has. Such a word gets a new key, so the change is listed for review."""
    before: dict[str, set[str]] = {}
    for word in earlier.newest:
        before.setdefault(word.lemma, set()).add(word.upos)
    lexicon = lexicon_in_frequency_order(documents)
    now: dict[str, set[str]] = {}
    for _, document in lexicon:
        now.setdefault(unicodedata.normalize("NFC", document["lemma"]), set()).add(document["upos"])
    changes: list[Problem] = []
    for path, document in lexicon:
        lemma = unicodedata.normalize("NFC", document["lemma"])
        old = before.get(lemma, set())
        gone = old - now[lemma]
        if gone and document["upos"] not in old:
            changes.append(Problem(path, "part-of-speech-changed", item_of(document), "/upos", "was " + ", ".join(sorted(gone))))
    return changes


# --- the changes made to the files


def leave_out_marked_pictures(documents: dict[str, Any]) -> tuple[dict[str, Any], list[Problem]]:
    """The documents without the pictures marked content_note: nudity, and a note for each media record left out.

    A place that uses such a picture is left out with it: an entry in a list of pictures (of a sense), an entry in a
    list of photos, and a media field (of an activity). The documents given are not changed.
    """
    marked = {
        path: document["sha256"]
        for path, document in documents.items()
        if path.startswith("media/")
        and document.get("content_note") == MARKED_PICTURE_NOTE
        and str(document.get("mime", "")).startswith("image/")
    }
    hashes = set(marked.values())
    kept = {path: without_media(document, hashes) for path, document in documents.items() if path not in marked}
    return kept, [Problem(path, "content-note-nudity", sha) for path, sha in marked.items()]


def without_media(node: Any, hashes: set[str]) -> Any:
    """A copy of a document without the places that use the media files in hashes (see leave_out_marked_pictures)."""
    if isinstance(node, list):
        return [without_media(value, hashes) for value in node]
    if not isinstance(node, dict):
        return node
    kept: dict[str, Any] = {}
    for key, value in node.items():
        if key == "media" and value in hashes:
            continue
        if key == "pictures" and isinstance(value, list):
            value = [picture for picture in value if not (isinstance(picture, dict) and picture.get("media") in hashes)]
        elif key == "photos" and isinstance(value, list):
            value = [photo for photo in value if photo not in hashes]
        kept[key] = without_media(value, hashes)
    return kept


def with_html(node: Any) -> Any:
    """A document with an _html field beside each Markdown field (a key that ends in _md)."""
    if isinstance(node, dict):
        changed = {key: with_html(value) for key, value in node.items()}
        for key, value in node.items():
            if key.endswith("_md") and isinstance(value, str):
                changed[key.removesuffix("_md") + "_html"] = render_markdown(value)
        return changed
    if isinstance(node, list):
        return [with_html(value) for value in node]
    return node


def without_answer_tests(document: dict[str, Any]) -> dict[str, Any]:
    activities = [{key: value for key, value in activity.items() if key != "answer_tests"} for activity in document["activities"]]
    return document | {"activities": activities}


def prepared(path: str, document: Any) -> Any:
    document = with_html(document)
    return without_answer_tests(document) if is_lesson(path) else document


# --- the pack file


def sha256_lines(entries: Sequence[tuple[str, bytes]]) -> str:
    lines = "".join(f"{hashlib.sha256(data).hexdigest()}  {name}\n" for name, data in entries)
    return hashlib.sha256(lines.encode("utf-8")).hexdigest()


def schema_version() -> str:
    schemas = checkout() / "contracts" / "pack"
    return sha256_lines([(path.name, path.read_bytes()) for path in sorted(schemas.glob("*.schema.json"))])


def content_path(source: str) -> str:
    return "content/" + source.removesuffix(".yaml") + ".json"


def as_json(value: Any) -> bytes:
    """A document as compact JSON with sorted keys. Raises ValueError for NaN or an infinity, which JSON cannot hold."""
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def write_zip(target: Path, entries: Sequence[tuple[str, bytes]], built_at: datetime) -> None:
    """Writes the entries to a zip file, in the order given, with the build time on each, so the bytes repeat."""
    target.parent.mkdir(parents=True, exist_ok=True)
    moment = built_at.astimezone(UTC)
    stamp = (moment.year, moment.month, moment.day, moment.hour, moment.minute, moment.second)
    handle, temporary = tempfile.mkstemp(dir=target.parent, prefix=".", suffix=".partial")
    try:
        with os.fdopen(handle, "wb") as file, zipfile.ZipFile(file, "w") as archive:
            for name, data in entries:
                info = zipfile.ZipInfo(name, date_time=stamp)
                info.compress_type = zipfile.ZIP_DEFLATED
                info.create_system = ZIP_SYSTEM_UNIX
                info.external_attr = 0o644 << 16
                archive.writestr(info, data)
        os.replace(temporary, target)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise


def build_pack(
    folder: Path, out_dir: Path, *, checker: AnswerChecker = check_answer, now: datetime | None = None, earlier: Sequence[Path] = ()
) -> BuiltPack:
    """Checks the pack in folder and writes its pack file to out_dir, or raises BuildFailed with the problems.

    checker runs the answer tests. It is the answer checker of franca.checking, unless a test passes another one.
    earlier has the pack files of the pack's earlier versions, whose word keys are kept and reserved.
    """
    problems = schema_problems(folder)
    if problems:
        raise BuildFailed(problems)
    sources = sorted(path.relative_to(folder).as_posix() for path in pack_files(folder))
    documents, problems = checked_documents(folder, sources)
    if problems:
        raise BuildFailed(problems)
    earlier_words, problems = read_earlier_versions(earlier, documents["pack.yaml"])
    if problems:
        raise BuildFailed(problems)
    results = cross_file_problems(documents, checker)
    problems = results.problems + list(lexeme_key_problems(documents, earlier_words))
    if problems:
        raise BuildFailed(problems)

    kept, left_out = leave_out_marked_pictures(documents)
    contents = [(content_path(source), as_json(prepared(source, document))) for source, document in kept.items()]
    built_at = now if now is not None else utc_now()
    pack = documents["pack.yaml"]
    private = any(document["rights_scope"] == "private" for path, document in kept.items() if path.startswith("media/"))
    manifest: dict[str, Any] = {
        "format": PACK_FORMAT,
        "pack": pack["language"],
        "version": pack["version"],
        "schema_version": schema_version(),
        "built_at": iso(built_at),
        "distribution": "private" if private else "shareable",
        "content_sha256": sha256_lines(contents),
        "files": [
            {"path": name, "source": source, "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}
            for source, (name, data) in zip(kept, contents, strict=True)
        ],
        "left_out": [{"path": note.path, "reason": note.rule} for note in left_out],
    }
    pack_file = out_dir / f"{pack['language']}-{pack['version']}{PACK_FILE_SUFFIX}"
    write_zip(pack_file, [("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8")), *contents], built_at)
    return BuiltPack(
        pack_file, manifest, results.not_checked, part_of_speech_changes(documents, earlier_words), list(earlier_words.versions)
    )


def main(arguments: Sequence[str]) -> int:
    if len(arguments) < 2:
        print(USAGE, file=sys.stderr)
        return 2
    folder, out_dir, earlier = Path(arguments[0]), Path(arguments[1]), [Path(argument) for argument in arguments[2:]]
    if not folder.is_dir():
        print(f"{validate_pack().shown_path(arguments[0])} is not a folder.\n\n{USAGE}", file=sys.stderr)
        return 2
    for pack_file in earlier:
        if not pack_file.is_file():
            print(f"{validate_pack().shown_path(str(pack_file))} is not a file.\n\n{USAGE}", file=sys.stderr)
            return 2
    try:
        built = build_pack(folder, out_dir, earlier=earlier)
    except BuildFailed as failure:
        for problem in failure.problems:
            print(problem)
        print(f"Problems: {len(failure.problems)}. No pack file was written.")
        return 1
    for note in built.error_types_not_checked:
        print(note)
    if built.error_types_not_checked:
        count = len(built.error_types_not_checked)
        print(f"Expected error types not compared: {count}. The answer checker named no error type for these answers.")
    for note in built.part_of_speech_changes:
        print(note)
    if built.part_of_speech_changes:
        count = len(built.part_of_speech_changes)
        print(f"Changes of part of speech: {count}. These words have new keys. Check that the new part of speech is right for them.")
    if built.earlier_versions:
        print(f"Earlier versions compared: {', '.join(built.earlier_versions)}.")
    else:
        print("No pack files of earlier versions were named, so the word keys were checked as in a first version.")
    print(f"Wrote {built.pack_file}.")
    print(f"Files: {len(built.manifest['files'])}. Pictures left out: {len(built.manifest['left_out'])}.")
    return 0
