"""The provisional answer checker that the pack builder command uses until stories E07-001 and E07-002 are done.

The builder takes the checker as an argument, so the checker of the answer-checking stories can be passed in when it is
built. These tests cover the provisional checker in franca.catalogue.answer_tests. It is not exported from the package
root, so that no other module takes it for the answer checker of the app.
"""

from __future__ import annotations

import pytest

import franca.catalogue
from franca.catalogue import Accepted, Verdict
from franca.catalogue.answer_tests import check_answer_provisionally

ACCEPTED = [Accepted("fixture answer"), Accepted("fixture northern answer", "fx-north"), Accepted("één")]


@pytest.mark.parametrize("answer", ["fixture answer", "  fixture   answer ", "Fixture Answer", "één", "één"])
def test_an_accepted_answer_is_correct(answer: str) -> None:
    assert check_answer_provisionally(answer, ACCEPTED, None) == Verdict("correct")


@pytest.mark.parametrize("answer", ["fixture answr", "fixture answeer", "fixture asnwer", "fixture answet", "een", "eén"])
def test_a_typo_or_an_accent_slip_is_almost(answer: str) -> None:
    assert check_answer_provisionally(answer, ACCEPTED, None) == Verdict("almost")


@pytest.mark.parametrize("answer", ["", "fixture wrong answer", "fixture answ", "fixture ansexr", "ee", "en"])
def test_another_answer_is_wrong_with_no_error_type(answer: str) -> None:
    assert check_answer_provisionally(answer, ACCEPTED, None) == Verdict("wrong")


def test_an_answer_of_a_variety_is_correct_for_that_variety_or_when_no_variety_is_named() -> None:
    assert check_answer_provisionally("fixture northern answer", ACCEPTED, "fx-north") == Verdict("correct")
    assert check_answer_provisionally("fixture northern answer", ACCEPTED, None) == Verdict("correct")
    assert check_answer_provisionally("fixture northern answer", ACCEPTED, "fx-south") == Verdict("wrong")
    assert check_answer_provisionally("fixture answer", ACCEPTED, "fx-south") == Verdict("correct")


def test_a_one_letter_slip_in_a_short_answer_is_wrong() -> None:
    assert check_answer_provisionally("kat", [Accepted("kar")], None) == Verdict("wrong")


def test_the_provisional_checker_is_not_exported_from_the_package_root() -> None:
    assert "check_answer_provisionally" not in franca.catalogue.__all__
    assert not hasattr(franca.catalogue, "check_answer_provisionally")
