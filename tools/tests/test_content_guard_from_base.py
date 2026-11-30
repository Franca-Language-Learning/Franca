"""Tests for tools/content-guard-from-base.sh (audit finding SUPPLY-04).

In the pipeline, the content guard is read from the commit under test. A pull request that weakens the guard, removes
values from the fingerprint file or adds to the allowed-media list would pass its own check. The script runs the guard of
the base commit as well: it copies content_guard.py, content-fingerprints.txt and content-guard-allowed-media.txt from
the base commit into a temporary folder and runs that copy with --ci in the same checkout.

In these tests the guard is a stand-in that prints which copy ran, its arguments and the files next to it, and exits
with a code written in it.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "content-guard-from-base.sh"
ZERO = "0" * 40
GUARD_FILES = ["content-fingerprints.txt", "content-guard-allowed-media.txt", "content_guard.py"]


def stand_in_guard(name: str, exit_code: int) -> str:
    return f"""\
import os, sys
here = os.path.dirname(os.path.abspath(__file__))
print("{name} guard ran with", " ".join(sys.argv[1:]))
print("files:", " ".join(sorted(os.listdir(here))))
print("fingerprints:", open(os.path.join(here, "content-fingerprints.txt")).read().strip())
sys.exit({exit_code})
"""


def git(repo: Path, *args: str) -> str:
    environment = {
        "PATH": os.environ["PATH"],
        "HOME": str(repo),
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_AUTHOR_NAME": "Test",
        "GIT_AUTHOR_EMAIL": "test@example.invalid",
        "GIT_COMMITTER_NAME": "Test",
        "GIT_COMMITTER_EMAIL": "test@example.invalid",
    }
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=True, env=environment).stdout.strip()


def commit_guard(repo: Path, name: str, exit_code: int) -> str:
    tools = repo / "tools"
    tools.mkdir(exist_ok=True)
    (tools / "content_guard.py").write_text(stand_in_guard(name, exit_code), encoding="utf-8")
    (tools / "content-fingerprints.txt").write_text(f"{name} values\n", encoding="utf-8")
    (tools / "content-guard-allowed-media.txt").write_text(f"# {name} list\n", encoding="utf-8")
    git(repo, "add", "tools")
    git(repo, "commit", "--quiet", "--message", f"{name} guard")
    return git(repo, "rev-parse", "HEAD")


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    folder = tmp_path / "repo"
    folder.mkdir()
    git(folder, "init", "--quiet", "--initial-branch", "main")
    return folder


def run(repo: Path, base: str, event: str, tmp_path: Path) -> subprocess.CompletedProcess[str]:
    runner_temp = tmp_path / "runner-temp"
    runner_temp.mkdir(exist_ok=True)
    return subprocess.run(
        ["bash", str(SCRIPT), base],
        cwd=repo,
        capture_output=True,
        text=True,
        env={"PATH": os.environ["PATH"], "GITHUB_EVENT_NAME": event, "RUNNER_TEMP": str(runner_temp), "HOME": str(repo)},
    )


@pytest.mark.parametrize("event", ["pull_request", "merge_group", "push"])
def test_the_guard_of_the_base_commit_is_run_with_its_own_lists(repo: Path, tmp_path: Path, event: str) -> None:
    base = commit_guard(repo, "base", exit_code=1)
    commit_guard(repo, "changed", exit_code=0)

    result = run(repo, base, event, tmp_path)

    assert result.returncode == 1, result.stdout + result.stderr
    assert "base guard ran with --ci" in result.stdout
    assert "files: " + " ".join(GUARD_FILES) in result.stdout
    assert "fingerprints: base values" in result.stdout
    assert "changed guard" not in result.stdout


def test_a_passing_base_guard_passes(repo: Path, tmp_path: Path) -> None:
    base = commit_guard(repo, "base", exit_code=0)
    commit_guard(repo, "changed", exit_code=1)

    result = run(repo, base, "pull_request", tmp_path)

    assert result.returncode == 0, result.stdout + result.stderr
    assert "base guard ran with --ci" in result.stdout


def test_the_temporary_copy_is_removed(repo: Path, tmp_path: Path) -> None:
    base = commit_guard(repo, "base", exit_code=0)

    run(repo, base, "pull_request", tmp_path)

    assert list((tmp_path / "runner-temp").iterdir()) == []


@pytest.mark.parametrize("event", ["pull_request", "merge_group"])
@pytest.mark.parametrize("base", ["", ZERO, "1234567890abcdef1234567890abcdef12345678"])
def test_a_missing_base_fails_for_pull_requests_and_the_merge_queue(repo: Path, tmp_path: Path, event: str, base: str) -> None:
    commit_guard(repo, "changed", exit_code=0)

    result = run(repo, base, event, tmp_path)

    assert result.returncode == 2
    assert "guard ran" not in result.stdout


@pytest.mark.parametrize("event", ["push", "schedule"])
@pytest.mark.parametrize("base", ["", ZERO, "1234567890abcdef1234567890abcdef12345678"])
def test_a_push_or_weekly_run_without_a_base_is_skipped_with_a_message(repo: Path, tmp_path: Path, event: str, base: str) -> None:
    commit_guard(repo, "changed", exit_code=1)

    result = run(repo, base, event, tmp_path)

    assert result.returncode == 0, result.stdout + result.stderr
    assert "guard ran" not in result.stdout
    assert "no base commit" in result.stdout


def test_a_base_commit_without_the_guard_is_an_error(repo: Path, tmp_path: Path) -> None:
    (repo / "README").write_text("no guard yet\n", encoding="utf-8")
    git(repo, "add", "README")
    git(repo, "commit", "--quiet", "--message", "first")
    base = git(repo, "rev-parse", "HEAD")
    commit_guard(repo, "changed", exit_code=0)

    result = run(repo, base, "pull_request", tmp_path)

    assert result.returncode == 2
    assert "could not be read from the base commit" in result.stderr


# --- the step in content-guard.yml that runs the script

WORKFLOW = SCRIPT.parents[1] / ".github" / "workflows" / "content-guard.yml"


def base_guard_step() -> str:
    import yaml

    steps = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))["jobs"]["content-guard"]["steps"]
    [step] = [step for step in steps if "content-guard-from-base.sh" in step.get("run", "")]
    run_text: str = step["run"]
    return run_text


def run_step(repo: Path, base: str, tmp_path: Path) -> subprocess.CompletedProcess[str]:
    runner_temp = tmp_path / "runner-temp"
    runner_temp.mkdir(exist_ok=True)
    return subprocess.run(
        ["bash", "-eo", "pipefail", "-c", base_guard_step()],
        cwd=repo,
        capture_output=True,
        text=True,
        env={
            "PATH": os.environ["PATH"],
            "GITHUB_EVENT_NAME": "pull_request",
            "RUNNER_TEMP": str(runner_temp),
            "HOME": str(repo),
            "BASE": base,
        },
    )


def commit_script(repo: Path, text: str) -> None:
    (repo / "tools").mkdir(exist_ok=True)
    (repo / "tools" / "content-guard-from-base.sh").write_text(text, encoding="utf-8")
    git(repo, "add", "tools")
    git(repo, "commit", "--quiet", "--message", "script")


def test_the_step_runs_the_script_of_the_base_commit(repo: Path, tmp_path: Path) -> None:
    # A pull request that changes the script so that it passes is still checked by the script of the base commit.
    commit_script(repo, SCRIPT.read_text(encoding="utf-8"))
    base = commit_guard(repo, "base", exit_code=1)
    commit_script(repo, "echo weakened script ran\nexit 0\n")

    result = run_step(repo, base, tmp_path)

    assert result.returncode == 1, result.stdout + result.stderr
    assert "base guard ran with --ci" in result.stdout
    assert "weakened" not in result.stdout


def test_the_step_runs_the_script_of_the_checkout_when_the_base_commit_has_none(repo: Path, tmp_path: Path) -> None:
    base = commit_guard(repo, "base", exit_code=1)
    commit_script(repo, SCRIPT.read_text(encoding="utf-8"))

    result = run_step(repo, base, tmp_path)

    assert result.returncode == 1, result.stdout + result.stderr
    assert "base guard ran with --ci" in result.stdout
