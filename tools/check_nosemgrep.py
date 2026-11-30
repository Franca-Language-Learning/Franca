"""Checks the Semgrep suppression comments in the files that Git tracks (docs/code-scanning.md).

Semgrep accepts a suppression comment with no rule name, and that comment hides the findings of every rule on its line.
It also accepts a comment with rule names and no reason. Here a comment has to name the rules and give a reason after
" - ", for example (with the marker written in full):

    run(command)  # <marker>: dangerous-subprocess-use-audit - a list of arguments, run without a shell

Run from the top of the checkout with python3 -I tools/check_nosemgrep.py. tools/run-semgrep.sh runs it before the scan.
The marker is put together from two parts in this file, so that this file passes the check.

Exit codes: 0 each comment names its rules and gives a reason, 1 a comment does not, 2 git could not list the files.
"""

from __future__ import annotations

import re
import subprocess
import sys

MARKER = "no" + "sem"
# Any word that Semgrep reads as a suppression comment: the short and the long form, in any letter case.
FOUND = re.compile(r"\b" + MARKER + r"(?:grep)?\b", re.IGNORECASE)
# The form that is accepted: the long marker, a colon, one or more rule names separated by commas, " - " and a reason
# of at least ten characters.
ACCEPTED = re.compile(r"\b" + MARKER + r"grep: [\w.-]+(?:, [\w.-]+)* - \S.{9,}")


def problems(path: str, text: str) -> list[str]:
    """One message for each line of the text with a suppression comment that is not in the accepted form."""
    found = []
    for number, line in enumerate(text.splitlines(), start=1):
        if FOUND.search(line) and not ACCEPTED.search(line):
            found.append(
                f"{path}:{number}: a Semgrep suppression comment has to name the rules and give a reason, as in"
                f" '{MARKER}grep: <rule> - <reason>': {line.strip()[:160]}"
            )
    return found


def tracked_files() -> list[str]:
    listed = subprocess.run(["git", "ls-files", "-z"], capture_output=True, check=True)
    return [name for name in listed.stdout.decode("utf-8", "surrogateescape").split("\0") if name]


def main() -> int:
    try:
        names = tracked_files()
    except (OSError, subprocess.CalledProcessError) as error:
        print(f"The tracked files could not be listed: {error}", file=sys.stderr)
        return 2
    found = []
    for name in names:
        try:
            with open(name, "rb") as file:
                text = file.read().decode("utf-8")
        except (OSError, UnicodeDecodeError):
            continue  # a link to a folder, a file deleted in the work tree, or a binary file
        found += problems(name, text)
    for message in found:
        print(message, file=sys.stderr)
    if found:
        return 1
    print("Each Semgrep suppression comment names its rules and gives a reason.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
