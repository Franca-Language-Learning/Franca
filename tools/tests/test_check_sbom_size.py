"""Tests for tools/check-sbom-size.sh.

actions/attest refuses an SBOM over 16 MiB (16,777,216 bytes), and in the release workflow that step comes after the image is pushed.
The script prints the size of each SBOM and stops when one is over the limit, so that the release stops before any image
is pushed, and the Container bundle job shows a growing SBOM before a release.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "tools" / "check-sbom-size.sh"
# MAX_SBOM_SIZE_BYTES in actions/attest, the action used for the SBOM attestation in the release workflow.
LIMIT = 16 * 1024 * 1024


def run(*paths: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["bash", str(SCRIPT), *map(str, paths)], capture_output=True, text=True, check=False)


def test_the_size_of_each_sbom_is_printed(tmp_path: Path) -> None:
    small = tmp_path / "sbom-app.spdx.json"
    small.write_bytes(b"x" * 1234)

    result = run(small)

    assert result.returncode == 0, result.stderr
    assert f"{small}: 1234 bytes" in result.stdout


def test_an_sbom_over_the_limit_of_attest_sbom_stops_the_script(tmp_path: Path) -> None:
    small = tmp_path / "sbom-caddy.spdx.json"
    small.write_bytes(b"x")
    large = tmp_path / "sbom-app.spdx.json"
    with large.open("wb") as file:
        file.truncate(LIMIT + 1)

    result = run(small, large)

    assert result.returncode == 1
    assert f"::error title=SBOM too large::{large} has {LIMIT + 1} bytes" in result.stdout


def test_an_sbom_at_the_limit_passes(tmp_path: Path) -> None:
    sbom = tmp_path / "sbom-app.spdx.json"
    with sbom.open("wb") as file:
        file.truncate(LIMIT)

    assert run(sbom).returncode == 0


def test_a_missing_sbom_stops_the_script(tmp_path: Path) -> None:
    assert run(tmp_path / "missing.spdx.json").returncode != 0
