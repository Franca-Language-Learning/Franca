"""Tests of pipeline settings from the whole-app audit (findings SUPPLY-01, SUPPLY-03, SUPPLY-04 and SUPPLY-09).

- Each workflow runs its steps in bash with pipefail, so a failed command on the left of a pipe fails the step.
- The Semgrep job (an M0 gate) runs on pull requests and in the merge queue, with Semgrep pinned by version and hash,
  and with the rules that are fetched from the Semgrep registry pinned by commit.
- Renovate does not merge updates to the actions and images in the release workflow, or to Semgrep, without a person's
  review.
- The job "Content guard" runs the guard of the base commit as well as the guard of the commit under test.
- The weekly run of the job "Content guard" fetches the heads of pull requests before the guard checks every ref.
"""

from __future__ import annotations

import json
import re
import tomllib
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[2]
WORKFLOWS = sorted((ROOT / ".github" / "workflows").glob("*.y*ml"))
RENOVATE = json.loads((ROOT / ".github" / "renovate.json").read_text(encoding="utf-8"))
RUN_SEMGREP = ROOT / "tools" / "run-semgrep.sh"
SEMGREP_PROJECT = ROOT / "tools" / "semgrep"


def load(path: Path) -> dict[Any, Any]:
    loaded: dict[Any, Any] = yaml.safe_load(path.read_text(encoding="utf-8"))
    return loaded


def triggers(workflow: dict[Any, Any]) -> set[str]:
    """The events that start a workflow. PyYAML reads the key on: as True."""
    events = workflow.get("on", workflow.get(True))
    if isinstance(events, str):
        return {events}
    return set(events)


def javascript_regex(pattern: str) -> re.Pattern[str]:
    """A regular expression from renovate.json, with JavaScript's named groups written in Python's form."""
    return re.compile(pattern.replace("(?<", "(?P<"))


def rule_index(description_start: str) -> int:
    for index, rule in enumerate(RENOVATE["packageRules"]):
        if rule.get("description", "").startswith(description_start):
            return index
    raise AssertionError(f"no package rule starts with {description_start!r}")


# --- SUPPLY-09: bash with pipefail


def test_each_workflow_runs_its_steps_in_bash() -> None:
    # A run: step with no shell is run as bash -e {0}, without pipefail. With shell: bash it is run as
    # bash --noprofile --norc -eo pipefail {0}.
    for path in WORKFLOWS:
        assert load(path).get("defaults") == {"run": {"shell": "bash"}}, path.name


def test_no_job_or_step_goes_back_to_sh() -> None:
    for path in WORKFLOWS:
        for job_id, job in load(path)["jobs"].items():
            assert (job.get("defaults") or {}).get("run", {}).get("shell", "bash") == "bash", f"{path.name} {job_id}"
            for step in job.get("steps") or []:
                assert step.get("shell", "bash") in {"bash", "pwsh"}, f"{path.name} {job_id}: {step}"


# --- SUPPLY-01: Semgrep


def semgrep_job() -> dict[Any, Any]:
    job: dict[Any, Any] = load(ROOT / ".github" / "workflows" / "ci.yml")["jobs"]["semgrep"]
    return job


def test_the_semgrep_job_runs_on_pull_requests_and_in_the_merge_queue() -> None:
    assert {"pull_request", "merge_group"} <= triggers(load(ROOT / ".github" / "workflows" / "ci.yml"))
    job = semgrep_job()
    # The check name that the ruleset requires is the job's name.
    assert job["name"] == "Semgrep"
    assert "if" not in job
    assert job["permissions"] == {"contents": "read"}


def test_the_semgrep_job_runs_the_script_with_no_token() -> None:
    steps = semgrep_job()["steps"]
    runs = [step for step in steps if "run" in step]
    assert [step["run"] for step in runs] == ["tools/run-semgrep.sh"]
    assert "env" not in runs[0]


def test_semgrep_is_pinned_by_version_in_its_own_project_with_the_seven_day_rule() -> None:
    project = tomllib.loads((SEMGREP_PROJECT / "pyproject.toml").read_text(encoding="utf-8"))
    assert re.fullmatch(r"semgrep==\d+\.\d+\.\d+", project["project"]["dependencies"][0])
    assert len(project["project"]["dependencies"]) == 1
    assert project["tool"]["uv"]["exclude-newer"] == "7 days"
    assert project["tool"]["uv"]["no-build"] is True


def test_each_locked_semgrep_wheel_has_a_hash() -> None:
    lock = tomllib.loads((SEMGREP_PROJECT / "uv.lock").read_text(encoding="utf-8"))
    packages = [package for package in lock["package"] if package.get("source", {}).get("registry")]
    assert any(package["name"] == "semgrep" for package in packages)
    for package in packages:
        assert package["wheels"], package["name"]
        for wheel in package["wheels"]:
            assert re.fullmatch(r"sha256:[0-9a-f]{64}", wheel["hash"]), package["name"]


def test_the_script_checks_the_semgrep_environment_for_start_up_files_before_semgrep_runs() -> None:
    text = RUN_SEMGREP.read_text(encoding="utf-8")
    sync = text.index("uv sync --locked")
    check = text.index("tools/check-startup-files.sh")
    first_run = text.index('"$semgrep"')
    assert sync < check < first_run


def test_the_script_runs_semgrep_offline_and_fails_on_findings() -> None:
    text = RUN_SEMGREP.read_text(encoding="utf-8")
    for option in ("--metrics=off", "--disable-version-check", "--error", "--config .semgrep"):
        assert option in text
    assert "--test" in text


def test_the_script_checks_the_suppression_comments_before_the_scan() -> None:
    # Semgrep accepts a suppression comment without a rule or a reason, so tools/check_nosemgrep.py is run first.
    text = RUN_SEMGREP.read_text(encoding="utf-8")
    assert text.index("python3 -I tools/check_nosemgrep.py") < text.index('"$semgrep" scan')


def test_the_registry_rules_are_pinned_by_commit_and_renovate_reads_the_pin() -> None:
    text = RUN_SEMGREP.read_text(encoding="utf-8")
    managers = [m for m in RENOVATE["customManagers"] if "/^tools/run-semgrep\\.sh$/" in m.get("managerFilePatterns", [])]
    assert len(managers) == 1
    match = javascript_regex(managers[0]["matchStrings"][0]).search(text)
    assert match is not None
    assert re.fullmatch(r"[0-9a-f]{40}", match["currentDigest"])
    assert match["datasource"] == "git-refs"
    assert match["depName"] == "https://github.com/semgrep/semgrep-rules"


def test_updates_to_semgrep_and_its_rules_are_reviewed() -> None:
    rule = RENOVATE["packageRules"][rule_index("Semgrep and the rules")]
    assert set(rule["matchDepNames"]) == {"semgrep", "https://github.com/semgrep/semgrep-rules"}
    assert rule["automerge"] is False
    assert "needs-review" in rule["addLabels"]


# --- SUPPLY-03: the release workflow


def test_updates_in_the_release_workflow_are_reviewed() -> None:
    index = rule_index("The actions and the BuildKit image in the release workflow")
    rule = RENOVATE["packageRules"][index]
    # The rule names the file only, so that each action and image in it is covered, whatever the type of update.
    assert {key for key in rule if key.startswith("match")} == {"matchFileNames"}
    assert rule["matchFileNames"] == [".github/workflows/release.yml"]
    assert rule["automerge"] is False
    assert "needs-review" in rule["addLabels"]
    # Later rules win, so the rule comes after the rule that merges minor and patch updates, and no later rule
    # merges updates again.
    assert index > rule_index("Minor and patch updates merge themselves")
    assert index > rule_index("GitHub Actions updates are grouped")
    assert all(later.get("automerge") is not True for later in RENOVATE["packageRules"][index + 1 :])


def test_the_buildkit_image_is_read_by_renovate_from_the_release_workflow() -> None:
    text = (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    managers = [m for m in RENOVATE["customManagers"] if "/^\\.github/workflows/.+\\.ya?ml$/" in m.get("managerFilePatterns", [])]
    found = {match["depName"] for manager in managers for match in javascript_regex(manager["matchStrings"][0]).finditer(text)}
    assert "moby/buildkit" in found


# --- SUPPLY-04: the content guard of the base commit


def test_the_guard_job_runs_the_guard_of_the_base_commit_too() -> None:
    steps = load(ROOT / ".github" / "workflows" / "content-guard.yml")["jobs"]["content-guard"]["steps"]
    runs = [step for step in steps if "run" in step and "if" not in step]  # the weekly fetch has an if: and is left out
    assert runs[0]["run"] == "python3 -I tools/content_guard.py --ci"
    base_step = runs[1]
    # The script is read from the base commit when the base commit has it (tests in test_content_guard_from_base.py).
    assert 'git show "$BASE:$script"' in base_step["run"]
    assert base_step["env"]["BASE"] == (
        "${{ github.event.pull_request.base.sha || github.event.merge_group.base_sha || github.event.before }}"
    )
    assert base_step["env"]["FRANCA_FINGERPRINT_KEY"] == "${{ secrets.FRANCA_FINGERPRINT_KEY }}"
    assert "if" not in base_step


# --- the weekly run of the content guard reads the heads of pull requests


def test_the_weekly_guard_run_fetches_the_heads_of_pull_requests_before_the_guard() -> None:
    job = load(ROOT / ".github" / "workflows" / "content-guard.yml")["jobs"]["content-guard"]
    steps = job["steps"]
    names = [step.get("name", step.get("uses", "")) for step in steps]
    fetch_index = next(i for i, step in enumerate(steps) if "refs/pull/*/head" in step.get("run", ""))
    guard_index = next(i for i, step in enumerate(steps) if step.get("run") == "python3 -I tools/content_guard.py --ci")
    assert fetch_index < guard_index, names
    fetch = steps[fetch_index]
    assert fetch["if"] == "github.event_name == 'schedule'"
    assert "+refs/pull/*/head:refs/pull/*/head" in fetch["run"]
    # The fetch goes to github.com, which is on the job's list of allowed endpoints in block mode.
    harden = steps[0]["with"]
    assert harden["egress-policy"] == "block"
    assert harden["allowed-endpoints"].split() == ["github.com:443"]
