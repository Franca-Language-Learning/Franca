"""Tests for the tag filter and the order of the steps in the publish job of the release workflow, and for the check
commands in docs/verifying-releases.md (audit findings SUPPLY-05 and SUPPLY-06).

The release workflow is run by a version tag only, so these tests read the workflow file.
"""

from __future__ import annotations

import re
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
    assert '"docker://$IMAGE@$DIGEST" "docker://$IMAGE:$VERSION"' in tag_step["run"]
    assert "--preserve-digests" in tag_step["run"]
    assert "steps.push.outputs.digest" in tag_step["env"]["DIGEST"]
    assert "if" not in tag_step


def doc_commands(program: str) -> list[str]:
    """The commands in the docs' code blocks that start with the program, with their continued lines joined."""
    text = DOCS.read_text(encoding="utf-8").replace("\\\n", " ")
    blocks = re.findall(r"```sh\n(.*?)```", text, flags=re.DOTALL)
    return [line for block in blocks for line in block.splitlines() if line.startswith(program + " ")]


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
