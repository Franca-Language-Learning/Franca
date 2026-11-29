"""The sums and rules that turn the runtime test's measurements into results (story E09-011)."""

from __future__ import annotations

import re
import statistics
import unicodedata
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

import numpy as np
import numpy.typing as npt

# sherpa-onnx with Piper's phonemes is taken to speak a word as Piper does when the two waveforms, made without the
# random noise of the voice, have the same length and a correlation of at least this.
SAME_SPEECH_CORRELATION = 0.999
# A voice passes the listening check when at least this share of the words is heard by one of the two recognisers.
WORDS_HEARD_NEEDED = 0.7
# Voice activity may start or end this many seconds outside the speech, and has to cover this share of it.
VAD_MARGIN_SECONDS = 0.5
VAD_COVER_NEEDED = 0.8

WORD = re.compile(r"[\w'-]+")


def words(transcript: str) -> list[str]:
    """The words of a transcript, in lower case and without punctuation."""
    return WORD.findall(unicodedata.normalize("NFC", transcript).lower())


def words_heard(expected: Iterable[str], transcripts: Iterable[str]) -> dict[str, bool]:
    """For each expected word, whether one of the transcripts has it. A compound written as two words counts too."""
    heard = set()
    for transcript in transcripts:
        found = words(transcript)
        heard.update(found)
        heard.update(first + second for first, second in zip(found, found[1:], strict=False))
    return {word: word.lower() in heard for word in expected}


def share_heard(heard: Mapping[str, bool]) -> float:
    return sum(heard.values()) / len(heard) if heard else 0.0


def real_time_factor(processing_seconds: float, audio_seconds: float) -> float:
    """Processing time over audio time. Below 1, the work is done faster than the audio plays."""
    if audio_seconds <= 0:
        raise ValueError("the audio has no length")
    return processing_seconds / audio_seconds


def median(values: Sequence[float]) -> float:
    return float(statistics.median(values))


@dataclass(frozen=True)
class WaveformComparison:
    same_length: bool
    correlation: float

    @property
    def same_speech(self) -> bool:
        return self.same_length and self.correlation >= SAME_SPEECH_CORRELATION


def compare_waveforms(first: npt.ArrayLike, second: npt.ArrayLike) -> WaveformComparison:
    """The length check and the correlation of two waveforms. The volume does not count, because Piper normalises it."""
    a = np.asarray(first, dtype=np.float64)
    b = np.asarray(second, dtype=np.float64)
    same_length = len(a) == len(b)
    length = min(len(a), len(b))
    a, b = a[:length] - a[:length].mean(), b[:length] - b[:length].mean()
    scale = float(np.linalg.norm(a) * np.linalg.norm(b))
    correlation = float(np.dot(a, b) / scale) if scale > 0 else 0.0
    return WaveformComparison(same_length, correlation)


def vad_found_the_speech(segments: Sequence[tuple[float, float]], speech_start: float, speech_end: float) -> bool:
    """True when the segments lie around the speech, within the margin, and cover most of it."""
    if not segments:
        return False
    if min(start for start, _ in segments) < speech_start - VAD_MARGIN_SECONDS:
        return False
    if max(end for _, end in segments) > speech_end + VAD_MARGIN_SECONDS:
        return False
    covered = sum(max(0.0, min(end, speech_end) - max(start, speech_start)) for start, end in segments)
    return covered >= VAD_COVER_NEEDED * (speech_end - speech_start)
