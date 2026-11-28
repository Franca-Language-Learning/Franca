"""Tests for tools/gpl-source-bundle.sh and the steps in the workflows that run it.

The script makes the release attachments for one image: an archive with the source of the image's GPL and LGPL
packages, and a manifest of the files in it. The release workflow attaches them, and the Container bundle job in
ci.yml runs the same script on the images it builds, without attaching anything. The SBOM in these tests is made up and
has no GPL packages, so nothing is downloaded.
"""

from __future__ import annotations

import json
import os
import subprocess
import tarfile
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "tools" / "gpl-source-bundle.sh"
IMAGES = ["app", "caddy", "updater", "backup", "tailscale", "status"]


def workflow(name: str) -> dict[str, Any]:
    loaded: dict[str, Any] = yaml.safe_load((ROOT / ".github" / "workflows" / name).read_text(encoding="utf-8"))
    return loaded


def run_steps(job: dict[str, Any]) -> str:
    return "\n".join(str(step.get("run", "")) for step in job["steps"])


def test_the_script_writes_an_archive_and_a_manifest_named_after_the_image_and_version(tmp_path: Path) -> None:
    sbom = tmp_path / "sbom.spdx.json"
    musl = {
        "name": "musl",
        "licenseDeclared": "MIT",
        "externalRefs": [{"referenceType": "purl", "referenceLocator": "pkg:apk/alpine/musl@1.2.5-r10?arch=x86_64&distro=alpine-3.23.0"}],
    }
    sbom.write_text(json.dumps({"spdxVersion": "SPDX-2.3", "packages": [musl]}), encoding="utf-8")
    out = tmp_path / "out"

    result = subprocess.run(
        ["bash", str(SCRIPT), str(sbom), "caddy", "v0.1.0", str(out)],
        capture_output=True,
        text=True,
        env={"PATH": os.environ["PATH"]},
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert sorted(p.name for p in out.iterdir()) == ["franca-caddy-v0.1.0-gpl-source.manifest.tsv", "franca-caddy-v0.1.0-gpl-source.tar"]
    with tarfile.open(out / "franca-caddy-v0.1.0-gpl-source.tar") as archive:
        assert sorted(archive.getnames()) == [
            "franca-caddy-v0.1.0-gpl-source",
            "franca-caddy-v0.1.0-gpl-source/MANIFEST.tsv",
            "franca-caddy-v0.1.0-gpl-source/packages.json",
        ]
    manifest = (out / "franca-caddy-v0.1.0-gpl-source.manifest.tsv").read_text(encoding="utf-8")
    assert manifest.startswith("# Source of the GPL and LGPL packages in franca-caddy v0.1.0.")


def test_the_script_stops_when_the_sbom_cannot_be_read(tmp_path: Path) -> None:
    sbom = tmp_path / "sbom.spdx.json"
    sbom.write_text("not json", encoding="utf-8")

    result = subprocess.run(
        ["bash", str(SCRIPT), str(sbom), "app", "v0.1.0", str(tmp_path / "out")], capture_output=True, text=True, check=False
    )

    assert result.returncode != 0


def test_the_release_makes_the_source_attachments_for_each_image_before_the_release_is_published() -> None:
    jobs = workflow("release.yml")["jobs"]
    source = jobs["gpl-source"]

    assert source["needs"] == "images"
    assert source["strategy"]["matrix"]["image"] == IMAGES == jobs["images"]["strategy"]["matrix"]["image"]
    assert "tools/gpl-source-bundle.sh" in run_steps(source)
    assert "gpl-source" in jobs["release"]["needs"]
    # The job downloads files from outside GitHub, so it has no write permission and no id-token.
    assert source["permissions"] == {"contents": "read", "packages": "read"}


def test_the_container_bundle_job_runs_the_script_on_the_images_it_builds() -> None:
    job = workflow("ci.yml")["jobs"]["container-bundle"]
    steps = run_steps(job)

    assert "tools/gpl-source-bundle.sh" in steps
    for image in IMAGES:
        assert image in steps
    assert "gh release" not in steps


def test_the_container_bundle_job_tries_the_source_weekly_and_on_pull_requests_that_change_the_scripts() -> None:
    ci = workflow("ci.yml")
    # PyYAML reads the key on: as True.
    assert "schedule" in ci[True]
    steps = {step.get("name", ""): step for step in ci["jobs"]["container-bundle"]["steps"]}
    changes = next(step for name, step in steps.items() if name.startswith("Check whether the GPL source"))
    download = next(step for name, step in steps.items() if name.startswith("Download the source of the GPL"))
    assert "github.event_name == 'schedule'" in download["if"]
    for path in ("list_gpl_packages", "fetch_gpl_sources", "gpl-source-bundle", "release"):
        assert path in changes["run"]
    # Image updates from Renovate are frequent, and a slow or refusing mirror would hold them up, so they are left to
    # the weekly run and the release.
    assert "infra/images" not in changes["run"]
