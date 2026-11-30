"""Tests for runtime_test/scoring.py and runtime_test/audio.py: the sums and rules behind the runtime test's results."""

from __future__ import annotations

import numpy as np
import pytest

from runtime_test import audio, scoring


def test_transcripts_are_compared_as_lower_case_words_without_punctuation() -> None:
    assert scoring.words("Blorf, snik! Tavo-pim.") == ["blorf", "snik", "tavo-pim"]


def test_a_word_counts_as_heard_when_one_of_the_transcripts_has_it() -> None:
    heard = scoring.words_heard(["blorf", "snik", "tavo"], ["Blorf, snok.", "plorf, snik."])

    assert heard == {"blorf": True, "snik": True, "tavo": False}


def test_a_compound_heard_as_two_words_counts_as_heard() -> None:
    heard = scoring.words_heard(["blorfsnik", "tavo"], ["Blorf snik, ta vo pim."])

    assert heard == {"blorfsnik": True, "tavo": True}


def test_the_share_of_words_heard() -> None:
    assert scoring.share_heard({"a": True, "b": True, "c": False, "d": True}) == 0.75
    assert scoring.share_heard({}) == 0.0


def test_the_real_time_factor_is_processing_time_over_audio_time() -> None:
    assert scoring.real_time_factor(2.5, 10.0) == 0.25
    with pytest.raises(ValueError):
        scoring.real_time_factor(1.0, 0.0)


def test_the_median_of_the_timed_runs() -> None:
    assert scoring.median([3.0, 1.0, 2.0]) == 2.0
    assert scoring.median([4.0, 1.0, 2.0, 3.0]) == 2.5


def test_the_same_waveform_at_another_volume_counts_as_the_same_speech() -> None:
    wave = np.sin(np.linspace(0, 40, 4000)).astype(np.float32)

    result = scoring.compare_waveforms(wave, wave * 0.2)

    assert result.same_length
    assert result.correlation == pytest.approx(1.0)
    assert result.same_speech


def test_other_waveforms_do_not_count_as_the_same_speech() -> None:
    rng = np.random.default_rng(1)

    result = scoring.compare_waveforms(rng.standard_normal(4000), rng.standard_normal(4000))

    assert not result.same_speech


def test_waveforms_of_other_lengths_do_not_count_as_the_same_speech() -> None:
    wave = np.sin(np.linspace(0, 40, 4000))

    result = scoring.compare_waveforms(wave, wave[:3900])

    assert not result.same_length
    assert not result.same_speech


def test_a_silent_waveform_has_no_correlation() -> None:
    assert scoring.compare_waveforms(np.zeros(100), np.zeros(100)).correlation == 0.0


def test_voice_activity_found_around_the_speech_passes() -> None:
    assert scoring.vad_found_the_speech([(0.95, 4.0), (4.3, 9.1)], speech_start=1.0, speech_end=9.0)


def test_voice_activity_that_misses_most_of_the_speech_fails() -> None:
    assert not scoring.vad_found_the_speech([(1.0, 3.0)], speech_start=1.0, speech_end=9.0)


def test_voice_activity_far_outside_the_speech_fails() -> None:
    assert not scoring.vad_found_the_speech([(0.0, 9.0)], speech_start=1.0, speech_end=9.0)


def test_no_voice_activity_fails() -> None:
    assert not scoring.vad_found_the_speech([], speech_start=1.0, speech_end=9.0)


def test_resampling_keeps_the_duration() -> None:
    samples = np.ones(22050, dtype=np.float32)

    resampled = audio.resample(samples, 22050, 16000)

    assert len(resampled) == 16000
    assert resampled.dtype == np.float32


def test_a_clip_is_centred_in_silence_to_the_length_asked_for() -> None:
    clip, start = audio.centre(np.ones(16000, dtype=np.float32), 16000, 10.0)

    assert len(clip) == 160000
    assert start == pytest.approx(4.5)
    assert clip[: int(4.5 * 16000)].max() == 0.0
    assert clip[int(4.5 * 16000) : int(5.5 * 16000)].min() == 1.0


def test_a_clip_longer_than_asked_for_is_refused() -> None:
    with pytest.raises(ValueError, match="longer"):
        audio.centre(np.ones(16001, dtype=np.float32), 16000, 1.0)


def test_quiet_noise_is_quiet_and_the_same_on_each_run() -> None:
    first = audio.quiet_noise(2.0, 16000)

    assert len(first) == 32000
    assert np.abs(first).max() < 0.01
    assert np.array_equal(first, audio.quiet_noise(2.0, 16000))
