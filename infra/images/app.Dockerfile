# The application service (container "app"), story E01-005. Built from the repository root:
#   docker build -f infra/images/app.Dockerfile .
# Base images are named by tag and digest, and Renovate updates both. A tag without a digest is reported by
# tools/check_pins.py, and the pipeline fails.

FROM python:3.14.10-slim-trixie@sha256:22eafb370920ad8b429e0aec3fff433e0669968519f5d60469d83729c138b28b AS build
COPY --from=ghcr.io/astral-sh/uv:0.11.32@sha256:df4cae8f3a96d175e2e5f992e597550000edbe78fdc2594d5cd8de1a217f504c /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never UV_PROJECT_ENVIRONMENT=/app/.venv
WORKDIR /src
COPY pyproject.toml uv.lock ./
COPY server/pyproject.toml server/
COPY tools/check-startup-files.sh tools/startup-files-allowed.txt tools/
RUN uv sync --locked --no-dev --package franca-server
# The build stops if a package installs a file that Python would run at start-up (stories E01-004 and E01-013).
RUN tools/check-startup-files.sh /app/.venv
# The licence files of the installed Python packages, for the licence folder. The build stops if a package has none.
COPY tools/collect_python_licenses.py tools/
RUN /app/.venv/bin/python -I tools/collect_python_licenses.py /licenses/python

FROM python:3.14.10-slim-trixie@sha256:22eafb370920ad8b429e0aec3fff433e0669968519f5d60469d83729c138b28b
ARG FRANCA_VERSION=0.1.0-dev
# Security fixes from Debian that came out after the base image was built are installed here. The vulnerability scan
# in the pipeline fails on a high or critical finding that has a fix.
RUN apt-get update \
    && apt-get upgrade --yes --no-install-recommends \
    && rm -rf /var/lib/apt/lists/*
RUN useradd --uid 10001 --user-group --no-create-home --shell /usr/sbin/nologin franca \
    && install -d -o franca -g franca /data
COPY --from=build /app/.venv /app/.venv
# The licence folder, /usr/share/licenses/franca/ (docs/verifying-releases.md), with Franca's files and the licence
# files of the third-party software in this image.
COPY LICENSE NOTICE /usr/share/licenses/franca/
COPY infra/images/licence-folder-README.txt /usr/share/licenses/franca/README.txt
COPY --from=build /licenses/ /usr/share/licenses/franca/
COPY server/src /app/src
ENV PATH=/app/.venv/bin:$PATH \
    PYTHONPATH=/app/src \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    FRANCA_VERSION=$FRANCA_VERSION \
    FRANCA_ENVIRONMENT=production \
    FRANCA_DATABASE_PATH=/data/franca.db
# The address of the release page with the source of the GPL and LGPL packages in this image
# (docs/verifying-releases.md, "Source of the GPL and LGPL packages").
RUN mkdir -p /usr/share/licenses/franca \
    && printf 'The source of the GPL and LGPL packages in this image is attached to the Franca release %s:\nhttps://github.com/Franca-Language-Learning/Franca/releases/tag/%s\n' \
        "$FRANCA_VERSION" "$FRANCA_VERSION" > /usr/share/licenses/franca/SOURCE.txt
USER 10001:10001
WORKDIR /app
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health', timeout=4)"]
# The database is brought up to date with the migrations before the service starts. When the updater installs a release,
# it takes a snapshot of the database before this runs, and puts the snapshot back if the new release does not start.
CMD ["sh", "-c", "python -m franca.platform.migrate && exec uvicorn franca.api:create_app --factory --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips '*'"]
