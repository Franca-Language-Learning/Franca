"""The checker rules that a pack names in its grammar files, and the match of a rule (story E07-002).

A checker rule in a grammar file (contracts/pack/grammar-point.schema.json, checker_rules) has an id, an error type,
an English description, the rule step it is about, and a match. The match is defined here, as the schema says. It
names the word of the accepted answer that the learner changed or left out (expected), the word the learner typed in its
place or typed as an extra word (given), or both:

    match:
      expected: {text: [fo, fa]}
      given: {pos: DET, morph: {Definite: Def}}

A rule with both matches a word typed in place of another. A rule with expected alone matches a word typed in its place
or left out, and a rule with given alone matches a word typed in place of another or typed as an extra word. A word is
described by these fields, and a word matches when each field given matches:

- text: the word, or a list of words, in the normalised form of franca.checking.normalising;
- lemma: the lemma, or a list of lemmas, as the parser gives it;
- pos: the part of speech, or a list, from the Universal Dependencies list (NOUN, VERB, DET, ...);
- morph: features that the word has, such as {Tense: Past}, from the Universal Dependencies features.

lemma, pos and morph need a parser for the pack's language (franca.checking.parsing). Without one, the lemma is the
word and the other two are empty.

A rule with no match is kept, and it matches nothing. A rule that names a step is linked to the rule of the grammar
point that has that step. A rule with no step is linked to the grammar point's rule when the grammar point has one rule.

checker_rules reads the rules of one grammar file and raises CheckerRuleError, with the JSON pointer of the field, for a
match or a step that cannot be read. The pack builder reports that as a problem in the file.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from franca.checking.normalising import normalise
from franca.checking.parsing import Token

SIDES = ("expected", "given")
WORD_FIELDS = ("text", "lemma", "pos", "morph")


class CheckerRuleError(ValueError):
    """A checker rule that cannot be read. place is the JSON pointer of the field in the grammar file."""

    def __init__(self, place: str, reason: str) -> None:
        super().__init__(f"{reason} at {place}")
        self.place = place
        self.reason = reason


@dataclass(frozen=True, slots=True)
class WordPattern:
    """The description of a word in a match. A field that is None, or a morph that is empty, matches any word."""

    text: frozenset[str] | None = None
    lemma: frozenset[str] | None = None
    pos: frozenset[str] | None = None
    morph: Mapping[str, str] = field(default_factory=dict)

    def matches(self, token: Token) -> bool:
        return (
            (self.text is None or token.key in self.text)
            and (self.lemma is None or token.lemma in self.lemma)
            and (self.pos is None or token.pos in self.pos)
            and all(token.morph.get(name) == value for name, value in self.morph.items())
        )


@dataclass(frozen=True, slots=True)
class CheckerRule:
    """A checker rule of a grammar point, with the keys of the rule and the step it is linked to."""

    id: str
    error_type: str
    description_en: str
    grammar_key: str
    rule_key: str | None = None
    step_key: str | None = None
    expected: WordPattern | None = None
    given: WordPattern | None = None

    def matches(self, expected: Token | None, given: Token | None) -> bool:
        """Whether the rule matches a difference between the answers: a word typed in place of another (both), a word
        left out (expected alone) or a word too many (given alone)."""
        if self.expected is None and self.given is None:
            return False
        if self.expected is not None and (expected is None or not self.expected.matches(expected)):
            return False
        return self.given is None or (given is not None and self.given.matches(given))


def checker_rules(grammar: Mapping[str, Any]) -> tuple[CheckerRule, ...]:
    """The checker rules of a grammar file, as loaded from its YAML, which has passed its schema."""
    steps = {step["id"]: rule["key"] for rule in grammar.get("rules", []) for step in rule.get("steps", [])}
    only_rule = grammar["rules"][0]["key"] if len(grammar.get("rules", [])) == 1 else None
    found = []
    for number, entry in enumerate(grammar.get("checker_rules", [])):
        place = f"/checker_rules/{number}"
        step = entry.get("step")
        if step is not None and step not in steps:
            raise CheckerRuleError(f"{place}/step", "no rule of the grammar point has this step")
        rule_key = steps[step] if step is not None else only_rule
        sides = read_match(entry["match"], f"{place}/match") if "match" in entry else {}
        found.append(
            CheckerRule(
                id=entry["id"],
                error_type=entry["error_type"],
                description_en=entry["description_en"],
                grammar_key=grammar["key"],
                rule_key=rule_key,
                step_key=f"{rule_key}#{step}" if step is not None else None,
                expected=sides.get("expected"),
                given=sides.get("given"),
            )
        )
    return tuple(found)


def read_match(match: Mapping[str, Any], place: str) -> dict[str, WordPattern]:
    unknown = sorted(set(match) - set(SIDES))
    if unknown:
        raise CheckerRuleError(f"{place}/{unknown[0]}", "a match has the fields expected and given")
    if not match:
        raise CheckerRuleError(place, "a match names the expected word, the given word or both")
    return {side: read_word(match[side], f"{place}/{side}") for side in SIDES if side in match}


def read_word(word: object, place: str) -> WordPattern:
    if not isinstance(word, Mapping):
        raise CheckerRuleError(place, "a word is a mapping of text, lemma, pos and morph")
    unknown = sorted(set(word) - set(WORD_FIELDS))
    if unknown:
        raise CheckerRuleError(f"{place}/{unknown[0]}", "a word has the fields text, lemma, pos and morph")
    morph = word.get("morph", {})
    if not isinstance(morph, Mapping) or not all(isinstance(name, str) and isinstance(value, str) for name, value in morph.items()):
        raise CheckerRuleError(f"{place}/morph", "morph is a mapping of feature names to values")
    return WordPattern(
        text=read_texts(word, "text", place, normalise),
        lemma=read_texts(word, "lemma", place, normalise),
        pos=read_texts(word, "pos", place, str.upper),
        morph=dict(morph),
    )


def read_texts(word: Mapping[str, Any], name: str, place: str, form: Callable[[str], str]) -> frozenset[str] | None:
    if name not in word:
        return None
    value = word[name]
    values = [value] if isinstance(value, str) else value
    if not isinstance(values, list) or not values or not all(isinstance(text, str) for text in values):
        raise CheckerRuleError(f"{place}/{name}", f"{name} is a text or a list of texts")
    return frozenset(form(text) for text in values)


# A function that gives the checker rules of a pack version (its language and version), by grammar point key.
type RulesFor = Callable[[str, str], Mapping[str, Sequence[CheckerRule]]]


def no_pack_rules(language: str, version: str) -> Mapping[str, Sequence[CheckerRule]]:
    """The checker rules of a pack version on the server, which are none for now. The rules are kept in the pack file
    and not in the database (contracts/pack/README.md), and the server will read them from the pack file once the
    importer (story E03-004) keeps it. Until then the errors of lesson-run answers are named by the built-in classes of
    franca.checking.error_classes."""
    return {}
