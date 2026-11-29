"""The speech runtime test of story E09-011: sherpa-onnx with Parakeet, Whisper, Silero VAD and the Belgian Piper voices.

    python -m runtime_test.measure MODELS_FOLDER [--threads N] [--json REPORT.json] [--summary SUMMARY.md]

MODELS_FOLDER is the folder that runtime_test/fetch_models.py unpacked the models into. The test runs on the
processor only. These are the checks. The exit code is 1 when a check marked "required" fails:

- For each voice, each Dutch word in DUTCH_WORDS is spoken by sherpa-onnx from the phonemes of Piper's espeak-ng
  phonemizer, and by Piper itself (piper-tts), both without the voice's random noise. The waveforms have to be the
  same (required). sherpa-onnx alone, with no lexicon and no phonemes, says nothing for the word (not required; it
  shows why the phonemizer is needed).
- For each voice, a lexicon with a made-up fx word is used. sherpa-onnx's own lexicon reading skips the Dutch word
  that is not in it (not required), and the front end in frontend.py speaks it through the phonemizer (required).
- For each voice, the list of Dutch words is spoken as one clip, without the voice's random noise, and recognised by
  Parakeet and Whisper. At least 70% of the words have to be heard by one of the two (required). The recognisers'
  input is Piper's own speech, and the result is the same on each run.
- Silero VAD has to find the speech in the 10-second clip, and no speech in 10 seconds of faint noise (required).

The speed is measured on a 10-second clip at 16 kHz: the word list spoken by the first voice, with silence around
it. Each recogniser and the VAD are run once to warm up and then TIMED_RUNS times, and the median is reported, with
the real time factor (processing time over audio time). The voices are timed in the same way on the word list.

The words are ordinary Dutch words and the lexicon word is made up, so no course text is used.
"""

from __future__ import annotations

import argparse
import functools
import importlib.metadata
import json
import os
import platform
import sys
import tempfile
import time
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import sherpa_onnx
from piper import PiperVoice, SynthesisConfig
from piper.phonemize_espeak import EspeakPhonemizer

from runtime_test import audio, scoring
from runtime_test.frontend import PhonemeFrontEnd, Phonemizer

DUTCH_WORDS = (
    "fiets",
    "gezellig",
    "schilderij",
    "huis",
    "appelboom",
    "vrachtwagen",
    "sleutelbos",
    "uitgang",
    "boterham",
    "kikker",
    "regenjas",
    "deur",
    "molen",
    "zeep",
)
# A made-up fx word with its phonemes, for the lexicon check, and the Dutch word that is said after it.
FX_LEXICON = {"blorf": "blˈɔrf"}
LEXICON_TEXT = "blorf huis"
VOICES = ("nl_BE-nathalie-medium", "nl_BE-rdh-medium")
PARAKEET = "sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8"
WHISPER = "sherpa-onnx-whisper-turbo"
SILERO = "silero_vad_v5.onnx"
RATE = 16000
CLIP_SECONDS = 10.0
TIMED_RUNS = 3
# The word "huis" lasts about 0.4 s. The front end has to make the lexicon sentence at least this much longer than the
# lexicon word alone, and sherpa-onnx's own lexicon reading is taken to have skipped it within the other margin.
SPOKEN_WORD_SECONDS = 0.2
SKIPPED_WORD_SECONDS = 0.05


@dataclass
class Check:
    name: str
    passed: bool
    required: bool
    detail: str


@dataclass
class Timing:
    model: str
    task: str
    load_seconds: float
    audio_seconds: float
    runs_seconds: list[float]

    @property
    def median_seconds(self) -> float:
        return scoring.median(self.runs_seconds)

    @property
    def real_time_factor(self) -> float:
        return scoring.real_time_factor(self.median_seconds, self.audio_seconds)


@dataclass
class Report:
    environment: dict[str, Any]
    checks: list[Check] = field(default_factory=list)
    timings: list[Timing] = field(default_factory=list)
    transcripts: dict[str, str] = field(default_factory=dict)

    @property
    def passed(self) -> bool:
        return all(check.passed for check in self.checks if check.required)

    def as_json(self) -> dict[str, Any]:
        return {
            "passed": self.passed,
            "environment": self.environment,
            "checks": [asdict(check) for check in self.checks],
            "timings": [asdict(t) | {"median_seconds": t.median_seconds, "real_time_factor": t.real_time_factor} for t in self.timings],
            "transcripts": self.transcripts,
        }


def timed[T](work: Callable[[], T], runs: int = TIMED_RUNS) -> tuple[T, list[float]]:
    """Runs the work once to warm up and then `runs` times, and gives the last result with the time of each timed run."""
    result = work()
    seconds = []
    for _ in range(runs):
        start = time.perf_counter()
        result = work()
        seconds.append(time.perf_counter() - start)
    return result, seconds


def load[T](make: Callable[[], T]) -> tuple[T, float]:
    start = time.perf_counter()
    made = make()
    return made, time.perf_counter() - start


class Voice:
    """One Piper voice in sherpa-onnx, with its espeak-ng voice and Piper's own copy for the comparison."""

    def __init__(self, models: Path, name: str, threads: int) -> None:
        self.name = name
        self.folder = models / f"vits-piper-{name}"
        self.onnx = self.folder / f"{name}.onnx"
        config = json.loads((self.folder / f"{name}.onnx.json").read_text(encoding="utf-8"))
        self.espeak_voice: str = config["espeak"]["voice"]
        self.threads = threads

    def sherpa(self, noise_free: bool = False, lexicon: Path | None = None) -> Any:
        vits = sherpa_onnx.OfflineTtsVitsModelConfig(model=str(self.onnx), tokens=str(self.folder / "tokens.txt"))
        if lexicon is not None:
            vits.lexicon = str(lexicon)
        if noise_free:
            vits.noise_scale, vits.noise_scale_w, vits.length_scale = 0.0, 0.0, 1.0
        model = sherpa_onnx.OfflineTtsModelConfig(vits=vits, num_threads=self.threads, provider="cpu")
        return sherpa_onnx.OfflineTts(sherpa_onnx.OfflineTtsConfig(model=model))

    def piper(self) -> Any:
        return PiperVoice.load(str(self.onnx), config_path=str(self.folder / f"{self.name}.onnx.json"))


def speak(tts: Any, text: str = "", codepoints: list[list[int]] | None = None) -> tuple[audio.Samples, int]:
    """sherpa-onnx's speech for the phoneme codepoints, or for the text when no codepoints are given."""
    config = sherpa_onnx.GenerationConfig()
    if codepoints is not None:
        config.phoneme_codepoints = codepoints
    generated = tts.generate(text, config)
    return np.asarray(generated.samples, dtype=np.float32), int(generated.sample_rate)


def piper_speech(voice: Any, text: str) -> audio.Samples:
    chunks = list(voice.synthesize(text, syn_config=SynthesisConfig(noise_scale=0.0, noise_w_scale=0.0, length_scale=1.0)))
    return np.concatenate([chunk.audio_float_array for chunk in chunks]).astype(np.float32)


def recognise(recogniser: Any, samples: audio.Samples) -> str:
    stream = recogniser.create_stream()
    stream.accept_waveform(RATE, samples)
    recogniser.decode_stream(stream)
    return str(stream.result.text).strip()


def detect_speech(model: Path, samples: audio.Samples) -> list[tuple[float, float]]:
    """The speech segments that Silero VAD finds, as (start, end) in seconds."""
    config = sherpa_onnx.VadModelConfig()
    config.silero_vad.model = str(model)
    config.sample_rate = RATE
    config.num_threads = 1
    detector = sherpa_onnx.VoiceActivityDetector(config, buffer_size_in_seconds=CLIP_SECONDS * 2)
    window = config.silero_vad.window_size
    for start in range(0, len(samples), window):
        detector.accept_waveform(samples[start : start + window])
    detector.flush()
    segments = []
    while not detector.empty():
        segment = detector.front
        segments.append((segment.start / RATE, (segment.start + len(segment.samples)) / RATE))
        detector.pop()
    return segments


def check_voice(report: Report, voice: Voice, phonemize: Phonemizer) -> tuple[audio.Samples, float, float]:
    """The pronunciation, lexicon and speed checks of one voice.

    Gives the voice's word-list clip at 16 kHz, made without the voice's noise, the time the speech starts in the clip,
    and the length of the speech in seconds.
    """
    front_end = PhonemeFrontEnd(phonemize, voice.espeak_voice)
    noise_free, piper = voice.sherpa(noise_free=True), voice.piper()
    comparisons = {
        word: scoring.compare_waveforms(speak(noise_free, codepoints=front_end.codepoints(word))[0], piper_speech(piper, word))
        for word in DUTCH_WORDS
    }
    different = [f"{word} (r={c.correlation:.4f})" for word, c in comparisons.items() if not c.same_speech]
    lowest = min(c.correlation for c in comparisons.values())
    report.checks.append(
        Check(
            f"{voice.name}: the Dutch words through piper_phonemize sound as they do in Piper",
            not different,
            True,
            f"{len(DUTCH_WORDS) - len(different)} of {len(DUTCH_WORDS)} words the same, lowest correlation {lowest:.4f}"
            + (f"; different: {', '.join(different)}" if different else ""),
        )
    )
    silent, _ = speak(noise_free, text=DUTCH_WORDS[0])
    report.checks.append(
        Check(
            f"{voice.name}: sherpa-onnx alone, with no lexicon and no phonemes, says nothing",
            len(silent) == 0,
            False,
            f"{len(silent)} samples for '{DUTCH_WORDS[0]}'",
        )
    )

    with tempfile.TemporaryDirectory() as folder:
        lexicon_file = Path(folder) / "lexicon.txt"
        lexicon_file.write_text("".join(f"{word} || {' '.join(phonemes)}\n" for word, phonemes in FX_LEXICON.items()), encoding="utf-8")
        with_lexicon = voice.sherpa(noise_free=True, lexicon=lexicon_file)
        word_only = len(speak(with_lexicon, text="blorf")[0])
        sherpa_sentence = len(speak(with_lexicon, text=LEXICON_TEXT)[0])
    lexicon_front_end = PhonemeFrontEnd(phonemize, voice.espeak_voice, FX_LEXICON)
    sentence = len(speak(noise_free, codepoints=lexicon_front_end.codepoints(LEXICON_TEXT))[0])
    rate = noise_free.sample_rate
    extra = (sentence - word_only) / rate
    skipped = abs(sherpa_sentence - word_only) / rate
    outside = ", ".join(lexicon_front_end.words_outside_lexicon(LEXICON_TEXT))
    report.checks.append(
        Check(
            f"{voice.name}: a word outside the voice's lexicon is spoken through piper_phonemize",
            extra >= SPOKEN_WORD_SECONDS,
            True,
            f"'{LEXICON_TEXT}' with '{outside}' outside the lexicon is {extra:.2f} s longer than 'blorf' alone",
        )
    )
    report.checks.append(
        Check(
            f"{voice.name}: sherpa-onnx's own lexicon reading skips that word",
            skipped <= SKIPPED_WORD_SECONDS,
            False,
            f"'{LEXICON_TEXT}' is {skipped:.2f} s longer than 'blorf' alone",
        )
    )

    tts, load_seconds = load(voice.sherpa)
    word_list = ", ".join(DUTCH_WORDS) + "."
    codepoints = front_end.codepoints(word_list)
    (samples, sample_rate), seconds = timed(lambda: speak(tts, codepoints=codepoints))
    report.timings.append(Timing(voice.name, "synthetic speech of the word list", load_seconds, len(samples) / sample_rate, seconds))
    # The clip for the recognisers and the VAD is made without the voice's random noise, so that the checks give the
    # same result on each run. The speed above is measured with the noise, as the service will use the voice.
    clip_samples, clip_rate = speak(noise_free, codepoints=codepoints)
    clip, start = audio.centre(audio.resample(clip_samples, clip_rate, RATE), RATE, CLIP_SECONDS)
    return clip, start, len(clip_samples) / clip_rate


def check_recognisers(report: Report, models: Path, threads: int, clips: dict[str, audio.Samples]) -> None:
    """Speed of Parakeet and Whisper on the first voice's 10-second clip, and the listening check of each voice."""
    parakeet = models / PARAKEET
    whisper = models / WHISPER
    makers: dict[str, Callable[[], Any]] = {
        PARAKEET: lambda: sherpa_onnx.OfflineRecognizer.from_transducer(
            encoder=str(parakeet / "encoder.int8.onnx"),
            decoder=str(parakeet / "decoder.int8.onnx"),
            joiner=str(parakeet / "joiner.int8.onnx"),
            tokens=str(parakeet / "tokens.txt"),
            model_type="nemo_transducer",
            num_threads=threads,
            provider="cpu",
        ),
        WHISPER: lambda: sherpa_onnx.OfflineRecognizer.from_whisper(
            encoder=str(whisper / "turbo-encoder.int8.onnx"),
            decoder=str(whisper / "turbo-decoder.int8.onnx"),
            tokens=str(whisper / "turbo-tokens.txt"),
            language="nl",
            task="transcribe",
            num_threads=threads,
            provider="cpu",
        ),
    }
    first_voice = VOICES[0]
    for name, make in makers.items():
        recogniser, load_seconds = load(make)
        transcript, seconds = timed(functools.partial(recognise, recogniser, clips[first_voice]))
        report.timings.append(Timing(name, f"recognition of the 10-second clip ({first_voice})", load_seconds, CLIP_SECONDS, seconds))
        report.transcripts[f"{name} / {first_voice}"] = transcript
        for voice in VOICES[1:]:
            report.transcripts[f"{name} / {voice}"] = recognise(recogniser, clips[voice])
    for voice in VOICES:
        heard = scoring.words_heard(DUTCH_WORDS, [report.transcripts[f"{name} / {voice}"] for name in makers])
        missed = [word for word, was_heard in heard.items() if not was_heard]
        report.checks.append(
            Check(
                f"{voice}: the words are heard by Parakeet or Whisper",
                scoring.share_heard(heard) >= scoring.WORDS_HEARD_NEEDED,
                True,
                f"{sum(heard.values())} of {len(heard)} heard" + (f"; missed: {', '.join(missed)}" if missed else ""),
            )
        )


def check_vad(report: Report, models: Path, clip: audio.Samples, speech: tuple[float, float]) -> None:
    model = models / SILERO
    segments, seconds = timed(lambda: detect_speech(model, clip))
    report.timings.append(Timing(SILERO, f"voice activity in the 10-second clip ({VOICES[0]})", 0.0, CLIP_SECONDS, seconds))
    report.checks.append(
        Check(
            "Silero VAD finds the speech in the clip",
            scoring.vad_found_the_speech(segments, *speech),
            True,
            f"speech from {speech[0]:.2f} s to {speech[1]:.2f} s; segments: " + ", ".join(f"{a:.2f}-{b:.2f}" for a, b in segments),
        )
    )
    in_noise = detect_speech(model, audio.quiet_noise(CLIP_SECONDS, RATE))
    report.checks.append(Check("Silero VAD finds no speech in faint noise", not in_noise, True, f"{len(in_noise)} segments"))


def environment(threads: int) -> dict[str, Any]:
    return {
        "python": platform.python_version(),
        "machine": platform.machine(),
        "processor": platform.processor() or "unknown",
        "cpu_count": os.cpu_count(),
        "threads": threads,
        "sherpa_onnx": importlib.metadata.version("sherpa-onnx"),
        "piper_tts": importlib.metadata.version("piper-tts"),
        "provider": "cpu",
    }


def run(models: Path, threads: int) -> Report:
    report = Report(environment(threads))
    phonemizer = EspeakPhonemizer()
    clips: dict[str, audio.Samples] = {}
    speech = (0.0, 0.0)
    for name in VOICES:
        voice = Voice(models, name, threads)
        clip, start, spoken = check_voice(report, voice, phonemizer.phonemize)
        clips[name] = clip
        if name == VOICES[0]:
            speech = (start, start + spoken)
    check_recognisers(report, models, threads, clips)
    check_vad(report, models, clips[VOICES[0]], speech)
    return report


def markdown(report: Report) -> str:
    env = report.environment
    lines = [
        "## Speech runtime test (E09-011)",
        "",
        f"sherpa-onnx {env['sherpa_onnx']}, piper-tts {env['piper_tts']}, Python {env['python']}, {env['machine']}, "
        f"{env['cpu_count']} processors, {env['threads']} threads, provider {env['provider']}.",
        "",
        "| Model | Task | Load (s) | Median (s) | Audio (s) | Real time factor |",
        "|---|---|---|---|---|---|",
    ]
    for t in report.timings:
        lines.append(
            f"| {t.model} | {t.task} | {t.load_seconds:.2f} | {t.median_seconds:.2f} | {t.audio_seconds:.2f} | {t.real_time_factor:.3f} |"
        )
    lines += ["", "| Check | Result | Required | Detail |", "|---|---|---|---|"]
    for c in report.checks:
        lines.append(f"| {c.name} | {'passed' if c.passed else 'failed'} | {'yes' if c.required else 'no'} | {c.detail} |")
    lines += ["", "| Recogniser / voice | Transcript |", "|---|---|"]
    lines += [f"| {key} | {text} |" for key, text in report.transcripts.items()]
    lines += ["", f"Result: {'passed' if report.passed else 'failed'}.", ""]
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("models", type=Path, help="the folder with the unpacked models")
    parser.add_argument("--threads", type=int, default=os.cpu_count() or 1, help="processor threads for each model")
    parser.add_argument("--json", type=Path, help="write the report as JSON to this file")
    parser.add_argument("--summary", type=Path, help="add the report in Markdown to this file (the job summary)")
    arguments = parser.parse_args(argv)
    report = run(arguments.models, arguments.threads)
    text = markdown(report)
    print(text)
    if arguments.json:
        arguments.json.write_text(json.dumps(report.as_json(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    if arguments.summary:
        with arguments.summary.open("a", encoding="utf-8") as summary:
            summary.write(text)
    return 0 if report.passed else 1


if __name__ == "__main__":
    sys.exit(main())
