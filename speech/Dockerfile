# The test image of the speech container (story E09-011, decision record 0005). It has the speech runtime (sherpa-onnx
# and piper-tts) and the runtime test in runtime_test/, and no models: they are mounted at /models. It is built and run
# by the workflow speech-runtime.yml, from the repository root:
#   docker build -f speech/Dockerfile -t franca/speech-test .
#   docker run --rm --network none --read-only --tmpfs /tmp --cap-drop ALL --security-opt no-new-privileges \
#     --memory=6g --pids-limit=256 -v <models folder>:/models:ro franca/speech-test
# The production speech service is story E09-001. The image is GPL-3.0-or-later, like the folder (speech/LICENSE).
# Base images are named by tag and digest, and Renovate updates both (tools/check_pins.py).

FROM python:3.14.10-slim-trixie@sha256:22eafb370920ad8b429e0aec3fff433e0669968519f5d60469d83729c138b28b AS build
COPY --from=ghcr.io/astral-sh/uv:0.11.32@sha256:df4cae8f3a96d175e2e5f992e597550000edbe78fdc2594d5cd8de1a217f504c /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never UV_PROJECT_ENVIRONMENT=/app/.venv
WORKDIR /src/speech
COPY speech/pyproject.toml speech/uv.lock ./
COPY tools/check-startup-files.sh tools/startup-files-allowed.txt /src/tools/
RUN uv sync --locked --no-dev
# The build stops if a package installs a file that Python would run at start-up (stories E01-004 and E01-013).
RUN /src/tools/check-startup-files.sh /app/.venv
# The licence files of the installed Python packages, for the licence folder. The build stops if a package has none.
# sherpa-onnx-core, onnxruntime and flatbuffers have no licence file in .dist-info (licence-folder-README.txt).
COPY tools/collect_python_licenses.py /src/tools/
RUN site="$(/app/.venv/bin/python -I -c 'import sysconfig; print(sysconfig.get_paths()["purelib"])')" \
    && /app/.venv/bin/python -I /src/tools/collect_python_licenses.py /licenses/python \
        --licence-from sherpa-onnx-core=sherpa-onnx \
        --licence-file "onnxruntime=$site/onnxruntime/LICENSE" \
        --licence-file "onnxruntime=$site/onnxruntime/ThirdPartyNotices.txt" \
        --licence-file flatbuffers=/usr/share/common-licenses/Apache-2.0

FROM python:3.14.10-slim-trixie@sha256:22eafb370920ad8b429e0aec3fff433e0669968519f5d60469d83729c138b28b
ARG FRANCA_COMMIT=unknown
# Security fixes from Debian that came out after the base image was built.
RUN apt-get update \
    && apt-get upgrade --yes --no-install-recommends \
    && rm -rf /var/lib/apt/lists/*
RUN useradd --uid 10001 --user-group --no-create-home --shell /usr/sbin/nologin franca
COPY --from=build /app/.venv /app/.venv
# The licence folder, /usr/share/licenses/franca/, as in the other images (docs/verifying-releases.md), with the GPL
# text of the speech code, the licence files of the Python packages and the source offer.
COPY speech/LICENSE NOTICE /usr/share/licenses/franca/
COPY speech/licence-folder-README.txt /usr/share/licenses/franca/README.txt
COPY speech/source-offer.txt /usr/share/licenses/franca/SOURCE.txt
COPY --from=build /licenses/ /usr/share/licenses/franca/
RUN cp /usr/share/common-licenses/LGPL-2.1 /usr/share/licenses/franca/alsa-lib-LGPL-2.1.txt \
    && printf 'Franca commit: %s\nhttps://github.com/Franca-Language-Learning/Franca/tree/%s/speech\n' \
        "$FRANCA_COMMIT" "$FRANCA_COMMIT" >> /usr/share/licenses/franca/SOURCE.txt
COPY speech/runtime_test /app/runtime_test
ENV PATH=/app/.venv/bin:$PATH \
    PYTHONPATH=/app \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1
USER 10001:10001
WORKDIR /app
ENTRYPOINT ["python", "-m", "runtime_test.measure"]
CMD ["/models"]
