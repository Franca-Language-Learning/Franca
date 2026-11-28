#!/usr/bin/env bash
# Makes the release attachments with the source of the GPL and LGPL packages in one image
# (docs/verifying-releases.md, "Source of the GPL and LGPL packages").
#
#   tools/gpl-source-bundle.sh SBOM IMAGE VERSION OUT [IMAGE_REFERENCE]
#
# SBOM is the image's SBOM in SPDX JSON, as Syft writes it, and IMAGE is the short name (app, caddy, ...). The script
# lists the GPL, LGPL and AGPL source packages with tools/list_gpl_packages.py, downloads their exact source with
# tools/fetch_gpl_sources.py, and writes these files to OUT:
#
#   franca-IMAGE-VERSION-gpl-source.tar            a folder with the source files, MANIFEST.tsv and packages.json
#   franca-IMAGE-VERSION-gpl-source.manifest.tsv   the same MANIFEST.tsv
#
# With IMAGE_REFERENCE, an APKBUILD is run by the image's own shell in a container with no network and no
# capabilities. Without it, the local sh is used, which is for tests only. The script stops when the source of a
# package cannot be found.
set -euo pipefail

if [[ "$#" -lt 4 || "$#" -gt 5 ]]; then
    echo "Usage: $0 SBOM IMAGE VERSION OUT [IMAGE_REFERENCE]" >&2
    exit 2
fi
sbom="$1"
image="$2"
version="$3"
out="$4"
reference="${5:-}"
tools="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
name="franca-$image-$version-gpl-source"

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
mkdir -p "$out" "$work/$name"

python3 -I "$tools/list_gpl_packages.py" "$sbom" --json "$work/$name/packages.json"

shell="sh -s"
if [[ -n "$reference" ]]; then
    shell="docker run --rm -i --network none --cap-drop ALL --security-opt no-new-privileges --memory=256m --pids-limit=64 --entrypoint sh $reference -s"
fi
python3 -I "$tools/fetch_gpl_sources.py" "$work/$name/packages.json" --out "$work/$name" --manifest "$work/$name/MANIFEST.tsv" \
    --title "franca-$image $version" --apkbuild-shell "$shell"

tar -C "$work" -cf "$out/$name.tar" "$name"
cp "$work/$name/MANIFEST.tsv" "$out/$name.manifest.tsv"
echo "Wrote $out/$name.tar ($(du -h "$out/$name.tar" | cut -f1)) and $out/$name.manifest.tsv."
