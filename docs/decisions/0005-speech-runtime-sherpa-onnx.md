---
status: accepted
date: 2026-11-29
decision-makers: product owner
---

# sherpa-onnx as the one speech runtime

Accepted by the owner on 29 November 2026.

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

The numbers are from run 46261521592 of the workflow *Speech runtime test* (commit 6c7aa1e on pull request 61, 29 November 2026), on a GitHub-hosted ubuntu-24.04 runner with 4 processors. All the required checks passed. The test was also run on a development computer with 2 processors, with the same check results apart from the listening counts (see "Listening check").

The speed was measured on a 10-second clip at 16 kHz: the word list spoken by nathalie without the voice's random noise, with silence before and after it. Each model was run once to warm up and then three times, and the table has the median. The real time factor is the processing time divided by the length of the audio, so a factor below 1 means faster than the audio plays. The voices were timed on the word list, about 8 seconds of speech, with their random noise, as the service will use them. The models were run on the processor only.

| Model | Task | Runner, 4 processors (s) | Real time factor | Development computer, 2 processors (s) | Real time factor |
|---|---|---|---|---|---|
| Parakeet TDT 0.6B v3 int8 | Recognition of the 10-second clip | 0.86 | 0.086 | 1.02 | 0.10 |
| Whisper large-v3-turbo int8 | Recognition of the 10-second clip | 4.77 | 0.48 | 4.45 | 0.45 |
| Silero VAD v5 | Voice activity in the 10-second clip | 0.08 | 0.008 | 0.11 | 0.011 |
| nl_BE nathalie medium | Synthetic speech of the word list (8.3 s) | 0.44 | 0.053 | 0.49 | 0.058 |
| nl_BE rdh medium | Synthetic speech of the word list (8.0 s) | 0.41 | 0.052 | 0.38 | 0.045 |

Loading a model took 0.8 to 1.5 seconds on the runner. The tables, with the transcripts, are on the summary page of the run.

| Check | Result in run 46261521592 |
|---|---|
| Each Dutch word spoken by sherpa-onnx from Piper's phonemes is the same as in Piper, for both voices | Passed: 14 of 14 words for each voice, correlation 1.0000 |
| A Dutch word outside the voice's lexicon is spoken through the phonemizer, for both voices | Passed: "huis" adds 0.37 s after the lexicon word |
| The words are heard by Parakeet or Whisper (at least 70%) | Passed: nathalie 13 of 14, rdh 12 of 14 |
| Silero VAD finds the speech in the clip (0.99 to 9.01 s; found 1.09 to 9.07 s), and none in faint noise | Passed |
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

All four parts run faster than real time on the processor. Parakeet needs about 1 second for 10 seconds of speech, and Whisper about 4.5 seconds, four to five times as long. The voices make about 8 seconds of speech in under half a second, and the VAD needs less than a tenth of a second. In the runs on pull request 61, the times changed by up to half between runs and computers (Parakeet took between 0.86 and 1.53 seconds on the runner), so they show the size of the times and not exact values. The first run of a model after loading is slower and is not in the table, so the service will have to load and warm up its models when it starts.

### Listening check

In run 46261521592, nathalie had 13 of the 14 words heard, with "regenjas" missed. rdh had 12, with "appelboom" (heard as "appel bom") and "zeep" (heard as "zee") missed. On the development computer, the counts were 12 for nathalie and 13 for rdh. The clip is made without the voice's random noise, so the result is the same on each run on one computer, but the recognisers gave slightly other transcripts on the two processors. From this test, there is no way to tell whether a miss is in the voice or in the recognisers, and the voices speak as they do in Piper. Whisper also ran some words of the rdh clip together, such as "molenzee". In an earlier run, before the clip was made without the noise, rdh had 8 of 14 words heard, which shows how much the random noise changed the result.

## Licences of the models and voices

Franca is a private, non-commercial app, run for a few people. The models are not in Franca's repository or images. `speech/runtime_test/fetch_models.py` downloads them from the sherpa-onnx release page onto the computer that runs Franca. The licences, and what they mean for that use, are in this table. The licences are also in the last column of `speech/models.txt`.

| Model | Licence | Training data | What the licence asks of Franca |
|---|---|---|---|
| Parakeet TDT 0.6B v3 int8 | CC-BY-4.0 (NVIDIA). The int8 ONNX files are an adaptation by the sherpa-onnx project | | The conditions of CC-BY apply when the model is shared. Running it and showing its transcripts to a few users does not share it, so there is no legal duty. The owner decided that NVIDIA is credited anyway (see "Decision outcome"). If the model is ever put in an image or a release, the creator, a link to the licence and a note that it was changed are needed |
| Whisper large-v3-turbo | MIT (OpenAI) | | Nothing while the model is not passed on. If it is put in an image, the copyright line and the MIT text go with it |
| Silero VAD v5 | MIT (Silero team) | | As for Whisper |
| nl_BE rdh medium | MIT (the Piper voices repository, rhasspy/piper-voices) | CC0-1.0 (r-dh/dutch-vl-tts), trained from scratch | As for Whisper. The data has no conditions |
| nl_BE nathalie medium | MIT (the Piper voices repository) | CC0 (rhasspy/dataset-voice-nathalie), fine-tuned from the U.S. English lessac voice | The lessac data is from the Blizzard Challenge 2013, under a licence that does not allow commercial use. Whether that licence reaches a voice fine-tuned from a lessac voice is not settled. Private, non-commercial use fits the restriction either way. Franca has to stay non-commercial while nathalie is used: no sale and no paid service. If that changes, nathalie can no longer be used |

The voice archives also have `espeak-ng-data/` from espeak-ng (GPL-3.0-or-later), which the test does not use, and the rdh archive has two example scripts from sherpa-onnx (Apache-2.0).

## Licence of the speech container

The speech container is GPL-3.0-or-later (`speech/LICENSE`), because piper-tts and the espeak-ng built into it are GPL-3.0-or-later. Parselmouth, for pronunciation feedback in a later story, is GPL-3.0-or-later too. The test image has a licence folder at `/usr/share/licenses/franca/`, as in the other images. It has the GPL text, NOTICE, the licence files of the Python packages, the LGPL text for alsa-lib (which is bundled in the sherpa-onnx wheel), and `SOURCE.txt`, the source offer. The source offer names the source of Franca's speech code by commit, and the source of piper-tts, espeak-ng, sherpa-onnx and alsa-lib at the versions in the image. The folder is listed, and these files are checked, in the workflow.

The compiled libraries in sherpa-onnx-core have code from other projects built in, such as onnxruntime and Kaldi's libraries. Their licence texts are not in the wheel. The source offer names them and where their versions are recorded, and their licence texts are a task for the production image (E09-001).

## Options considered

- The plan of 11 November: Parakeet through its own runtime and Piper as its own program, next to sherpa-onnx. It works, but there would be three runtimes to install, update and call, where sherpa-onnx alone runs all four models. It is the fallback for a part that fails, and none failed.
- sherpa-onnx 1.x (`<2`), which still has espeak-ng built in and speaks Piper voices from text with no front end. The GPL position is the same. It was not chosen, because the last 1.x release was 1.13.8 in September 2026 and the fixes since then are in 2.x, and because a front end is needed in any case for words that are given their own pronunciation in a lexicon.
- Piper's own voice code (`piper.PiperVoice` from piper-tts) for synthetic speech. piper-tts is in the image already, and its waveforms are the same as sherpa-onnx's. It was not chosen, so that one runtime has the models and the threads of all four parts. With sherpa-onnx for the voices, the second onnxruntime that piper-tts brings can be left out, but only when piper-tts's dependencies are overridden (see "piper_phonemize is now part of piper-tts").
- Debian's `libespeak-ng1` with a small binding of Franca's own, in place of piper-tts. This is more code of Franca's own, and the phonemes would have to be checked against Piper's, because Piper's phonemizer splits clauses and handles punctuation in its own way. piper-tts gives Piper's phonemes as they are.

## Decision outcome

sherpa-onnx 2 is the runtime for all four parts: Parakeet, Whisper, Silero VAD and the Piper voices. None of the parts failed, so the plan of 11 November (Parakeet through its own runtime, Piper as its own program) is not kept for any part. Piper's phonemizer is used as a Python module from piper-tts, with the text front end in front of sherpa-onnx, and not as a separate program. The product owner accepted this decision on 29 November 2026, with these decisions on the licences:

- Both voices are kept. Franca is a private, non-commercial app run for a few people, and nathalie may be used while Franca is not sold or offered as a paid service.
- Parakeet is credited in two places. The credit line "Parakeet TDT 0.6B v3 by NVIDIA, CC BY 4.0, https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3, converted to ONNX int8 by the sherpa-onnx project" is in `NOTICE`, which is copied into the licence folder of each image of the installed system. The same credit goes on an About page in the app. That page does not exist yet (see "Open items").

### Consequences

- The speech folder has its own Python project and lockfile (`speech/pyproject.toml`, `speech/uv.lock`), outside the root uv workspace, with the same seven-day rule and wheels-only rule. The lockfile is scanned by OSV-Scanner like the others, and piper-tts is allowed in the dependency review, because it is a package of the speech container only.
- sherpa-onnx is pinned to major version 2. Renovate's pull request for version 3 waits for a review, and this test is run on it again.
- The models are pinned by SHA-256 in `speech/models.txt`. Renovate does not update them. `speech/runtime_test/fetch_models.py` refuses a file that the server dates less than seven days ago, and a person checks the date of a new file before the change is merged.
- `tools/collect_python_licenses.py` can now take the licence files of a package whose wheel has none in `.dist-info` (`--licence-from` and `--licence-file`), for sherpa-onnx-core, onnxruntime and flatbuffers. The collection stops when the versions differ, a named file is empty, or a name is not used.
- Updates of the speech packages are not merged by Renovate on their own (a rule for `speech/**` in `.github/renovate.json`), because *Speech runtime test* is not a required check. A test in `tools/tests/test_speech_packages.py` fails when piper-tts is in the app's lockfile, because its allowance in the dependency review is for the whole repository.

## Open items

- The story that builds the About page in the app adds the Parakeet credit line to it.
- Both voices should be listened to by the product owner before one is chosen for the course (see "Listening check").
- Whisper took more than 4 seconds for a 10-second clip on 4 processors. Story E09-003 asks for under 2 seconds for a 10-second clip on the server. Parakeet fits and Whisper does not. This is an input for E09-002, where the recogniser for each task is chosen.

## For E09-001

- Leave out piper-tts's onnxruntime and flatbuffers, or turn off onnxruntime's telemetry (`onnxruntime.disable_telemetry_events()`). The PyPI onnxruntime has telemetry code, and the job log has a line from it ("Failed to persist telemetry device ID"). The test container has no network.
- Learner and course text goes to espeak-ng, a C library, in the same process. espeak-ng had out-of-bounds bugs on crafted text (CVE-2023-49990 to CVE-2023-49994). Someone has to check that commit 724808c has the fixes. The service needs a maximum text length for the phonemizer, a maximum size and length for audio to recognise, and the container options of the test (no network, no capabilities, a read-only file system, a memory and process limit).
- Put the licence texts of the libraries compiled into sherpa-onnx-core in the image, and attach the source of the GPL and LGPL programs to the release.
