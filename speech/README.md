# Speech container

The speech container does speech recognition, voice activity detection and text to speech, using sherpa-onnx with the Parakeet, Whisper, Silero VAD models and Piper voices. The application service calls it over HTTP on the internal network (module `franca.speech_client`).

This folder is licensed under GPL-3.0-or-later (see `LICENSE`), because the Piper voices need Piper's espeak-ng phonemizer (piper_phonemize, now in piper-tts), and espeak-ng is GPL-3.0-or-later. No code outside this folder imports from it. The rest of the app reaches the container over HTTP only.

The container will be built in story E12-001 and later stories.

## Speech runtime test

The test of story E09-011 is in `runtime_test/`, and the decision that came out of it is decision record 0005 (`docs/decisions/0005-speech-runtime-sherpa-onnx.md`). The test runs in the workflow *Speech runtime test* on pull requests that change this folder, and can be started by hand from the Actions tab (Run workflow). The measured speed and the results are on the run's summary page.

To run it on a computer with Python 3.14 and uv, from the repository root:

```sh
python3 -I speech/runtime_test/fetch_models.py ~/franca-speech-models
cd speech
uv run python -m runtime_test.measure ~/franca-speech-models
```

The models take about 1.2 GB to download and 1.8 GB when unpacked. They are listed in `models.txt`, with their licences. The packages of the speech project take about 310 MB, and they are installed by `scripts/check` too (the `speech` part).
