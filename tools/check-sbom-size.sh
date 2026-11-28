#!/usr/bin/env bash
# Prints the size of each SBOM and stops when one is over 16 MiB (16,777,216 bytes), the largest SBOM that
# actions/attest-sbom accepts (MAX_SBOM_SIZE_BYTES in actions/attest; docs/verifying-releases.md). In the release workflow the attestation is made after the image is pushed, so the size
# is checked in the build job, before any image is pushed.
#
#   tools/check-sbom-size.sh SBOM...
set -euo pipefail

limit=$((16 * 1024 * 1024))
status=0
for sbom in "$@"; do
    size="$(stat -c %s "$sbom")"
    echo "$sbom: $size bytes"
    if (( size > limit )); then
        echo "::error title=SBOM too large::$sbom has $size bytes, and actions/attest-sbom accepts up to $limit bytes."
        status=1
    fi
done
exit "$status"
