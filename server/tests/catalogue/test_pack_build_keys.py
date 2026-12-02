"""The keys of the words in a pack build (story E03-007).

The words in these tests are made up for the fixture language fx. A pack's earlier versions are built from a copy of
the fixture pack with another version number, or written by hand when a test needs a pack file that the builder would
not write.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import zipfile
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
import yaml

from franca.catalogue import BuildFailed, BuiltPack, Problem, build_pack
from franca.catalogue.pack_build import main

ROOT = Path(__file__).resolve().parents[3]
FIXTURE = ROOT / "packs" / "fixture"
BUILT_AT = datetime(2026, 12, 2, 10, 0, 0, tzinfo=UTC)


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


def add_word(pack: Path, name: str, key: str, lemma: str, upos: str, rank: int | None = None) -> None:
    word: dict[str, Any] = {"key": key, "lemma": lemma, "upos": upos}
    if rank is not None:
        word["frequency_rank"] = rank
    word["senses"] = [{"gloss_en": "fixture word"}]
    (pack / "lexicon" / f"{name}.yaml").write_text(yaml.safe_dump(word, allow_unicode=True, sort_keys=False), encoding="utf-8")


def remove_word(pack: Path, name: str) -> None:
    (pack / "lexicon" / f"{name}.yaml").unlink()


def set_version(pack: Path, version: str) -> None:
    edit(pack, "pack.yaml", lambda document: document.update({"version": version}))


def build(pack: Path, out_dir: Path, earlier: list[Path] | None = None) -> BuiltPack:
    return build_pack(pack, out_dir, now=BUILT_AT, earlier=earlier or [])


def problems_of(pack: Path, out_dir: Path, earlier: list[Path] | None = None) -> list[Problem]:
    with pytest.raises(BuildFailed) as failure:
        build(pack, out_dir, earlier)
    assert not out_dir.exists() or not any(out_dir.iterdir()), "a failed build writes no pack file"
    return failure.value.problems


def release(pack: Path, tmp_path: Path, version: str, earlier: list[Path] | None = None) -> Path:
    """Builds the pack as the given version into its own folder and returns the pack file."""
    set_version(pack, version)
    return build(pack, tmp_path / f"release-{version}", earlier).pack_file


def hand_made_pack_file(
    path: Path, manifest: dict[str, Any] | None = None, lexicon: dict[str, Any] | None = None, *, wrong_hash: bool = False
) -> Path:
    """A pack file written by hand: a manifest and the lexicon files given, as name: document."""
    entries = {f"content/lexicon/{name}.json": json.dumps(document).encode() for name, document in (lexicon or {}).items()}
    files = [
        {
            "path": name,
            "source": name.removeprefix("content/").removesuffix(".json") + ".yaml",
            "sha256": hashlib.sha256(data + (b" " if wrong_hash else b"")).hexdigest(),
            "bytes": len(data),
        }
        for name, data in entries.items()
    ]
    written = {"format": 1, "pack": "fx", "version": "0.0.1", "files": files} if manifest is None else manifest
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("manifest.json", json.dumps(written))
        for name, data in entries.items():
            archive.writestr(name, data)
    return path


# --- the rule in franca/catalogue/item_keys.py


def test_the_fixture_pack_passes_the_key_check(tmp_path: Path) -> None:
    built = build(FIXTURE, tmp_path / "out")
    assert built.part_of_speech_changes == []


@pytest.mark.parametrize(
    "lemma, key",
    [
        ("fëlo", "fx:lexeme:felo"),
        ("'s tamo", "fx:lexeme:s-tamo"),
        ("Zøra", "fx:lexeme:zora"),
        ("kæp", "fx:lexeme:kaep"),
        ("vo'n", "fx:lexeme:vo-n"),
        ("tak­ko", "fx:lexeme:takko"),
        ("bi‑mo", "fx:lexeme:bi-mo"),
    ],
)
def test_a_word_key_made_by_the_rule_passes(pack: Path, tmp_path: Path, lemma: str, key: str) -> None:
    add_word(pack, "word", key, lemma, "NOUN")
    build(pack, tmp_path / "out")


def test_a_word_key_that_is_not_made_by_the_rule_stops_the_build(pack: Path, tmp_path: Path) -> None:
    add_word(pack, "felo", "fx:lexeme:felo-2", "fëlo", "NOUN")
    assert problems_of(pack, tmp_path / "out") == [
        Problem("lexicon/felo.yaml", "lexeme-key-rule", "fx:lexeme:felo-2", "/key", "expected fx:lexeme:felo")
    ]


def test_the_word_that_comes_first_in_frequency_order_gets_the_plain_key(pack: Path, tmp_path: Path) -> None:
    add_word(pack, "fena-num", "fx:lexeme:fena-2", "fena", "NUM", rank=50)
    add_word(pack, "fena-det", "fx:lexeme:fena", "féna", "DET", rank=7)
    # A word without a frequency rank comes after the ranked words.
    add_word(pack, "fena-adv", "fx:lexeme:fena-3", "Fena", "ADV")
    build(pack, tmp_path / "out")


def test_words_without_a_frequency_rank_are_numbered_in_the_order_of_their_files(pack: Path, tmp_path: Path) -> None:
    add_word(pack, "a-pomo", "fx:lexeme:pomo", "pomo", "NOUN")
    add_word(pack, "b-pomo", "fx:lexeme:pomo-2", "pomo", "VERB")
    build(pack, tmp_path / "out")


def test_numbering_in_another_order_stops_the_build(pack: Path, tmp_path: Path) -> None:
    add_word(pack, "fena-num", "fx:lexeme:fena", "fena", "NUM", rank=50)
    add_word(pack, "fena-det", "fx:lexeme:fena-2", "féna", "DET", rank=7)
    assert problems_of(pack, tmp_path / "out") == [
        Problem("lexicon/fena-det.yaml", "lexeme-key-rule", "fx:lexeme:fena-2", "/key", "expected fx:lexeme:fena"),
        Problem("lexicon/fena-num.yaml", "lexeme-key-rule", "fx:lexeme:fena", "/key", "expected fx:lexeme:fena-2"),
    ]


# --- keys from earlier versions


def test_keys_from_the_previous_version_are_kept(pack: Path, tmp_path: Path) -> None:
    add_word(pack, "fena-num", "fx:lexeme:fena", "fena", "NUM", rank=50)
    add_word(pack, "fena-det", "fx:lexeme:fena-2", "féna", "DET", rank=70)
    earlier = release(pack, tmp_path, "0.1.0")
    # In the new version the determiner is more frequent. Both words keep the keys they had.
    edit(pack, "lexicon/fena-det.yaml", lambda document: document.update({"frequency_rank": 7}))
    set_version(pack, "0.2.0")
    build(pack, tmp_path / "out", [earlier])


def test_a_key_that_differs_from_the_previous_version_stops_the_build(pack: Path, tmp_path: Path) -> None:
    add_word(pack, "fena-num", "fx:lexeme:fena", "fena", "NUM", rank=50)
    add_word(pack, "fena-det", "fx:lexeme:fena-2", "féna", "DET", rank=70)
    earlier = release(pack, tmp_path, "0.1.0")
    edit(pack, "lexicon/fena-det.yaml", lambda document: document.update({"frequency_rank": 7, "key": "fx:lexeme:fena"}))
    edit(pack, "lexicon/fena-num.yaml", lambda document: document.update({"key": "fx:lexeme:fena-2"}))
    set_version(pack, "0.2.0")
    assert problems_of(pack, tmp_path / "out", [earlier]) == [
        Problem("lexicon/fena-det.yaml", "lexeme-key-changed", "fx:lexeme:fena", "/key", "previous key fx:lexeme:fena-2"),
        Problem("lexicon/fena-num.yaml", "lexeme-key-changed", "fx:lexeme:fena-2", "/key", "previous key fx:lexeme:fena"),
    ]


NFC_FENA = "féna"
NFD_FENA = "féna"


@pytest.mark.parametrize("before, after", [(NFD_FENA, NFC_FENA), (NFC_FENA, NFD_FENA)])
def test_the_same_word_in_another_unicode_form_keeps_its_key(pack: Path, tmp_path: Path, before: str, after: str) -> None:
    # fena has the plain key, so féna is numbered. If the two forms of féna were not the same word, féna would be a new
    # word in 0.2.0, and fena-2 would be reserved.
    add_word(pack, "fena", "fx:lexeme:fena", "fena", "NOUN", rank=1)
    add_word(pack, "fena-accent", "fx:lexeme:fena-2", before, "NOUN", rank=2)
    earlier = release(pack, tmp_path, "0.1.0")
    add_word(pack, "fena-accent", "fx:lexeme:fena-2", after, "NOUN", rank=2)
    set_version(pack, "0.2.0")
    build(pack, tmp_path / "out", [earlier])


@pytest.mark.parametrize("before, after", [(NFD_FENA, NFC_FENA), (NFC_FENA, NFD_FENA)])
def test_a_changed_key_of_a_word_in_another_unicode_form_is_named_as_changed(pack: Path, tmp_path: Path, before: str, after: str) -> None:
    add_word(pack, "fena", "fx:lexeme:fena", "fena", "NOUN", rank=1)
    add_word(pack, "fena-accent", "fx:lexeme:fena-2", before, "NOUN", rank=2)
    earlier = release(pack, tmp_path, "0.1.0")
    add_word(pack, "fena-accent", "fx:lexeme:fena-3", after, "NOUN", rank=2)
    set_version(pack, "0.2.0")
    assert problems_of(pack, tmp_path / "out", [earlier]) == [
        Problem("lexicon/fena-accent.yaml", "lexeme-key-changed", "fx:lexeme:fena-3", "/key", "previous key fx:lexeme:fena-2")
    ]


def test_the_same_word_in_two_files_stops_the_build(pack: Path, tmp_path: Path) -> None:
    add_word(pack, "a-pomo", "fx:lexeme:pomo", "pomo", "NOUN")
    add_word(pack, "b-pomo", "fx:lexeme:pomo", "pomo", "NOUN")
    assert problems_of(pack, tmp_path / "out") == [
        Problem(
            "lexicon/b-pomo.yaml", "duplicate-lexeme", "fx:lexeme:pomo", "/lemma", "same lemma and part of speech as lexicon/a-pomo.yaml"
        )
    ]


def test_the_same_word_in_another_unicode_form_in_two_files_stops_the_build(pack: Path, tmp_path: Path) -> None:
    add_word(pack, "a-fena", "fx:lexeme:fena", NFC_FENA, "NOUN")
    add_word(pack, "b-fena", "fx:lexeme:fena-2", NFD_FENA, "NOUN")
    assert [(problem.path, problem.rule) for problem in problems_of(pack, tmp_path / "out")] == [
        ("lexicon/b-fena.yaml", "duplicate-lexeme")
    ]


def test_the_key_of_a_removed_word_is_not_given_out_again(pack: Path, tmp_path: Path) -> None:
    add_word(pack, "fena-num", "fx:lexeme:fena", "féna", "NUM")
    earlier = release(pack, tmp_path, "0.1.0")
    remove_word(pack, "fena-num")
    add_word(pack, "fena-det", "fx:lexeme:fena", "fena", "DET")
    set_version(pack, "0.2.0")
    assert problems_of(pack, tmp_path / "out", [earlier]) == [
        Problem("lexicon/fena-det.yaml", "lexeme-key-rule", "fx:lexeme:fena", "/key", "expected fx:lexeme:fena-2")
    ]
    add_word(pack, "fena-det", "fx:lexeme:fena-2", "fena", "DET")
    build(pack, tmp_path / "out", [earlier])


def test_the_keys_of_each_earlier_version_given_are_reserved(pack: Path, tmp_path: Path) -> None:
    add_word(pack, "fena-num", "fx:lexeme:fena", "féna", "NUM")
    first = release(pack, tmp_path, "0.1.0")
    remove_word(pack, "fena-num")
    second = release(pack, tmp_path, "0.2.0", [first])
    add_word(pack, "fena-det", "fx:lexeme:fena", "fena", "DET")
    set_version(pack, "0.3.0")
    # The key was used in 0.1.0 and not in 0.2.0, so it is reserved when the pack file of 0.1.0 is given.
    assert [problem.rule for problem in problems_of(pack, tmp_path / "out", [second, first])] == ["lexeme-key-rule"]


def test_a_word_that_comes_back_gets_its_old_key(pack: Path, tmp_path: Path) -> None:
    add_word(pack, "fena-num", "fx:lexeme:fena", "féna", "NUM")
    first = release(pack, tmp_path, "0.1.0")
    remove_word(pack, "fena-num")
    second = release(pack, tmp_path, "0.2.0", [first])
    add_word(pack, "fena-num", "fx:lexeme:fena", "féna", "NUM")
    set_version(pack, "0.3.0")
    build(pack, tmp_path / "out", [first, second])


def test_a_word_kept_from_an_earlier_version_needs_no_automatic_key(pack: Path, tmp_path: Path) -> None:
    # A pack file written before the key rule was checked can have a word whose lemma has no automatic key.
    word = {"key": "fx:lexeme:fxz", "lemma": "f.x.z.", "upos": "ADV", "senses": [{"gloss_en": "fixture word"}]}
    earlier = hand_made_pack_file(tmp_path / "fx-0.0.1.franca-pack.zip", lexicon={"fxz": word})
    add_word(pack, "fxz", "fx:lexeme:fxz", "f.x.z.", "ADV")
    build(pack, tmp_path / "out", [earlier])


# --- lemmas that need a romanised key


@pytest.mark.parametrize("lemma", ["f.x.z.", "фимо", "ふぃも"])
def test_a_lemma_with_no_automatic_key_stops_the_build_with_its_name(pack: Path, tmp_path: Path, lemma: str) -> None:
    add_word(pack, "word", "fx:lexeme:fimo", lemma, "ADV")
    assert problems_of(pack, tmp_path / "out") == [
        Problem("lexicon/word.yaml", "no-automatic-key", "fx:lexeme:fimo", "/lemma", f"lemma {lemma}")
    ]


def test_a_lemma_is_printed_on_one_line_that_cannot_be_read_as_a_command(pack: Path, tmp_path: Path) -> None:
    add_word(pack, "word", "fx:lexeme:fimo", "fi.mo\n::error::##[x]", "ADV")
    (problem,) = problems_of(pack, tmp_path / "out")
    assert str(problem) == "lexicon/word.yaml [fx:lexeme:fimo]: no-automatic-key at /lemma (lemma fi.mo\\x0a::error::##\\x5bx])"


def test_a_lemma_whose_key_would_be_too_long_has_no_automatic_key(pack: Path, tmp_path: Path) -> None:
    # A key in a lexicon file has up to 139 characters (common.schema.json), and fx:lexeme: has 10.
    add_word(pack, "long", "fx:lexeme:" + "f" * 129, "f" * 129, "NOUN")
    add_word(pack, "longer", "fx:lexeme:fimo", "f" * 130, "NOUN")
    assert [(problem.path, problem.rule) for problem in problems_of(pack, tmp_path / "out")] == [
        ("lexicon/longer.yaml", "no-automatic-key")
    ]


def test_a_lemma_whose_numbered_key_would_be_too_long_has_no_automatic_key(pack: Path, tmp_path: Path) -> None:
    # The plain key has 139 characters, so the numbered key of the second word, with -2, would have 141.
    add_word(pack, "long", "fx:lexeme:" + "f" * 129, "f" * 129, "NOUN", rank=1)
    add_word(pack, "long-verb", "fx:lexeme:fimo", "f" * 129, "VERB", rank=2)
    assert problems_of(pack, tmp_path / "out") == [
        Problem("lexicon/long-verb.yaml", "no-automatic-key", "fx:lexeme:fimo", "/lemma", "lemma " + "f" * 129)
    ]


# --- changes of part of speech


def test_a_change_of_part_of_speech_is_listed_for_review(pack: Path, tmp_path: Path) -> None:
    add_word(pack, "fena", "fx:lexeme:fena", "fena", "NOUN")
    add_word(pack, "pomo", "fx:lexeme:pomo", "pomo", "NOUN")
    earlier = release(pack, tmp_path, "0.1.0")
    # The tagger now gives fena another part of speech, so it is another word with a new key.
    add_word(pack, "fena", "fx:lexeme:fena-2", "fena", "VERB")
    set_version(pack, "0.2.0")
    built = build(pack, tmp_path / "out", [earlier])
    assert built.part_of_speech_changes == [Problem("lexicon/fena.yaml", "part-of-speech-changed", "fx:lexeme:fena-2", "/upos", "was NOUN")]


def test_a_word_with_a_new_part_of_speech_beside_the_old_one_is_not_a_change(pack: Path, tmp_path: Path) -> None:
    add_word(pack, "fena", "fx:lexeme:fena", "fena", "NOUN")
    earlier = release(pack, tmp_path, "0.1.0")
    add_word(pack, "fena-verb", "fx:lexeme:fena-2", "fena", "VERB")
    set_version(pack, "0.2.0")
    assert build(pack, tmp_path / "out", [earlier]).part_of_speech_changes == []


def test_the_change_is_compared_with_the_newest_earlier_version(pack: Path, tmp_path: Path) -> None:
    add_word(pack, "fena", "fx:lexeme:fena", "fena", "NOUN")
    first = release(pack, tmp_path, "0.1.0")
    add_word(pack, "fena", "fx:lexeme:fena-2", "fena", "VERB")
    second = release(pack, tmp_path, "0.2.0", [first])
    add_word(pack, "fena", "fx:lexeme:fena-3", "fena", "ADJ")
    set_version(pack, "0.3.0")
    changes = build(pack, tmp_path / "out", [second, first]).part_of_speech_changes
    assert [change.detail for change in changes] == ["was VERB"]


# --- the pack files of earlier versions


def test_an_earlier_pack_file_of_another_language_stops_the_build(pack: Path, tmp_path: Path) -> None:
    other = hand_made_pack_file(tmp_path / "zz-0.0.1.franca-pack.zip", {"format": 1, "pack": "zz", "version": "0.0.1", "files": []})
    assert problems_of(pack, tmp_path / "out", [other]) == [Problem("zz-0.0.1.franca-pack.zip", "earlier-pack-other-language")]


@pytest.mark.parametrize("version", ["0.1.0", "0.2.0", "0.0.10"])
def test_an_earlier_pack_file_that_is_not_an_earlier_version_stops_the_build(pack: Path, tmp_path: Path, version: str) -> None:
    set_version(pack, "0.0.9")
    later = hand_made_pack_file(tmp_path / "later.zip", {"format": 1, "pack": "fx", "version": version, "files": []})
    assert problems_of(pack, tmp_path / "out", [later]) == [Problem("later.zip", "earlier-pack-not-earlier")]


@pytest.mark.parametrize(
    "manifest, detail",
    [
        ({"format": 2, "pack": "fx", "version": "0.0.1", "files": []}, "another format"),
        ({"format": 1, "pack": "fx", "version": "1", "files": []}, "no version"),
        ({"format": 1, "pack": "fx", "version": "0.0.1"}, "no list of files"),
        ([], "the manifest cannot be read"),
    ],
)
def test_an_earlier_pack_file_with_a_manifest_that_cannot_be_read_stops_the_build(
    pack: Path, tmp_path: Path, manifest: Any, detail: str
) -> None:
    earlier = hand_made_pack_file(tmp_path / "earlier.zip", manifest)
    assert problems_of(pack, tmp_path / "out", [earlier]) == [Problem("earlier.zip", "earlier-pack-unreadable", detail=detail)]


def test_an_earlier_pack_file_that_is_not_a_zip_file_stops_the_build(pack: Path, tmp_path: Path) -> None:
    earlier = tmp_path / "earlier.zip"
    earlier.write_text("not a zip file", encoding="utf-8")
    assert problems_of(pack, tmp_path / "out", [earlier]) == [Problem("earlier.zip", "earlier-pack-unreadable", detail="not a zip file")]


def test_an_earlier_pack_file_without_a_manifest_stops_the_build(pack: Path, tmp_path: Path) -> None:
    earlier = tmp_path / "earlier.zip"
    with zipfile.ZipFile(earlier, "w") as archive:
        archive.writestr("content/pack.json", "{}")
    assert problems_of(pack, tmp_path / "out", [earlier]) == [Problem("earlier.zip", "earlier-pack-unreadable", detail="no manifest")]


def test_an_earlier_pack_file_whose_word_does_not_match_its_hash_stops_the_build(pack: Path, tmp_path: Path) -> None:
    word = {"key": "fx:lexeme:pomo", "lemma": "pomo", "upos": "NOUN"}
    earlier = hand_made_pack_file(tmp_path / "earlier.zip", lexicon={"pomo": word}, wrong_hash=True)
    assert problems_of(pack, tmp_path / "out", [earlier]) == [
        Problem("earlier.zip", "earlier-pack-unreadable", detail="a file does not match its hash")
    ]


def test_an_earlier_pack_file_without_a_word_its_manifest_lists_stops_the_build(pack: Path, tmp_path: Path) -> None:
    listed = {"path": "content/lexicon/pomo.json", "source": "lexicon/pomo.yaml", "sha256": "0" * 64, "bytes": 2}
    earlier = hand_made_pack_file(tmp_path / "earlier.zip", {"format": 1, "pack": "fx", "version": "0.0.1", "files": [listed]})
    assert problems_of(pack, tmp_path / "out", [earlier]) == [Problem("earlier.zip", "earlier-pack-unreadable", detail="a file is missing")]


@pytest.mark.parametrize(
    "word",
    [
        {"key": "fx:lexeme:pomo", "lemma": "pomo"},
        {"key": "FX lexeme", "lemma": "pomo", "upos": "NOUN"},
        {"key": "fx:lexeme:pomo", "lemma": "pomo", "upos": "noun\n"},
        {"key": "fx:lexeme:pomo", "lemma": 7, "upos": "NOUN"},
        ["fx:lexeme:pomo"],
    ],
)
def test_an_earlier_pack_file_with_a_word_that_cannot_be_read_stops_the_build(pack: Path, tmp_path: Path, word: Any) -> None:
    earlier = hand_made_pack_file(tmp_path / "earlier.zip", lexicon={"pomo": word})
    assert problems_of(pack, tmp_path / "out", [earlier]) == [
        Problem("earlier.zip", "earlier-pack-unreadable", detail="a word cannot be read")
    ]


def test_an_earlier_pack_file_with_a_file_over_the_size_limit_stops_the_build(pack: Path, tmp_path: Path) -> None:
    # The limit is the one of tools/validate_pack.py, 5 MB. The entry is compressed, so the zip file is small.
    word = {"key": "fx:lexeme:pomo", "lemma": "pomo", "upos": "NOUN", "senses": [{"gloss_en": "f" * 5 * 1024 * 1024}]}
    earlier = hand_made_pack_file(tmp_path / "earlier.zip", lexicon={"pomo": word})
    assert problems_of(pack, tmp_path / "out", [earlier]) == [
        Problem("earlier.zip", "earlier-pack-unreadable", detail="a file is too large")
    ]


def test_an_earlier_pack_file_is_read_after_the_schema_check(pack: Path, tmp_path: Path) -> None:
    (pack / "pack.yaml").unlink()
    problems = problems_of(pack, tmp_path / "out", [tmp_path / "missing.zip"])
    assert [problem.rule for problem in problems] == ["missing-pack-file"]


# --- the command


def test_the_command_reads_the_earlier_pack_files_after_the_output_folder(
    pack: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    add_word(pack, "fena", "fx:lexeme:fena", "fena", "NOUN")
    earlier = release(pack, tmp_path, "0.1.0")
    add_word(pack, "fena", "fx:lexeme:fena-2", "fena", "VERB")
    set_version(pack, "0.2.0")
    assert main([str(pack), str(tmp_path / "out"), str(earlier)]) == 0
    out = capsys.readouterr().out
    assert "lexicon/fena.yaml [fx:lexeme:fena-2]: part-of-speech-changed at /upos (was NOUN)" in out
    assert "Changes of part of speech: 1. These words have new keys. Check that the new part of speech is right for them." in out
    assert (tmp_path / "out" / "fx-0.2.0.franca-pack.zip").is_file()


def test_the_command_says_nothing_about_parts_of_speech_when_none_changed(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main([str(FIXTURE), str(tmp_path / "out")]) == 0
    assert "part of speech" not in capsys.readouterr().out


def test_the_command_names_the_earlier_versions_it_compared(pack: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    # A pack file that is left off the command line shows in the log as a version that is not there.
    first = release(pack, tmp_path, "0.1.0")
    second = release(pack, tmp_path, "0.2.0", [first])
    set_version(pack, "0.3.0")
    assert main([str(pack), str(tmp_path / "out"), str(second), str(first)]) == 0
    assert "Earlier versions compared: 0.1.0, 0.2.0." in capsys.readouterr().out


def test_the_command_says_when_no_earlier_version_was_compared(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main([str(FIXTURE), str(tmp_path / "out")]) == 0
    assert "No pack files of earlier versions were named, so the word keys were checked as in a first version." in capsys.readouterr().out


def test_the_built_pack_lists_the_earlier_versions_in_order(pack: Path, tmp_path: Path) -> None:
    first = release(pack, tmp_path, "0.1.0")
    second = release(pack, tmp_path, "0.2.0", [first])
    set_version(pack, "0.3.0")
    assert build(pack, tmp_path / "out", [second, first]).earlier_versions == ["0.1.0", "0.2.0"]


def test_the_command_refuses_an_earlier_pack_file_that_is_not_a_file(
    pack: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main([str(pack), str(tmp_path / "out"), str(tmp_path / "missing.zip")]) == 2
    err = capsys.readouterr().err
    assert "missing.zip is not a file" in err
    assert "Usage" in err
