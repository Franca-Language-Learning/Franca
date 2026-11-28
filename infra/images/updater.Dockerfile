# The updater (container "updater"), story E01-007. Built from the repository root:
#   docker build -f infra/images/updater.Dockerfile .
# Base images are named by tag and digest, and Renovate updates both. A tag without a digest is reported by
# tools/check_pins.py, and the pipeline fails.

# The published compose and cosign binaries were built with Go 1.27.1 and older versions of the compress library,
# which have known vulnerabilities (GO-2026-6603 and others; GO-2026-6865). They are built here from the same
# releases with Go 1.27.4 and compress 1.20.2. Remove these two builds when the published binaries have these versions.
#
# The docker command is built here from its release too. Docker builds it in GOPATH mode, so the published binary has no
# module information and its modules cannot be read from it for the licence folder. The docker/cli repository has its
# module file as vendor.mod, which is linked as go.mod for a build in module mode from the vendor folder, with the build
# tag and version stamps of Docker's own build (scripts/build/binary and .variables in that repository). The version and
# the short commit in the stamps are read from the checkout, so they match the tag and commit that Renovate updates.
FROM golang:1.27.4-trixie@sha256:430985542100b871e108ccc00e8dcc5eef08ca14ee5825e98ebf563d8ffec4ee AS tools
ENV CGO_ENABLED=0 GOFLAGS=-trimpath
# Each tag is checked against its commit, so a moved tag is noticed.
RUN git clone --quiet --depth 1 --branch v5.8.0 https://github.com/docker/compose /src/compose \
    && cd /src/compose \
    && test "$(git rev-parse HEAD)" = aee88dcde588d9dc7d8d2902f97b6b5502fdb771 \
    && go get github.com/klauspost/compress@v1.20.2 \
    && go build -ldflags "-s -w -X github.com/docker/compose/v5/internal.Version=v5.8.0" -o /out/docker-compose ./cmd
RUN git clone --quiet --depth 1 --branch v3.1.4 https://github.com/sigstore/cosign /src/cosign \
    && cd /src/cosign \
    && test "$(git rev-parse HEAD)" = 0e48502cf5ef34e2e60bbd3617aa19945712f705 \
    && go get github.com/klauspost/compress@v1.20.2 \
    && go build -ldflags "-s -w" -o /out/cosign ./cmd/cosign
RUN git clone --quiet --depth 1 --branch v29.10.0 https://github.com/docker/cli /src/docker-cli \
    && cd /src/docker-cli \
    && test "$(git rev-parse HEAD)" = fdd4b8e5da335e1d0d83d29af5045f57280cd694 \
    && ln -s vendor.mod go.mod && ln -s vendor.sum go.sum \
    && tag="$(git describe --tags --exact-match)" \
    && go build -mod=vendor -tags grpcnotrace -o /out/docker \
        -ldflags "-s -w -X github.com/docker/cli/cli/version.Version=${tag#v} \
            -X github.com/docker/cli/cli/version.GitCommit=$(git rev-parse --short HEAD)" \
        ./cmd/docker \
    && go version -m /out/docker | head -4
COPY tools/collect-go-licenses.sh /usr/local/bin/collect-go-licenses
COPY tools/go-licence-statements.txt /usr/local/share/franca/
# The modules of the docker command are not in the module cache, because it is built from its vendor folder, so they
# are downloaded for their licence files.
RUN collect-go-licenses /licenses/docker-compose /out/docker-compose /src/compose \
    && collect-go-licenses /licenses/cosign /out/cosign /src/cosign \
    && collect-go-licenses /licenses/docker /out/docker /src/docker-cli

FROM python:3.14.10-slim-trixie@sha256:22eafb370920ad8b429e0aec3fff433e0669968519f5d60469d83729c138b28b
ARG FRANCA_VERSION=0.1.0-dev
# Security fixes from Debian that came out after the base image was built are installed here.
RUN apt-get update \
    && apt-get upgrade --yes --no-install-recommends \
    && rm -rf /var/lib/apt/lists/*
COPY --from=tools /out/docker /usr/local/bin/docker
COPY --from=tools /out/docker-compose /usr/local/lib/docker/cli-plugins/docker-compose
COPY --from=tools /out/cosign /usr/local/bin/cosign
# The licence folder, /usr/share/licenses/franca/ (docs/verifying-releases.md), with Franca's files and the licence
# files of the third-party software in this image.
COPY LICENSE NOTICE /usr/share/licenses/franca/
COPY infra/images/licence-folder-README.txt /usr/share/licenses/franca/README.txt
COPY --from=tools /licenses/ /usr/share/licenses/franca/
# /restore-test is shared with the backup and the one-off app container of the monthly restore test, which write
# there as user 10001. A new volume takes the owner of the folder in the image that mounts it first.
RUN useradd --uid 10003 --user-group --no-create-home --shell /usr/sbin/nologin updater \
    && install -d -o updater -g updater /status \
    && install -d -o 10001 -g 10001 -m 775 /restore-test
COPY infra/updater/franca_updater.py /app/franca_updater.py
# The file system is read-only; cosign and docker keep their caches under HOME, which is a temporary folder.
ENV HOME=/tmp \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    FRANCA_VERSION=$FRANCA_VERSION
# The address of the release page with the source of the GPL and LGPL packages in this image
# (docs/verifying-releases.md, "Source of the GPL and LGPL packages").
RUN mkdir -p /usr/share/licenses/franca \
    && printf 'The source of the GPL and LGPL packages in this image is attached to the Franca release %s:\nhttps://github.com/Franca-Language-Learning/Franca/releases/tag/%s\n' \
        "$FRANCA_VERSION" "$FRANCA_VERSION" > /usr/share/licenses/franca/SOURCE.txt
USER 10003:10003
HEALTHCHECK --interval=60s --timeout=5s --retries=3 CMD ["python", "-c", "import os; os.kill(1, 0)"]
CMD ["python", "/app/franca_updater.py"]
