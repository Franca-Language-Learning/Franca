#!/usr/bin/env bash
# Pulls the images that are named by digest in compose.yaml, in the image files and in the rehearsals, with the retries
# in registry-retry.sh (story E18-011). It is run in the Container bundle job before the bundle test, so the images are
# on the runner when the builds and the rehearsals need them, and the registries are not asked for them again. Run from
# anywhere:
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
