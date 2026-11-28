"""Tests for tools/gpl-source-bundle.sh, the steps in the workflows that run it, and the address file in the images.

The script downloads the source of one image's GPL and LGPL packages into a folder, and tools/pack_gpl_sources.py
makes the release attachments from the folders of all the images. The release workflow runs both before an image is
pushed, and the Container bundle job in ci.yml runs them on the images it builds, without attaching anything. The SBOMs
in these tests are made up, so nothing is downloaded.
"""

from __future__ import annotations

import json
import os
import subprocess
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


def run_script(*arguments: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["bash", str(SCRIPT), *arguments], capture_output=True, text=True, env={"PATH": os.environ["PATH"]}, check=False)


def os_package(name: str, purl: str, licence: str = "NOASSERTION") -> dict[str, Any]:
    return {"name": name, "licenseDeclared": licence, "externalRefs": [{"referenceType": "purl", "referenceLocator": purl}]}


def test_the_script_writes_a_folder_named_after_the_image_and_version(tmp_path: Path) -> None:
    sbom = tmp_path / "sbom.spdx.json"
    musl = os_package("musl", "pkg:apk/alpine/musl@1.2.5-r10?arch=x86_64&distro=alpine-3.23.0", "MIT")
    sbom.write_text(json.dumps({"spdxVersion": "SPDX-2.3", "packages": [musl]}), encoding="utf-8")
    out = tmp_path / "out"

    result = run_script(str(sbom), "caddy", "v0.1.0", str(out))

    assert result.returncode == 0, result.stderr
    folder = out / "franca-caddy-v0.1.0-gpl-source"
    assert sorted(p.name for p in folder.iterdir()) == ["MANIFEST.tsv", "packages.json"]
    assert (folder / "MANIFEST.tsv").read_text(encoding="utf-8").startswith("# Source of the GPL and LGPL packages in franca-caddy v0.1.0.")
    assert "alpine 3.23 musl 1.2.5-r10  MIT" in result.stdout


def test_the_script_stops_when_the_sbom_cannot_be_read(tmp_path: Path) -> None:
    sbom = tmp_path / "sbom.spdx.json"
    sbom.write_text("not json", encoding="utf-8")

    assert run_script(str(sbom), "app", "v0.1.0", str(tmp_path / "out")).returncode != 0


def test_the_script_stops_on_a_package_with_no_licence_that_is_not_in_the_reviewed_list(tmp_path: Path) -> None:
    sbom = tmp_path / "sbom.spdx.json"
    sbom.write_text(
        json.dumps({"packages": [os_package("made-up", "pkg:deb/debian/made-up@1.0-1?arch=amd64&distro=debian-13")]}), encoding="utf-8"
    )

    result = run_script(str(sbom), "app", "v0.1.0", str(tmp_path / "out"))

    assert result.returncode != 0
    assert "::warning title=No licence in SBOM::debian made-up NOASSERTION (made-up 1.0-1)" in result.stdout


def test_the_script_and_the_packing_script_make_the_release_attachments(tmp_path: Path) -> None:
    sbom = tmp_path / "sbom.spdx.json"
    sbom.write_text(json.dumps({"packages": []}), encoding="utf-8")
    for image in ("app", "status"):
        assert run_script(str(sbom), image, "v0.1.0", str(tmp_path / "folders")).returncode == 0

    subprocess.run(
        [
            "python3",
            "-I",
            str(ROOT / "tools" / "pack_gpl_sources.py"),
            str(tmp_path / "folders"),
            "--version",
            "v0.1.0",
            "--out",
            str(tmp_path / "assets"),
        ],
        check=True,
        capture_output=True,
    )

    assert sorted(p.name for p in (tmp_path / "assets").iterdir()) == [
        "franca-app-v0.1.0-gpl-source.manifest.tsv",
        "franca-status-v0.1.0-gpl-source.manifest.tsv",
    ]


def steps_by_name(job: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {str(step.get("name", step.get("uses", ""))): step for step in job["steps"]}


def step_names(job: dict[str, Any]) -> list[str]:
    return [str(step.get("name", step.get("uses", ""))) for step in job["steps"]]


def test_no_image_is_pushed_before_all_the_images_and_the_packing_have_passed() -> None:
    """The images are built, scanned and given their source in one job for each image. The pushes are in a later job,
    which needs the packing job, which needs all the build jobs, so a failure in any image leaves nothing on ghcr.io."""
    jobs = workflow("release.yml")["jobs"]

    assert list(jobs) == ["build", "pack", "publish", "release"]
    assert jobs["pack"]["needs"] == "build"
    assert jobs["publish"]["needs"] == "pack"
    assert jobs["release"]["needs"] == "publish"
    # A condition such as always() or !cancelled() would let a later job run after a failed build or pack job.
    for job_id in ("pack", "publish", "release"):
        assert "if" not in jobs[job_id], job_id
        assert all("if" not in step for step in jobs[job_id]["steps"] if "skopeo copy" in str(step.get("run", ""))), job_id
    assert jobs["build"]["strategy"]["matrix"]["image"] == IMAGES == jobs["publish"]["strategy"]["matrix"]["image"]
    for job_id, job in jobs.items():
        pushes = "skopeo copy" in run_steps(job) or any("login-action" in str(step.get("uses", "")) for step in job["steps"])
        assert pushes == (job_id == "publish"), job_id


def test_the_jobs_that_download_from_outside_github_have_read_permission_only() -> None:
    jobs = workflow("release.yml")["jobs"]

    assert jobs["build"]["permissions"] == {"contents": "read"}
    assert jobs["pack"]["permissions"] == {"contents": "read"}
    assert "environment" not in jobs["build"]
    assert "environment" not in jobs["pack"]
    assert "tools/gpl-source-bundle.sh" in run_steps(jobs["build"])
    assert "tools/pack_gpl_sources.py" in run_steps(jobs["pack"])


def test_a_publish_job_is_not_cancelled_between_its_push_and_its_signature() -> None:
    publish = workflow("release.yml")["jobs"]["publish"]
    names = step_names(publish)

    assert publish["strategy"]["fail-fast"] is False
    assert names.index("Push") < names.index("Sign the image") < names.index("Attach the build provenance")


def test_the_pushed_image_is_the_scanned_oci_archive() -> None:
    jobs = workflow("release.yml")["jobs"]
    build, publish = steps_by_name(jobs["build"]), steps_by_name(jobs["publish"])

    assert "type=oci,dest=image-oci.tar" in build["Build"]["with"]["outputs"]
    assert build["Build"]["with"].get("push") in (None, False)
    assert "oci-archive:image-oci.tar" in build["Make the SBOM"]["run"]
    uploads = [step["with"] for step in jobs["build"]["steps"] if "upload-artifact" in str(step.get("uses", ""))]
    assert {"name": "oci-${{ matrix.image }}", "path": "image-oci.tar"}.items() <= next(
        u for u in uploads if u["path"] == "image-oci.tar"
    ).items()
    downloads = [step["with"] for step in jobs["publish"]["steps"] if "download-artifact" in str(step.get("uses", ""))]
    assert {"name": "oci-${{ matrix.image }}"} in downloads
    assert "--preserve-digests" in publish["Push"]["run"]
    for name in ("Sign the image", "Record the digest"):
        assert "steps.push.outputs.digest" in publish[name]["env"]["DIGEST"]
    for name in ("Attach the build provenance", "Attach the SBOM"):
        assert "steps.push.outputs.digest" in publish[name]["with"]["subject-digest"]


def test_the_release_attaches_the_packed_source_and_attests_the_attachments() -> None:
    release = workflow("release.yml")["jobs"]["release"]
    steps = steps_by_name(release)

    downloads = [step["with"] for step in release["steps"] if "download-artifact" in str(step.get("uses", ""))]
    assert {"name": "gpl-attachments", "path": "assets"} in downloads
    attest = next(step for name, step in steps.items() if name.startswith("Attach the build provenance"))
    subjects = attest["with"]["subject-path"].split()
    assert subjects == ["assets/franca-installer.zip", "assets/franca-*-gpl-source-*.tar", "assets/franca-*-gpl-source.manifest.tsv"]


def test_the_container_bundle_job_runs_the_scripts_on_the_images_it_builds() -> None:
    job = workflow("ci.yml")["jobs"]["container-bundle"]
    steps = run_steps(job)

    assert "tools/gpl-source-bundle.sh" in steps
    assert "tools/pack_gpl_sources.py" in steps
    for image in IMAGES:
        assert image in steps
    assert "gh release" not in steps


def test_the_container_bundle_job_tries_the_source_weekly_and_on_pull_requests_that_change_the_scripts() -> None:
    ci = workflow("ci.yml")
    # PyYAML reads the key on: as True.
    assert "schedule" in ci[True]
    # A push to main does not cancel a weekly run that waits in the same group.
    assert "schedule" in ci["concurrency"]["group"]
    steps = {step.get("name", ""): step for step in ci["jobs"]["container-bundle"]["steps"]}
    changes = next(step for name, step in steps.items() if name.startswith("Check whether the GPL source"))
    download = next(step for name, step in steps.items() if name.startswith("Download the source of the GPL"))
    assert "github.event_name == 'schedule'" in download["if"]
    for path in (
        "list_gpl_packages",
        "fetch_gpl_sources",
        "pack_gpl_sources",
        "gpl-source-bundle",
        "gpl_licence_reviewed",
        "release",
        "ci",
    ):
        assert path in changes["run"]
    # Image updates from Renovate are frequent, and a slow or refusing mirror would hold them up, so they are left to
    # the weekly run and the release.
    assert "infra/images" not in changes["run"]


def test_each_image_has_the_address_of_its_release_page() -> None:
    for image in IMAGES:
        text = (ROOT / "infra" / "images" / f"{image}.Dockerfile").read_text(encoding="utf-8")
        final_stage = text[text.rindex("\nFROM ") :]
        assert "ARG FRANCA_VERSION" in final_stage, image
        assert "https://github.com/Franca-Language-Learning/Franca/releases/tag/%s" in final_stage, image
        assert final_stage.index("/usr/share/licenses/franca/SOURCE.txt") < final_stage.index("\nUSER "), image


def test_the_release_warns_when_an_image_cannot_be_pulled_without_signing_in() -> None:
    release = steps_by_name(workflow("release.yml")["jobs"]["release"])
    step = release["Check that the images can be pulled without signing in"]
    run = step["run"]
    # A hanging or failing check does not stop the release.
    assert step["continue-on-error"] is True
    assert step["timeout-minutes"] <= 10
    assert "--command-timeout" in run

    assert "--no-creds" in run
    assert "::warning title=Image not public::" in run
    docs = (ROOT / "docs" / "verifying-releases.md").read_text(encoding="utf-8")
    assert "### Making the images public after the first release" in docs
    assert "Making the images public after the first release" in run


def test_the_sbom_size_is_checked_before_any_image_is_pushed_and_in_the_container_bundle_job() -> None:
    build = steps_by_name(workflow("release.yml")["jobs"]["build"])
    assert "tools/check-sbom-size.sh" in build["Make the SBOM"]["run"]
    ci = steps_by_name(workflow("ci.yml")["jobs"]["container-bundle"])
    download = next(step for name, step in ci.items() if name.startswith("Download the source of the GPL"))
    assert "tools/check-sbom-size.sh" in download["run"]


def test_the_images_are_labelled_with_the_repository_so_that_their_packages_are_connected() -> None:
    build = steps_by_name(workflow("release.yml")["jobs"]["build"])

    assert build["Build"]["with"]["labels"] == "org.opencontainers.image.source=https://github.com/${{ github.repository }}"
