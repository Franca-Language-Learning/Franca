#!/usr/bin/env bash
# Pulls the images that are named by digest in compose.yaml, in the image files and in the rehearsals, with the retries
# in registry-retry.sh (story E18-011). The Container bundle job runs it before the bundle test, so that the builds and
# the rehearsals find these images on the runner and do not ask the registries for them again. Run from anywhere:
#   infra/tests/pull-images.sh          pulls the images
#   infra/tests/pull-images.sh --list   prints the images and pulls nothing
# Each image is pulled by its digest, and the registry's answer is checked against it by Docker.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.."
# The helper is checked on its own by shellcheck, which is run without -x and does not follow it here.
# shellcheck source=/dev/null
source infra/tests/registry-retry.sh

images="$(grep -ohE '[a-z0-9][a-z0-9./_-]*(:[A-Za-z0-9._-]+)?@sha256:[0-9a-f]{64}' \
    infra/compose.yaml infra/images/*.Dockerfile infra/tests/rehearsal.py infra/tests/rehearse_*.py | sort -u)"
if [[ -z "$images" ]]; then
    echo "No images named by digest were found." >&2
    exit 1
fi
if [[ "${1:-}" == "--list" ]]; then
    echo "$images"
    exit 0
fi
while read -r image; do
    echo "Pulling $image"
    registry_retry docker pull --quiet "$image"
done <<< "$images"
