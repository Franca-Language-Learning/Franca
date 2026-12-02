"""The parsers of the error classes (story E07-002): split_words, and the spaCy pipeline of a pack language.

The tests marked language_model load the Dutch spaCy pipeline, which takes a few seconds the first time. They parse
made-up fx text, so they show that the pipeline is installed and that its tokens are read in the right places, not how
well it tags Dutch.
"""

from __future__ import annotations

import pytest

from franca.checking import SpacyParser, Token, parser_for, split_words


def test_split_words_gives_the_words_with_their_places_in_the_answer_as_typed() -> None:
    assert split_words(" 't Fixture-woord, ánswer!") == [
        Token("'t", 1, 3, "'t", "'t"),
        Token("Fixture-woord", 4, 17, "fixture-woord", "fixture-woord"),
        Token("ánswer", 19, 25, "ánswer", "ánswer"),
    ]


def test_split_words_leaves_out_punctuation_and_reads_no_context() -> None:
    assert split_words("...", before="fixture ", after=" answer") == []


def test_a_language_with_no_pipeline_has_split_words() -> None:
    assert parser_for("fx") is split_words


def test_dutch_has_its_spacy_pipeline() -> None:
    parser = parser_for("nl")
    assert isinstance(parser, SpacyParser)
    assert parser.pipeline == "nl_core_news_sm"


@pytest.mark.language_model
def test_the_spacy_parser_gives_the_tokens_of_the_answer_only() -> None:
    tokens = SpacyParser("nl_core_news_sm")("fixture answer", before="Fixture text before the gap ", after=" after.")
    assert [(token.text, token.start, token.end, token.key) for token in tokens] == [
        ("fixture", 0, 7, "fixture"),
        ("answer", 8, 14, "answer"),
    ]
    assert all(token.lemma and token.pos for token in tokens)


@pytest.mark.language_model
def test_the_spacy_parser_reads_the_features_of_each_token() -> None:
    tokens = SpacyParser("nl_core_news_sm")("Fixture answers.")
    assert [token.key for token in tokens] == ["fixture", "answers"]
    assert all(isinstance(token.morph, dict) for token in tokens)
    assert all("=" not in name and "|" not in value for token in tokens for name, value in token.morph.items())
