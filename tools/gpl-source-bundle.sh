#!/usr/bin/env bash
# Downloads the source of the GPL and LGPL packages in one image into a folder
# (docs/verifying-releases.md, "Source of the GPL and LGPL packages").
#
#   tools/gpl-source-bundle.sh SBOM IMAGE VERSION OUT [IMAGE_REFERENCE]
#
# SBOM is the image's SBOM in SPDX JSON, as Syft writes it, and IMAGE is the short name (app, caddy, ...). The GPL,
# LGPL and AGPL source packages are listed by tools/list_gpl_packages.py, and their source is downloaded by
# tools/fetch_gpl_sources.py. The folder OUT/franca-IMAGE-VERSION-gpl-source/ is written, with the source folders,
# MANIFEST.tsv and packages.json. tools/pack_gpl_sources.py makes the release attachments from the folders of all the
# images.
#
# With IMAGE_REFERENCE, the image's package database is read, so that a source package missing from the SBOM stops
# the script and the aports commit of each Alpine package is known. The APKBUILDs are then run by the image's own shell.
# Both run in a container with no network and no capabilities. Without IMAGE_REFERENCE, the local sh is used, which is
# for tests only. The script stops when the source of a package cannot be found, and when a package has no licence in
# the SBOM and none in tools/gpl_licence_reviewed.txt.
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
folder="$out/franca-$image-$version-gpl-source"

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
rm -rf "$folder"
mkdir -p "$folder"

sandbox=(docker run --rm --network none --cap-drop ALL --security-opt no-new-privileges --memory=256m --pids-limit=64)
database=()
shell="sh -s"
if [[ -n "$reference" ]]; then
    "${sandbox[@]}" --entrypoint sh "$reference" -c 'cat /var/lib/dpkg/status 2>/dev/null || cat /lib/apk/db/installed' \
        > "$work/package-database"
    database=(--package-database "$work/package-database")
    shell="${sandbox[*]} -i --entrypoint sh $reference -s"
fi

python3 -I "$tools/list_gpl_packages.py" "$sbom" --json "$folder/packages.json" "${database[@]}" \
    --reviewed "$tools/gpl_licence_reviewed.txt" --fail-on-unknown
python3 -I "$tools/fetch_gpl_sources.py" "$folder/packages.json" --out "$folder" --manifest "$folder/MANIFEST.tsv" \
    --title "franca-$image $version" --apkbuild-shell "$shell"
echo "Wrote $folder ($(du -sh "$folder" | cut -f1))."
