#!/bin/sh
# Lists the installed Alpine packages with their licences, for the licence folder of the Alpine images.
#
#   collect-alpine-licenses.sh OUT
#
# It is run in the final stage of an image, after the last apk command, so that the list matches the packages in the
# image. OUT/packages.txt lists the installed packages with the licence named in apk's database. Licence files that
# are installed in /usr/share/licenses/ are copied to OUT/ as well. Most Alpine packages have no licence files, or have
# them in a -doc subpackage, which is not installed. None of the packages in Franca's images has licence files at
# present, so OUT has packages.txt alone. No packages are installed or downloaded.
#
# APK_ROOT is for the tests: the file system root that the database and the licence files are read from (by default /).
set -eu

if [ "$#" -ne 1 ]; then
    echo "Usage: $0 OUT" >&2
    exit 2
fi
out="$1"
root="${APK_ROOT:-}"
licences="$root/usr/share/licenses"
database="$root/lib/apk/db/installed"
mkdir -p "$out"

# The list below is made with a pipe, and sh has no pipefail, so a missing database is checked here.
if [ ! -s "$database" ]; then
    echo "$database is missing or empty, so the installed packages cannot be listed." >&2
    exit 1
fi

# One line for each installed package: name, version and licence. The licence comes last, as it can have spaces.
awk '
    /^P:/ { name = substr($0, 3) }
    /^V:/ { version = substr($0, 3) }
    /^L:/ { licence = substr($0, 3) }
    /^$/ { if (name != "") print name " " version ": " licence; name = version = licence = "" }
    END { if (name != "") print name " " version ": " licence }
' "$database" | sort > "$out/packages.txt"

# Franca's own folder is in the same place, and is not copied into itself.
for folder in "$licences"/*; do
    [ -e "$folder" ] || continue
    [ "$(basename "$folder")" = franca ] && continue
    cp -R "$folder" "$out/"
done
