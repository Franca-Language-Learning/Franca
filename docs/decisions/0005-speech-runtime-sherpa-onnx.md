---
status: proposed
date: 2026-11-29
decision-makers: product owner
---

# sherpa-onnx as the one speech runtime

## Context and problem statement

The speech container needs speech recognition, voice activity detection and synthetic speech. In the plan of 11 November, Parakeet ran in its own runtime and Piper was its own program, next to sherpa-onnx for Whisper and Silero VAD. Each runtime is more code of Franca's own to write, test and keep up to date. Decision record 0002 named sherpa-onnx for all of them, and story E09-011 was the test of that choice before the speech service is written (story E09-001).

Can sherpa-onnx run Parakeet TDT 0.6B v3 int8, Whisper large-v3-turbo, Silero VAD and the Belgian Piper voices (nl_BE nathalie and rdh) on the processor, fast enough, and with Dutch words spoken correctly?

## What was tested

The test is in `speech/runtime_test/` and runs in the workflow *Speech runtime test* (`.github/workflows/speech-runtime.yml`), in a test image built from `speech/Dockerfile`, with no network. The models are in `speech/models.txt`, pinned by SHA-256. They are the files that the sherpa-onnx project publishes on its release page, and the newest of them is dated 7 November 2026.

| Part | Version |
|---|---|
| sherpa-onnx | 2.0.2 (`sherpa-onnx>=2,<3` in `speech/pyproject.toml`, so a new major version needs a review) |
| Piper's phonemizer | piper-tts 1.8.0, module `piper.phonemize_espeak`, with espeak-ng at commit 724808c built in |
| Recognition | Parakeet TDT 0.6B v3 int8 (`sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8`) and Whisper large-v3-turbo with int8 weights (`sherpa-onnx-whisper-turbo`) |
| Voice activity | Silero VAD v5 (`silero_vad_v5.onnx`) |
| Voices | `vits-piper-nl_BE-nathalie-medium` and `vits-piper-nl_BE-rdh-medium` |

The test text is a list of 14 ordinary Dutch words and a made-up fx word. No course text or recordings were used. The input of the recognisers is the speech of the Piper voices.

## Results

All the required checks passed, in the workflow run of 29 November 2026 on pull request 61 and in a run on a development computer.

The speed was measured on a 10-second clip at 16 kHz: the word list spoken by nathalie, with silence before and after it. Each model was run once to warm up and then three times, and the table has the median. The real time factor is the processing time divided by the length of the audio, so a factor below 1 means faster than the audio plays. The voices were timed on the word list, which is about 8.4 seconds of speech. The models were run on the processor only.

| Model | Task | Runner, 4 processors (s) | Real time factor | Development computer, 2 processors (s) | Real time factor |
|---|---|---|---|---|---|
| Parakeet TDT 0.6B v3 int8 | Recognition of the 10-second clip | 1.53 | 0.15 | 1.02 | 0.10 |
| Whisper large-v3-turbo int8 | Recognition of the 10-second clip | 4.25 | 0.43 | 4.45 | 0.45 |
| Silero VAD v5 | Voice activity in the 10-second clip | 0.09 | 0.009 | 0.11 | 0.011 |
| nl_BE nathalie medium | Synthetic speech of the word list | 0.36 | 0.042 | 0.49 | 0.058 |
| nl_BE rdh medium | Synthetic speech of the word list | 0.32 | 0.038 | 0.38 | 0.045 |

The runner is a GitHub-hosted ubuntu-24.04 runner. Loading a model took 1.4 to 2.7 seconds. The tables, with the transcripts, are on the summary page of each run of the workflow.

| Check | Result |
|---|---|
| Each Dutch word spoken by sherpa-onnx from Piper's phonemes is the same as in Piper, for both voices | Passed: 14 of 14 words, correlation 1.0000 |
| A Dutch word outside the voice's lexicon is spoken through the phonemizer, for both voices | Passed: "huis" adds 0.37 s after the lexicon word |
| The words are heard by Parakeet or Whisper (at least 70%) | Passed: 12 of 14 for each voice on the runner |
| Silero VAD finds the speech in the clip, and none in faint noise | Passed |
| sherpa-onnx alone, without a lexicon or phonemes, says nothing (not required) | Confirmed |
| sherpa-onnx's own lexicon reading skips a word that is not in the lexicon (not required) | Confirmed |

## What was found

### sherpa-onnx 2.0 has no espeak-ng

espeak-ng and piper-phonemize were taken out of sherpa-onnx in version 2.0.0 (sherpa-onnx pull request 4055). A Piper voice is now spoken from a lexicon file, or from phoneme codepoints that the caller gives in `GenerationConfig.phoneme_codepoints`. With neither, the voice says nothing. With a lexicon, a word that is not in it is skipped, and "OOV word skipped" is written to the log. The voices on the sherpa-onnx release page have no lexicon. So sherpa-onnx alone cannot speak Dutch text with these voices. Both cases were confirmed in the test.

For this reason the speech container has a small text front end (`speech/runtime_test/frontend.py`). A word that is in the voice's lexicon is taken from the lexicon, and the other words go to Piper's espeak-ng phonemizer. The phonemes are given to sherpa-onnx as codepoints. With the random noise of the voice turned off, sherpa-onnx then gives the same waveform as Piper itself for each of the 14 words, with both voices: the same length and a correlation of 1.0000. A word outside a lexicon is spoken through the phonemizer, as in Piper.

### piper_phonemize is now part of piper-tts

The piper-phonemize repository was archived on 10 July 2025, and its README says that Piper development moved to piper1-gpl (Open Home Foundation), whose Python package piper-tts has espeak-ng built in. The last piper_phonemize release (1.1.0, March 2024) has wheels for Python 3.9 to 3.11 only, and the speech image is on Python 3.14 like the other images. The phonemizer was compared on 29 November: piper_phonemize 1.1.0 on Python 3.11 and piper-tts 1.8.0 gave the same phonemes for ten of the Dutch words. piper-tts is GPL-3.0-or-later, which fits the speech container's licence.

piper-tts also installs onnxruntime and flatbuffers, which the phonemizer does not need. sherpa-onnx has its own copy of onnxruntime. In the test, Piper's own voice code is used for the comparison above, so the second copy is used there. In the production service (E09-001), the two packages could be left out, for example with a dependency override in `speech/pyproject.toml`, which saves about 80 MB in the image.

### Speed

All four parts run faster than real time on the processor. Parakeet needs about 1 to 1.5 seconds for 10 seconds of speech, and Whisper about 4.3 seconds, three to four times as long. The voices make about 8 seconds of speech in under half a second, and the VAD needs about a tenth of a second. The numbers changed by up to half between runs and computers, so they show the size of the times and not exact values. The first run of a model after loading is slower and is not in the table, so the service will have to load and warm up its models when it starts.

### Listening check

On the runner, two of the 14 words were missed for each voice: "appelboom" (heard as "appelbom") and "regenjas" for nathalie, and "kikker" and "zeep" (heard as "zee") for rdh. On the development computer, the misses were partly other words, because the voices have random noise in them. The test cannot tell whether a miss is in the voice or in the recognisers, and the voices speak as they do in Piper. Whisper also ran some words of the rdh clip together, such as "fietsgezellig". Before a voice is chosen for the course (E09-001), the product owner should listen to both voices.

## Licences of the models and voices

| Model | Licence of the model | Training data | Notes |
|---|---|---|---|
| Parakeet TDT 0.6B v3 int8 | CC-BY-4.0 (NVIDIA) | | NVIDIA has to be named where the model is used, for example on an About page |
| Whisper large-v3-turbo | MIT (OpenAI) | | |
| Silero VAD v5 | MIT (Silero team) | | |
| nl_BE nathalie medium | MIT (the Piper voices repository, rhasspy/piper-voices) | CC0 (rhasspy/dataset-voice-nathalie) | Fine-tuned from the U.S. English lessac voice. The lessac data is from the Blizzard Challenge 2013, under a licence that does not allow commercial use. Whether that licence covers a voice fine-tuned from a lessac voice is not settled |
| nl_BE rdh medium | MIT (the Piper voices repository) | CC0-1.0 (r-dh/dutch-vl-tts) | Trained from scratch, so no other data is in it |

The licences are also in the last column of `speech/models.txt`. The model files are not in the image.

## Licence of the speech container

The speech container is GPL-3.0-or-later (`speech/LICENSE`), because piper-tts and the espeak-ng built into it are GPL-3.0-or-later. Parselmouth, for pronunciation feedback in a later story, is GPL-3.0-or-later too. The test image has a licence folder at `/usr/share/licenses/franca/`, as in the other images. It has the GPL text, NOTICE, the licence files of the Python packages, the LGPL text for alsa-lib (which is bundled in the sherpa-onnx wheel), and `SOURCE.txt`, the source offer. The source offer names the source of Franca's speech code by commit, and the source of piper-tts, espeak-ng, sherpa-onnx and alsa-lib at the versions in the image. The folder is listed, and these files are checked, in the workflow.

The compiled libraries in sherpa-onnx-core have code from other projects built in, such as onnxruntime and Kaldi's libraries. Their licence texts are not in the wheel. The source offer names them and where their versions are recorded, and their licence texts are a task for the production image (E09-001).

## Decision outcome

sherpa-onnx 2 is the runtime for all four parts: Parakeet, Whisper, Silero VAD and the Piper voices. None of the parts failed, so the plan of 11 November (Parakeet through its own runtime, Piper as its own program) is not kept for any part. Piper's phonemizer is used as a Python module from piper-tts, with the text front end in front of sherpa-onnx, and not as a separate program. The status is "proposed" until the product owner accepts it.

### Consequences

- The speech folder has its own Python project and lockfile (`speech/pyproject.toml`, `speech/uv.lock`), outside the root uv workspace, with the same seven-day rule and wheels-only rule. The lockfile is scanned by OSV-Scanner like the others, and piper-tts is allowed in the dependency review, because it is a package of the speech container only.
- sherpa-onnx is pinned to major version 2. Renovate's pull request for version 3 waits for a review, and this test is run on it again.
- The models are pinned by SHA-256 in `speech/models.txt`. Renovate does not update them. `speech/runtime_test/fetch_models.py` refuses a file that the server dates less than seven days ago, and a person checks the date of a new file before the change is merged.
- `tools/collect_python_licenses.py` can now take the licence files of a package whose wheel has none in `.dist-info` (`--licence-from` and `--licence-file`), for sherpa-onnx-core, onnxruntime and flatbuffers.

## Questions for the product owner

- The nathalie voice is fine-tuned from a voice trained on the lessac data, whose licence does not allow commercial use. Franca is used by one learner and not sold. Should nathalie be used, or rdh only, whose data is CC0?
- Parakeet's licence (CC-BY-4.0) asks for NVIDIA to be named. Is an About page or the licence folder the right place?
