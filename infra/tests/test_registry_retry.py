"""Tests for infra/tests/registry-retry.sh and infra/tests/pull-images.sh (story E18-011).

An image registry can answer toomanyrequests or time out for a short while, and the Container bundle job then failed for
a reason on the registry's side. registry-retry.sh runs a command again after 5, 15 and 45 seconds when its output has
one of those faults, and a command that fails for another reason is not run again. pull-images.sh pulls the images that
the bundle, its image files and the rehearsals name by digest, with those retries, before the bundle test in CI.
"""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path
from typing import Any

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
RETRY = ROOT / "infra" / "tests" / "registry-retry.sh"
PULL = ROOT / "infra" / "tests" / "pull-images.sh"
DIGEST_REFERENCE = re.compile(r"^[a-z0-9][a-z0-9./_-]*(:[A-Za-z0-9._-]+)?@sha256:[0-9a-f]{64}$")


def fake_command(folder: Path, failures: int, message: str, status: int = 1) -> Path:
    """A command that prints message to stderr and exits with status the first failures times it is run, and then
    succeeds. The number of runs is counted in the file runs next to it."""
    script = folder / "fake"
    script.write_text(
        f"""#!/usr/bin/env bash
runs=$(( $(cat "{folder}/runs" 2>/dev/null || echo 0) + 1 ))
echo "$runs" > "{folder}/runs"
if [[ "$runs" -le {failures} ]]; then echo {message!r} >&2; exit {status}; fi
echo "pulled"
""",
        encoding="utf-8",
    )
    script.chmod(0o755)
    return script


def runs(folder: Path) -> int:
    return int((folder / "runs").read_text(encoding="utf-8"))


def retry(*command: str | Path) -> subprocess.CompletedProcess[str]:
    environment = {**os.environ, "REGISTRY_RETRY_DELAYS": "0 0 0"}
    return subprocess.run(["bash", str(RETRY), *map(str, command)], capture_output=True, text=True, check=False, env=environment)


def test_a_command_that_fails_twice_with_toomanyrequests_is_run_again_until_it_succeeds(tmp_path: Path) -> None:
    fake = fake_command(tmp_path, 2, "Error response from daemon: toomanyrequests: retry-after: 449.776µs, allowed: 44000/minute")

    result = retry(fake, "pull", "example")

    assert result.returncode == 0, result.stdout + result.stderr
    assert runs(tmp_path) == 3
    assert "pulled" in result.stdout
    notices = [line for line in result.stderr.splitlines() if line.startswith("registry-retry:")]
    assert len(notices) == 2
    assert "try 2 of 4 in 0 seconds" in notices[0]
    assert "try 3 of 4" in notices[1]
    assert "toomanyrequests" in notices[0]


@pytest.mark.parametrize(
    "message",
    [
        "failed to resolve source metadata: 429 Too Many Requests",
        'Get "https://sum.golang.org/lookup/x": net/http: TLS handshake timeout',
        "dial tcp 1.2.3.4:443: i/o timeout",
        "read tcp 10.1.0.4:5432->1.2.3.4:443: read: connection reset by peer",
        "Head https://registry-1.docker.io/v2/: context deadline exceeded (Client.Timeout exceeded while awaiting headers)",
    ],
)
def test_the_faults_of_a_registry_or_a_download_are_retried(tmp_path: Path, message: str) -> None:
    fake = fake_command(tmp_path, 1, message)

    result = retry(fake)

    assert result.returncode == 0, result.stdout + result.stderr
    assert runs(tmp_path) == 2


def test_a_command_that_fails_for_another_reason_is_not_run_again_and_keeps_its_exit_status(tmp_path: Path) -> None:
    fake = fake_command(tmp_path, 1, "Error response from daemon: manifest unknown", status=3)

    result = retry(fake)

    assert result.returncode == 3
    assert runs(tmp_path) == 1
    assert "manifest unknown" in result.stdout + result.stderr
    assert "registry-retry:" not in result.stderr


def test_a_build_log_with_the_word_timeout_in_a_setting_is_not_a_timeout(tmp_path: Path) -> None:
    # xcaddy prints "exec (timeout=0s)" for each command of a build, so a failed build of the caddy image has the word.
    fake = fake_command(tmp_path, 1, "[INFO] exec (timeout=0s): go build\nundefined: caddy.Module")

    result = retry(fake)

    assert result.returncode == 1
    assert runs(tmp_path) == 1


def test_a_command_is_tried_four_times_and_then_fails_with_its_own_status(tmp_path: Path) -> None:
    fake = fake_command(tmp_path, 10, "toomanyrequests: retry-after: 1s", status=18)

    result = retry(fake)

    assert result.returncode == 18
    assert runs(tmp_path) == 4
    assert "registry-retry: gave up after 4 tries" in result.stderr


def test_the_images_to_pull_are_named_by_digest_and_include_those_of_the_bundle_and_the_rehearsals() -> None:
    listed = subprocess.run(["bash", str(PULL), "--list"], capture_output=True, text=True, check=True, cwd=ROOT).stdout.split()

    assert listed, "pull-images.sh --list printed no images"
    assert all(DIGEST_REFERENCE.match(image) for image in listed), listed
    names = {image.split("@")[0].rsplit(":", 1)[0] for image in listed}
    # The socket proxy is in compose.yaml, Headscale in the rehearsals and golang in the image files.
    assert {"lscr.io/linuxserver/socket-proxy", "headscale/headscale", "golang"} <= names


def test_the_container_bundle_job_pulls_the_images_before_the_bundle_test() -> None:
    workflow: dict[str, Any] = yaml.safe_load((ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8"))
    commands = [step.get("run", "") for step in workflow["jobs"]["container-bundle"]["steps"]]
    pull = next(index for index, command in enumerate(commands) if "infra/tests/pull-images.sh" in command)
    bundle = next(index for index, command in enumerate(commands) if "infra/tests/test-bundle.sh" in command)
    assert pull < bundle
