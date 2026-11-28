#!/bin/sh
# Copies the licence files of the installed Alpine packages into a folder, for the licence folder of the Alpine images.
#
#   collect-alpine-licenses.sh OUT
#
# It is run as root in the final stage of an image, after the last apk command, so that the list matches the packages
# in the image. OUT/packages.txt lists the installed packages with the licence named in apk's database. Alpine puts
# licence files in /usr/share/licenses/, mostly in a package's -doc subpackage. The -doc package of each origin
# (source package) is installed for a moment, the folders in /usr/share/licenses/ are copied to OUT/, and the -doc
# packages are removed again with the package index. An origin without a -doc package, or whose -doc package has no
# licence files, is in packages.txt only. The script fails on any apk error other than a missing -doc package.
#
# APK_ROOT and APK_CACHE_DIR are for the tests: the file system root that the database and the licence files are read
# from (by default /), and the folder of the package index (by default /var/cache/apk).
set -eu

if [ "$#" -ne 1 ]; then
    echo "Usage: $0 OUT" >&2
    exit 2
fi
out="$1"
root="${APK_ROOT:-}"
cache="${APK_CACHE_DIR:-/var/cache/apk}"
licences="$root/usr/share/licenses"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
mkdir -p "$out"

# One line for each installed package: name, version, origin and licence. The licence comes last, as it can have spaces.
awk '
    /^P:/ { name = substr($0, 3) }
    /^V:/ { version = substr($0, 3) }
    /^o:/ { origin = substr($0, 3) }
    /^L:/ { licence = substr($0, 3) }
    /^$/ { if (name != "") print name, version, origin, licence; name = version = origin = licence = "" }
    END { if (name != "") print name, version, origin, licence }
' "$root/lib/apk/db/installed" | sort > "$work/packages"

while read -r name version _origin licence; do
    echo "$name $version: $licence"
done < "$work/packages" > "$out/packages.txt"

apk update --quiet >/dev/null
awk '{ print $3 }' "$work/packages" | sort -u > "$work/origins"
: > "$work/added"
while read -r origin; do
    doc="$origin-doc"
    if apk info -e "$doc" < /dev/null >/dev/null 2>&1; then
        continue
    fi
    if apk add --quiet "$doc" < /dev/null >/dev/null 2> "$work/error"; then
        echo "$doc" >> "$work/added"
    elif ! grep -q "no such package" "$work/error"; then
        cat "$work/error" >&2
        exit 1
    fi
done < "$work/origins"

# Franca's own folder is in the same place, and is not copied into itself.
for folder in "$licences"/*; do
    [ -e "$folder" ] || continue
    [ "$(basename "$folder")" = franca ] && continue
    cp -R "$folder" "$out/"
done

if [ -s "$work/added" ]; then
    # shellcheck disable=SC2046 # one package name per line, without spaces
    apk del --quiet $(cat "$work/added") >/dev/null
fi
rm -rf "${cache:?}"/*
