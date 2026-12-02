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
        "failed to copy: httpReadSeeker: failed open: unexpected status code https://example.org/v2/x: 429 Too Many Requests",
        '{"errors":[{"code":"TOOMANYREQUESTS","message":"You have reached your pull rate limit."}]}',
        "ERR_PNPM_FETCH_429  GET https://registry.npmjs.org/x: Too Many Requests - 429",
        "ERROR: HTTP error 429 while getting https://files.pythonhosted.org/x.whl",
        'Get "https://sum.golang.org/lookup/x": net/http: TLS handshake timeout',
        "dial tcp 1.2.3.4:443: i/o timeout",
        "dial tcp 1.2.3.4:443: connect: connection timed out",
        "read tcp 10.1.0.4:5432->1.2.3.4:443: read: connection reset by peer",
        "lookup registry-1.docker.io on 127.0.0.53:53: read udp 127.0.0.1:4->127.0.0.53:53: i/o timeout",
        'Head "https://ghcr.io/v2/x/manifests/1": context deadline exceeded',
        'Get "https://registry-1.docker.io/v2/": net/http: request canceled (Client.Timeout exceeded while awaiting headers)',
        "('Connection aborted.', ConnectionResetError(104, 'Connection reset by peer'))",
        "HTTPSConnectionPool(host='files.pythonhosted.org', port=443): Read timed out.",
        "Could not connect to deb.debian.org:80 (151.101.2.132), connection timed out",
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


@pytest.mark.parametrize(
    "message",
    [
        "FAILED tests/test_limits.py::test_toomanyrequests_gives_status_429 - AssertionError",
        "FAILED tests/test_pull.py::test_err_pnpm_fetch_429_is_retried - AssertionError",
        "app  | GET /api/v1/session status 429 in 3 ms",
        "the health check timed out after 30 seconds",
        "connection timed out",
        "connection reset by peer",
        "context deadline exceeded",
        "waiting for the database: i/o timeout",
        "1 error: build 429 failed",
    ],
)
def test_a_line_that_only_has_the_words_of_a_fault_is_not_retried(tmp_path: Path, message: str) -> None:
    fake = fake_command(tmp_path, 1, message)

    result = retry(fake)

    assert result.returncode == 1
    assert runs(tmp_path) == 1
    assert message in result.stdout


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


def test_the_waits_between_tries_are_5_15_and_45_seconds(tmp_path: Path) -> None:
    # A stand-in for sleep writes down each wait, so the test does not wait 65 seconds.
    bin_folder = tmp_path / "bin"
    bin_folder.mkdir()
    sleep = bin_folder / "sleep"
    sleep.write_text(f'#!/usr/bin/env bash\necho "$1" >> "{tmp_path}/waits"\n', encoding="utf-8")
    sleep.chmod(0o755)
    fake = fake_command(tmp_path, 10, "toomanyrequests: retry-after: 1s")
    environment = {key: value for key, value in os.environ.items() if key != "REGISTRY_RETRY_DELAYS"}
    environment["PATH"] = f"{bin_folder}{os.pathsep}{environment['PATH']}"

    result = subprocess.run(["bash", str(RETRY), str(fake)], capture_output=True, text=True, check=False, env=environment)

    assert result.returncode == 1
    assert (tmp_path / "waits").read_text(encoding="utf-8").split() == ["5", "15", "45"]


def test_the_output_of_a_command_is_printed_on_each_try(tmp_path: Path) -> None:
    fake = fake_command(tmp_path, 1, "toomanyrequests: retry-after: 1s")

    result = retry(fake)

    assert result.stdout.count("toomanyrequests: retry-after: 1s") == 1
    assert result.stdout.endswith("pulled\n")


def test_the_images_to_pull_are_named_by_digest_and_include_those_of_the_bundle_and_the_rehearsals() -> None:
    listed = subprocess.run(["bash", str(PULL), "--list"], capture_output=True, text=True, check=True, cwd=ROOT).stdout.split()

    assert listed, "pull-images.sh --list printed no images"
    assert all(DIGEST_REFERENCE.match(image) for image in listed), listed
    names = {image.split("@")[0].rsplit(":", 1)[0] for image in listed}
    # The socket proxy is in compose.yaml, Headscale in the rehearsals and golang in the image files.
    assert {"lscr.io/linuxserver/socket-proxy", "headscale/headscale", "golang"} <= names


def images_named_by_digest() -> set[str]:
    """The images named by digest in compose.yaml, the image files and the rehearsals, read without the pattern in
    pull-images.sh."""
    compose = yaml.safe_load((ROOT / "infra" / "compose.yaml").read_text(encoding="utf-8"))
    named = {service["image"] for service in compose["services"].values() if "@sha256:" in service.get("image", "")}
    for dockerfile in (ROOT / "infra" / "images").glob("*.Dockerfile"):
        for line in dockerfile.read_text(encoding="utf-8").splitlines():
            words = line.split()
            if words and words[0] == "FROM":
                named |= {word for word in words[1:] if "@sha256:" in word}
            named |= {word.removeprefix("--from=") for word in words if word.startswith("--from=") and "@sha256:" in word}
    for rehearsal in [ROOT / "infra" / "tests" / "rehearsal.py", *(ROOT / "infra" / "tests").glob("rehearse_*.py")]:
        named |= set(re.findall(r'"([^"\s]+@sha256:[0-9a-f]{64})"', rehearsal.read_text(encoding="utf-8")))
    return named


def test_each_image_named_by_digest_in_the_bundle_files_is_pulled_as_it_is_written() -> None:
    listed = set(subprocess.run(["bash", str(PULL), "--list"], capture_output=True, text=True, check=True, cwd=ROOT).stdout.split())
    named = images_named_by_digest()

    assert named, "no images named by digest were found in the bundle files"
    assert named <= listed, f"not pulled by pull-images.sh: {sorted(named - listed)}"


def test_the_update_rehearsal_pulls_the_socket_proxy_image_with_retries_before_it_starts_the_proxy() -> None:
    # The failures of 2 December were in this pull. In the pipeline the image is on the runner already, from
    # pull-images.sh, and pull_if_missing does not pull it again.
    source = (ROOT / "infra" / "tests" / "rehearse_update.py").read_text(encoding="utf-8")
    pulled = source.index('pull_if_missing(service_image(compose._compose("--profile", "updates"), "socket-proxy"))')
    started = source.index('"--wait-timeout", "60", "socket-proxy"')
    assert pulled < started


def test_the_container_bundle_job_pulls_the_images_before_the_bundle_test() -> None:
    workflow: dict[str, Any] = yaml.safe_load((ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8"))
    commands = [step.get("run", "") for step in workflow["jobs"]["container-bundle"]["steps"]]
    pull = next(index for index, command in enumerate(commands) if "infra/tests/pull-images.sh" in command)
    bundle = next(index for index, command in enumerate(commands) if "infra/tests/test-bundle.sh" in command)
    assert pull < bundle
