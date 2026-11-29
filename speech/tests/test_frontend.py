"""Tests for runtime_test/frontend.py, which turns text into the phoneme codepoints that sherpa-onnx speaks.

The phonemizer is a fake that marks each piece of text it was given, so the tests do not need espeak-ng. The words
in the lexicon are made-up fx words.
"""

from __future__ import annotations

from runtime_test.frontend import PhonemeFrontEnd


class FakePhonemizer:
    """Gives each text back in brackets, as one sentence of single characters, and keeps the calls."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []

    def __call__(self, voice: str, text: str) -> list[list[str]]:
        self.calls.append((voice, text))
        return [list(f"[{text}]")]


def as_text(sentences: list[list[int]]) -> list[str]:
    return ["".join(chr(codepoint) for codepoint in sentence) for sentence in sentences]


def test_without_a_lexicon_the_text_goes_to_the_phonemizer_in_one_piece() -> None:
    phonemizer = FakePhonemizer()
    front_end = PhonemeFrontEnd(phonemizer, "nl")

    sentences = front_end.codepoints("blorf snik, tavo.")

    assert phonemizer.calls == [("nl", "blorf snik, tavo.")]
    assert as_text(sentences) == ["[blorf snik, tavo.]"]


def test_a_word_in_the_lexicon_is_taken_from_the_lexicon_and_the_others_from_the_phonemizer() -> None:
    phonemizer = FakePhonemizer()
    front_end = PhonemeFrontEnd(phonemizer, "nl", lexicon={"blorf": "blˈɔrf"})

    sentences = front_end.codepoints("snik blorf tavo pim")

    assert phonemizer.calls == [("nl", "snik"), ("nl", "tavo pim")]
    assert as_text(sentences) == ["[snik] blˈɔrf [tavo pim]"]


def test_the_lexicon_is_looked_up_without_case_and_punctuation() -> None:
    phonemizer = FakePhonemizer()
    front_end = PhonemeFrontEnd(phonemizer, "nl", lexicon={"Blorf": "blˈɔrf"})

    sentences = front_end.codepoints("BLORF, snik.")

    assert as_text(sentences) == ["blˈɔrf, [snik.]"]


def test_each_sentence_is_kept_apart() -> None:
    phonemizer = FakePhonemizer()
    front_end = PhonemeFrontEnd(phonemizer, "nl", lexicon={"blorf": "blˈɔrf"})

    sentences = front_end.codepoints("Blorf snik. Tavo blorf!")

    assert as_text(sentences) == ["blˈɔrf [snik.]", "[Tavo] blˈɔrf!"]


def test_a_sentence_of_lexicon_words_only_does_not_call_the_phonemizer() -> None:
    phonemizer = FakePhonemizer()
    front_end = PhonemeFrontEnd(phonemizer, "nl", lexicon={"blorf": "blˈɔrf", "snik": "snˈɪk"})

    sentences = front_end.codepoints("blorf snik")

    assert phonemizer.calls == []
    assert as_text(sentences) == ["blˈɔrf snˈɪk"]


def test_text_without_words_gives_no_sentences() -> None:
    front_end = PhonemeFrontEnd(FakePhonemizer(), "nl", lexicon={"blorf": "blˈɔrf"})

    assert front_end.codepoints("   ") == []


def test_the_codepoints_are_those_of_the_phoneme_characters() -> None:
    def phonemizer(voice: str, text: str) -> list[list[str]]:
        return [["h", "ˈ", "œ"], ["s"]]

    sentences = PhonemeFrontEnd(phonemizer, "nl").codepoints("x")

    assert sentences == [[ord("h"), ord("ˈ"), ord("œ")], [ord("s")]]


def test_words_outside_the_lexicon_are_listed() -> None:
    front_end = PhonemeFrontEnd(FakePhonemizer(), "nl", lexicon={"blorf": "blˈɔrf"})

    assert front_end.words_outside_lexicon("Blorf snik, tavo.") == ["snik", "tavo"]


def test_each_sentence_that_the_phonemizer_gives_for_a_run_is_kept() -> None:
    def phonemizer(voice: str, text: str) -> list[list[str]]:
        return [list("[one]"), list("[two]")]

    sentences = PhonemeFrontEnd(phonemizer, "nl", lexicon={"blorf": "blˈɔrf"}).codepoints("snik, tavo blorf")

    assert as_text(sentences) == ["[one][two] blˈɔrf"]
