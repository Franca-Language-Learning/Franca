"""The answer checker for a typed answer in one gap (story E07-001, accepted answers per variety).

check_answer compares the learner's answer with the gap's accepted answers, after both are normalised
(franca.checking.normalising). The verdicts are tested in this order:

- correct: the answer is an accepted answer that counts for the learner's variety. An accepted answer with no variety
  counts for each variety. An accepted answer with a variety counts for that variety, because the pack gives an answer
  a variety when it is not right everywhere (contracts/pack/lesson.schema.json). When no variety is named, as in an
  answer test without one, each accepted answer counts.
- wrong: the answer is a real word that is not right here, even when it is close to an accepted answer. The real words
  are the item's other forms that the caller passes (for example the other article, or another form of the verb), and
  the accepted answers of the other varieties.
- almost: the answer differs from an accepted answer by an accent slip or by typos within the threshold, and the
  learner's tolerance allows that:
  - strict: no accent slip and no typo is allowed, so such an answer is wrong;
  - accents_strict (the default of the learner setting): a typo is almost, and an answer with an accent slip is wrong;
  - lenient: a typo and an accent slip are both almost.
  The threshold for typos is counted for each word of the accepted answer, by the word's length
  (franca.checking.distance.typos_allowed): none in a word of three letters or fewer, one in a word of four to seven
  letters, and two in a longer word. A typo is a letter added, left out, changed, or swapped with its neighbour
  (Damerau-Levenshtein). An answer with a space too many or too few, and no other difference, is almost as well.
  Under accents_strict, a word with an accent slip is not almost, though the slip is within the threshold. A typed
  word has an accent slip when its distance from the accepted word is smaller with the accents left out.
- wrong: any other answer, an empty answer, and any answer in a gap with no accepted answer for the variety.

The checker names no error type yet. Error types are added in story E07-002 (checker rules and error classes).

The first three arguments (answer, accepted and variety) are those of the provisional checker that the pack builder
used before this story (check_answer_provisionally in franca.catalogue, which is removed), so code that called it can
call check_answer in its place.
"""

from __future__ import annotations

from collections.abc import Collection, Sequence
from dataclasses import dataclass
from typing import Literal, NamedTuple, Protocol

from franca.checking.distance import damerau_levenshtein, typos_allowed
from franca.checking.normalising import normalise, without_accents

type VerdictName = Literal["correct", "almost", "wrong"]
# The values of identity_preferences.typo_tolerance in contracts/db/tables.sql.
type Tolerance = Literal["strict", "accents_strict", "lenient"]
DEFAULT_TOLERANCE: Tolerance = "accents_strict"


@dataclass(frozen=True)
class Accepted:
    """An accepted answer for a gap, from the answers of an activity in a lesson file, with its variety, if it has one."""

    text: str
    variety: str | None = None


class Verdict(NamedTuple):
    """The checker's verdict on an answer, and the error type it names for a wrong answer, if it names one."""

    verdict: VerdictName
    error_type: str | None = None


class AnswerChecker(Protocol):
    """A function that checks a typed answer for one gap against the gap's accepted answers, as check_answer does.

    variety is the learner's variety, or None for each variety. other_forms and tolerance are those of check_answer.
    """

    def __call__(
        self,
        answer: str,
        accepted: Sequence[Accepted],
        variety: str | None,
        *,
        other_forms: Collection[str] = ...,
        tolerance: Tolerance = ...,
    ) -> Verdict: ...


CORRECT = Verdict("correct")
ALMOST = Verdict("almost")
WRONG = Verdict("wrong")


def check_answer(
    answer: str,
    accepted: Sequence[Accepted],
    variety: str | None,
    *,
    other_forms: Collection[str] = (),
    tolerance: Tolerance = DEFAULT_TOLERANCE,
    case_sensitive: bool = False,
) -> Verdict:
    """The verdict on a typed answer, by the rules in the module docstring.

    other_forms are the forms of the gap's item that are not right in the gap, such as the other article or other forms
    of the verb. tolerance is the learner's setting (identity_preferences.typo_tolerance). case_sensitive is for an
    answer whose capitals count; the pack has no field for it yet, so the pack builder leaves it False.
    """
    given = normalise(answer, case_sensitive=case_sensitive)
    if not given:
        return WRONG
    right = {normalise(entry.text, case_sensitive=case_sensitive) for entry in accepted if counts_for(entry, variety)}
    if given in right:
        return CORRECT
    not_right_here = [entry.text for entry in accepted if not counts_for(entry, variety)]
    if given in {normalise(text, case_sensitive=case_sensitive) for text in [*other_forms, *not_right_here]}:
        return WRONG
    if any(is_near(given, candidate, tolerance) for candidate in right):
        return ALMOST
    return WRONG


def counts_for(entry: Accepted, variety: str | None) -> bool:
    return entry.variety is None or variety is None or entry.variety == variety


def is_near(given: str, candidate: str, tolerance: Tolerance) -> bool:
    """Whether a normalised answer differs from a normalised accepted answer by slips that the tolerance allows."""
    if tolerance == "strict":
        return False
    if tolerance == "lenient":
        given, candidate = without_accents(given), without_accents(candidate)
    given_words, candidate_words = given.split(" "), candidate.split(" ")
    if len(given_words) != len(candidate_words):
        return given.replace(" ", "") == candidate.replace(" ", "")
    return all(word_is_near(typed, word, tolerance) for typed, word in zip(given_words, candidate_words, strict=True))


def word_is_near(typed: str, word: str, tolerance: Tolerance) -> bool:
    distance = damerau_levenshtein(typed, word)
    if distance > typos_allowed(len(word)):
        return False
    return tolerance == "lenient" or damerau_levenshtein(without_accents(typed), without_accents(word)) == distance
