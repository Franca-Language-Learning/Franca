"""The answer checker for a pack's answer tests, and the provisional checker that is used until there is a real one.

A lesson file gives answer tests for its gaps: an answer and the verdict the checker has to give it (correct, almost or
wrong), and for a wrong answer the error type it has to name. The pack builder runs them with a checker that it takes as
an argument (AnswerChecker). franca.catalogue cannot import franca.checking, because the modules are independent of
each other (the layers contract in server/pyproject.toml), so the checker of the answer-checking stories is passed in
by the code that calls the builder.

check_answer_provisionally is provisional. It is used by the pack builder command (python -m franca.catalogue) until
story E07-001 (accepted answers per variety) gives the verdicts and story E07-002 (checker rules and error classes)
gives the error types. The build command then moves to a place that can import franca.checking. The provisional checker
is not exported from the package root, so that no module takes it for the answer checker of the app by mistake. The
lesson run routes (story E06-001) check answers with it until story E07-001 as well: create_app in franca.api imports
it from this file and puts it in app.state as the app's AnswerChecker, so that the real checker can be put in its
place there. It knows the verdicts and no error types:

- correct: the answer is an accepted answer, with case, spaces at the ends and runs of spaces left out of the
  comparison, and with the text in Unicode form NFC;
- almost: the answer differs from an accepted answer by its accents, or by one letter added, left out, changed or
  swapped with its neighbour, in an accepted answer of four letters or more;
- wrong: anything else, with no error type.

An accepted answer with a variety counts for that variety, and for any variety when the answer test names none.
"""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass
from typing import Literal, NamedTuple, Protocol

type VerdictName = Literal["correct", "almost", "wrong"]

# A one-letter slip in a shorter answer more often makes another word than a typo, so it is wrong.
SHORTEST_ANSWER_WITH_TYPOS = 4


@dataclass(frozen=True)
class Accepted:
    """An accepted answer for a gap, from the answers of an activity in a lesson file."""

    text: str
    variety: str | None = None


class Verdict(NamedTuple):
    """The checker's verdict on an answer, and the error type it names for a wrong answer, if it names one."""

    verdict: VerdictName
    error_type: str | None = None


class AnswerChecker(Protocol):
    """A function that checks a typed answer for one gap against the gap's accepted answers.

    variety is the variety the answer test names, or None when it names none.
    """

    def __call__(self, answer: str, accepted: list[Accepted], variety: str | None) -> Verdict: ...


def check_answer_provisionally(answer: str, accepted: list[Accepted], variety: str | None) -> Verdict:
    """The verdict on an answer by the provisional rules in the module docstring (until stories E07-001 and E07-002)."""
    given = normalised(answer)
    candidates = [normalised(entry.text) for entry in accepted if entry.variety is None or variety is None or entry.variety == variety]
    if given in candidates:
        return Verdict("correct")
    if any(is_slip(given, candidate) for candidate in candidates):
        return Verdict("almost")
    return Verdict("wrong")


def normalised(text: str) -> str:
    return " ".join(unicodedata.normalize("NFC", text).casefold().split())


def without_accents(text: str) -> str:
    return unicodedata.normalize("NFC", "".join(c for c in unicodedata.normalize("NFD", text) if not unicodedata.combining(c)))


def is_slip(given: str, candidate: str) -> bool:
    """Whether a normalised answer differs from a normalised accepted answer by its accents or by one letter."""
    plain_given, plain_candidate = without_accents(given), without_accents(candidate)
    if plain_given == plain_candidate:
        return True
    return len(plain_candidate) >= SHORTEST_ANSWER_WITH_TYPOS and edit_distance_is_one(plain_given, plain_candidate)


def edit_distance_is_one(first: str, second: str) -> bool:
    """Whether two different strings differ by one letter added, left out, changed, or swapped with its neighbour."""
    if abs(len(first) - len(second)) > 1:
        return False
    if len(first) == len(second):
        differences = [index for index, (a, b) in enumerate(zip(first, second, strict=True)) if a != b]
        if len(differences) == 1:
            return True
        return (
            len(differences) == 2
            and differences[1] == differences[0] + 1
            and first[differences[0]] == second[differences[1]]
            and first[differences[1]] == second[differences[0]]
        )
    shorter, longer = sorted((first, second), key=len)
    index = next((i for i, (a, b) in enumerate(zip(shorter, longer, strict=False)) if a != b), len(shorter))
    return shorter[index:] == longer[index + 1 :]
