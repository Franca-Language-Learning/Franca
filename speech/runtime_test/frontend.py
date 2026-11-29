"""The text front end for the Piper voices: text to the phoneme codepoints that sherpa-onnx speaks (story E09-011).

From version 2.0, sherpa-onnx has no espeak-ng. A Piper voice is spoken from a lexicon file, or from phoneme
codepoints given in GenerationConfig.phoneme_codepoints. With a lexicon file, sherpa-onnx skips a word that is not
in the lexicon, and the voice says nothing for it. This front end looks each word up in the voice's lexicon, when
there is one, and sends the other words to Piper's espeak-ng phonemizer (piper_phonemize, now part of piper-tts as
piper.phonemize_espeak). A run of words that are not in the lexicon is sent in one piece, so that espeak-ng can stress
them as it would in a sentence. Without a lexicon, the whole text is sent in one piece, which is what Piper does.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable, Mapping

# Piper's phonemizer: (espeak-ng voice, text) to the phonemes of each sentence, one character per phoneme symbol.
Phonemizer = Callable[[str, str], list[list[str]]]

SENTENCE = re.compile(r"[^.!?]+[.!?]*")
PUNCTUATION = ",;:.!?"


def lexicon_key(word: str) -> str:
    """The form in which a word is looked up: NFC, lower case, without the punctuation around it."""
    return unicodedata.normalize("NFC", word.strip(PUNCTUATION + "\"'()")).lower()


class PhonemeFrontEnd:
    """Turns text into sentences of phoneme codepoints, from a voice's lexicon and Piper's phonemizer."""

    def __init__(self, phonemize: Phonemizer, espeak_voice: str, lexicon: Mapping[str, str] | None = None) -> None:
        self._phonemize = phonemize
        self._voice = espeak_voice
        self._lexicon = {lexicon_key(word): phonemes for word, phonemes in (lexicon or {}).items()}

    def words_outside_lexicon(self, text: str) -> list[str]:
        """The words of the text that are not in the lexicon, without their punctuation."""
        return [lexicon_key(word) for word in text.split() if lexicon_key(word) and lexicon_key(word) not in self._lexicon]

    def codepoints(self, text: str) -> list[list[int]]:
        """The phoneme codepoints of each sentence of the text, for GenerationConfig.phoneme_codepoints."""
        if not text.strip():
            return []
        if not self._lexicon:
            return [[ord(symbol) for symbol in sentence] for sentence in self._phonemize(self._voice, text)]
        sentences = [self._sentence(match.group().strip()) for match in SENTENCE.finditer(text) if match.group().strip()]
        return [[ord(symbol) for symbol in sentence] for sentence in sentences if sentence]

    def _sentence(self, sentence: str) -> str:
        """One sentence as phoneme text: lexicon words from the lexicon, runs of other words from the phonemizer."""
        pieces: list[str] = []
        run: list[str] = []

        def end_run() -> None:
            if run:
                pieces.append("".join("".join(part) for part in self._phonemize(self._voice, " ".join(run))))
                run.clear()

        for word in sentence.split():
            phonemes = self._lexicon.get(lexicon_key(word))
            if phonemes is None:
                run.append(word)
                continue
            end_run()
            trailing = word[len(word.rstrip(PUNCTUATION)) :]
            pieces.append(phonemes + trailing)
        end_run()
        return " ".join(pieces)
