"""The error classes of a wrong or almost answer (story E07-002, checker rules and error classes).

find_errors compares the words of the learner's answer with the words of an accepted answer, as a parser gives them
(franca.checking.parsing), and names the error type of each difference. The error types are those of
catalogue_error_type (contracts/db/seed.sql). The words are compared by their normalised form, so a difference of
capitals, spaces or punctuation around a word is not an error.

When the answer has the words of the accepted answer in another order, that is one error of the type word_order, from
the first word that is out of place to the last one. Otherwise the two lists of words are lined up (difflib), and each
difference is a word typed in place of another, a word left out or a word too many. For each difference, the checker
rules of the pack are tried first, in their order (franca.checking.pack_rules), and the error is named by the first
rule that matches. When none matches, these rules are tried in this order:

- a word left out is missing_word, and a word too many is extra_word;
- a word that differs from the word it replaces by accents alone is spelling. When the learner's tolerance allows
  accent slips (lenient), it is not an error and has no finding. This comes before the rules that need a parse,
  because a parser can give the word with the slip the lemma and features of the right word;
- a word typed in place of another with the same lemma and part of speech is another form of the word. It is verb_form
  when the verb forms differ (VerbForm, such as a participle for a finite verb), tense when the tenses differ, and
  agreement otherwise, as for a verb of another person or number or an adjective with another ending;
- a determiner typed in place of a determiner of another Gender, with the same features apart from Gender, such as the
  definite article of the other gender, is gender;
- an article typed in place of another article, when both are definite articles of a gender in the pack
  (definite_articles in pack.yaml, given as GapContext.gender_articles) and the parser gave neither of them another
  part of speech than DET, is gender (story E03-009). By this rule de typed for het is gender, although
  nl_core_news_sm gives determiners no Gender, and so is a wrong article in a language with no parser. A word written
  like an article that the parser gives another part of speech, such as het as a pronoun, is left to the rules below;
- a word that is another form of the gap's item, and was not named by the rules above, has no class;
- a word that is near the word it replaces, within the typo threshold of franca.checking.distance, is spelling. Under
  the lenient tolerance the accents are left out before the distance is counted, as in the checker. A word
  of three letters or fewer has no room for a typo, so a short word typed in place of another, such as another
  article, is not spelling;
- a word typed in place of another is word_choice when the parser gave both a part of speech, unless both are
  determiners with the same features apart from Gender. nl_core_news_sm gives no Gender to determiners, so dit typed
  for dat cannot be told apart from gender, and has no class. de typed for het has the same features, and is named
  gender by the rule of the pack's articles when the pack has them;
- any other word typed in place of another has no class.

A difference that has no class has no finding, so that a class that cannot be decided is not guessed. Several words
typed in place of others are taken one by one, unless together they are near the words they replace, as when a space
is left out. Then they are one spelling error. Without a parser for the language there is no lemma, part of speech or
features, so a word typed in place of another is spelling or has no class.

Each error is a Finding with its place in the answer as typed (span), an English message, and the word of the accepted
answer as a suggestion. The caller decides whether the suggestion may be shown, because it can give the answer away.
"""

from __future__ import annotations

from collections.abc import Collection, Iterator, Mapping, Sequence
from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Any, Literal

from franca.checking.distance import damerau_levenshtein, typos_allowed
from franca.checking.normalising import normalise, without_accents
from franca.checking.pack_rules import CheckerRule
from franca.checking.parsing import Parser, Token, split_words

type Layer = Literal["accepted_answer", "pack_rule"]

# The English messages of the built-in classes, by error type. Each says what kind of error it is, and the answer is not
# in it.
MESSAGES: Mapping[str, str] = {
    "word_order": "These words are in the wrong order.",
    "spelling": "This word is not spelt right.",
    "gender": "This word is for nouns of another gender.",
    "agreement": "This form does not agree with the word it goes with.",
    "tense": "This verb is in the wrong tense.",
    "verb_form": "This is the wrong form of the verb.",
    "word_choice": "Another word is needed here.",
    "missing_word": "A word is missing here.",
    "extra_word": "This word is not needed here.",
}
# The prefix of the code of a built-in class in checking_feedback.code. A pack rule has its id as its code.
BUILT_IN = "franca."
# A word of up to this many characters is compared by its distance from the word it replaces, as in the checker.
LONGEST_MEASURED_WORD = 64


@dataclass(frozen=True, slots=True)
class Finding:
    """One remark on the answer in a gap, as a row of checking_feedback has it, with the keys of the rule and the step
    in place of their item ids."""

    layer: Layer
    error_type: str | None
    message_en: str
    span: tuple[int, int] | None = None
    message_tl: str | None = None
    suggestion: str | None = None
    rule_key: str | None = None
    step_key: str | None = None
    code: str | None = None
    slot: int = 0


@dataclass(frozen=True, slots=True)
class GapContext:
    """What the error classes need besides the answers: the parser of the pack's language, the checker rules of the
    grammar points that the activity practises, the text before and after the gap, and the definite articles of a
    gender in the pack's language (the values of definite_articles.by_gender in pack.yaml)."""

    parse: Parser = split_words
    rules: Sequence[CheckerRule] = ()
    before: str = ""
    after: str = ""
    gender_articles: Collection[str] = ()


@dataclass(frozen=True, slots=True)
class Difference:
    """A word of the accepted answer and the word typed in its place. One of them is None for a word left out or a word
    too many. at is where the difference is in the answer as typed. joined is true for several words that together are
    near the words they replace, which are then one token each."""

    expected: Token | None
    given: Token | None
    at: tuple[int, int]
    joined: bool = False


def find_errors(
    answer: str, accepted: str, context: GapContext, *, other_forms: Collection[str] = (), accent_slips_allowed: bool = False
) -> tuple[Finding, ...]:
    """The errors of the answer when it is compared with an accepted answer, by the rules in the module docstring.

    other_forms are the forms of the gap's item that are not right in the gap, as for check_answer. accent_slips_allowed
    is true when the learner's tolerance is lenient.
    """
    given = context.parse(answer, context.before, context.after)
    expected = context.parse(accepted, context.before, context.after)
    given_keys, expected_keys = [token.key for token in given], [token.key for token in expected]
    if given_keys == expected_keys:
        return ()
    if sorted(given_keys) == sorted(expected_keys):
        return (word_order(given, given_keys, expected_keys),)
    forms = {normalise(text) for text in other_forms}
    articles = {normalise(text) for text in context.gender_articles}
    found = (
        classify(difference, context.rules, forms, articles, accent_slips_allowed) for difference in differences(given, expected, answer)
    )
    return tuple(finding for finding in found if finding is not None)


def word_order(given: list[Token], given_keys: list[str], expected_keys: list[str]) -> Finding:
    first = next(index for index, pair in enumerate(zip(given_keys, expected_keys, strict=True)) if pair[0] != pair[1])
    last = max(index for index, pair in enumerate(zip(given_keys, expected_keys, strict=True)) if pair[0] != pair[1])
    return built_in("word_order", (given[first].start, given[last].end))


def differences(given: list[Token], expected: list[Token], answer: str) -> Iterator[Difference]:
    """The differences between the two lists of words, in the order of the answer."""
    matcher = SequenceMatcher(None, [token.key for token in expected], [token.key for token in given], autojunk=False)
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            continue
        typed, wanted = given[j1:j2], expected[i1:i2]
        if typed and wanted and len(typed) != len(wanted) and is_near("".join(t.key for t in typed), "".join(t.key for t in wanted)):
            yield Difference(joined_token(wanted), joined_token(typed), (typed[0].start, typed[-1].end), joined=True)
            continue
        for index in range(max(len(typed), len(wanted))):
            word = typed[index] if index < len(typed) else None
            other = wanted[index] if index < len(wanted) else None
            yield Difference(other, word, place(word, given, j1 + len(typed), answer))


def joined_token(tokens: list[Token]) -> Token:
    key = "".join(token.key for token in tokens)
    return Token(" ".join(token.text for token in tokens), tokens[0].start, tokens[-1].end, key, key)


def place(word: Token | None, given: list[Token], next_index: int, answer: str) -> tuple[int, int]:
    """The span of a typed word, or for a word left out, the empty span where it is missing: before the next typed word,
    or after the last one."""
    if word is not None:
        return (word.start, word.end)
    if next_index < len(given):
        return (given[next_index].start, given[next_index].start)
    end = given[-1].end if given else 0
    return (end, end)


def classify(
    difference: Difference, rules: Sequence[CheckerRule], forms: Collection[str], articles: Collection[str], accent_slips_allowed: bool
) -> Finding | None:
    expected, given = difference.expected, difference.given
    if difference.joined:
        return built_in("spelling", difference.at, expected)
    for rule in rules:
        if rule.matches(expected, given):
            return Finding(
                layer="pack_rule",
                error_type=rule.error_type,
                message_en=rule.description_en,
                span=difference.at,
                suggestion=expected.text if expected is not None else None,
                rule_key=rule.rule_key,
                step_key=rule.step_key,
                code=rule.id,
            )
    if given is None:
        return built_in("missing_word", difference.at, expected)
    if expected is None:
        return built_in("extra_word", difference.at)
    error_type = word_class(expected, given, forms, articles, accent_slips_allowed)
    return built_in(error_type, difference.at, expected) if error_type is not None else None


def word_class(expected: Token, given: Token, forms: Collection[str], articles: Collection[str], accent_slips_allowed: bool) -> str | None:
    """The class of a word typed in place of another, by the rules in the module docstring, or None when it has none.
    forms are the normalised other forms of the gap's item, and articles the normalised definite articles of a gender."""
    if without_accents(given.key) == without_accents(expected.key):
        return None if accent_slips_allowed else "spelling"
    if expected.pos and expected.pos == given.pos and expected.lemma == given.lemma:
        if expected.morph.get("VerbForm") != given.morph.get("VerbForm"):
            return "verb_form"
        if expected.morph.get("Tense") != given.morph.get("Tense"):
            return "tense"
        return "agreement"
    same_determiner = expected.pos == given.pos == "DET" and without_gender(expected.morph) == without_gender(given.morph)
    genders = (expected.morph.get("Gender"), given.morph.get("Gender"))
    if same_determiner and None not in genders and genders[0] != genders[1]:
        return "gender"
    if is_article_of_another_gender(expected, given, articles):
        return "gender"
    if given.key in forms:
        return None
    typed, word = (without_accents(given.key), without_accents(expected.key)) if accent_slips_allowed else (given.key, expected.key)
    if is_near(typed, word):
        return "spelling"
    if expected.pos and given.pos and not same_determiner:
        return "word_choice"
    return None


def is_article_of_another_gender(expected: Token, given: Token, articles: Collection[str]) -> bool:
    """Whether the two words are different definite articles of a gender in the pack, and the parser gave neither of
    them another part of speech than DET. Without a parse the part of speech is empty."""
    return (
        expected.key != given.key
        and expected.key in articles
        and given.key in articles
        and expected.pos in ("", "DET")
        and given.pos in ("", "DET")
    )


def without_gender(morph: Mapping[str, str]) -> dict[str, str]:
    return {name: value for name, value in morph.items() if name != "Gender"}


def is_near(typed: str, word: str) -> bool:
    """Whether a typed word is near enough to a word to be a spelling error: within the typo threshold of the word."""
    allowed = typos_allowed(len(word))
    if max(len(typed), len(word)) > LONGEST_MEASURED_WORD or abs(len(typed) - len(word)) > allowed:
        return False
    return damerau_levenshtein(typed, word) <= allowed


def built_in(error_type: str, span: tuple[int, int] | None, expected: Token | None = None) -> Finding:
    suggestion = expected.text if expected is not None and expected.text else None
    return Finding("pack_rule", error_type, MESSAGES[error_type], span, suggestion=suggestion, code=BUILT_IN + error_type)


def text_around(segments: Sequence[Mapping[str, Any]], slot: int, answers: Mapping[int, str]) -> tuple[str, str]:
    """The text before and after a gap in the segments of a typed sentence (contracts/pack/lesson.schema.json), with
    the other gaps filled in from answers. A gap with no answer is left empty."""
    before: list[str] = []
    after: list[str] = []
    side = before
    for segment in segments:
        if "slot" in segment and segment["slot"] == slot:
            side = after
        elif "slot" in segment:
            side.append(answers.get(segment["slot"], ""))
        else:
            side.append(str(segment.get("text", "")))
    return "".join(before), "".join(after)
