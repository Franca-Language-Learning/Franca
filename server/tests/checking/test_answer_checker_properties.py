"""Property tests of the answer checker (story E07-001, Hypothesis): normalisation, varieties and the typo thresholds.

tests/checking/test_answer_checker.py has the examples. Here the answers are generated: any text for the
normalisation, and words of plain letters with edits made to them for the thresholds.
"""

from __future__ import annotations

from hypothesis import assume, given
from hypothesis import strategies as st

from franca.checking import Accepted, Verdict, check_answer, normalise
from franca.checking.distance import damerau_levenshtein, typos_allowed

LETTERS = "abcdefghijklmnopqrstuvwxyz"
WORDS = st.text(alphabet=LETTERS, min_size=1, max_size=14)


@given(text=st.text(), case_sensitive=st.booleans())
def test_normalisation_is_idempotent(text: str, case_sensitive: bool) -> None:
    once = normalise(text, case_sensitive=case_sensitive)
    assert normalise(once, case_sensitive=case_sensitive) == once


@given(text=st.text())
def test_a_normalised_answer_has_no_space_at_the_ends_and_no_run_of_spaces(text: str) -> None:
    normalised = normalise(text)
    assert normalised == normalised.strip()
    assert "  " not in normalised
    assert normalised == " ".join(normalised.split())


@given(text=st.text())
def test_a_normalised_answer_is_its_own_accepted_answer(text: str) -> None:
    assume(normalise(text))
    assert check_answer(text, [Accepted(text)], None) == Verdict("correct")
    assert check_answer(normalise(text), [Accepted(text)], None) == Verdict("correct")


@given(text=WORDS, its_variety=st.sampled_from(["fx-north", "fx-south"]), learner=st.sampled_from(["fx-north", "fx-south"]))
def test_an_accepted_answer_of_either_variety_is_correct_for_each_learner(text: str, its_variety: str, learner: str) -> None:
    named = None if its_variety == learner else its_variety
    assert check_answer(text, [Accepted(text, its_variety)], learner) == Verdict("correct", variety=named)


@given(first=st.text(max_size=8), second=st.text(max_size=8), third=st.text(max_size=8))
def test_the_distance_is_a_metric(first: str, second: str, third: str) -> None:
    assert damerau_levenshtein(first, first) == 0
    assert damerau_levenshtein(first, second) == damerau_levenshtein(second, first)
    assert (damerau_levenshtein(first, second) == 0) == (first == second)
    assert damerau_levenshtein(first, third) <= damerau_levenshtein(first, second) + damerau_levenshtein(second, third)
    assert damerau_levenshtein(first, second) <= max(len(first), len(second))


@st.composite
def one_edit(draw: st.DrawFn) -> tuple[str, str]:
    """A word and the word with one letter added, left out, changed, or swapped with its neighbour."""
    word = draw(WORDS)
    position = draw(st.integers(min_value=0, max_value=len(word) - 1))
    letter = draw(st.sampled_from(LETTERS))
    kind = draw(st.sampled_from(["add", "leave out", "change", "swap"]))
    if kind == "add":
        edited = word[:position] + letter + word[position:]
    elif kind == "leave out":
        edited = word[:position] + word[position + 1 :]
    elif kind == "change":
        edited = word[:position] + letter + word[position + 1 :]
    else:
        assume(position + 1 < len(word))
        edited = word[:position] + word[position + 1] + word[position] + word[position + 2 :]
    assume(edited != word)
    return word, edited


@given(edit=one_edit())
def test_one_edit_is_at_a_distance_of_one(edit: tuple[str, str]) -> None:
    word, edited = edit
    assert damerau_levenshtein(word, edited) == 1


@given(edit=one_edit())
def test_one_typo_is_almost_in_a_word_of_four_letters_or_more_and_wrong_in_a_shorter_word(edit: tuple[str, str]) -> None:
    word, edited = edit
    assume(edited)
    expected = "almost" if len(word) >= 4 else "wrong"
    assert check_answer(edited, [Accepted(word)], None).verdict == expected


@given(word=WORDS, typed=WORDS)
def test_a_typed_word_is_almost_when_its_distance_is_within_the_threshold_for_the_length(word: str, typed: str) -> None:
    distance = damerau_levenshtein(typed, word)
    if distance == 0:
        expected = "correct"
    elif distance <= typos_allowed(len(word)):
        expected = "almost"
    else:
        expected = "wrong"
    assert check_answer(typed, [Accepted(word)], None).verdict == expected
    assert check_answer(typed, [Accepted(word)], None, tolerance="strict").verdict == ("correct" if distance == 0 else "wrong")


@given(length=st.integers(min_value=0, max_value=40))
def test_the_threshold_grows_with_the_length_of_the_word(length: int) -> None:
    allowed = typos_allowed(length)
    assert allowed == (0 if length < 4 else 1 if length < 8 else 2)
    assert typos_allowed(length + 1) >= allowed


@given(edit=one_edit(), other=WORDS)
def test_a_typo_that_makes_another_form_of_the_item_is_never_almost(edit: tuple[str, str], other: str) -> None:
    word, edited = edit
    assume(edited)
    assert check_answer(edited, [Accepted(word)], None, other_forms=[edited, other]) == Verdict("wrong")
