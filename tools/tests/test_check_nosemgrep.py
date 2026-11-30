"""Tests for tools/check_nosemgrep.py, which is run by tools/run-semgrep.sh before the scan.

Semgrep accepts a suppression comment with no rule name and no reason, and such a comment hides the findings of every
rule on its line. The check accepts a comment that names the rules and gives a reason after " - ", and nothing else.
The comment marker is put together from two parts in this file, so that the file itself passes the check.
"""

from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest

TOOLS = Path(__file__).resolve().parents[1]
ROOT = TOOLS.parent


def load_tool() -> ModuleType:
    spec = importlib.util.spec_from_file_location("check_nosemgrep", TOOLS / "check_nosemgrep.py")
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


check_nosemgrep = load_tool()

MARKER = "no" + "semgrep"
SHORT_MARKER = "no" + "sem"


@pytest.mark.parametrize(
    "line",
    [
        f"    run(command)  # {MARKER}: dangerous-subprocess-use-audit - a list of arguments, run without a shell",
        f"    # {MARKER}: sql-built-from-strings, formatted-sql-query - the table names are constants",
        f"  element.focus(); // {MARKER}: inner-html - the text is a constant in this file",
        f"      - uses: ./.github/actions/setup-pnpm  # {MARKER}: github-actions-mutable-action-tag - an action in this repository",
    ],
)
def test_a_comment_with_rules_and_a_reason_passes(line: str) -> None:
    assert check_nosemgrep.problems("example.py", f"first line\n{line}\n") == []


@pytest.mark.parametrize(
    "comment",
    [
        f"# {MARKER}",
        f"# {SHORT_MARKER}",
        f"# {MARKER.upper()}",
        f"# {MARKER}: dangerous-subprocess-use-audit",
        f"# {MARKER}: dangerous-subprocess-use-audit -",
        f"# {MARKER}: dangerous-subprocess-use-audit - ok",
        f"# {MARKER} - a reason without the name of a rule",
        f"// {SHORT_MARKER}: inner-html",
    ],
)
def test_a_comment_without_rules_or_a_reason_fails(comment: str) -> None:
    found = check_nosemgrep.problems("server/example.py", f"value = 1\nrun(command)  {comment}\n")

    assert len(found) == 1
    assert found[0].startswith("server/example.py:2: ")


def test_a_word_that_only_contains_the_marker_passes() -> None:
    assert check_nosemgrep.problems("notes.txt", f"x{MARKER}y and {SHORT_MARKER}antic\n") == []


def git(repo: Path, *args: str) -> None:
    environment = {"PATH": os.environ["PATH"], "HOME": str(repo), "GIT_CONFIG_NOSYSTEM": "1"}
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, env=environment)


def run_check(repo: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-I", str(TOOLS / "check_nosemgrep.py")],
        cwd=repo,
        capture_output=True,
        text=True,
        env={"PATH": os.environ["PATH"], "HOME": str(repo), "GIT_CONFIG_NOSYSTEM": "1"},
    )


def test_the_check_reads_the_tracked_files_and_fails_on_a_bare_comment(tmp_path: Path) -> None:
    git(tmp_path, "init", "--quiet")
    (tmp_path / "good.py").write_text(f"run(x)  # {MARKER}: rule-a - a reason that a reviewer can judge\n", encoding="utf-8")
    (tmp_path / "bad.py").write_text(f"\n\nrun(x, shell=True)  # {MARKER}\n", encoding="utf-8")
    (tmp_path / "image.png").write_bytes(b"\x89PNG\r\n\x1a\n\xff\xfe" + MARKER.encode())
    (tmp_path / "untracked.py").write_text(f"run(x)  # {MARKER}\n", encoding="utf-8")
    git(tmp_path, "add", "good.py", "bad.py", "image.png")

    result = run_check(tmp_path)

    assert result.returncode == 1, result.stdout + result.stderr
    assert "bad.py:3: " in result.stderr
    assert "good.py" not in result.stderr
    assert "untracked.py" not in result.stderr


def test_the_check_passes_when_each_comment_has_rules_and_a_reason(tmp_path: Path) -> None:
    git(tmp_path, "init", "--quiet")
    (tmp_path / "good.py").write_text(f"run(x)  # {MARKER}: rule-a - a reason that a reviewer can judge\n", encoding="utf-8")
    git(tmp_path, "add", "good.py")

    result = run_check(tmp_path)

    assert result.returncode == 0, result.stdout + result.stderr


def test_the_repository_passes() -> None:
    result = run_check(ROOT)

    assert result.returncode == 0, result.stderr
