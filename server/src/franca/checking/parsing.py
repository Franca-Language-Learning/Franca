"""The words of an answer, with what a parser knows about each word (story E07-002, checker rules and error classes).

The error classes are worked out from the words of the learner's answer and of the accepted answer it is compared
with. A word is a Token: its place in the text, its normalised form (franca.checking.normalising), and the lemma, part
of speech and morphological features that a parser gives it. The parts of speech and features are those of Universal
Dependencies (https://universaldependencies.org/u/pos/ and /u/feat/), which spaCy's pipelines use.

There are two parsers:

- split_words, which finds the words and knows nothing else about them. Its lemma is the normalised word, and the part
  of speech and features are empty. It is used for a language with no pipeline, and in the tests that need no parse.
- SpacyParser, which runs a spaCy pipeline. The pipeline for Dutch is nl_core_news_sm (CC BY-SA 4.0, see NOTICE). It is
  installed from the address and SHA-256 in uv.lock, and loaded the first time a Dutch answer is parsed, so the server
  starts as quickly as before and the tests that need no parse do not load it.

parser_for gives the parser for a pack's language. An answer is parsed in its sentence, with the text before and after
the gap, because a word on its own is often given the wrong part of speech. The tokens of that text are left out.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from functools import cache
from typing import TYPE_CHECKING, Protocol

from franca.checking.normalising import normalise

if TYPE_CHECKING:
    from spacy.language import Language

logger = logging.getLogger(__name__)

# The spaCy pipeline for each pack language that has one. The pipeline's named-entity recogniser and dependency parser
# are not used by the error classes, so they are not loaded.
PIPELINES: Mapping[str, str] = {"nl": "nl_core_news_sm"}
UNUSED_COMPONENTS = ("ner", "parser")

# A word for split_words: a run of letters, digits and combining marks, with apostrophes and hyphens inside it or an
# apostrophe at its start (the Dutch short forms 't and 's). Anything else is a break between words. A combining mark
# is not a word character in Python's re, so the blocks of combining marks are named.
MARKS = "\u0300-\u036f\u1ab0-\u1aff\u1dc0-\u1dff\u20d0-\u20ff\ufe20-\ufe2f"
APOSTROPHES = "'\N{RIGHT SINGLE QUOTATION MARK}"
WORD = re.compile(rf"[{APOSTROPHES}]?[^\W_](?:[^\W_]|[{MARKS}]|[{APOSTROPHES}-](?=[^\W_]))*")


@dataclass(frozen=True, slots=True)
class Token:
    """A word of an answer. start and end are counted in Unicode code points from the start of the answer as typed, and
    end is the character after the word. key is the normalised word, by which words are compared."""

    text: str
    start: int
    end: int
    key: str
    lemma: str
    pos: str = ""
    morph: Mapping[str, str] = field(default_factory=dict)


class Parser(Protocol):
    """A function that gives the words of an answer, typed in a gap between the text before and the text after."""

    def __call__(self, answer: str, before: str = "", after: str = "") -> list[Token]: ...


def split_words(answer: str, before: str = "", after: str = "") -> list[Token]:
    """The words of the answer, found with WORD. The text around the gap is not needed, so it is not read."""
    found = []
    for match in WORD.finditer(answer):
        key = normalise(match.group())
        if key:
            found.append(Token(match.group(), match.start(), match.end(), key, key))
    return found


class SpacyParser:
    """A parser that runs the spaCy pipeline of a language. The pipeline is loaded the first time it is needed."""

    def __init__(self, pipeline: str) -> None:
        self.pipeline = pipeline

    def __call__(self, answer: str, before: str = "", after: str = "") -> list[Token]:
        offset = len(before)
        document = load_pipeline(self.pipeline)(before + answer + after)
        found = []
        for token in document:
            start = token.idx - offset
            end = start + len(token.text)
            key = normalise(token.text)
            if start < 0 or end > len(answer) or not key:
                continue
            morph = {name: value for name, _, value in (feature.partition("=") for feature in str(token.morph).split("|") if feature)}
            found.append(Token(token.text, start, end, key, normalise(token.lemma_) or key, token.pos_, morph))
        return found


@cache
def load_pipeline(pipeline: str) -> Language:
    """The spaCy pipeline, loaded once in each process."""
    import spacy  # noqa: PLC0415 - imported here, so that the server starts without loading spaCy

    logger.info("Loading the spaCy pipeline %s", pipeline)
    return spacy.load(pipeline, exclude=list(UNUSED_COMPONENTS))


def parser_for(language: str) -> Parser:
    """The parser for a pack's language: its spaCy pipeline, or split_words for a language with none."""
    pipeline = PIPELINES.get(language)
    return SpacyParser(pipeline) if pipeline is not None else split_words


type ParserFor = Callable[[str], Parser]
