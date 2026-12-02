"""Story E07-002: checker rules and error classes.

User story: as a learner, I want errors named by type, so that I know what kind of mistake I made.

Acceptance criteria and the tests that show them:

- A rule engine over a spaCy parse: find_errors compares the words of the answer with those of the accepted answer, as
  a parser gives them (franca.checking.parsing). The classes that need a parse are tested here with the fx parser in
  fx_parse.py, and test_parsing.py has the tests that load the spaCy pipeline.
- The classes word order, agreement, gender, tense, spelling and word choice: test_word_order_is_named,
  test_agreement_is_named, test_gender_is_named, test_tense_is_named, test_spelling_is_named and
  test_word_choice_is_named, with the classes next to them (verb form, missing word and extra word).
- A rule that the pack can name: the checker rules of a grammar file, with the match defined in franca.checking
  (test_a_pack_rule_names_its_error_type_rule_and_step and the tests after it).
- Tests from the pack: the answer tests of the fixture lesson give the error type they name
  (test_the_answer_tests_of_the_fixture_pack_give_their_error_types), and no accepted answer of the fixture pack gets an
  error class (test_no_accepted_answer_of_the_fixture_pack_gets_an_error_class).
- A difference whose class cannot be decided gets no class rather than a guessed one
  (test_without_a_parse_the_classes_that_need_one_are_not_guessed, test_a_typo_that_makes_another_form_has_no_class,
  test_two_determiners_that_differ_in_no_feature_are_not_named), and an accent slip that the learner's tolerance allows
  is not spelling (test_an_accent_slip_that_the_tolerance_allows_is_not_spelling).

Story E03-009 (articles from noun gender in the pack): the article of another gender is gender when the pack names its
definite articles, with or without a parse (test_an_article_of_another_gender_is_gender_when_the_pack_names_its_articles
and the tests after it).

The answers are made-up fx text. fx_parse.py lists the made-up words that have a parse.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
import yaml
from fx_parse import FX_WORDS, fx_parse

from franca.checking import (
    Accepted,
    CheckerRule,
    CheckerRuleError,
    Finding,
    GapContext,
    Parser,
    SpacyParser,
    Token,
    Verdict,
    check_answer,
    checker_rules,
    find_errors,
    split_words,
    text_around,
)

FIXTURE = Path(__file__).resolve().parents[3] / "packs" / "fixture"
FX = GapContext(parse=fx_parse)


def classes(
    answer: str, accepted: str, context: GapContext = FX, other_forms: tuple[str, ...] = (), *, accent_slips_allowed: bool = False
) -> list[str | None]:
    found = find_errors(answer, accepted, context, other_forms=other_forms, accent_slips_allowed=accent_slips_allowed)
    return [finding.error_type for finding in found]


def only(answer: str, accepted: str, context: GapContext = FX) -> Finding:
    found = find_errors(answer, accepted, context)
    assert len(found) == 1, found
    return found[0]


def grammar_file(name: str) -> dict[str, Any]:
    document: dict[str, Any] = yaml.safe_load((FIXTURE / "grammar" / name).read_text(encoding="utf-8"))
    return document


# --- the classes


def test_an_answer_that_is_the_accepted_answer_has_no_error() -> None:
    assert find_errors("Fixture  answer.", "fixture answer", FX) == ()


def test_word_order_is_named() -> None:
    found = only("Traalt fa blim", "fa blim traalt")
    assert (found.error_type, found.span, found.layer) == ("word_order", (0, 14), "pack_rule")


def test_word_order_names_the_part_that_moved() -> None:
    assert only("fixture fa traalt blim", "fixture fa blim traalt").span == (11, 22)


def test_spelling_is_named() -> None:
    found = only("fixture answr", "fixture answer")
    assert (found.error_type, found.span, found.suggestion) == ("spelling", (8, 13), "answer")


def test_an_accent_slip_is_spelling() -> None:
    assert classes("fixture ánswer", "fixture answer") == ["spelling"]


def test_an_accent_slip_that_the_tolerance_allows_is_not_spelling() -> None:
    assert classes("fixture ánswer", "fixture answer", accent_slips_allowed=True) == []
    assert classes("fixture ánswr", "fixture answer", accent_slips_allowed=True) == ["spelling"]


def test_an_accent_slip_is_spelling_and_not_another_form_when_the_parser_gives_both_words_the_same_lemma() -> None:
    def same_lemma(answer: str, before: str = "", after: str = "") -> list[Token]:
        return [replace(token, lemma="answer", pos="NOUN") for token in split_words(answer)]

    assert classes("ánswer", "answer", GapContext(parse=same_lemma)) == ["spelling"]
    assert classes("ánswer", "answer", GapContext(parse=same_lemma), accent_slips_allowed=True) == []


def test_a_space_left_out_is_spelling() -> None:
    found = only("fixtureanswer", "fixture answer")
    assert (found.error_type, found.span) == ("spelling", (0, 13))


def test_a_typo_that_makes_another_form_has_no_class() -> None:
    # The word is another form of the gap's item, so it is not spelling and not another word, and with no parse its
    # class cannot be told.
    assert classes("fixture answers", "fixture answer", other_forms=("answers",)) == []


def test_gender_is_named() -> None:
    found = only("fa zorp", "fo zorp")
    assert (found.error_type, found.span, found.suggestion) == ("gender", (0, 2), "fo")


def test_an_article_of_another_definiteness_is_not_gender() -> None:
    assert classes("fi zorp", "fo zorp") == ["word_choice"]


def test_two_determiners_that_differ_in_no_feature_are_not_named() -> None:
    # A parser that gives determiners no Gender, as nl_core_news_sm does for de and het, cannot tell gender from another
    # determiner.
    def no_gender(answer: str, before: str = "", after: str = "") -> list[Token]:
        return [replace(token, morph={k: v for k, v in token.morph.items() if k != "Gender"}) for token in fx_parse(answer)]

    assert classes("fa zorp", "fo zorp", GapContext(parse=no_gender)) == []
    assert FX_WORDS["fa"][2]["Gender"] != FX_WORDS["fo"][2]["Gender"]


# The definite articles of the fx pack (definite_articles in packs/fixture/pack.yaml): fa for a noun of common gender
# and fo for a neuter noun (story E03-009).
FX_ARTICLES = GapContext(gender_articles=("fa", "fo"))


def test_an_article_of_another_gender_is_gender_when_the_pack_names_its_articles() -> None:
    # Without a parse, or with a parser that gives determiners no Gender, gender is told apart by the articles of the pack.
    found = find_errors("Fa zakje", "fo zakje", FX_ARTICLES)
    assert [(f.error_type, f.span, f.suggestion, f.code) for f in found] == [("gender", (0, 2), "fo", "franca.gender")]
    assert classes("fa", "fo", FX_ARTICLES) == ["gender"]
    assert classes("fa zorp", "fo zorp", GapContext(parse=without_gender, gender_articles=("fa", "fo"))) == ["gender"]


def test_an_article_of_another_gender_is_gender_when_it_is_one_of_the_other_forms() -> None:
    # The other article of a noun is one of the other forms of the activity (Course.other_forms), and a word that is
    # another form has no class. The rule of the pack's articles comes before that one.
    assert classes("fa zakje", "fo zakje", FX_ARTICLES, other_forms=("fa", "fa zakje")) == ["gender"]
    assert classes("fa zakje", "fo zakje", GapContext(), other_forms=("fa", "fa zakje")) == []


def test_a_word_that_is_not_an_article_of_a_gender_is_not_gender() -> None:
    # fi is the indefinite article, which is not in the pack's definite articles.
    assert classes("fi zorp", "fo zorp", GapContext(parse=fx_parse, gender_articles=("fa", "fo"))) == ["word_choice"]
    assert classes("fi zorp", "fo zorp", FX_ARTICLES) == []


def test_an_article_word_that_the_parser_gives_another_part_of_speech_is_not_gender() -> None:
    # A word written like an article can be a pronoun, as Dutch het is in "het regent".
    def pronoun(answer: str, before: str = "", after: str = "") -> list[Token]:
        return [replace(token, pos="PRON") if token.key == "fo" else token for token in fx_parse(answer)]

    assert classes("fa traalt", "fo traalt", GapContext(parse=pronoun, gender_articles=("fa", "fo"))) == ["word_choice"]


def test_check_answer_marks_the_other_article_wrong_and_names_gender() -> None:
    verdict = check_answer(
        "fa zakje", [Accepted("fo zakje")], None, other_forms={"fa", "fa zakje"}, tolerance="lenient", context=FX_ARTICLES
    )
    assert (verdict.verdict, verdict.error_type) == ("wrong", "gender")


def without_gender(answer: str, before: str = "", after: str = "") -> list[Token]:
    """The fx parse with no Gender on any word, as nl_core_news_sm gives determiners."""
    return [replace(token, morph={k: v for k, v in token.morph.items() if k != "Gender"}) for token in fx_parse(answer)]


def test_agreement_is_named() -> None:
    assert classes("fa blim traal", "fa blim traalt") == ["agreement"]
    assert classes("fi vlink blim", "fi vlinke blim") == ["agreement"]


def test_tense_is_named() -> None:
    assert classes("fa blim traalde", "fa blim traalt") == ["tense"]


def test_another_form_of_the_verb_is_verb_form() -> None:
    assert classes("fa blim getraald", "fa blim traalde") == ["verb_form"]


def test_word_choice_is_named() -> None:
    found = only("fa blim", "fa zorp")
    assert (found.error_type, found.span, found.suggestion) == ("word_choice", (3, 7), "zorp")


def test_a_word_left_out_is_named_where_it_is_missing() -> None:
    assert [(f.error_type, f.span) for f in find_errors("fixture", "fixture answer", FX)] == [("missing_word", (7, 7))]
    assert [(f.error_type, f.span) for f in find_errors("answer", "fixture answer", FX)] == [("missing_word", (0, 0))]


def test_a_word_too_many_is_named() -> None:
    found = only("fixture wrong answer", "fixture answer")
    assert (found.error_type, found.span, found.suggestion) == ("extra_word", (8, 13), None)


def test_the_errors_of_an_answer_are_named_in_order() -> None:
    assert classes("fa zorp traalde", "fo zorp traalt") == ["gender", "tense"]


def test_two_words_typed_for_one_that_are_not_near_it_are_named_one_by_one() -> None:
    assert classes("fa blim zorp", "fa vlink") == ["word_choice", "extra_word"]


def test_the_spans_are_in_the_answer_as_typed() -> None:
    assert only("  Fixture   ANSWR!", "fixture answer").span == (12, 17)


def test_without_a_parse_the_classes_that_need_one_are_not_guessed() -> None:
    plain = GapContext()
    assert classes("fa zorp", "fo zorp", plain) == []
    assert classes("fa blim traalde", "fa blim traalt", plain) == []
    assert classes("fixture reply", "fixture answer", plain) == []
    assert classes("fixture answr", "fixture answer", plain) == ["spelling"]
    assert classes("fixture wrong answer", "fixture answer", plain) == ["extra_word"]


def test_the_findings_have_english_messages_that_do_not_give_the_answer() -> None:
    answers = [("Traalt fa blim", "fa blim traalt"), ("fa zorp traalde", "fo zorp traalt"), ("fixture", "fixture answer")]
    for answer, accepted in answers:
        for finding in find_errors(answer, accepted, FX):
            assert finding.message_en.endswith(".")
            assert accepted not in finding.message_en.casefold()
            assert finding.code == f"franca.{finding.error_type}"


# --- the classes with the Dutch pipeline
#
# nl_core_news_sm gives no Gender to determiners, and gives an accent slip the lemma of the word. The Dutch sentences
# here were written for these tests.

DUTCH = SpacyParser("nl_core_news_sm")


@pytest.mark.language_model
def test_with_the_dutch_pipeline_determiners_with_the_same_features_are_not_named() -> None:
    sentence = GapContext(parse=DUTCH, before="Ik zie ", after=" huis.")
    assert classes("dat", "dit", sentence) == []
    assert classes("de", "het", sentence) == []


@pytest.mark.language_model
def test_with_the_dutch_pipeline_the_other_article_is_gender_when_the_pack_names_its_articles() -> None:
    # The mapping of the Dutch pack: de for a noun of common gender and for a plural noun, het for a neuter noun.
    sentence = GapContext(parse=DUTCH, before="Ik zie ", after=" huis.", gender_articles=("de", "het"))
    assert classes("de", "het", sentence) == ["gender"]
    assert classes("dat", "dit", sentence) == []


@pytest.mark.language_model
def test_with_the_dutch_pipeline_an_accent_slip_is_spelling() -> None:
    sentence = GapContext(parse=DUTCH, before="Ik drink ", after=" noir.")
    assert classes("cafe", "café", sentence) == ["spelling"]
    assert classes("cafe", "café", sentence, accent_slips_allowed=True) == []


@pytest.mark.language_model
def test_with_the_dutch_pipeline_another_person_of_the_verb_is_agreement() -> None:
    assert classes("loop", "loopt", GapContext(parse=DUTCH, before="Hij ", after=" naar huis.")) == ["agreement"]


# --- rules that the pack names

RULE = {
    "id": "fx-wrong-word",
    "error_type": "word_choice",
    "description_en": "Fixture rule message.",
    "step": "ng-1",
    "match": {"given": {"text": "Wrong"}},
}


def pack_rules(*rules: dict[str, Any]) -> tuple[CheckerRule, ...]:
    grammar = grammar_file("niet-geen.yaml")
    grammar["checker_rules"] = list(rules)
    return checker_rules(grammar)


def test_a_pack_rule_names_its_error_type_rule_and_step() -> None:
    found = only("fixture wrong answer", "fixture answer", GapContext(parse=fx_parse, rules=pack_rules(RULE)))
    assert (found.error_type, found.span, found.code) == ("word_choice", (8, 13), "fx-wrong-word")
    assert (found.rule_key, found.step_key) == ("fx:grammar:niet-geen-rule", "fx:grammar:niet-geen-rule#ng-1")
    assert (found.message_en, found.message_tl, found.layer) == ("Fixture rule message.", None, "pack_rule")


def test_a_pack_rule_is_tried_before_the_classes() -> None:
    rule = {**RULE, "error_type": "register", "match": {"expected": {"text": ["fo", "fa"]}, "given": {"pos": "DET"}}}
    assert classes("fa zorp", "fo zorp", GapContext(parse=fx_parse, rules=pack_rules(rule))) == ["register"]


def test_a_pack_rule_matches_on_the_lemma_part_of_speech_and_features() -> None:
    rule = {**RULE, "match": {"expected": {"lemma": "tralen", "morph": {"Tense": "Pres"}}, "given": {"morph": {"Tense": "Past"}}}}
    context = GapContext(parse=fx_parse, rules=pack_rules(rule))
    assert classes("fa blim traalde", "fa blim traalt", context) == ["word_choice"]
    assert classes("fa blim getraald", "fa blim traalt", context) == ["verb_form"]


def test_a_pack_rule_with_only_the_expected_word_matches_a_missing_word() -> None:
    rule = {**RULE, "error_type": "gender", "match": {"expected": {"pos": "DET"}}}
    assert classes("zorp", "fo zorp", GapContext(parse=fx_parse, rules=pack_rules(rule))) == ["gender"]


def test_a_pack_rule_with_no_match_names_no_error() -> None:
    rules = pack_rules({key: value for key, value in RULE.items() if key != "match"})
    assert classes("fixture wrong answer", "fixture answer", GapContext(parse=fx_parse, rules=rules)) == ["extra_word"]


def test_a_rule_with_no_step_links_to_the_grammar_points_rule_when_there_is_one() -> None:
    (rule,) = pack_rules({key: value for key, value in RULE.items() if key != "step"})
    assert (rule.rule_key, rule.step_key) == ("fx:grammar:niet-geen-rule", None)


def test_the_checker_rules_of_the_fixture_grammar_point_are_read() -> None:
    (rule,) = checker_rules(grammar_file("niet-geen.yaml"))
    assert (rule.id, rule.error_type, rule.grammar_key) == ("geen-before-noun", "word_choice", "fx:grammar:niet-geen")


def test_a_grammar_point_with_no_checker_rules_has_none() -> None:
    assert checker_rules(grammar_file("kofschip.yaml")) == ()


@pytest.mark.parametrize(
    ("match", "place"),
    [
        ({}, "/checker_rules/0/match"),
        ({"given": {"txt": "x"}}, "/checker_rules/0/match/given/txt"),
        ({"other": {}}, "/checker_rules/0/match/other"),
        ({"given": {"text": 3}}, "/checker_rules/0/match/given/text"),
        ({"given": {"morph": {"Tense": 3}}}, "/checker_rules/0/match/given/morph"),
        ({"given": "x"}, "/checker_rules/0/match/given"),
    ],
    ids=["empty", "unknown field", "unknown side", "not text", "feature not text", "not a mapping"],
)
def test_a_match_that_cannot_be_read_is_refused_with_its_place(match: dict[str, Any], place: str) -> None:
    with pytest.raises(CheckerRuleError) as refused:
        pack_rules({**RULE, "match": match})
    assert refused.value.place == place


def test_a_step_that_no_rule_has_is_refused() -> None:
    with pytest.raises(CheckerRuleError) as refused:
        pack_rules({**RULE, "step": "no-such-step"})
    assert refused.value.place == "/checker_rules/0/step"


# --- check_answer with error classes


def test_check_answer_names_the_error_of_a_wrong_answer_when_it_is_given_a_context() -> None:
    verdict = check_answer("fa zorp", [Accepted("fo zorp")], None, context=FX)
    assert (verdict.verdict, verdict.error_type) == ("wrong", "gender")
    assert [finding.error_type for finding in verdict.findings] == ["gender"]


def test_check_answer_compares_a_wrong_answer_with_the_nearest_accepted_answer() -> None:
    accepted = [Accepted("fixture other text"), Accepted("fo zorp traalt"), Accepted("fixture northern answer", "fx-north")]
    verdict = check_answer("fa zorp traalt", accepted, "fx-south", context=FX)
    assert verdict.error_type == "gender"


def test_check_answer_names_spelling_for_an_almost_answer() -> None:
    verdict = check_answer("fixture answr", [Accepted("fixture answer")], None, context=FX)
    assert (verdict.verdict, verdict.error_type, [f.span for f in verdict.findings]) == ("almost", "spelling", [(8, 13)])


def test_an_almost_answer_with_an_accent_slip_that_the_tolerance_allows_has_no_error() -> None:
    lenient = check_answer("fixture ánswer", [Accepted("fixture answer")], None, context=FX, tolerance="lenient")
    assert (lenient.verdict, lenient.error_type, lenient.findings) == ("almost", None, ())
    strict = check_answer("fixture ánswer", [Accepted("fixture answer")], None, context=FX)
    assert (strict.verdict, strict.error_type) == ("wrong", "spelling")


def test_an_almost_answer_with_a_difference_between_the_words_is_spelling_with_no_span() -> None:
    verdict = check_answer("fixture, answer", [Accepted("fixture answer")], None, context=FX, tolerance="lenient")
    assert (verdict.verdict, verdict.error_type, verdict.findings[0].span) == ("almost", "spelling", None)


def test_check_answer_names_no_error_without_a_context() -> None:
    assert check_answer("fa zorp", [Accepted("fo zorp")], None) == Verdict("wrong")


def test_an_empty_answer_and_a_gap_with_no_answers_have_no_error_class() -> None:
    assert check_answer(" ", [Accepted("fo zorp")], None, context=FX).findings == ()
    assert check_answer("fa zorp", [], None, context=FX).findings == ()


def test_the_text_around_a_gap_has_the_other_gaps_filled_in() -> None:
    segments = [{"text": "Fa "}, {"slot": 0}, {"text": " traalt "}, {"slot": 1}, {"text": "."}]
    assert text_around(segments, 1, {0: "blim"}) == ("Fa blim traalt ", ".")
    assert text_around(segments, 0, {}) == ("Fa ", " traalt .")
    assert text_around([], 0, {}) == ("", "")


def test_the_parser_is_given_the_text_around_the_gap() -> None:
    seen: list[tuple[str, str, str]] = []

    def parse(answer: str, before: str = "", after: str = "") -> list[Any]:
        seen.append((answer, before, after))
        return list(split_words(answer))

    recording: Parser = parse
    find_errors("fixture reply", "fixture answer", GapContext(parse=recording, before="Fa ", after="."))
    assert seen == [("fixture reply", "Fa ", "."), ("fixture answer", "Fa ", ".")]


# --- tests from the pack


def lesson_activities() -> Iterator[tuple[str, dict[str, Any]]]:
    for path in sorted((FIXTURE / "course").glob("*.lesson.yaml")):
        lesson = yaml.safe_load(path.read_text(encoding="utf-8"))
        for activity in lesson.get("activities", []):
            yield f"{path.name}#{activity['id']}", activity


def fixture_rules() -> tuple[CheckerRule, ...]:
    return tuple(rule for path in sorted((FIXTURE / "grammar").glob("*.yaml")) for rule in checker_rules(grammar_file(path.name)))


@pytest.mark.parametrize(
    "parse",
    [split_words, fx_parse, pytest.param(SpacyParser("nl_core_news_sm"), marks=pytest.mark.language_model)],
    ids=["no parse", "fx parse", "spacy parse"],
)
def test_no_accepted_answer_of_the_fixture_pack_gets_an_error_class(parse: Parser) -> None:
    rules = fixture_rules()
    assert any(rule.given is not None or rule.expected is not None for rule in rules)
    checked = 0
    for _place, activity in lesson_activities():
        for gap in activity.get("answers", []):
            accepted = [Accepted(entry["text"], entry.get("variety")) for entry in gap["accepted"]]
            for entry in gap["accepted"]:
                for learner in (None, entry.get("variety")):
                    verdict = check_answer(entry["text"], accepted, learner, context=GapContext(parse=parse, rules=rules))
                    assert (verdict.verdict, verdict.error_type, verdict.findings) == ("correct", None, ())
                assert find_errors(entry["text"], entry["text"], GapContext(parse=parse, rules=rules)) == ()
                checked += 1
    assert checked >= 3


def test_the_answer_tests_of_the_fixture_pack_give_their_error_types() -> None:
    rules = fixture_rules()
    named = 0
    for place, activity in lesson_activities():
        gaps = {gap.get("slot", 0): gap for gap in activity.get("answers", [])}
        for test in activity.get("answer_tests", []):
            accepted = [Accepted(entry["text"], entry.get("variety")) for entry in gaps[test.get("slot", 0)]["accepted"]]
            verdict = check_answer(
                test["text"], accepted, test.get("variety"), tolerance="lenient", context=GapContext(parse=fx_parse, rules=rules)
            )
            assert verdict.verdict == test["expect"], place
            if "error_type" in test:
                assert verdict.error_type == test["error_type"], place
                named += 1
    assert named >= 1
