# Speech container

- This folder is GPL-3.0-or-later. Do not copy code from here into other folders, and do not import other folders' code here. The app reaches the container over HTTP only. The Dockerfile runs two scripts from `tools/` during the build (the start-up file check and the licence collection); that is not an import.
- The folder has its own Python project and lockfile (`pyproject.toml`, `uv.lock`), kept out of the root uv workspace. Add packages with `uv add` from this folder. Check them with `scripts/check speech` from the root.
- `runtime_test/` is the speech runtime test of story E09-011 (decision record 0005). It is not the production service, which is story E09-001. The tests that need the models are skipped unless `FRANCA_SPEECH_MODELS` names the models folder. The same checks are run in the workflow `speech-runtime.yml`, in the test image built from `Dockerfile`.
- Models are listed in `models.txt`, pinned by SHA-256, with their licence. `runtime_test/fetch_models.py` uses the standard library only and is run with `python3 -I` on the runner's Python, so it is kept to Python 3.10 syntax.
- Test text is made-up fx words, English, or Dutch written for Franca. No text or recordings from the owner's sources (decision record 0007).
