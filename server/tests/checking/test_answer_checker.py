"""The answer checker for typed answers (story E07-001): normalisation, accepted answers per variety, and the learner's
tolerance of accent slips and typos.

The answers are made-up fixture text. Some have the Dutch letter ij or the short form 't, because the normalisation has
rules for them.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import get_args

import pytest

import franca.checking.answers as answers_module
from franca import checking
from franca.checking import Accepted, Verdict, check_answer, normalise

ROOT = Path(__file__).resolve().parents[3]
CORRECT, ALMOST, WRONG = Verdict("correct"), Verdict("almost"), Verdict("wrong")

ACCEPTED = [
    Accepted("fixture answer"),
    Accepted("fixture northern answer", "fx-north"),
    Accepted("fixture southern answer", "fx-south"),
    Accepted("één"),
]


# --- normalisation


@pytest.mark.parametrize(
    ("typed", "normalised"),
    [
        ("  Fixture   Answer ", "fixture answer"),
        ("fixture\u00a0answer", "fixture answer"),
        ("e\u0301e\u0301n", "één"),
        ("Fixture answer.", "fixture answer"),
        ("¿«Fixture answer!»?", "fixture answer"),
        ("\u201cfixture answer\u201d", "fixture answer"),
        ("\u2019t fixture", "'t fixture"),
        ("\u2018s fixture", "'s fixture"),
        ("fixture\u02bcs", "fixture's"),
        ("fixture`s", "fixture's"),
        ("k\u0133kwoord", "kijkwoord"),
        ("\u0132KWOORD", "ijkwoord"),
        ("'t", "'t"),
        ("-fixture", "-fixture"),
        ("fixture, answer", "fixture, answer"),
    ],
    ids=[
        "case and spaces",
        "no-break space",
        "NFC",
        "full stop at the end",
        "punctuation at both ends",
        "typographic quotes",
        "typographic apostrophe in 't",
        "opening quote used as an apostrophe in 's",
        "modifier letter apostrophe",
        "grave accent used as an apostrophe",
        "ij as one letter",
        "capital IJ as one letter",
        "an apostrophe at the start is kept",
        "a hyphen at the start is kept",
        "punctuation inside is kept",
    ],
)
def test_normalisation(typed: str, normalised: str) -> None:
    assert normalise(typed) == normalised


def test_case_is_kept_when_the_answer_is_case_sensitive() -> None:
    assert normalise(" \u0132kwoord Fixture. ", case_sensitive=True) == "IJkwoord Fixture"
    assert normalise("k\u0133kwoord", case_sensitive=True) == "kijkwoord"


@pytest.mark.parametrize(
    "answer",
    ["fixture answer", "  FIXTURE answer  ", "Fixture answer.", "\u201cfixture answer\u201d", "één", "e\u0301e\u0301n", "ÉÉN!"],
)
def test_an_accepted_answer_after_normalisation_is_correct(answer: str) -> None:
    assert check_answer(answer, ACCEPTED, None) == CORRECT


def test_a_typographic_apostrophe_and_the_ij_letter_match_their_plain_spelling() -> None:
    accepted = [Accepted("'t kijkwoord")]
    assert check_answer("\u2019t k\u0133kwoord", accepted, None) == CORRECT
    assert check_answer("'T K\u0132KWOORD", accepted, None) == CORRECT


def test_a_case_sensitive_answer_with_other_capitals_is_not_correct() -> None:
    accepted = [Accepted("Fixture")]
    assert check_answer("Fixture", accepted, None, case_sensitive=True) == CORRECT
    assert check_answer("fixture", accepted, None, case_sensitive=True) != CORRECT
    assert check_answer("fixture", accepted, None) == CORRECT


# --- accepted answers per variety


def test_an_answer_with_no_variety_is_correct_for_each_variety() -> None:
    for variety in (None, "fx-north", "fx-south"):
        assert check_answer("fixture answer", ACCEPTED, variety) == CORRECT


def test_an_answer_of_a_variety_is_correct_for_that_variety() -> None:
    assert check_answer("fixture northern answer", ACCEPTED, "fx-north") == CORRECT
    assert check_answer("fixture southern answer", ACCEPTED, "fx-south") == CORRECT


def test_a_northern_answer_is_correct_for_a_southern_learner_and_the_verdict_names_its_variety() -> None:
    # An accepted answer is a standard form in at least one variety, so it is right for learners of either variety
    # (the owner's design: the forms of both standard varieties are accepted).
    assert check_answer("fixture northern answer", ACCEPTED, "fx-south") == Verdict("correct", variety="fx-north")


def test_a_southern_answer_is_correct_for_a_northern_learner_and_the_verdict_names_its_variety() -> None:
    assert check_answer("fixture southern answer", ACCEPTED, "fx-north") == Verdict("correct", variety="fx-south")


def test_the_verdict_names_no_variety_for_an_answer_of_the_learners_variety_or_of_each_variety() -> None:
    assert check_answer("fixture northern answer", ACCEPTED, "fx-north").variety is None
    assert check_answer("fixture answer", ACCEPTED, "fx-north").variety is None
    assert check_answer("fixture northern answer", ACCEPTED, None).variety is None


def test_an_answer_of_both_varieties_is_correct_with_no_variety_named() -> None:
    accepted = [Accepted("fixture", "fx-south"), Accepted("fixture", "fx-north")]
    assert check_answer("fixture", accepted, "fx-north") == CORRECT


def test_a_typo_in_an_answer_of_another_variety_is_almost_and_the_verdict_names_its_variety() -> None:
    accepted = [Accepted("fixturo", "fx-north"), Accepted("fixtural", "fx-south")]
    assert check_answer("fixtura", accepted, "fx-north") == ALMOST
    assert check_answer("fixturall", accepted, "fx-north") == Verdict("almost", variety="fx-south")


def test_an_answer_that_is_accepted_in_neither_variety_is_wrong() -> None:
    assert check_answer("fixture western answer", ACCEPTED, "fx-north") == WRONG
    assert check_answer("fixture western answer", ACCEPTED, "fx-south") == WRONG


def test_each_answer_counts_when_no_variety_is_named() -> None:
    assert check_answer("fixture northern answer", ACCEPTED, None) == CORRECT
    assert check_answer("fixture southern answer", ACCEPTED, None) == CORRECT


# --- the learner's tolerance of accent slips and typos


@pytest.mark.parametrize(
    ("tolerance", "verdict"),
    [("strict", WRONG), ("accents_strict", WRONG), ("lenient", ALMOST)],
)
def test_an_accent_slip(tolerance: checking.Tolerance, verdict: Verdict) -> None:
    for answer in ("een", "eén", "èèn"):
        assert check_answer(answer, ACCEPTED, None, tolerance=tolerance) == verdict


@pytest.mark.parametrize(
    ("tolerance", "verdict"),
    [("strict", WRONG), ("accents_strict", ALMOST), ("lenient", ALMOST)],
)
def test_a_typo_within_the_threshold(tolerance: checking.Tolerance, verdict: Verdict) -> None:
    for answer in ("fixture answr", "fixture answeer", "fixture asnwer", "fixture answet", "fixtureanswer", "fixture  answer"):
        expected = CORRECT if answer == "fixture  answer" else verdict
        assert check_answer(answer, ACCEPTED, None, tolerance=tolerance) == expected


def test_the_default_tolerance_is_the_default_of_the_learner_setting() -> None:
    assert check_answer("fixture answr", ACCEPTED, None) == ALMOST
    assert check_answer("een", ACCEPTED, None) == WRONG


def test_an_accent_slip_and_a_typo_in_one_word_is_almost_when_accents_are_not_counted() -> None:
    accepted = [Accepted("fixtüre")]
    assert check_answer("fixtre", accepted, None, tolerance="accents_strict") == ALMOST  # the ü left out is a typo
    assert check_answer("fixtuer", accepted, None, tolerance="accents_strict") == WRONG
    assert check_answer("fixtuer", accepted, None, tolerance="lenient") == ALMOST


@pytest.mark.parametrize(
    ("answer", "accepted", "verdict"),
    [
        ("kar", "kat", WRONG),
        ("katt", "kat", WRONG),
        ("fixtur", "fixt", WRONG),
        ("fixe", "fixt", ALMOST),
        ("fixturs", "fixture", ALMOST),
        ("fixtrs", "fixture", WRONG),
        ("fixtureword", "fixturewor", ALMOST),
        ("fixtrewrd", "fixtureword", ALMOST),
        ("fixtrwrd", "fixtureword", WRONG),
    ],
    ids=["3 letters, 1 typo", "3 letters, 1 added", "4 letters, 2 typos", "4 letters, 1 typo", "7 letters, 1 typo",
         "7 letters, 2 typos", "10 letters, 1 typo", "11 letters, 2 typos", "11 letters, 3 typos"],
)  # fmt: skip
def test_the_typo_threshold_depends_on_the_length_of_the_word(answer: str, accepted: str, verdict: Verdict) -> None:
    assert check_answer(answer, [Accepted(accepted)], None) == verdict


def test_the_threshold_is_counted_for_each_word() -> None:
    # The typo in the first answer is in a word of two letters, which has no room for a typo, so the answer is wrong,
    # though the answer as a whole has room for more.
    accepted = [Accepted("fx fixture fixtures")]
    assert check_answer("fy fixture fixtures", accepted, None) == WRONG
    assert check_answer("fx fixtre fixtures", accepted, None) == ALMOST
    assert check_answer("fx fixtre fixtues", accepted, None) == ALMOST


def test_a_space_too_many_or_too_few_is_almost_and_with_a_typo_as_well_is_wrong() -> None:
    accepted = [Accepted("fixture answer")]
    assert check_answer("fixtureanswer", accepted, None) == ALMOST
    assert check_answer("fix ture answer", accepted, None) == ALMOST
    assert check_answer("fixtureanswr", accepted, None) == WRONG
    assert check_answer("fixtureanswer", accepted, None, tolerance="strict") == WRONG


def test_a_space_slip_in_an_answer_with_an_accent_slip_is_almost_when_accents_are_not_counted() -> None:
    accepted = [Accepted("fixtüre answer")]
    assert check_answer("fixtureanswer", accepted, None, tolerance="lenient") == ALMOST
    assert check_answer("fixtureanswer", accepted, None, tolerance="accents_strict") == WRONG


# --- a typo that makes another real word


def test_a_typo_that_makes_another_form_of_the_item_is_wrong() -> None:
    accepted = [Accepted("fixtures")]
    others = ["fixture", "fixtured"]
    assert check_answer("fixture", accepted, None, other_forms=others) == WRONG
    assert check_answer("Fixtured.", accepted, None, other_forms=others) == WRONG
    assert check_answer("fixtuers", accepted, None, other_forms=others) == ALMOST


def test_a_word_of_a_longer_answer_typed_as_another_form_of_the_item_is_wrong() -> None:
    accepted = [Accepted("fx fixtures")]
    others = ["fixture", "fixtured"]
    assert check_answer("fx fixture", accepted, None, other_forms=others) == WRONG
    assert check_answer("fx fixtured", accepted, None, other_forms=others) == WRONG
    assert check_answer("fx fixtuers", accepted, None, other_forms=others) == ALMOST


def test_a_word_that_is_another_form_and_is_also_the_accepted_word_is_not_a_slip() -> None:
    # fixture is another form of the item, but it is the right word in the first place of the answer.
    accepted = [Accepted("fixture fixtures")]
    assert check_answer("fixture fixtuers", accepted, None, other_forms=["fixture"]) == ALMOST


def test_an_accent_slip_that_makes_another_form_of_the_item_is_wrong() -> None:
    assert check_answer("een", ACCEPTED, None, tolerance="lenient", other_forms=["een"]) == WRONG


def test_an_accepted_answer_that_is_also_listed_as_another_form_is_correct() -> None:
    assert check_answer("fixture answer", ACCEPTED, None, other_forms=["fixture answer"]) == CORRECT


# --- long answers


def test_a_word_whose_length_differs_by_more_than_the_threshold_is_not_measured(monkeypatch: pytest.MonkeyPatch) -> None:
    def not_called(first: str, second: str) -> int:
        raise AssertionError("the distance was computed")

    monkeypatch.setattr(answers_module, "damerau_levenshtein", not_called)
    assert check_answer("f" * 1000, [Accepted("fixture")], None) == WRONG
    assert check_answer("fixture", [Accepted("f" * 1000)], None) == WRONG


def test_a_word_longer_than_the_longest_measured_word_is_correct_or_wrong() -> None:
    word = "fixture" * 10
    assert len(word) > answers_module.LONGEST_MEASURED_WORD
    assert check_answer(word, [Accepted(word)], None) == CORRECT
    assert check_answer(word[:-1] + "x", [Accepted(word)], None) == WRONG


# --- answers that are wrong


@pytest.mark.parametrize("answer", ["", "   ", "...", "fixture wrong answer", "fixture answ", "fixture ansexr", "ee", "en"])
def test_another_answer_is_wrong_with_no_error_type(answer: str) -> None:
    assert check_answer(answer, ACCEPTED, None, tolerance="lenient") == WRONG


def test_an_answer_in_a_gap_with_no_accepted_answers_is_wrong() -> None:
    assert check_answer("fixture", [], None) == WRONG
    assert check_answer("fixture", [], "fx-north") == WRONG


# --- the interface for the pack builder and the lesson routes


def test_the_tolerances_are_the_values_of_the_learner_setting_in_the_database() -> None:
    tables = (ROOT / "contracts" / "db" / "tables.sql").read_text(encoding="utf-8")
    found = re.search(r"typo_tolerance\s.*CHECK \(typo_tolerance IN \(([^)]*)\)\)", tables)
    assert found is not None
    assert get_args(checking.Tolerance.__value__) == tuple(value.strip(" '") for value in found.group(1).split(","))
    assert checking.DEFAULT_TOLERANCE == "accents_strict"
    assert f"DEFAULT '{checking.DEFAULT_TOLERANCE}'" in found.group(0)


def test_the_checker_types_are_exported_from_franca_catalogue_as_well() -> None:
    # Code written before story E07-001 imports them from franca.catalogue.
    import franca.catalogue

    assert franca.catalogue.Accepted is checking.Accepted
    assert franca.catalogue.AnswerChecker is checking.AnswerChecker
    assert franca.catalogue.Verdict is checking.Verdict


def test_the_verdicts_are_those_of_the_pack_answer_tests() -> None:
    import json

    schema = json.loads((ROOT / "contracts" / "pack" / "lesson.schema.json").read_text(encoding="utf-8"))
    assert list(get_args(checking.VerdictName.__value__)) == schema["$defs"]["answer_test"]["properties"]["expect"]["enum"]


def test_the_checker_can_be_called_as_the_provisional_checker_was() -> None:
    # answer, accepted answers and variety as positional arguments, as in check_answer_provisionally (story E03-002).
    checker: checking.AnswerChecker = check_answer
    assert checker("fixture answr", ACCEPTED, "fx-north") == ALMOST
