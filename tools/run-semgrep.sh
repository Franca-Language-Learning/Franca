#!/usr/bin/env bash
# Scans the code with Semgrep (an M0 gate, audit finding SUPPLY-01). Run from anywhere in the checkout:
#   tools/run-semgrep.sh
# The job "Semgrep" in .github/workflows/ci.yml runs this script, and it can be run on a computer the same way.
#
# Semgrep is installed from tools/semgrep/uv.lock, which pins it and its packages by version and SHA-256. Its
# environment is checked for start-up files before Semgrep is started, as the project's environment is.
#
# Two sets of rules are used:
#   - Franca's own rules in .semgrep/, which are tested first with semgrep --test against the test cases next to them;
#   - the security rules for Python, JavaScript and TypeScript, Dockerfiles and GitHub Actions from the Semgrep
#     registry's repository (github.com/semgrep/semgrep-rules), fetched at the commit below. They are under the
#     Semgrep Rules License v1.0, which allows them to be used for one's own internal purposes and does not allow
#     them to be distributed, so they are kept in ~/.cache/franca and not committed (docs/code-scanning.md).
#
# A finding of any severity fails the script, and so does a suppression comment without the names of its rules and a
# reason (tools/check_nosemgrep.py). Files that are not scanned are listed in .semgrepignore. Semgrep scans the files
# that git tracks. Nothing is sent to Semgrep's servers: metrics and the version check are switched off, and in the
# pipeline Harden-Runner allows GitHub (for the rules and uv), the Python package index and uv's download site only.
#
# Exit codes: 0 no findings, 1 findings or failed rule tests, other codes from uv, git or Semgrep.

set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
root="$(pwd)"

rules_commit=a5ad1714f00c9f7fde980cab0ea1d6dc6d414fd2  # renovate: datasource=git-refs depName=https://github.com/semgrep/semgrep-rules branch=develop
rules_repository=https://github.com/semgrep/semgrep-rules
# The folders of the registry's repository whose security rules are used.
rules_languages=(python javascript typescript dockerfile yaml/github-actions)

# Semgrep checks for a newer version and sends metrics unless these are switched off. The options below do the same
# for the scan, and the variables cover semgrep --version and semgrep --test as well.
export SEMGREP_ENABLE_VERSION_CHECK=0 SEMGREP_SEND_METRICS=off

step() { printf '\n== %s\n' "$1"; }

step "Semgrep"
uv sync --locked --quiet --directory tools/semgrep
tools/check-startup-files.sh tools/semgrep/.venv
semgrep="$root/tools/semgrep/.venv/bin/semgrep"
"$semgrep" --version

step "Rules from the Semgrep registry, commit $rules_commit"
rules="${XDG_CACHE_HOME:-$HOME/.cache}/franca/semgrep-rules-$rules_commit"
# A folder from an earlier run is used again only when it is at the commit and has no changed or added files.
if [ "$(git -C "$rules" rev-parse HEAD 2>/dev/null || true)" != "$rules_commit" ] \
    || [ -n "$(git -C "$rules" status --porcelain --untracked-files=all 2>/dev/null || echo unreadable)" ]; then
    rm -rf "$rules"
    mkdir -p "$rules"
    git -C "$rules" init --quiet
    git -C "$rules" fetch --quiet --depth 1 "$rules_repository" "$rules_commit"
    git -C "$rules" -c advice.detachedHead=false checkout --quiet FETCH_HEAD
fi
test "$(git -C "$rules" rev-parse HEAD)" = "$rules_commit"
configs=(--config .semgrep)
folders=()
for language in "${rules_languages[@]}"; do
    while IFS= read -r folder; do
        folders+=("$folder")
    done < <(find "$rules/$language" -type d -name security | sort)
done
if [ ${#folders[@]} -eq 0 ]; then
    echo "No security rules were found in $rules." >&2
    exit 2
fi
for folder in "${folders[@]}"; do
    configs+=(--config "$folder")
done
echo "${#folders[@]} folders of security rules."

step "Tests of Franca's rules (.semgrep)"
# Semgrep leaves out folders named .semgrep when it looks for tests from the top of the checkout, so the tests are
# run from inside the folder.
(cd .semgrep && "$semgrep" --test --metrics=off --disable-version-check .)

step "Suppression comments"
python3 -I tools/check_nosemgrep.py

step "Scan"
"$semgrep" scan --metrics=off --disable-version-check --error --no-autofix "${configs[@]}" .
