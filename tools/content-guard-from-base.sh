#!/usr/bin/env bash
# Runs the content guard of the base commit on the commits of the current GitHub Actions event (audit finding SUPPLY-04).
#
# The job "Content guard" runs tools/content_guard.py from the commit under test. A change that weakens the guard,
# removes values from content-fingerprints.txt or adds an entry to content-guard-allowed-media.txt would then be checked
# by its own changed files. This script copies those three files from the base commit into a temporary folder and runs
# that copy with --ci, in the same checkout. The guard reads the fingerprints and the allowed-media list from its own
# folder, so the copy uses the base commit's lists. The job runs both guards, and both have to pass.
#
# Usage:  tools/content-guard-from-base.sh <base commit>
#
# For a pull request and the merge queue, the base commit has to be in the checkout. For a push, an empty base, the zero
# ID of a new branch or tag, or a commit that is not in the checkout (after a force push) is skipped with a message.
# The weekly run has no base commit and is skipped in the same way. In those runs the guard of the checked-out commit
# is run on its own, as before.
#
# Exit codes: those of content_guard.py (0 nothing found, 1 something found, 2 the guard could not run), and 2 when the
# base commit or its guard could not be read.

set -euo pipefail

base="${1-}"
event="${GITHUB_EVENT_NAME:-}"
zero=0000000000000000000000000000000000000000

if [ -z "$base" ] || [ "$base" = "$zero" ] || ! git cat-file -e "$base^{commit}" 2>/dev/null; then
    if [ "$event" = pull_request ] || [ "$event" = merge_group ]; then
        echo "The base commit '${base}' is not in this checkout, so the guard of the base commit could not be run." >&2
        exit 2
    fi
    echo "There is no base commit for this ${event:-local} run, so only the guard of the checked-out commit is run."
    exit 0
fi

folder="$(mktemp -d "${RUNNER_TEMP:-${TMPDIR:-/tmp}}/base-guard.XXXXXX")"
trap 'rm -rf "$folder"' EXIT
for file in content_guard.py content-fingerprints.txt content-guard-allowed-media.txt; do
    if ! git show "$base:tools/$file" > "$folder/$file" 2>/dev/null; then
        echo "tools/$file could not be read from the base commit $base." >&2
        exit 2
    fi
done

echo "Checking the new commits with the content guard of the base commit $base."
python3 -I "$folder/content_guard.py" --ci
