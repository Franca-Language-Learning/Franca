#!/bin/sh
# Copies the licence files of the Go modules that are compiled into a program, for the licence folder of the images.
#
#   tools/collect-go-licenses.sh OUT PROGRAM MAIN
#
# OUT      the folder to write to. Each module's files go to OUT/<module path>@<version>/, the Go standard library's
#          to OUT/go@<Go version>/, and OUT/modules.txt lists the modules.
# PROGRAM  a Go program. Its modules are read with `go version -m`, and a replaced module is taken from its replacement.
# MAIN     the program's own module: a folder with its source, a module@version to download, or - to leave it out
#          (xcaddy builds Caddy from a stand-in main module that has no licence of its own).
#
# The modules are read from the module cache (`go env GOMODCACHE`), where `go build` left them. A module that is not
# there, as for a program copied from another image, is downloaded with `go mod download`, which checks it against
# the Go checksum database. The script fails if a module has no licence file, unless the module is listed in
# GO_LICENCE_STATEMENTS (by default tools/go-licence-statements.txt as copied into the image) with the file in the
# module that has its licence statement. It is a POSIX shell script, because it runs in Debian's and Alpine's Go images.
set -eu

if [ "$#" -ne 3 ]; then
    echo "Usage: $0 OUT PROGRAM MAIN" >&2
    exit 2
fi
out="$1"
program="$2"
main="$3"
statements="${GO_LICENCE_STATEMENTS:-/usr/local/share/franca/go-licence-statements.txt}"
modcache="$(go env GOMODCACHE)"
goroot="$(go env GOROOT)"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
mkdir -p "$out"
: > "$work/missing"

# The module cache writes each capital letter as ! and the small letter (github.com/!burnt!sushi).
escape() {
    printf '%s' "$1" | awk '{ s = ""; for (i = 1; i <= length($0); i++) { c = substr($0, i, 1); if (c ~ /[A-Z]/) s = s "!" tolower(c); else s = s c } printf "%s", s }'
}

# Copies the licence, copying, notice and patents files at the top of folder $1 to folder $2. When there are none, the
# file named for module $4 in the statements list is copied, and $3 is recorded as missing if there is no such file.
copy_licences() {
    copied=0
    for file in "$1"/*; do
        [ -f "$file" ] || continue
        name="$(basename "$file")"
        case "$(printf '%s' "$name" | tr '[:upper:]' '[:lower:]')" in
            licen[cs]e* | copying* | notice* | patents* | copyright* | unlicense*)
                mkdir -p "$2"
                cp "$file" "$2/$name"
                copied=1
                ;;
        esac
    done
    if [ "$copied" -eq 0 ] && [ -n "${4:-}" ] && [ -f "$statements" ]; then
        statement="$(awk -v module="$4" '$1 == module { print $2 }' "$statements")"
        if [ -n "$statement" ] && [ -f "$1/$statement" ]; then
            mkdir -p "$2"
            cp "$1/$statement" "$2/$(basename "$statement")"
            copied=1
        fi
    fi
    if [ "$copied" -eq 0 ]; then
        echo "$3" >> "$work/missing"
    fi
}

# Returns the module's folder in the cache, and downloads the module first if it is not there.
module_folder() {
    folder="$modcache/$(escape "$1")@$(escape "$2")"
    if [ ! -d "$folder" ]; then
        (cd "$work" && GOFLAGS=-mod=mod go mod download "$1@$2") >&2
    fi
    printf '%s' "$folder"
}

# One line for each module: "go <version>", "main <path> <version>" or "dep <path> <version>". A => line replaces the
# dep line before it. A replacement by a local folder has no version and is reported as missing.
go version -m "$program" | awk -F '\t' '
    NR == 1 { sub(/^.*: /, ""); print "go", $0; next }
    $2 == "mod" { print "main", $3, $4 }
    $2 == "dep" { if (pending != "") print pending; pending = "dep " $3 " " $4 }
    $2 == "=>" { pending = "dep " $3 " " ($4 == "" ? "local-folder" : $4) }
    END { if (pending != "") print pending }
' > "$work/modules"

: > "$out/modules.txt.new"
while read -r kind path version; do
    case "$kind" in
        go)
            copy_licences "$goroot" "$out/go@$path" "the Go standard library $path"
            echo "go $path" >> "$out/modules.txt.new"
            ;;
        main)
            case "$main" in
                -) ;;
                *@*)
                    module="${main%@*}"
                    module_version="${main##*@}"
                    copy_licences "$(module_folder "$module" "$module_version")" "$out/$main" "$main"
                    echo "$module $module_version" >> "$out/modules.txt.new"
                    ;;
                *)
                    copy_licences "$main" "$out/$path@source" "$path (source in $main)"
                    echo "$path source" >> "$out/modules.txt.new"
                    ;;
            esac
            ;;
        dep)
            if [ "$version" = "local-folder" ]; then
                echo "$path (replaced by a local folder)" >> "$work/missing"
                continue
            fi
            copy_licences "$(module_folder "$path" "$version")" "$out/$path@$version" "$path $version" "$path"
            echo "$path $version" >> "$out/modules.txt.new"
            ;;
    esac
done < "$work/modules"

# The list is added to, so that several programs can be collected into one folder.
if [ -f "$out/modules.txt" ]; then
    cat "$out/modules.txt" "$out/modules.txt.new" | awk '!seen[$0]++' > "$out/modules.txt.all"
    mv "$out/modules.txt.all" "$out/modules.txt"
    rm "$out/modules.txt.new"
else
    mv "$out/modules.txt.new" "$out/modules.txt"
fi

if [ -s "$work/missing" ]; then
    echo "These modules in $program have no licence file:" >&2
    sed 's/^/  /' "$work/missing" >&2
    exit 1
fi
