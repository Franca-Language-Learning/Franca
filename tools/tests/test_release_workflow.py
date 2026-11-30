"""Tests for the tag filter and the order of the steps in the publish job of the release workflow, for the checksum file
of the installer package, and for the check commands in docs/verifying-releases.md (audit findings SUPPLY-05 and
SUPPLY-06).

The release workflow is run by a version tag only, so these tests read the workflow file.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "infra" / "updater"))

import franca_updater  # noqa: E402

WORKFLOW = ROOT / ".github" / "workflows" / "release.yml"
DOCS = ROOT / "docs" / "verifying-releases.md"
VERSION_TAG_FILTER = "v[0-9]+.[0-9]+.[0-9]+"
IDENTITY = "https://github.com/Franca-Language-Learning/Franca/.github/workflows/release.yml@refs/tags/<version>"


def release_workflow() -> dict[Any, Any]:
    loaded: dict[Any, Any] = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    return loaded


def publish_steps() -> list[dict[str, Any]]:
    steps: list[dict[str, Any]] = release_workflow()["jobs"]["publish"]["steps"]
    return steps


def step_index(name: str) -> int:
    return next(index for index, step in enumerate(publish_steps()) if step.get("name") == name)


def matches_tag_filter(tag: str) -> bool:
    """GitHub's filter pattern for the tag, read as a regular expression. In the filter, [0-9]+ has the same meaning as
    in a regular expression, and a dot is a dot."""
    return re.fullmatch(VERSION_TAG_FILTER.replace(".", r"\."), tag) is not None


def test_only_version_tags_start_a_release() -> None:
    # PyYAML reads the key on: as True.
    assert release_workflow()[True] == {"push": {"tags": [VERSION_TAG_FILTER]}}


@pytest.mark.parametrize("tag", ["v0.1.0", "v1.10.200", "v0.2.0-rc1", "v0.2.0-rc.1", "v1.2", "v1.2.3.4", "1.2.3", "va.b.c"])
def test_the_tags_that_start_a_release_are_the_tags_the_updater_installs(tag: str) -> None:
    # A release that the updater cannot read as a version would be skipped by the updater, so the workflow is not
    # started for one.
    assert matches_tag_filter(tag) == bool(franca_updater.VERSION_PATTERN.match(tag) and tag.startswith("v"))


def test_the_image_gets_its_version_tag_after_it_is_signed_and_attested() -> None:
    steps = publish_steps()
    tagging = step_index("Add the version tag")

    assert step_index("Push") < step_index("Sign the image") < tagging
    assert step_index("Attach the build provenance") < tagging
    assert step_index("Attach the SBOM") < tagging
    assert tagging < step_index("Record the digest")
    # Before the tag is added, the image is named by its digest only.
    push = steps[step_index("Push")]["run"]
    assert '"docker://$IMAGE@$expected"' in push
    for step in steps[:tagging]:
        assert "$IMAGE:$VERSION" not in str(step.get("run", "")), step.get("name")
    tag_step = steps[tagging]
    # The tag is pushed from the scanned OCI archive, as in the Push step, so the step reads no blob from ghcr.io (a
    # blob read is sent on to pkg-containers.githubusercontent.com). The step checks the digest against the signed one.
    assert 'oci-archive:image-oci.tar "docker://$IMAGE:$VERSION"' in tag_step["run"]
    assert "--dest-authfile" in tag_step["run"]
    assert "--preserve-digests" in tag_step["run"]
    assert '"$tagged" != "$DIGEST"' in tag_step["run"]
    assert "steps.push.outputs.digest" in tag_step["env"]["DIGEST"]
    assert "if" not in tag_step


def test_the_sbom_is_attested_with_actions_attest() -> None:
    # actions/attest-sbom is deprecated and warned so in the v0.1.0 run. It passed the inputs on to actions/attest, with
    # a larger limit for the size of HTTP headers.
    step = publish_steps()[step_index("Attach the SBOM")]
    assert re.fullmatch(r"actions/attest@[0-9a-f]{40}", step["uses"])
    assert step["with"]["sbom-path"] == "sbom-${{ matrix.image }}.spdx.json"
    assert step["with"]["push-to-registry"] is True
    assert step["env"]["NODE_OPTIONS"] == "--max-http-header-size=32768"


@pytest.mark.parametrize("name", ["Attach the build provenance", "Attach the SBOM"])
def test_no_storage_record_is_made_for_the_attestations(name: str) -> None:
    # A storage record needs the artifact-metadata permission, which the publish job does not have. In the v0.1.0 run
    # each attestation step warned that the record could not be made.
    assert publish_steps()[step_index(name)]["with"]["create-storage-record"] is False


def test_the_build_records_are_not_uploaded() -> None:
    # docker/build-push-action uploads a build record as an artifact kept for 90 days unless this is false.
    assert release_workflow()["jobs"]["build"]["env"]["DOCKER_BUILD_RECORD_UPLOAD"] == "false"


@pytest.mark.skipif(shutil.which("bash") is None or shutil.which("sha256sum") is None, reason="needs bash and sha256sum")
def test_the_checksum_file_of_the_installer_package_names_the_file_without_a_folder(tmp_path: Path) -> None:
    # The v0.1.1 checksum file named assets/franca-installer.zip, so sha256sum -c failed in the folder that the owner
    # downloads both files into. The line from the workflow is run on a stand-in package.
    script = release_step("Make the installer package")["run"]
    lines = [line.strip() for line in script.splitlines()]
    (command,) = [line for line in lines if "sha256sum" in line and not line.startswith("#")]
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets" / "franca-installer.zip").write_bytes(b"stand-in package")

    subprocess.run(["bash", "-euo", "pipefail", "-c", command], cwd=tmp_path, check=True)

    line = (tmp_path / "assets" / "franca-installer.zip.sha256").read_text(encoding="utf-8")
    assert re.fullmatch(r"[0-9a-f]{64}  franca-installer\.zip\n", line), line
    check = subprocess.run(["sha256sum", "-c", "franca-installer.zip.sha256"], cwd=tmp_path / "assets", capture_output=True, text=True)
    assert check.returncode == 0, check.stdout + check.stderr


def release_step(name: str) -> dict[str, Any]:
    """A step of the job that makes the GitHub release, by its name."""
    steps: list[dict[str, Any]] = release_workflow()["jobs"]["release"]["steps"]
    return next(step for step in steps if step.get("name") == name)


def doc_commands(program: str, language: str = "sh") -> list[str]:
    """The commands in the docs' code blocks of the language that start with the program, with their continued lines
    joined."""
    text = DOCS.read_text(encoding="utf-8").replace("\\\n", " ")
    blocks = re.findall(rf"```{language}\n(.*?)```", text, flags=re.DOTALL)
    # A code block in a numbered step is indented.
    lines = [line.strip() for block in blocks for line in block.splitlines()]
    return [line for line in lines if line.startswith(program + " ")]


def test_the_signature_check_in_the_docs_names_the_release_workflow_at_the_version_tag() -> None:
    (command,) = doc_commands("cosign verify")
    assert f"--certificate-identity '{IDENTITY}'" in command
    assert "--certificate-oidc-issuer https://token.actions.githubusercontent.com" in command
    assert "regexp" not in command


def test_the_attestation_checks_in_the_docs_name_the_release_workflow_at_the_version_tag() -> None:
    commands = doc_commands("gh attestation verify")
    # The provenance and SBOM of an image, the installer package and the GPL source.
    assert len(commands) == 4
    for command in commands:
        assert f"--cert-identity '{IDENTITY}'" in command, command
        assert "--repo Franca-Language-Learning/Franca" in command, command
        assert "--signer-workflow" not in command, command
    assert sum("--predicate-type https://spdx.dev/Document/v2.3" in command for command in commands) == 1


def test_the_docs_say_what_the_updater_checks() -> None:
    text = DOCS.read_text(encoding="utf-8")
    assert "The updater runs the same checks" not in text
    assert "## What the updater checks" in text


def test_the_docs_name_the_cosign_version_that_finds_the_signatures() -> None:
    # The images are signed with cosign 3, which stores the signature in a format that cosign 2 does not look for.
    text = DOCS.read_text(encoding="utf-8")
    assert "cosign](https://docs.sigstore.dev/cosign/system_config/installation/) 3.0 or later" in text


def test_the_docs_say_what_happens_when_the_newest_release_cannot_be_checked() -> None:
    text = DOCS.read_text(encoding="utf-8")
    assert "Nightly/Update" in text
    assert "marked as a pre-release" in text


def test_the_docs_show_how_to_check_the_installer_package_with_its_checksum_file() -> None:
    # The commands are run in the folder where franca-installer.zip and franca-installer.zip.sha256 were downloaded.
    assert doc_commands("sha256sum") == ["sha256sum -c franca-installer.zip.sha256"]
    (command,) = doc_commands("(Get-FileHash", language="powershell")
    assert "franca-installer.zip -Algorithm SHA256" in command
    assert "Get-Content franca-installer.zip.sha256" in command
