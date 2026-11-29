"""Tests for tools/check_harden_runner.py (stories E01-013 and E01-015).

In block mode, a connection from a job to a host that is not in the job's list of allowed endpoints is refused. The
check reports a job with steps and no Harden-Runner step, a Harden-Runner step that is not the first step, a step in
audit mode, and a job in block mode with no list or with a list that is not written as the check expects.

The release workflow is not run by CI, so its lists are also compared here with the hosts that the jobs of the v0.1.0
release connected to (run 46248885204, in audit mode), and with the hosts that a later release can need.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[2]
HARDEN_RUNNER = "step-security/harden-runner@" + "a" * 40
NEWLINE_MESSAGE = (
    "the allowed endpoints are on separate lines (a | block, or a blank or more-indented line in a > block); "
    "write them as a folded block (allowed-endpoints: >) with one endpoint on each line"
)


def load_tool() -> ModuleType:
    spec = importlib.util.spec_from_file_location("check_harden_runner", ROOT / "tools" / "check_harden_runner.py")
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["check_harden_runner"] = module
    spec.loader.exec_module(module)
    return module


check_harden_runner = load_tool()


def workflow(harden_runner_settings: str, name: str = "ci.yml", job: str = "build") -> tuple[str, str]:
    """A workflow file with one job, whose first step is Harden-Runner with the given lines under with:."""
    settings = "".join(f"          {line}\n" for line in harden_runner_settings.splitlines())
    text = f"""\
name: Test
on: push
jobs:
  {job}:
    runs-on: ubuntu-24.04
    steps:
      - uses: {HARDEN_RUNNER}
        with:
{settings}      - run: echo hello
"""
    return name, text


def problems_in(tmp_path: Path, *workflows: tuple[str, str]) -> list[str]:
    folder = tmp_path / ".github" / "workflows"
    folder.mkdir(parents=True, exist_ok=True)
    for name, text in workflows:
        (folder / name).write_text(text, encoding="utf-8")
    return [str(problem) for problem in check_harden_runner.check_repository(tmp_path)]


def test_a_job_in_block_mode_with_a_sorted_list_has_no_problem(tmp_path: Path) -> None:
    settings = "egress-policy: block\nallowed-endpoints: >\n  api.github.com:443\n  deb.debian.org:80\n  github.com:443"

    assert problems_in(tmp_path, workflow(settings)) == []


def test_a_job_in_audit_mode_is_reported(tmp_path: Path) -> None:
    assert problems_in(tmp_path, workflow("egress-policy: audit")) == ["ci.yml, job build: Harden-Runner is in audit mode, not block mode"]


def test_a_job_in_the_release_workflow_in_audit_mode_is_reported(tmp_path: Path) -> None:
    # Until story E01-015, the jobs in release.yml were allowed to stay in audit mode.
    assert problems_in(tmp_path, workflow("egress-policy: audit", name="release.yml")) == [
        "release.yml, job build: Harden-Runner is in audit mode, not block mode"
    ]


def test_a_job_in_block_mode_with_no_endpoints_is_reported(tmp_path: Path) -> None:
    assert problems_in(tmp_path, workflow("egress-policy: block")) == [
        "ci.yml, job build: Harden-Runner is in block mode with no allowed endpoints"
    ]


def test_a_job_in_the_release_workflow_in_block_mode_needs_endpoints_too(tmp_path: Path) -> None:
    assert problems_in(tmp_path, workflow("egress-policy: block", name="release.yml")) == [
        "release.yml, job build: Harden-Runner is in block mode with no allowed endpoints"
    ]


def test_with_no_egress_policy_the_action_is_in_block_mode(tmp_path: Path) -> None:
    # The default of egress-policy in Harden-Runner's action.yml is block.
    assert problems_in(tmp_path, workflow("disable-sudo: true")) == [
        "ci.yml, job build: Harden-Runner is in block mode with no allowed endpoints"
    ]


def test_an_unknown_egress_policy_is_reported(tmp_path: Path) -> None:
    assert problems_in(tmp_path, workflow("egress-policy: Block\nallowed-endpoints: github.com:443")) == [
        "ci.yml, job build: Harden-Runner has egress-policy 'Block', which is neither audit nor block"
    ]


def test_endpoints_on_separate_lines_of_a_literal_block_are_reported(tmp_path: Path) -> None:
    # The agent splits the list at spaces only, so the lines have to be folded into one with >.
    settings = "egress-policy: block\nallowed-endpoints: |\n  api.github.com:443\n  github.com:443"

    assert problems_in(tmp_path, workflow(settings)) == [f"ci.yml, job build: {NEWLINE_MESSAGE}"]


@pytest.mark.parametrize("gap", ["\n", "    "])
def test_a_blank_or_more_indented_line_in_a_folded_block_is_reported(tmp_path: Path, gap: str) -> None:
    # In a > block, a blank line or a line with more indentation is kept as a line break.
    second = "\n  github.com:443" if gap == "\n" else "  " + gap + "github.com:443"
    settings = f"egress-policy: block\nallowed-endpoints: >\n  api.github.com:443\n{second}"

    assert problems_in(tmp_path, workflow(settings)) == [f"ci.yml, job build: {NEWLINE_MESSAGE}"]


@pytest.mark.parametrize("port", ["0", "65536", "99999"])
def test_a_port_outside_1_to_65535_is_reported(tmp_path: Path, port: str) -> None:
    settings = f"egress-policy: block\nallowed-endpoints: github.com:{port}"

    assert problems_in(tmp_path, workflow(settings)) == [
        f"ci.yml, job build: allowed endpoint 'github.com:{port}' has a port outside 1 to 65535"
    ]


def test_an_endpoint_with_no_port_is_reported(tmp_path: Path) -> None:
    settings = "egress-policy: block\nallowed-endpoints: >\n  api.github.com\n  github.com:443"

    assert problems_in(tmp_path, workflow(settings)) == ["ci.yml, job build: allowed endpoint 'api.github.com' is not written as host:port"]


def test_a_wildcard_endpoint_is_accepted(tmp_path: Path) -> None:
    settings = "egress-policy: block\nallowed-endpoints: >\n  *.data.mcr.microsoft.com:443\n  mcr.microsoft.com:443"

    assert problems_in(tmp_path, workflow(settings)) == []


def test_endpoints_out_of_order_are_reported(tmp_path: Path) -> None:
    settings = "egress-policy: block\nallowed-endpoints: >\n  github.com:443\n  api.github.com:443"

    assert problems_in(tmp_path, workflow(settings)) == ["ci.yml, job build: the allowed endpoints are not in alphabetical order"]


def test_an_endpoint_listed_twice_is_reported(tmp_path: Path) -> None:
    settings = "egress-policy: block\nallowed-endpoints: >\n  github.com:443\n  github.com:443"

    assert problems_in(tmp_path, workflow(settings)) == ["ci.yml, job build: allowed endpoint 'github.com:443' is listed twice"]


def test_a_job_with_steps_and_no_harden_runner_step_is_reported(tmp_path: Path) -> None:
    text = """\
on: push
jobs:
  plain:
    runs-on: ubuntu-24.04
    steps:
      - run: echo hello
"""
    assert problems_in(tmp_path, ("other.yml", text)) == ["other.yml, job plain: the job has no Harden-Runner step"]


REUSABLE = """\
on: push
jobs:
  reused:
    uses: example/workflows/.github/workflows/scan.yml@0123456789abcdef0123456789abcdef01234567
"""


def test_a_job_that_calls_a_reusable_workflow_is_reported(tmp_path: Path) -> None:
    # The steps of a reusable workflow run in a job of their own, where no Harden-Runner step can be added.
    assert problems_in(tmp_path, ("other.yml", REUSABLE)) == [
        "other.yml, job reused: the job calls a reusable workflow, which has no Harden-Runner step"
    ]


def test_a_job_on_the_list_of_exceptions_may_call_a_reusable_workflow(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(check_harden_runner, "REUSABLE_WORKFLOW_EXCEPTIONS", {("other.yml", "reused"): "a made-up reason"})

    assert problems_in(tmp_path, ("other.yml", REUSABLE)) == []


def test_an_exception_for_a_job_that_no_longer_calls_a_reusable_workflow_is_reported(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(check_harden_runner, "REUSABLE_WORKFLOW_EXCEPTIONS", {("ci.yml", "build"): "a made-up reason"})

    assert problems_in(tmp_path, workflow("egress-policy: block\nallowed-endpoints: github.com:443")) == [
        "ci.yml, job build: the job is on the list of exceptions for reusable workflows, and it does not call one"
    ]


def test_an_exception_for_a_job_that_was_removed_is_reported(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # An exception for a workflow file that is not in the repository is not reported, so these tests can use other files.
    exceptions = {("other.yml", "removed"): "a made-up reason", ("not-here.yml", "reused"): "a made-up reason"}
    monkeypatch.setattr(check_harden_runner, "REUSABLE_WORKFLOW_EXCEPTIONS", exceptions)

    assert problems_in(tmp_path, ("other.yml", REUSABLE.replace("reused:", "removed-not:"))) == [
        "other.yml, job removed-not: the job calls a reusable workflow, which has no Harden-Runner step",
        "other.yml, job removed: the job is on the list of exceptions for reusable workflows, and it is not in the workflow",
    ]


def test_an_exception_needs_a_reason(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(check_harden_runner, "REUSABLE_WORKFLOW_EXCEPTIONS", {("other.yml", "reused"): " "})

    assert problems_in(tmp_path, ("other.yml", REUSABLE)) == [
        "other.yml, job reused: the job is on the list of exceptions for reusable workflows, and its reason is empty"
    ]


def test_there_are_no_exceptions_in_this_repository() -> None:
    assert check_harden_runner.REUSABLE_WORKFLOW_EXCEPTIONS == {}


def test_a_harden_runner_step_that_is_not_the_first_step_is_reported(tmp_path: Path) -> None:
    text = f"""\
on: push
jobs:
  late:
    runs-on: ubuntu-24.04
    steps:
      - run: curl https://example.org
      - uses: {HARDEN_RUNNER}
        with:
          egress-policy: block
          allowed-endpoints: github.com:443
"""
    assert problems_in(tmp_path, ("ci.yml", text)) == ["ci.yml, job late: Harden-Runner is step 2, not the first step"]


def test_a_second_harden_runner_step_that_is_not_in_block_mode_is_reported(tmp_path: Path) -> None:
    text = f"""\
on: push
jobs:
  twice:
    runs-on: ubuntu-24.04
    steps:
      - uses: {HARDEN_RUNNER}
        with:
          egress-policy: block
          allowed-endpoints: github.com:443
      - uses: {HARDEN_RUNNER}
        with:
          egress-policy: audit
"""
    assert problems_in(tmp_path, ("ci.yml", text)) == ["ci.yml, job twice: Harden-Runner step 2 is in audit mode, not block mode"]


def test_a_step_that_is_not_a_mapping_is_reported_without_a_traceback(tmp_path: Path) -> None:
    text = f"""\
on: push
jobs:
  odd:
    runs-on: ubuntu-24.04
    steps:
      - uses: {HARDEN_RUNNER}
        with:
          egress-policy: block
          allowed-endpoints: github.com:443
      - echo hello
"""
    assert problems_in(tmp_path, ("ci.yml", text)) == ["ci.yml, job odd: step 2 is not a mapping"]


def test_the_problems_of_each_job_are_reported(tmp_path: Path) -> None:
    problems = problems_in(
        tmp_path,
        workflow("egress-policy: audit", name="a.yml", job="first"),
        workflow("egress-policy: block", name="b.yaml", job="second"),
    )

    assert problems == [
        "a.yml, job first: Harden-Runner is in audit mode, not block mode",
        "b.yaml, job second: Harden-Runner is in block mode with no allowed endpoints",
    ]


def test_the_command_exits_with_1_and_lists_the_problems(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    problems_in(tmp_path, workflow("egress-policy: audit"))

    assert check_harden_runner.main(["--root", str(tmp_path)]) == 1
    assert "ci.yml, job build: Harden-Runner is in audit mode, not block mode" in capsys.readouterr().out


def test_the_command_exits_with_0_when_there_is_no_problem(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    problems_in(tmp_path, workflow("egress-policy: block\nallowed-endpoints: github.com:443"))

    assert check_harden_runner.main(["--root", str(tmp_path)]) == 0
    assert "1 job(s) checked, no problems found" in capsys.readouterr().out


def test_the_jobs_in_this_repository_pass() -> None:
    assert [str(problem) for problem in check_harden_runner.check_repository(ROOT)] == []


def test_the_jobs_in_this_repository_are_found() -> None:
    jobs = {(job.workflow, job.job_id) for job in check_harden_runner.harden_runner_jobs(ROOT)}

    assert {
        ("ci.yml", "container-bundle"),
        ("content-guard.yml", "content-guard"),
        ("osv-scanner.yml", "osv-scan"),
        ("release.yml", "build"),
        ("release.yml", "publish"),
    } <= jobs


RELEASE_JOBS = ("build", "pack", "publish", "release")
# The hosts that the jobs connected to in the v0.1.0 release, from the post-run lines of Harden-Runner in each job's
# log. The build list is for the six images together. Hosts that are allowed without being listed are left out. Some
# are on Harden-Runner's fixed list: *.actions.githubusercontent.com and the productionresultssa*.blob.core.windows.net
# storage, and Azure's 168.63.129.16. Others are on the list that Harden-Runner fetches when the job starts, such as
# *.githubapp.com for the runner's own agent, which was called in the build jobs.
RELEASE_V0_1_0_HOSTS = {
    "build": {
        "auth.docker.io:443",
        "deb.debian.org:443",
        "deb.debian.org:80",
        "distfiles.alpinelinux.org:443",
        "dl-cdn.alpinelinux.org:443",
        "docker-images-prod.s3.dualstack.us-east-1.amazonaws.com:443",
        "files.pythonhosted.org:443",
        "ghcr.io:443",
        "github.com:443",
        "gitlab.alpinelinux.org:443",
        "grype.anchore.io:443",
        "pkg-containers.githubusercontent.com:443",
        "production.cloudfront.docker.com:443",
        "proxy.golang.org:443",
        "registry-1.docker.io:443",
        "registry.npmjs.org:443",
        "release-assets.githubusercontent.com:443",
        "storage.googleapis.com:443",
        "sum.golang.org:443",
        "toolbox-data.anchore.io:443",
    },
    "pack": {"github.com:443"},
    "publish": {
        "api.github.com:443",
        "fulcio.sigstore.dev:443",
        "ghcr.io:443",
        "github.com:443",
        "rekor.sigstore.dev:443",
        "release-assets.githubusercontent.com:443",
        "timestamp.sigstore.dev:443",
        "tuf-repo-cdn.sigstore.dev:443",
    },
    "release": {
        "api.github.com:443",
        "fulcio.sigstore.dev:443",
        "ghcr.io:443",
        "github.com:443",
        "rekor.sigstore.dev:443",
        "uploads.github.com:443",
    },
}

# Hosts that the v0.1.0 jobs did not call, and that a later release can need.
RELEASE_LATER_HOSTS = {
    # The GPL source step downloads from it when a source package is no longer on deb.debian.org.
    "build": {"snapshot.debian.org:443"},
    "pack": set(),
    # The yearly Rekor v2 logs, and ghcr.io's blob storage for a layer that is already on ghcr.io.
    "publish": {"*.rekor.sigstore.dev:443", "pkg-containers.githubusercontent.com:443"},
    "release": {"*.rekor.sigstore.dev:443", "pkg-containers.githubusercontent.com:443"},
}


def release_harden_runner_settings() -> dict[str, dict[str, object]]:
    """The settings of the first Harden-Runner step of each job in this repository's release.yml, by job id."""
    jobs = {job.job_id: job for job in check_harden_runner.jobs_with_steps(ROOT) if job.workflow == "release.yml"}
    return {job_id: job.harden_runner_steps()[0][1] for job_id, job in jobs.items() if job.harden_runner_steps()}


def test_each_job_in_the_release_workflow_is_in_block_mode_with_a_list() -> None:
    settings = release_harden_runner_settings()

    assert sorted(settings) == sorted(RELEASE_JOBS)
    for job_id, job_settings in settings.items():
        assert job_settings.get("egress-policy") == "block", job_id
        assert str(job_settings.get("allowed-endpoints") or "").split(), job_id


@pytest.mark.parametrize("job_id", RELEASE_JOBS)
def test_the_release_jobs_allow_the_hosts_that_the_v0_1_0_release_used(job_id: str) -> None:
    allowed = set(str(release_harden_runner_settings()[job_id].get("allowed-endpoints") or "").split())

    assert sorted(RELEASE_V0_1_0_HOSTS[job_id] - allowed) == []


@pytest.mark.parametrize("job_id", RELEASE_JOBS)
def test_the_release_jobs_allow_the_hosts_that_a_later_release_can_need(job_id: str) -> None:
    allowed = set(str(release_harden_runner_settings()[job_id].get("allowed-endpoints") or "").split())

    assert sorted(RELEASE_LATER_HOSTS[job_id] - allowed) == []
