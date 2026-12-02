"""The answer checker for a typed answer in one gap (story E07-001, accepted answers per variety).

check_answer compares the learner's answer with the gap's accepted answers, after both are normalised
(franca.checking.normalising). The verdicts are tested in this order:

- correct: the answer is one of the accepted answers. An accepted answer is a standard form in at least one variety,
  and the forms of each standard variety are accepted (the Dutch course design of 10 November 2026: Belgian Dutch is
  taught for speaking and writing, and Netherlands forms are taught for recognition and accepted as well). An accepted
  answer with a variety belongs to that variety (contracts/pack/lesson.schema.json), and one with no variety belongs to
  each. When the answer belongs to another variety than the learner's, the verdict includes that variety, for feedback
  such as "this is the usual form in the Netherlands".
- wrong: the answer is another form of the gap's item, which the caller passes (for example the other article, or
  another form of the verb), even when it is close to an accepted answer. An answer of several words with a word typed
  as another form is wrong in the same way.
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
  An answer that is near an answer of the learner's variety, or of each variety, is almost with no variety named.
  Otherwise an answer near an answer of another variety is almost, and the verdict includes that variety.
  The distance is not computed for a word longer than LONGEST_MEASURED_WORD, or for two words whose lengths differ by
  more than the threshold, because the cost grows with the product of the two lengths. Such words are near when they
  are the same.
- wrong: any other answer, an empty answer, and any answer in a gap with no accepted answers.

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
# Words of up to this many characters are compared by their distance. The longest Dutch words in course text have
# about 35 letters.
LONGEST_MEASURED_WORD = 64


@dataclass(frozen=True)
class Accepted:
    """An accepted answer for a gap, from the answers of an activity in a lesson file, with its variety, if it has one."""

    text: str
    variety: str | None = None


class Verdict(NamedTuple):
    """The checker's verdict on an answer, with the error type it names for a wrong answer, if it names one.

    variety is the variety of the accepted answer that a correct or almost answer matched, when that is not the
    learner's variety. It is None when the answer belongs to the learner's variety or to each variety, and when no
    learner's variety is named.
    """

    verdict: VerdictName
    error_type: str | None = None
    variety: str | None = None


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
    own: set[str] = set()
    of_another_variety: dict[str, str] = {}
    for entry in accepted:
        text = normalise(entry.text, case_sensitive=case_sensitive)
        if entry.variety is None or variety is None or entry.variety == variety:
            own.add(text)
        else:
            of_another_variety.setdefault(text, entry.variety)
    if given in own:
        return CORRECT
    if given in of_another_variety:
        return Verdict("correct", variety=of_another_variety[given])
    forms = {normalise(text, case_sensitive=case_sensitive) for text in other_forms} - own - of_another_variety.keys()
    if given in forms:
        return WRONG
    if any(is_near(given, candidate, tolerance, forms) for candidate in own):
        return ALMOST
    for candidate, its_variety in of_another_variety.items():
        if is_near(given, candidate, tolerance, forms):
            return Verdict("almost", variety=its_variety)
    return WRONG


def is_near(given: str, candidate: str, tolerance: Tolerance, forms: Collection[str]) -> bool:
    """Whether a normalised answer differs from a normalised accepted answer by slips that the tolerance allows.

    forms are the normalised other forms of the item; a typed word that is one of them is not a slip.
    """
    if tolerance == "strict":
        return False
    given_words, candidate_words = given.split(" "), candidate.split(" ")
    if len(given_words) != len(candidate_words):
        if tolerance == "lenient":
            given, candidate = without_accents(given), without_accents(candidate)
        return given.replace(" ", "") == candidate.replace(" ", "")
    return all(word_is_near(typed, word, tolerance, forms) for typed, word in zip(given_words, candidate_words, strict=True))


def word_is_near(typed: str, word: str, tolerance: Tolerance, forms: Collection[str]) -> bool:
    if typed == word:
        return True
    if typed in forms:
        return False
    if tolerance == "lenient":
        typed, word = without_accents(typed), without_accents(word)
    allowed = typos_allowed(len(word))
    if len(word) > LONGEST_MEASURED_WORD or abs(len(typed) - len(word)) > allowed:
        return typed == word
    distance = damerau_levenshtein(typed, word)
    if distance > allowed:
        return False
    return tolerance == "lenient" or damerau_levenshtein(without_accents(typed), without_accents(word)) == distance
