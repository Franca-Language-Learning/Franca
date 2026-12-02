"""A parser for the made-up fx language, for the tests of the error classes (story E07-002).

The words of split_words are given the lemma, part of speech and features in FX_WORDS, so that the classes that need a
parse can be tested without a spaCy pipeline. The words are made up: fa and fo are the definite articles of the two
genders, fi is the indefinite article, blim and zorp are nouns, vlink is an adjective and tralen is a verb.
"""

from __future__ import annotations

from dataclasses import replace

from franca.checking import Token, split_words

FX_WORDS: dict[str, tuple[str, str, dict[str, str]]] = {
    "fa": ("fa", "DET", {"Definite": "Def", "Gender": "Com"}),
    "fo": ("fo", "DET", {"Definite": "Def", "Gender": "Neut"}),
    "fi": ("fi", "DET", {"Definite": "Ind"}),
    "blim": ("blim", "NOUN", {"Gender": "Com", "Number": "Sing"}),
    "zorp": ("zorp", "NOUN", {"Gender": "Neut", "Number": "Sing"}),
    "vlink": ("vlink", "ADJ", {"Degree": "Pos"}),
    "vlinke": ("vlink", "ADJ", {"Degree": "Pos", "Inflection": "E"}),
    "traal": ("tralen", "VERB", {"Number": "Sing", "Person": "1", "Tense": "Pres", "VerbForm": "Fin"}),
    "traalt": ("tralen", "VERB", {"Number": "Sing", "Person": "3", "Tense": "Pres", "VerbForm": "Fin"}),
    "traalde": ("tralen", "VERB", {"Number": "Sing", "Tense": "Past", "VerbForm": "Fin"}),
    "getraald": ("tralen", "VERB", {"VerbForm": "Part"}),
}


def fx_parse(answer: str, before: str = "", after: str = "") -> list[Token]:
    """The words of the answer, with what FX_WORDS has about each one."""
    found = []
    for token in split_words(answer, before, after):
        if token.key in FX_WORDS:
            lemma, pos, morph = FX_WORDS[token.key]
            token = replace(token, lemma=lemma, pos=pos, morph=morph)
        found.append(token)
    return found
