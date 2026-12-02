"""The pack builder (story E03-002), which writes a versioned pack file for a pack that passes its checks.

The broken packs in these tests are copies of the fixture pack in packs/fixture with one change each. The made-up
values PACK_VALUE and PACK_KEY are written into some of them, because the problems are printed without text from the
pack (the reason is in the docstring of franca.catalogue.pack_build).
"""

from __future__ import annotations

import hashlib
import inspect
import json
import re
import shutil
import zipfile
from collections.abc import Callable, Collection, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
import yaml

from franca.catalogue import BuildFailed, BuiltPack, Problem, build_pack
from franca.catalogue import pack_build as pack_build_module
from franca.catalogue.pack_build import as_json, leave_out_marked_pictures, main
from franca.checking import Accepted, GapContext, Tolerance, Verdict, check_answer

ROOT = Path(__file__).resolve().parents[3]
FIXTURE = ROOT / "packs" / "fixture"
LESSON = "course/u05-l03.lesson.yaml"
LESSON_KEY = "fx:lesson:a1-u05-l03"
BUILT_AT = datetime(2026, 12, 1, 9, 30, 15, 250000, tzinfo=UTC)
PACK_VALUE = "ZZ-PACK_VALUE-ZZ"
PACK_KEY = "zz-secret-key-zz"
PICTURE = "2c26b46b68ffc68ff99b453c1d30413413422d706483bfa0f98a5e886266e7ae"


@pytest.fixture
def pack(tmp_path: Path) -> Path:
    """A copy of the fixture pack that a test can change."""
    copy = tmp_path / "pack"
    shutil.copytree(FIXTURE, copy)
    return copy


def edit(pack: Path, relative: str, change: Callable[[Any], None]) -> None:
    path = pack / relative
    document = yaml.safe_load(path.read_text(encoding="utf-8"))
    change(document)
    path.write_text(yaml.safe_dump(document, allow_unicode=True, sort_keys=False), encoding="utf-8")


def activity(document: dict[str, Any], activity_id: str) -> dict[str, Any]:
    found: dict[str, Any] = next(entry for entry in document["activities"] if entry.get("id") == activity_id)
    return found


def build(folder: Path, out_dir: Path) -> BuiltPack:
    return build_pack(folder, out_dir, now=BUILT_AT)


def problems_of(pack: Path, tmp_path: Path) -> list[Problem]:
    with pytest.raises(BuildFailed) as failure:
        build(pack, tmp_path / "out")
    assert not (tmp_path / "out").exists() or not any((tmp_path / "out").iterdir()), "a failed build writes no pack file"
    return failure.value.problems


def lines_of(pack: Path, tmp_path: Path) -> list[str]:
    return [str(problem) for problem in problems_of(pack, tmp_path)]


# --- the fixture pack (criteria 2 and 5)


@pytest.fixture
def built(tmp_path: Path) -> BuiltPack:
    return build(FIXTURE, tmp_path / "out")


def read_zip(path: Path) -> dict[str, bytes]:
    with zipfile.ZipFile(path) as archive:
        return {name: archive.read(name) for name in archive.namelist()}


def test_the_fixture_pack_is_built_into_a_versioned_pack_file(built: BuiltPack, tmp_path: Path) -> None:
    assert built.pack_file == tmp_path / "out" / "fx-0.1.0.franca-pack.zip"
    assert built.pack_file.is_file()


def test_the_manifest_names_the_pack_its_version_the_schema_version_and_the_build_time(built: BuiltPack) -> None:
    manifest = json.loads(read_zip(built.pack_file)["manifest.json"])
    assert manifest == built.manifest
    assert manifest["format"] == 1
    assert manifest["pack"] == "fx"
    assert manifest["version"] == "0.1.0"
    assert manifest["built_at"] == "2026-12-01T09:30:15.250Z"
    assert re.fullmatch(r"[0-9a-f]{64}", manifest["schema_version"])


def test_the_schema_version_is_the_hash_of_the_pack_schemas(built: BuiltPack) -> None:
    schemas = sorted((ROOT / "contracts" / "pack").glob("*.schema.json"))
    lines = "".join(f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.name}\n" for path in schemas)
    assert built.manifest["schema_version"] == hashlib.sha256(lines.encode()).hexdigest()


def test_the_manifest_lists_each_file_with_its_sha256_and_size(built: BuiltPack) -> None:
    entries = read_zip(built.pack_file)
    listed = built.manifest["files"]
    assert sorted(entries) == sorted(["manifest.json", *(entry["path"] for entry in listed)])
    for entry in listed:
        assert entry["sha256"] == hashlib.sha256(entries[entry["path"]]).hexdigest()
        assert entry["bytes"] == len(entries[entry["path"]])


def test_each_file_of_the_fixture_pack_is_in_the_pack_file(built: BuiltPack) -> None:
    sources = sorted(path.relative_to(FIXTURE).as_posix() for path in FIXTURE.rglob("*.yaml"))
    assert [entry["source"] for entry in built.manifest["files"]] == sources
    lexeme = json.loads(read_zip(built.pack_file)["content/lexicon/zakje.json"])
    assert lexeme == yaml.safe_load((FIXTURE / "lexicon" / "zakje.yaml").read_text(encoding="utf-8"))


def test_the_content_hash_covers_the_listed_files(built: BuiltPack) -> None:
    lines = "".join(f"{entry['sha256']}  {entry['path']}\n" for entry in built.manifest["files"])
    assert built.manifest["content_sha256"] == hashlib.sha256(lines.encode()).hexdigest()


def test_a_pack_with_a_private_media_file_is_private(built: BuiltPack, pack: Path, tmp_path: Path) -> None:
    assert built.manifest["distribution"] == "private"
    (pack / "media" / "fixture-pair-b.yaml").unlink()
    edit(pack, "sounds/ui-uu.yaml", lambda document: document["minimal_pairs"][0]["recordings"].pop(1))
    assert build(pack, tmp_path / "shareable").manifest["distribution"] == "shareable"


def test_the_same_pack_and_build_time_give_the_same_pack_file(built: BuiltPack, tmp_path: Path) -> None:
    again = build(FIXTURE, tmp_path / "again")
    assert again.pack_file.read_bytes() == built.pack_file.read_bytes()


def test_the_zip_entries_have_the_build_time_and_no_operating_system_of_their_own(built: BuiltPack) -> None:
    # A zip file keeps times to two seconds, so 09:30:15 is written as 09:30:14.
    with zipfile.ZipFile(built.pack_file) as archive:
        entries = archive.infolist()
    assert {entry.date_time for entry in entries} == {(2026, 12, 1, 9, 30, 14)}
    assert {entry.create_system for entry in entries} == {3}


def test_a_pack_built_on_windows_records_unix_in_its_zip_entries(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # zipfile records the operating system it runs on (0 on Windows), which would change the bytes of the pack file.
    monkeypatch.setattr("zipfile.sys.platform", "win32")
    with zipfile.ZipFile(build(FIXTURE, tmp_path / "out").pack_file) as archive:
        assert {entry.create_system for entry in archive.infolist()} == {3}


def test_the_zip_entry_names_cannot_leave_the_folder_they_are_extracted_to(built: BuiltPack) -> None:
    with zipfile.ZipFile(built.pack_file) as archive:
        names = archive.namelist()
    assert names[0] == "manifest.json"
    assert all(re.fullmatch(r"content/[a-z0-9-]+(/[a-z0-9-]+)*(\.[a-z0-9-]+)*\.json", name) for name in names[1:])


def test_the_answer_tests_are_run_with_the_answer_checker_of_franca_checking() -> None:
    assert inspect.signature(build_pack).parameters["checker"].default is check_answer


def test_the_answer_tests_are_not_in_the_pack_file(built: BuiltPack) -> None:
    lesson = json.loads(read_zip(built.pack_file)["content/course/u05-l03.lesson.json"])
    assert all("answer_tests" not in entry for entry in lesson["activities"])


def test_the_error_types_of_the_fixture_answer_tests_are_compared(built: BuiltPack) -> None:
    # The answer test "fixture wrong answer" expects word_choice, which the fixture's checker rule names (story E07-002).
    assert built.error_types_not_checked == []


def test_an_error_type_that_the_checker_cannot_name_is_reported_as_not_checked(pack: Path, tmp_path: Path) -> None:
    def checker(
        answer: str,
        accepted: Sequence[Accepted],
        variety: str | None,
        *,
        other_forms: Collection[str] = (),
        tolerance: Tolerance = "lenient",
        context: GapContext | None = None,
    ) -> Verdict:
        return check_answer(answer, accepted, variety, other_forms=other_forms, tolerance=tolerance)

    assert build_pack(pack, tmp_path / "out", checker=checker, now=BUILT_AT).error_types_not_checked == [
        Problem(LESSON, "error-type-not-checked", f"{LESSON_KEY}#fill-gap", "/activities/2/answer_tests/2")
    ]


def test_the_checker_is_given_the_parser_the_rules_and_the_text_around_the_gap(pack: Path, tmp_path: Path) -> None:
    contexts: list[GapContext | None] = []

    def checker(
        answer: str,
        accepted: Sequence[Accepted],
        variety: str | None,
        *,
        other_forms: Collection[str] = (),
        tolerance: Tolerance = "lenient",
        context: GapContext | None = None,
    ) -> Verdict:
        contexts.append(context)
        return check_answer(answer, accepted, variety, other_forms=other_forms, tolerance=tolerance, context=context)

    build_pack(pack, tmp_path / "out", checker=checker, now=BUILT_AT)
    context = contexts[0]
    assert context is not None
    assert (context.before, context.after) == ("Fixture text before the gap ", " fixture text after the gap.")
    assert [rule.id for rule in context.rules] == ["geen-before-noun"]


def test_a_checker_rule_whose_match_cannot_be_read_is_a_problem(pack: Path, tmp_path: Path) -> None:
    edit(pack, "grammar/niet-geen.yaml", lambda document: document["checker_rules"][0].update(match={"given": {"txt": "x"}}))
    # Without the rule, the answer test that expects its error type gets another one.
    assert lines_of(pack, tmp_path) == [
        "grammar/niet-geen.yaml [fx:grammar:niet-geen]: unreadable-checker-rule at /checker_rules/0/match/given/txt",
        f"{LESSON} [{LESSON_KEY}#fill-gap]: answer-test-failed at /activities/2/answer_tests/2 (expected word_choice, got extra_word)",
    ]


# --- numbers that JSON cannot hold


def test_a_number_that_is_not_a_number_is_a_problem(pack: Path, tmp_path: Path) -> None:
    # .nan passes the schema, because a comparison with NaN is never true, but JSON has no NaN.
    edit(pack, "course/a1-shop.can-do.yaml", lambda document: document["components"]["vocabulary"][1].update(weight=float("nan")))
    assert lines_of(pack, tmp_path) == ["course/a1-shop.can-do.yaml [fx:can-do:a1-shop]: not-a-number at /components/vocabulary/1/weight"]


@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
def test_a_number_that_json_cannot_hold_is_not_written(value: float) -> None:
    with pytest.raises(ValueError):
        as_json({"weight": value})


# --- a file that changes after the schema check


def test_a_file_that_no_longer_passes_its_schema_when_it_is_read_again_is_a_problem(
    pack: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The schema check is skipped here, as if the file had been changed after it was checked.
    monkeypatch.setattr(pack_build_module, "schema_problems", lambda folder: [])
    edit(pack, "lexicon/zakje.yaml", lambda document: document.pop("lemma"))
    (pack / "chunks" / "nodig-hebben.yaml").write_text("key: [unclosed\n", encoding="utf-8")
    assert lines_of(pack, tmp_path) == ["chunks/nodig-hebben.yaml: changed-during-build", "lexicon/zakje.yaml: changed-during-build"]


def test_a_file_replaced_by_a_symlink_after_the_schema_check_is_not_read(
    pack: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    outside = tmp_path / "outside.yaml"
    outside.write_text((pack / "lexicon" / "zakje.yaml").read_text(encoding="utf-8"), encoding="utf-8")
    sources = [path for path in sorted(pack.rglob("*.yaml"))]
    (pack / "lexicon" / "zakje.yaml").unlink()
    (pack / "lexicon" / "zakje.yaml").symlink_to(outside)
    monkeypatch.setattr(pack_build_module, "schema_problems", lambda folder: [])
    monkeypatch.setattr(pack_build_module, "pack_files", lambda folder: sources)
    assert lines_of(pack, tmp_path) == ["lexicon/zakje.yaml: changed-during-build"]


# --- schema errors (criterion 1)


def test_a_schema_error_names_the_file_the_item_and_the_rule(pack: Path, tmp_path: Path) -> None:
    edit(pack, "lexicon/zakje.yaml", lambda document: document.pop("lemma"))
    assert lines_of(pack, tmp_path) == ['lexicon/zakje.yaml [fx:lexeme:zakje]: required at ""']


def test_a_schema_error_in_a_file_that_cannot_be_read_names_the_file(pack: Path, tmp_path: Path) -> None:
    (pack / "chunks" / "nodig-hebben.yaml").write_text("key: [unclosed\n", encoding="utf-8")
    assert lines_of(pack, tmp_path) == ["chunks/nodig-hebben.yaml: yaml-syntax at line 2, column 1"]


def test_a_value_that_is_not_a_key_is_not_printed_as_the_item(pack: Path, tmp_path: Path) -> None:
    edit(pack, "lexicon/zakje.yaml", lambda document: document.update(key=PACK_VALUE))
    lines = lines_of(pack, tmp_path)
    assert lines == ["lexicon/zakje.yaml: pattern at /key"]


def test_a_pack_without_pack_yaml_is_refused(pack: Path, tmp_path: Path) -> None:
    (pack / "pack.yaml").unlink()
    assert "pack.yaml: missing-pack-file" in lines_of(pack, tmp_path)


# --- missing translations (criterion 1)


def test_a_lesson_title_in_one_language_is_a_missing_translation(pack: Path, tmp_path: Path) -> None:
    edit(pack, LESSON, lambda document: document.update(title="Fixture title"))
    assert lines_of(pack, tmp_path) == [f"{LESSON} [{LESSON_KEY}]: missing-translation at /title"]


def test_a_typed_sentence_without_its_english_is_a_missing_translation(pack: Path, tmp_path: Path) -> None:
    edit(pack, LESSON, lambda document: activity(document, "fill-gap").pop("en"))
    assert lines_of(pack, tmp_path) == [f"{LESSON} [{LESSON_KEY}#fill-gap]: missing-translation at /activities/2/en"]


def test_a_transcript_line_without_its_english_is_a_missing_translation(pack: Path, tmp_path: Path) -> None:
    edit(pack, "media/fixture-greeting.yaml", lambda document: document["transcript"][0].pop("text_en"))
    sha = "fcde2b2edba56bf408601fb721fe9b5c338d10ee429ea04fae5511b68fbf8fb9"
    assert lines_of(pack, tmp_path) == [f"media/fixture-greeting.yaml [{sha}]: missing-translation at /transcript/0/text_en"]


# --- missing licences (criterion 1)


def test_a_media_file_with_no_media_record_has_a_missing_licence(pack: Path, tmp_path: Path) -> None:
    (pack / "media" / "fixture-bag-picture.yaml").unlink()
    assert lines_of(pack, tmp_path) == ["lexicon/zakje.yaml [fx:lexeme:zakje]: missing-licence at /senses/0/pictures/0/media"]


def test_a_media_record_without_a_licence_has_a_missing_licence(pack: Path, tmp_path: Path) -> None:
    edit(pack, "media/fixture-bag-picture.yaml", lambda document: document.pop("licence"))
    assert lines_of(pack, tmp_path) == [f"media/fixture-bag-picture.yaml [{PICTURE}]: missing-licence at /licence"]


def test_a_photo_with_no_media_record_has_a_missing_licence(pack: Path, tmp_path: Path) -> None:
    edit(pack, LESSON, lambda document: activity(document, "listen-fixture").update(photos=["ab" * 32]))
    assert lines_of(pack, tmp_path) == [f"{LESSON} [{LESSON_KEY}#listen-fixture]: missing-licence at /activities/0/photos/0"]


# --- answer tests (criterion 1)


def test_a_failing_answer_test_names_the_activity_the_test_and_the_verdicts(pack: Path, tmp_path: Path) -> None:
    edit(pack, LESSON, lambda document: activity(document, "fill-gap")["answer_tests"][1].update(expect="correct"))
    assert lines_of(pack, tmp_path) == [
        f"{LESSON} [{LESSON_KEY}#fill-gap]: answer-test-failed at /activities/2/answer_tests/1 (expected correct, got almost)"
    ]


def test_a_failing_answer_test_does_not_print_the_answer(pack: Path, tmp_path: Path) -> None:
    edit(pack, LESSON, lambda document: activity(document, "fill-gap")["answer_tests"].append({"text": PACK_VALUE, "expect": "correct"}))
    lines = lines_of(pack, tmp_path)
    assert lines == [f"{LESSON} [{LESSON_KEY}#fill-gap]: answer-test-failed at /activities/2/answer_tests/3 (expected correct, got wrong)"]
    assert PACK_VALUE not in "".join(lines)


def test_an_answer_of_the_other_variety_is_correct_in_an_answer_test_for_a_variety(pack: Path, tmp_path: Path) -> None:
    tests = [
        {"text": "fixture northern answer", "variety": "fx-north", "expect": "correct"},
        {"text": "fixture northern answer", "variety": "fx-south", "expect": "wrong"},
    ]
    edit(pack, LESSON, lambda document: activity(document, "fill-gap")["answer_tests"].extend(tests))
    assert lines_of(pack, tmp_path) == [
        f"{LESSON} [{LESSON_KEY}#fill-gap]: answer-test-failed at /activities/2/answer_tests/4 (expected wrong, got correct)"
    ]


def test_an_error_type_that_the_checker_names_is_compared(pack: Path, tmp_path: Path) -> None:
    def checker(
        answer: str,
        accepted: Sequence[Accepted],
        variety: str | None,
        *,
        other_forms: Collection[str] = (),
        tolerance: Tolerance = "lenient",
        context: GapContext | None = None,
    ) -> Verdict:
        return (
            Verdict("wrong", "spelling")
            if answer == "fixture wrong answer"
            else Verdict("correct" if answer == "fixture answer" else "almost")
        )

    with pytest.raises(BuildFailed) as failure:
        build_pack(pack, tmp_path / "out", checker=checker, now=BUILT_AT)
    assert [str(problem) for problem in failure.value.problems] == [
        f"{LESSON} [{LESSON_KEY}#fill-gap]: answer-test-failed at /activities/2/answer_tests/2 (expected word_choice, got spelling)"
    ]


def test_the_answer_tests_count_an_accent_slip_as_almost(pack: Path, tmp_path: Path) -> None:
    # The answer tests are run with the lenient tolerance, because the pack's almost means a typo or an accent slip
    # (contracts/pack/lesson.schema.json). Under the stricter settings, an almost answer is wrong.
    def accented(document: Any) -> None:
        activity(document, "fill-gap")["answers"][0]["accepted"][0]["text"] = "fixture ånswer"
        activity(document, "fill-gap")["answer_tests"] = [
            {"text": "fixture ånswer", "expect": "correct"},
            {"text": "fixture answer", "expect": "almost"},
            {"text": "fixture answr", "expect": "almost"},
        ]

    edit(pack, LESSON, accented)
    assert build(pack, tmp_path / "out").pack_file.is_file()


def make_zakjes_the_answer(document: Any) -> None:
    """The fixture cloze with the plural of its production target fx:lexeme:zakje as the answer."""
    activity(document, "fill-gap")["answers"][0]["accepted"] = [{"text": "zakjes", "preferred": True}]
    activity(document, "fill-gap")["answer_tests"] = [{"text": "zakjes", "expect": "correct"}, {"text": "zakjse", "expect": "almost"}]


def test_a_typo_that_makes_another_form_of_a_word_of_the_activity_is_wrong(pack: Path, tmp_path: Path) -> None:
    # zakje is one letter from zakjes, and it is the lemma of a word of the activity, so it is not a typo.
    edit(pack, LESSON, make_zakjes_the_answer)
    edit(pack, LESSON, lambda document: activity(document, "fill-gap")["answer_tests"].append({"text": "zakje", "expect": "wrong"}))
    assert build(pack, tmp_path / "first build").pack_file.is_file()

    edit(pack, LESSON, lambda document: activity(document, "fill-gap")["answer_tests"][2].update(expect="almost"))
    assert lines_of(pack, tmp_path) == [
        f"{LESSON} [{LESSON_KEY}#fill-gap]: answer-test-failed at /activities/2/answer_tests/2 (expected almost, got wrong)"
    ]


def test_the_other_forms_of_an_activity_come_from_its_words_and_chunks(pack: Path, tmp_path: Path) -> None:
    # The same answer is a typo when the word is not one of the activity's items or production targets.
    def without_zakje(document: Any) -> None:
        cloze = activity(document, "fill-gap")
        cloze["items"].remove("fx:lexeme:zakje")
        cloze["production_targets"].remove("fx:lexeme:zakje")
        cloze["answer_tests"].append({"text": "zakje", "expect": "almost"})

    edit(pack, LESSON, make_zakjes_the_answer)
    edit(pack, LESSON, without_zakje)
    assert build(pack, tmp_path / "out").pack_file.is_file()


# --- the definite articles (story E03-009)
#
# The fx pack has fa for a noun of common gender and for a plural noun, and fo for a neuter noun (pack.yaml). The
# fixture noun zakje is neuter.


def make_the_article_and_noun_the_answer(document: Any) -> None:
    """The fixture cloze with the article and the noun fx:lexeme:zakje as the answer."""
    cloze = activity(document, "fill-gap")
    cloze["answers"][0]["accepted"] = [{"text": "fo zakje", "preferred": True}]
    cloze["answer_tests"] = [
        {"text": "fo zakje", "expect": "correct"},
        {"text": "fa zakje", "expect": "wrong", "error_type": "gender"},
        {"text": "fo zakej", "expect": "almost"},
    ]


def test_a_wrong_article_is_wrong_and_named_gender_in_the_answer_tests(pack: Path, tmp_path: Path) -> None:
    edit(pack, LESSON, make_the_article_and_noun_the_answer)
    assert build(pack, tmp_path / "out").error_types_not_checked == []


def test_a_wrong_article_before_the_plural_is_wrong_and_named_gender_in_the_answer_tests(pack: Path, tmp_path: Path) -> None:
    def plural(document: Any) -> None:
        cloze = activity(document, "fill-gap")
        cloze["answers"][0]["accepted"] = [{"text": "fa zakjes", "preferred": True}]
        cloze["answer_tests"] = [
            {"text": "fa zakjes", "expect": "correct"},
            {"text": "fo zakjes", "expect": "wrong", "error_type": "gender"},
        ]

    edit(pack, LESSON, plural)
    assert build(pack, tmp_path / "out").error_types_not_checked == []


def test_a_wrong_article_alone_is_wrong_and_named_gender_in_the_answer_tests(pack: Path, tmp_path: Path) -> None:
    def article_alone(document: Any) -> None:
        cloze = activity(document, "fill-gap")
        cloze["answers"][0]["accepted"] = [{"text": "fo", "preferred": True}]
        cloze["answer_tests"] = [{"text": "fo", "expect": "correct"}, {"text": "fa", "expect": "wrong", "error_type": "gender"}]

    edit(pack, LESSON, article_alone)
    assert build(pack, tmp_path / "out").error_types_not_checked == []


def test_without_the_articles_a_wrong_article_is_not_named(pack: Path, tmp_path: Path) -> None:
    # The fixture language has no parser, so without the pack's articles the error type cannot be told.
    edit(pack, LESSON, make_the_article_and_noun_the_answer)
    edit(pack, "pack.yaml", lambda manifest: manifest.pop("definite_articles"))
    assert [problem.place for problem in build(pack, tmp_path / "out").error_types_not_checked] == ["/activities/2/answer_tests/1"]


def test_a_noun_whose_gender_has_no_article_is_a_problem(pack: Path, tmp_path: Path) -> None:
    edit(pack, "lexicon/zakje.yaml", lambda lexeme: lexeme["features"].update(Gender=["Neut", "Masc"]))
    assert lines_of(pack, tmp_path) == ["lexicon/zakje.yaml [fx:lexeme:zakje]: gender-without-article at /features/Gender/1"]


def test_the_gender_of_a_word_that_is_not_a_noun_needs_no_article(pack: Path, tmp_path: Path) -> None:
    edit(pack, "lexicon/hallo.yaml", lambda lexeme: lexeme.update(features={"Gender": ["Masc"]}))
    assert build(pack, tmp_path / "out").pack_file.is_file()


def test_a_pack_with_no_articles_has_no_genders_to_check(pack: Path, tmp_path: Path) -> None:
    edit(pack, "pack.yaml", lambda manifest: manifest.pop("definite_articles"))
    edit(pack, "lexicon/zakje.yaml", lambda lexeme: lexeme["features"].update(Gender=["Masc"]))
    assert build(pack, tmp_path / "out").pack_file.is_file()


def test_an_answer_test_for_a_gap_with_no_answers_is_a_problem(pack: Path, tmp_path: Path) -> None:
    edit(pack, LESSON, lambda document: activity(document, "fill-gap")["answer_tests"].append({"slot": 3, "text": "x", "expect": "wrong"}))
    assert lines_of(pack, tmp_path) == [f"{LESSON} [{LESSON_KEY}#fill-gap]: answer-test-without-gap at /activities/2/answer_tests/3"]


def test_an_answer_test_with_an_unknown_variety_is_a_problem(pack: Path, tmp_path: Path) -> None:
    edit(pack, LESSON, lambda document: activity(document, "fill-gap")["answer_tests"][0].update(variety="fx-east"))
    assert lines_of(pack, tmp_path) == [f"{LESSON} [{LESSON_KEY}#fill-gap]: unknown-variety at /activities/2/answer_tests/0/variety"]


# --- the lesson fields that a build needs (decision record 0004)


@pytest.mark.parametrize("field", ["unit", "position", "role"])
def test_a_lesson_without_a_field_that_a_build_needs_is_named(pack: Path, tmp_path: Path, field: str) -> None:
    edit(pack, LESSON, lambda document: document.pop(field))
    assert lines_of(pack, tmp_path) == [f"{LESSON} [{LESSON_KEY}]: required-for-build at /{field}"]


def test_an_activity_without_a_type_is_named(pack: Path, tmp_path: Path) -> None:
    edit(pack, LESSON, lambda document: activity(document, "market-role-play").pop("type"))
    assert lines_of(pack, tmp_path) == [f"{LESSON} [{LESSON_KEY}#market-role-play]: required-for-build at /activities/5/type"]


# --- gaps and their accepted answers


def test_a_gap_with_no_answers_is_a_problem(pack: Path, tmp_path: Path) -> None:
    edit(pack, LESSON, lambda document: activity(document, "fill-gap")["segments"].append({"slot": 1}))
    assert lines_of(pack, tmp_path) == [f"{LESSON} [{LESSON_KEY}#fill-gap]: missing-answer at /activities/2/segments/3"]


@pytest.mark.parametrize("preferred", [0, 2])
def test_a_gap_needs_one_preferred_answer(pack: Path, tmp_path: Path, preferred: int) -> None:
    def change(document: Any) -> None:
        accepted = activity(document, "fill-gap")["answers"][0]["accepted"]
        for answer in accepted:
            answer.pop("preferred", None)
        for answer in accepted[:preferred]:
            answer["preferred"] = True

    edit(pack, LESSON, change)
    assert lines_of(pack, tmp_path) == [
        f"{LESSON} [{LESSON_KEY}#fill-gap]: preferred-answer at /activities/2/answers/0 ({preferred} preferred, 1 needed)"
    ]


def test_an_accepted_answer_with_an_unknown_variety_is_a_problem(pack: Path, tmp_path: Path) -> None:
    edit(pack, LESSON, lambda document: activity(document, "fill-gap")["answers"][0]["accepted"][1].update(variety="fx-east"))
    assert lines_of(pack, tmp_path) == [f"{LESSON} [{LESSON_KEY}#fill-gap]: unknown-variety at /activities/2/answers/0/accepted/1/variety"]


# --- recall cards that name their answer (story E04-006, decision record 0010)


@pytest.mark.parametrize(
    ("change", "place", "found"),
    [
        ({"id": "recall-zakje"}, "/id", "production target 0"),
        ({"id": "zakjes-recall"}, "/id", "production target 0"),
        ({"id": "recall-fixture-word"}, "/id", "accepted answer"),
        ({"prompt": {"tl": "Fixture instruction for Zakje.", "en": "Fixture instruction."}}, "/prompt/tl", "production target 0"),
        ({"prompt": {"tl": "Fixture: the fixture word?"}}, "/prompt/tl", "accepted answer"),
    ],
    ids=["lemma in the id", "form in the id", "accepted answer in the id", "lemma in the prompt", "accepted answer in the prompt"],
)
def test_a_recall_card_whose_id_or_prompt_has_its_answer_is_a_problem(
    pack: Path, tmp_path: Path, change: dict[str, Any], place: str, found: str
) -> None:
    # The id is in the lesson, in the lesson run paths and in the exercise key of a review card, so a word in it is
    # seen before the learner answers. The detail says where the answer comes from, without the pack's text.
    edit(pack, LESSON, lambda document: activity(document, "recall-word").update(change))
    card = change.get("id", "recall-word")
    assert lines_of(pack, tmp_path) == [f"{LESSON} [{LESSON_KEY}#{card}]: answer-in-recall-card at /activities/4{place} ({found})"]


def short_form_answer(document: Any) -> None:
    """A recall card whose accepted answer is a short form written with an apostrophe, such as 't."""
    activity(document, "recall-word")["answers"][0]["accepted"] = [{"text": "'t", "preferred": True}]


def test_an_apostrophe_inside_a_word_is_part_of_the_word(pack: Path, tmp_path: Path) -> None:
    # 't is not in don't, so a prompt with a word like it is not a problem.
    edit(pack, LESSON, short_form_answer)
    edit(pack, LESSON, lambda document: activity(document, "recall-word").update(prompt={"tl": "Fixture don't."}))
    build(pack, tmp_path / "out")


def test_a_short_form_with_an_apostrophe_is_found_on_its_own(pack: Path, tmp_path: Path) -> None:
    edit(pack, LESSON, short_form_answer)
    edit(pack, LESSON, lambda document: activity(document, "recall-word").update(prompt={"tl": "Fixture 't."}))
    assert lines_of(pack, tmp_path) == [
        f"{LESSON} [{LESSON_KEY}#recall-word]: answer-in-recall-card at /activities/4/prompt/tl (accepted answer)"
    ]


def test_a_recognition_card_may_have_its_word_in_its_id(pack: Path, tmp_path: Path) -> None:
    edit(pack, LESSON, lambda document: activity(document, "recall-word").update(id="recognise-zakje", direction="recognise"))
    build(pack, tmp_path / "out")


def test_a_word_that_has_the_answer_inside_it_is_not_the_answer(pack: Path, tmp_path: Path) -> None:
    change = {"id": "recall-zakjeswinkel", "prompt": {"tl": "Fixture zakjeswinkel."}}
    edit(pack, LESSON, lambda document: activity(document, "recall-word").update(change))
    build(pack, tmp_path / "out")


# --- gaps, and other cards, that name a hidden word (story E04-008, decision record 0010)


@pytest.mark.parametrize(
    ("change", "place", "found"),
    [
        ({"id": "fill-zakje"}, "/id", "production target 1"),
        ({"id": "zakjes-gap"}, "/id", "production target 1"),
        ({"id": "fill-fixture-answer"}, "/id", "accepted answer"),
        ({"prompt": {"tl": "Fixture: fixture northern answer?"}}, "/prompt/tl", "accepted answer"),
        ({"prompt": {"tl": "Fixture instruction for Zakje."}}, "/prompt/tl", "production target 1"),
    ],
    ids=["lemma in the id", "form in the id", "accepted answer in the id", "accepted answer in the prompt", "lemma in the prompt"],
)
def test_a_gap_activity_whose_id_or_prompt_has_its_answer_is_a_problem(
    pack: Path, tmp_path: Path, change: dict[str, Any], place: str, found: str
) -> None:
    # The cloze has fx:grammar:niet-geen and fx:lexeme:zakje as production targets, so the word is typed in its gap.
    edit(pack, LESSON, lambda document: activity(document, "fill-gap").update(change))
    card = change.get("id", "fill-gap")
    assert lines_of(pack, tmp_path) == [f"{LESSON} [{LESSON_KEY}#{card}]: answer-in-gap-activity at /activities/2{place} ({found})"]


@pytest.mark.parametrize(
    ("activity_id", "index", "change", "place", "found"),
    [
        ("choose-sentence", 3, {"prompt": {"tl": "Fixture: which sentence has zakjes?"}}, "/prompt/tl", "fill-gap, production target 1"),
        ("listen-fixture", 0, {"id": "listen-zakje"}, "/id", "fill-gap, production target 1"),
        ("choose-sentence", 3, {"prompt": {"tl": "Fixture word sentence."}}, "/prompt/tl", "recall-word, accepted answer"),
        ("recall-word", 4, {"prompt": {"tl": "Fixture: not fixture northern answer."}}, None, None),
    ],
    ids=["form in another prompt", "lemma in another id", "recall answer in another prompt", "gap answer in another prompt"],
)
def test_an_activity_that_names_a_word_another_card_hides_is_a_problem(
    pack: Path, tmp_path: Path, activity_id: str, index: int, change: dict[str, Any], place: str | None, found: str | None
) -> None:
    # The ids and prompts of a lesson are all in getLesson, so a word hidden on one card is not named by another.
    # The accepted answers of a gap are not looked for in other activities: the answer of a grammar gap, such as an
    # article, is a word that an ordinary prompt has in it, and the item key of a grammar point is not hidden.
    edit(pack, LESSON, lambda document: activity(document, activity_id).update(change))
    if place is None:
        build(pack, tmp_path / "out")
        return
    card = change.get("id", activity_id)
    assert lines_of(pack, tmp_path) == [
        f"{LESSON} [{LESSON_KEY}#{card}]: word-hidden-elsewhere at /activities/{index}{place} (hidden by {found})"
    ]


def recognition_card_for_the_gaps_word(document: Any) -> None:
    """The fixture lesson with a recognition card in place of the recall card. The word is still hidden by the cloze."""
    activity(document, "recall-word").update(id="recognise-zakje", direction="recognise", prompt={"tl": "Fixture zakje?"})


def test_a_recognition_card_may_name_the_word_it_shows(pack: Path, tmp_path: Path) -> None:
    # A recognition card shows its word as the cue, so there is nothing in its id or prompt that is not in its content.
    edit(pack, LESSON, recognition_card_for_the_gaps_word)
    build(pack, tmp_path / "out")


def choices_with_the_answer(document: Any) -> None:
    """The fixture lesson with choices for the cloze, the right one being its accepted answer and another the word of its
    production target, and with the hidden word among the options of the structured input."""
    activity(document, "fill-gap")["options"] = [
        {"tl": "fixture answer", "correct": True},
        {"tl": "zakje", "correct": False},
    ]
    activity(document, "choose-sentence")["options"].append({"tl": "Fixture zakjes.", "correct": False})


def test_the_choices_of_a_cloze_may_have_its_answer(pack: Path, tmp_path: Path) -> None:
    # A cloze answered by tapping shows its choices, and one of them is the answer. The rules look at the id and the
    # prompt of an activity, which are not where the choices are.
    edit(pack, LESSON, choices_with_the_answer)
    build(pack, tmp_path / "out")


@pytest.mark.parametrize(
    "change",
    [
        {"prompt": {"tl": "Fixture: which sentence has ZAKJES?"}},
        {"prompt": {"tl": "Fixture zakje."}},
    ],
    ids=["upper case", "lemma"],
)
def test_a_hidden_word_is_found_in_another_prompt_whatever_its_case(pack: Path, tmp_path: Path, change: dict[str, Any]) -> None:
    edit(pack, LESSON, lambda document: activity(document, "choose-sentence").update(change))
    assert [problem.rule for problem in problems_of(pack, tmp_path)] == ["word-hidden-elsewhere"]


@pytest.mark.parametrize(
    "change",
    [
        {"id": "choose-zakjeswinkel"},
        {"prompt": {"tl": "Fixture zakje's."}},
    ],
    ids=["inside a longer word", "with an apostrophe inside the word"],
)
def test_a_hidden_word_inside_another_word_is_not_found_in_another_prompt(pack: Path, tmp_path: Path, change: dict[str, Any]) -> None:
    # As for the answer of a recall card, an apostrophe between two letters is part of the word.
    edit(pack, LESSON, lambda document: activity(document, "choose-sentence").update(change))
    build(pack, tmp_path / "out")


def zakje_as_a_pronoun(document: Any) -> None:
    """The fixture word with a closed part of speech, like a pronoun or an article in a real pack."""
    document["upos"] = "PRON"
    document.pop("features", None)


@pytest.mark.parametrize(
    "change",
    [
        {"prompt": {"tl": "Fixture: which sentence has zakjes?"}},
        {"prompt": {"tl": "Fixture word sentence."}},
    ],
    ids=["the gap's word", "the recall card's accepted answer"],
)
def test_a_closed_class_word_may_be_in_the_prompts_of_other_activities(pack: Path, tmp_path: Path, change: dict[str, Any]) -> None:
    # A pronoun, an article, a preposition or an auxiliary is in ordinary prompts, as the answer of a grammar gap is, so
    # such a word in another prompt is not a sign that it is the answer of a card.
    edit(pack, "lexicon/zakje.yaml", zakje_as_a_pronoun)
    edit(pack, LESSON, lambda document: activity(document, "choose-sentence").update(change))
    build(pack, tmp_path / "out")


@pytest.mark.parametrize(
    ("activity_id", "index", "rule"),
    [("fill-gap", 2, "answer-in-gap-activity"), ("recall-word", 4, "answer-in-recall-card")],
    ids=["gap", "recall card"],
)
def test_a_closed_class_word_is_still_found_in_the_id_of_its_own_card(
    pack: Path, tmp_path: Path, activity_id: str, index: int, rule: str
) -> None:
    edit(pack, "lexicon/zakje.yaml", zakje_as_a_pronoun)
    edit(pack, LESSON, lambda document: activity(document, activity_id).update(id="zakje-card"))
    assert [(problem.rule, problem.place) for problem in problems_of(pack, tmp_path)] == [(rule, f"/activities/{index}/id")]


def gaps_with_a_recording(document: Any) -> None:
    """The fixture lesson with a recording on the cloze and no recall card. The server gives an activity with a
    recording as media, so the word is not hidden on any card."""
    activity(document, "fill-gap")["media"] = activity(document, "listen-fixture")["media"]
    document["activities"] = [entry for entry in document["activities"] if entry["id"] != "recall-word"]


def test_an_activity_with_a_recording_hides_no_word(pack: Path, tmp_path: Path) -> None:
    edit(pack, LESSON, gaps_with_a_recording)
    edit(pack, LESSON, lambda document: activity(document, "choose-sentence").update(prompt={"tl": "Fixture zakjes?"}))
    build(pack, tmp_path / "out")


def recognition_card_for_two_targets(document: Any) -> None:
    """The fixture lesson with a recognition card for a chunk and the gap's word, in that order once sorted."""
    card = activity(document, "recall-word")
    card.update(id="recognise-card", direction="recognise", prompt={"tl": "Fixture zakje?"})
    card["items"] = ["fx:lexeme:zakje", "fx:chunk:nodig-hebben"]
    card["production_targets"] = ["fx:lexeme:zakje", "fx:chunk:nodig-hebben"]


def test_a_recognition_card_shows_its_first_target_in_the_order_of_the_keys(pack: Path, tmp_path: Path) -> None:
    # The server shows the first word target in the sorted list of keys, which is the chunk here. The word in the
    # card's prompt is then not the word on the card, and it is hidden by the cloze.
    edit(pack, LESSON, recognition_card_for_two_targets)
    assert lines_of(pack, tmp_path) == [
        f"{LESSON} [{LESSON_KEY}#recognise-card]: word-hidden-elsewhere at /activities/4/prompt/tl (hidden by fill-gap, production target 1)"
    ]


# --- English prompts (decision record 0010)


@pytest.mark.parametrize(
    ("activity_id", "index", "text", "rule"),
    [
        ("recall-word", 4, "Fixture: the fixture word?", "answer-in-recall-card"),
        ("fill-gap", 2, "Fill in the gap: fixture answer?", "answer-in-gap-activity"),
        ("choose-sentence", 3, "Fixture: which sentence has zakjes?", "word-hidden-elsewhere"),
    ],
    ids=["recall card", "gap", "another activity"],
)
@pytest.mark.parametrize("language", ["en", "tl"])
def test_only_the_course_language_prompt_is_looked_at(
    pack: Path, tmp_path: Path, activity_id: str, index: int, text: str, rule: str, language: str
) -> None:
    # The learner reads the English instruction as English, so a word in it that is spelled like the answer, such as
    # "in" in "Fill in the gap", does not give the answer away. The same word in the course language does.
    edit(pack, LESSON, lambda document: activity(document, activity_id).update(prompt={language: text}))
    if language == "en":
        build(pack, tmp_path / "out")
        return
    assert [(problem.rule, problem.place) for problem in problems_of(pack, tmp_path)] == [(rule, f"/activities/{index}/prompt/tl")]


# --- hints and steps that name the answer (story E03-010)

GAP_STEP = "fx:grammar:niet-geen-rule#ng-1"
OTHER_STEP = "fx:grammar:niet-geen-rule#ng-2"


def gap_hint(hint: dict[str, str]) -> Callable[[Any], None]:
    """A change to the fixture lesson: this hint on the cloze's gap."""
    return lambda document: activity(document, "fill-gap")["answers"][0].update(hint=hint)


def step_question(step: int, question: dict[str, str]) -> Callable[[Any], None]:
    """A change to the fixture grammar point: this question on a step of its rule, from 0."""
    return lambda document: document["rules"][0]["steps"][step].update(question=question)


@pytest.mark.parametrize(
    ("hint", "found"),
    [
        ({"en": "Fixture hint.", "tl": "Fixture: fixture answer."}, "accepted answer"),
        ({"en": "Fixture hint.", "tl": "Fixture: FIXTURE NORTHERN ANSWER."}, "accepted answer"),
        ({"en": "Fixture hint.", "tl": "Fixture zakjes."}, "production target 1"),
    ],
    ids=["accepted answer", "answer of another variety in upper case", "form of the hidden word"],
)
def test_a_gap_hint_that_has_the_answer_is_a_problem(pack: Path, tmp_path: Path, hint: dict[str, str], found: str) -> None:
    # The hint is the first rung of the help ladder, so it is read before the learner answers.
    edit(pack, LESSON, gap_hint(hint))
    assert lines_of(pack, tmp_path) == [f"{LESSON} [{LESSON_KEY}#fill-gap]: answer-in-help at /activities/2/answers/0/hint/tl ({found})"]


def test_a_recall_card_hint_that_has_the_word_is_a_problem(pack: Path, tmp_path: Path) -> None:
    edit(pack, LESSON, lambda document: activity(document, "recall-word")["answers"][0].update(hint={"en": "Hint.", "tl": "Zakje?"}))
    assert lines_of(pack, tmp_path) == [
        f"{LESSON} [{LESSON_KEY}#recall-word]: answer-in-help at /activities/4/answers/0/hint/tl (production target 0)"
    ]


def test_an_english_hint_may_have_a_word_spelled_like_the_answer(pack: Path, tmp_path: Path) -> None:
    # The learner reads the English hint as English, so a word in it that is spelled like the answer gives nothing away.
    edit(pack, LESSON, gap_hint({"en": "Fixture answer, not zakje: think of the fixture northern answer."}))
    build(pack, tmp_path / "out")


@pytest.mark.parametrize(
    "hint",
    ["Fixture zakjeswinkel.", "Fixture answers."],
    ids=["the hidden word inside a longer word", "the answer with a longer last word"],
)
def test_a_hint_with_the_answer_inside_a_longer_word_is_accepted(pack: Path, tmp_path: Path, hint: str) -> None:
    edit(pack, LESSON, gap_hint({"en": "Fixture hint.", "tl": hint}))
    build(pack, tmp_path / "out")


def test_a_short_form_in_a_hint_follows_the_same_word_rules(pack: Path, tmp_path: Path) -> None:
    # 't is not in don't, and it is found on its own, as in the id and the prompt.
    edit(pack, LESSON, short_form_answer)
    edit(
        pack, LESSON, lambda document: activity(document, "recall-word")["answers"][0].update(hint={"en": "Hint.", "tl": "Fixture don't."})
    )
    build(pack, tmp_path / "accepted")
    edit(pack, LESSON, lambda document: activity(document, "recall-word")["answers"][0].update(hint={"en": "Hint.", "tl": "Fixture 't."}))
    assert [(problem.rule, problem.place) for problem in problems_of(pack, tmp_path)] == [
        ("answer-in-help", "/activities/4/answers/0/hint/tl")
    ]


def test_a_step_question_on_the_gaps_path_that_has_the_answer_is_a_problem(pack: Path, tmp_path: Path) -> None:
    # The steps on the gap's path are the second rung. ng-1 is also the step of the grammar point's checker rule, and it is
    # named once, at its place on the path.
    edit(pack, GRAMMAR, step_question(0, {"en": "Fixture question?", "tl": "Fixture answer?"}))
    assert lines_of(pack, tmp_path) == [
        f"{LESSON} [{LESSON_KEY}#fill-gap]: answer-in-help at /activities/2/answers/0/steps/0 (accepted answer, in the question of {GAP_STEP})"
    ]


def test_the_question_of_a_checker_rules_step_that_has_the_answer_is_a_problem(pack: Path, tmp_path: Path) -> None:
    # After a wrong answer whose feedback names a step, the hint is the question of that step (story E07-003), so the
    # steps named by the checker rules of the activity's grammar points are looked at too, when they are not on the path.
    edit(pack, GRAMMAR, lambda document: document["checker_rules"][0].update(step="ng-2"))
    edit(pack, GRAMMAR, step_question(1, {"en": "Fixture second question?", "tl": "Fixture: zakje?"}))
    assert lines_of(pack, tmp_path) == [
        f"{LESSON} [{LESSON_KEY}#fill-gap]: answer-in-help at /activities/2 (production target 1, in the question of {OTHER_STEP})"
    ]


def test_a_step_question_in_english_may_have_a_word_spelled_like_the_answer(pack: Path, tmp_path: Path) -> None:
    edit(pack, GRAMMAR, step_question(0, {"en": "Is it the fixture answer, or zakje?", "tl": "Fixture vraag?"}))
    build(pack, tmp_path / "out")


def test_a_step_that_no_gap_reaches_is_not_looked_at(pack: Path, tmp_path: Path) -> None:
    # ng-2 is neither on the cloze's path nor the step of a checker rule, so its question is not shown for the gap.
    edit(pack, GRAMMAR, step_question(1, {"en": "Fixture second question?", "tl": "Fixture answer?"}))
    build(pack, tmp_path / "out")


def test_a_checker_rules_step_is_not_looked_at_for_gaps_with_no_hint(pack: Path, tmp_path: Path) -> None:
    # The question of a checker rule's step is shown on the hint rung, and a gap with no hint has no hint rung.
    edit(pack, LESSON, lambda document: activity(document, "fill-gap")["answers"][0].pop("hint"))
    edit(pack, GRAMMAR, lambda document: document["checker_rules"][0].update(step="ng-2"))
    edit(pack, GRAMMAR, step_question(1, {"en": "Fixture second question?", "tl": "Fixture: zakje?"}))
    build(pack, tmp_path / "out")


def test_the_help_of_an_activity_with_a_recording_is_not_looked_at(pack: Path, tmp_path: Path) -> None:
    # The server gives an activity with a recording as media, with no help ladder.
    edit(pack, LESSON, gaps_with_a_recording)
    edit(pack, LESSON, gap_hint({"en": "Fixture hint.", "tl": "Fixture: fixture answer."}))
    edit(pack, GRAMMAR, step_question(0, {"en": "Fixture question?", "tl": "Fixture zakje?"}))
    build(pack, tmp_path / "out")


def step_outcome(step: int, outcome: int, answer: dict[str, str]) -> Callable[[Any], None]:
    """A change to the fixture grammar point: this answer on an outcome of a step of its rule, both from 0."""
    return lambda document: document["rules"][0]["steps"][step]["outcomes"][outcome].update(answer=answer)


def test_an_outcome_of_a_step_on_the_gaps_path_that_has_the_answer_is_a_problem(pack: Path, tmp_path: Path) -> None:
    # The steps rung has the outcomes of each step on the path, and the one that fits is marked.
    edit(pack, GRAMMAR, step_outcome(0, 1, {"en": "No", "tl": "Fixture zakje."}))
    assert lines_of(pack, tmp_path) == [
        f"{LESSON} [{LESSON_KEY}#fill-gap]: answer-in-help at /activities/2/answers/0/steps/0 (production target 1, in an outcome of {GAP_STEP})"
    ]


def test_a_step_with_the_answer_in_two_outcomes_is_one_problem(pack: Path, tmp_path: Path) -> None:
    edit(pack, GRAMMAR, step_outcome(0, 0, {"en": "Yes", "tl": "Fixture answer, ja."}))
    edit(pack, GRAMMAR, step_outcome(0, 1, {"en": "No", "tl": "Fixture answer, nee."}))
    assert lines_of(pack, tmp_path) == [
        f"{LESSON} [{LESSON_KEY}#fill-gap]: answer-in-help at /activities/2/answers/0/steps/0 (accepted answer, in an outcome of {GAP_STEP})"
    ]


@pytest.mark.parametrize(
    ("changes"),
    [
        [step_outcome(0, 0, {"en": "Fixture answer, or zakje.", "tl": "Ja."})],
        [step_outcome(1, 0, {"en": "Always", "tl": "Fixture answer."})],
        [lambda document: document["checker_rules"][0].update(step="ng-2"), step_outcome(1, 0, {"en": "Always", "tl": "Fixture answer."})],
    ],
    ids=["an outcome in English", "an outcome of a step that no gap reaches", "an outcome of a checker rule's step on no path"],
)
def test_an_outcome_that_is_not_shown_on_the_steps_rung_in_the_course_language_is_accepted(
    pack: Path, tmp_path: Path, changes: list[Callable[[Any], None]]
) -> None:
    # The hint rung has the question of a checker rule's step and not its outcomes.
    for change in changes:
        edit(pack, GRAMMAR, change)
    build(pack, tmp_path / "out")


def second_gap_on_the_rule(document: Any) -> None:
    """The fixture lesson with a second cloze on the same rule and path, whose answer is the word fixturo."""
    second = json.loads(json.dumps(activity(document, "fill-gap")))
    second.update(id="fill-second", production_targets=["fx:grammar:niet-geen"], items=["fx:grammar:niet-geen"])
    second["answers"][0]["accepted"] = [{"text": "fixturo", "preferred": True}]
    second.pop("answer_tests")
    document["activities"].insert(3, second)


@pytest.mark.parametrize(
    ("question", "flagged"),
    [
        ("Fixture fixturo?", [("fill-second", 3, "accepted answer")]),
        ("Fixture fixturo or zakje?", [("fill-gap", 2, "production target 1"), ("fill-second", 3, "accepted answer")]),
    ],
    ids=["the answer of one gap", "the answers of both gaps"],
)
def test_a_shared_step_question_is_checked_against_each_gap_that_uses_it(
    pack: Path, tmp_path: Path, question: str, flagged: list[tuple[str, int, str]]
) -> None:
    edit(pack, LESSON, second_gap_on_the_rule)
    edit(pack, GRAMMAR, step_question(0, {"en": "Fixture question?", "tl": question}))
    assert lines_of(pack, tmp_path) == [
        f"{LESSON} [{LESSON_KEY}#{card}]: answer-in-help at /activities/{index}/answers/0/steps/0 ({found}, in the question of {GAP_STEP})"
        for card, index, found in flagged
    ]


def test_the_problem_lines_about_help_have_no_text_from_the_pack(pack: Path, tmp_path: Path) -> None:
    edit(pack, LESSON, gap_hint({"en": "Fixture hint.", "tl": f"{PACK_VALUE} fixture answer"}))
    edit(pack, GRAMMAR, step_question(0, {"en": "Fixture question?", "tl": f"{PACK_VALUE} zakje"}))
    lines = lines_of(pack, tmp_path)
    assert [line.split(": ", 1)[1].split(" at ")[0] for line in lines] == ["answer-in-help", "answer-in-help"]
    assert not any(PACK_VALUE.casefold() in line.casefold() for line in lines)


# --- the focus of a rule example (story E03-008)

GRAMMAR = "grammar/niet-geen.yaml"
RULE_KEY = "fx:grammar:niet-geen"


def focus(start: int, end: int, tl: str | None = None) -> Callable[[Any], None]:
    """A change to the first example of the fixture rule: this focus, and this text when one is given."""

    def change(document: Any) -> None:
        example = document["rules"][0]["examples"][0]
        example["focus"] = {"start": start, "end": end}
        if tl is not None:
            example["tl"] = tl

    return change


@pytest.mark.parametrize(
    ("start", "end", "detail"),
    [(25, 25, "empty"), (25, 21, "empty"), (21, 27, "past the end"), (26, 27, "past the end")],
    ids=["start at the end", "start after the end", "end past the text", "start at the end of the text"],
)
def test_a_focus_that_is_empty_or_outside_its_example_is_a_problem(pack: Path, tmp_path: Path, start: int, end: int, detail: str) -> None:
    # The fixture example has 26 code points. The problem line has no text from the pack.
    edit(pack, GRAMMAR, focus(start, end))
    assert lines_of(pack, tmp_path) == [f"{GRAMMAR} [{RULE_KEY}]: focus-outside-example at /rules/0/examples/0/focus ({detail})"]


@pytest.mark.parametrize(
    ("start", "end"),
    [(8, 12), (11, 12), (12, 18)],
    ids=["end before the accent", "end before the accent of a letter", "start at the accent"],
)
def test_a_focus_that_splits_a_letter_from_its_combining_accent_is_a_problem(pack: Path, tmp_path: Path, start: int, end: int) -> None:
    # The e of cafe is followed by U+0301, a combining acute accent, at code point 12. It would be left out of the underline, or underlined without its letter.
    edit(pack, GRAMMAR, focus(start, end, "Fixture café geen."))
    assert lines_of(pack, tmp_path) == [f"{GRAMMAR} [{RULE_KEY}]: focus-outside-example at /rules/0/examples/0/focus (splits a character)"]


def test_a_focus_on_a_letter_with_its_combining_accent_is_accepted(pack: Path, tmp_path: Path) -> None:
    edit(pack, GRAMMAR, focus(8, 13, "Fixture café geen."))
    build(pack, tmp_path / "out")


def test_a_focus_is_counted_in_code_points(pack: Path, tmp_path: Path) -> None:
    # The emoji is one code point and two UTF-16 code units, so the focus on geen ends at 14 and the text at 15.
    edit(pack, GRAMMAR, focus(10, 15, "Fixture \U0001f642 geen."))
    build(pack, tmp_path / "first")
    edit(pack, GRAMMAR, focus(10, 16, "Fixture \U0001f642 geen."))
    assert lines_of(pack, tmp_path) == [f"{GRAMMAR} [{RULE_KEY}]: focus-outside-example at /rules/0/examples/0/focus (past the end)"]


def test_the_focus_of_a_rule_example_is_in_the_pack_file(built: BuiltPack) -> None:
    point = json.loads(read_zip(built.pack_file)["content/grammar/niet-geen.json"])
    assert point["rules"][0]["examples"][0]["focus"] == {"start": 21, "end": 25}


# --- rule cards (criterion 3)


def test_rule_card_markdown_is_rendered_to_html_beside_the_markdown(built: BuiltPack) -> None:
    grammar = json.loads(read_zip(built.pack_file)["content/grammar/niet-geen.json"])
    first = grammar["explanations"][0]
    assert first["body_en_md"] == "Fixture explanation in **Markdown**."
    assert first["body_en_html"] == "<p>Fixture explanation in <strong>Markdown</strong>.</p>\n"
    assert grammar["explanations"][1]["body_tl_html"] == "<p>Fixture list in the target language.</p>\n"
    assert grammar["rules"][0]["why_en_html"] == "<p>Fixture reason.</p>\n"


def test_unsafe_markdown_in_a_pack_is_made_safe_in_the_pack_file(pack: Path, tmp_path: Path) -> None:
    unsafe = '<script>alert(1)</script> [link](javascript:alert(2)) <img src=x onerror="alert(3)">'
    edit(pack, "grammar/niet-geen.yaml", lambda document: document["explanations"][0].update(body_en_md=unsafe))
    built = build(pack, tmp_path / "out")
    html = json.loads(read_zip(built.pack_file)["content/grammar/niet-geen.json"])["explanations"][0]["body_en_html"]
    assert "<script" not in html
    assert "<img" not in html
    assert "href" not in html


# --- pictures with a content note (criterion 4)


def test_pictures_marked_nudity_are_left_out_with_the_places_that_use_them() -> None:
    documents: dict[str, Any] = {
        "media/marked.yaml": {"sha256": PICTURE, "mime": "image/webp", "content_note": "nudity", "rights_scope": "shareable"},
        "media/other.yaml": {"sha256": "cd" * 32, "mime": "image/webp", "rights_scope": "shareable"},
        "lexicon/zakje.yaml": {
            "key": "fx:lexeme:zakje",
            "senses": [{"pictures": [{"media": PICTURE, "alt": {"en": "a"}}, {"media": "cd" * 32, "alt": {"en": "b"}}]}],
        },
        LESSON: {"activities": [{"id": "photos", "media": PICTURE, "photos": [PICTURE, "cd" * 32]}]},
    }
    kept, left_out = leave_out_marked_pictures(documents)
    assert left_out == [Problem("media/marked.yaml", "content-note-nudity", PICTURE)]
    assert "media/marked.yaml" not in kept
    assert kept["lexicon/zakje.yaml"]["senses"][0]["pictures"] == [{"media": "cd" * 32, "alt": {"en": "b"}}]
    assert kept[LESSON]["activities"][0] == {"id": "photos", "photos": ["cd" * 32]}
    assert documents["lexicon/zakje.yaml"]["senses"][0]["pictures"][0]["media"] == PICTURE, "the documents read are not changed"


def test_a_recording_with_a_content_note_is_not_a_picture_and_is_kept() -> None:
    documents: dict[str, Any] = {"media/sound.yaml": {"sha256": PICTURE, "mime": "audio/ogg", "content_note": "nudity"}}
    kept, left_out = leave_out_marked_pictures(documents)
    assert kept == documents
    assert left_out == []


def test_the_fixture_pack_has_no_marked_pictures(built: BuiltPack) -> None:
    assert built.manifest["left_out"] == []


# --- the command


def test_the_command_writes_the_pack_file_and_exits_with_0(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main([str(FIXTURE), str(tmp_path / "out")]) == 0
    out = capsys.readouterr().out
    assert (tmp_path / "out" / "fx-0.1.0.franca-pack.zip").is_file()
    assert "fx-0.1.0.franca-pack.zip" in out
    assert "error-type-not-checked" not in out
    assert "provisional" not in out


def test_the_command_lists_the_answer_tests_whose_error_type_was_not_named(
    pack: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # An empty answer is wrong, and the checker names no error for it.
    test = {"text": "", "expect": "wrong", "error_type": "missing_word"}
    edit(pack, LESSON, lambda document: activity(document, "fill-gap")["answer_tests"].append(test))
    assert main([str(pack), str(tmp_path / "out")]) == 0
    out = capsys.readouterr().out
    assert f"{LESSON} [{LESSON_KEY}#fill-gap]: error-type-not-checked at /activities/2/answer_tests/3" in out
    assert "Expected error types not compared: 1. The answer checker named no error type for these answers." in out


def test_the_command_prints_each_problem_and_exits_with_1(pack: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (pack / "media" / "fixture-bag-picture.yaml").unlink()
    edit(pack, "lexicon/hallo.yaml", lambda document: document.update({PACK_KEY: PACK_VALUE}))
    assert main([str(pack), str(tmp_path / "out")]) == 1
    out = capsys.readouterr().out
    assert out.splitlines() == [
        'lexicon/hallo.yaml [fx:lexeme:hallo]: additionalProperties at ""',
        "Problems: 1. No pack file was written.",
    ]
    assert PACK_KEY not in out
    assert PACK_VALUE not in out


@pytest.mark.parametrize("arguments", [[], ["one"], ["one", "two", "three"]])
def test_the_command_needs_a_pack_folder_and_an_output_folder(arguments: list[str], capsys: pytest.CaptureFixture[str]) -> None:
    assert main(arguments) == 2
    assert "Usage" in capsys.readouterr().err


def test_the_command_refuses_a_pack_folder_that_is_not_a_folder(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main([str(tmp_path / "nothing"), str(tmp_path / "out")]) == 2
    assert "is not a folder" in capsys.readouterr().err
