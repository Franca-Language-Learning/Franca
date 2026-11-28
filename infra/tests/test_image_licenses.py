"""Checks of the licence folder in the images that Franca publishes.

The release workflow publishes the images built from infra/images/<name>.Dockerfile. Each of them has a licence folder,
/usr/share/licenses/franca/, with Franca's LICENSE and NOTICE and the licence files of the third-party software that
is built or copied into the image (docs/verifying-releases.md). These tests read the files, so that a new image or a
new Go program without its licences fails before any image is built. test-bundle.sh checks the folder in the built
images.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
IMAGES = ROOT / "infra" / "images"
LICENCE_FOLDER = "/usr/share/licenses/franca/"


def published_images() -> list[str]:
    release = yaml.safe_load((ROOT / ".github" / "workflows" / "release.yml").read_text())
    images: list[str] = release["jobs"]["images"]["strategy"]["matrix"]["image"]
    return images


def stages(dockerfile: str) -> list[str]:
    """The build stages of a Dockerfile, each as the text from its FROM line to the next."""
    return re.split(r"^(?=FROM\s)", dockerfile, flags=re.MULTILINE)[1:]


def test_each_dockerfile_is_published() -> None:
    assert sorted(published_images()) == sorted(p.name.removesuffix(".Dockerfile") for p in IMAGES.glob("*.Dockerfile"))


@pytest.mark.parametrize("image", published_images())
def test_the_image_has_franca_licence_and_notice(image: str) -> None:
    final_stage = stages((IMAGES / f"{image}.Dockerfile").read_text())[-1]
    assert f"COPY LICENSE NOTICE {LICENCE_FOLDER}" in final_stage
    assert f"COPY infra/images/licence-folder-README.txt {LICENCE_FOLDER}README.txt" in final_stage


@pytest.mark.parametrize("image", published_images())
def test_each_go_program_built_for_the_image_has_its_licences_collected(image: str) -> None:
    dockerfile = (IMAGES / f"{image}.Dockerfile").read_text()
    for stage in stages(dockerfile):
        builds = len(re.findall(r"\b(?:go|xcaddy) build\b", stage))
        collections = len(re.findall(r"\bcollect-go-licenses /licenses/", stage))
        assert collections >= builds, f"a Go build in {image}.Dockerfile has no collect-go-licenses after it"
        if builds:
            from_line = stage.splitlines()[0].split()
            assert from_line[-2].upper() == "AS", f"a Go build stage in {image}.Dockerfile has no name"
            assert f"COPY --from={from_line[-1]} /licenses/ {LICENCE_FOLDER}" in dockerfile


def test_the_app_image_has_the_licences_of_its_python_packages() -> None:
    dockerfile = (IMAGES / "app.Dockerfile").read_text()
    assert "/app/.venv/bin/python -I tools/collect_python_licenses.py /licenses/python" in dockerfile
    assert f"COPY --from=build /licenses/ {LICENCE_FOLDER}" in dockerfile


def test_the_caddy_image_has_the_client_licences() -> None:
    dockerfile = (IMAGES / "caddy.Dockerfile").read_text()
    assert f"COPY --from=client /src/client/dist/THIRD-PARTY-LICENSES.txt {LICENCE_FOLDER}client/" in dockerfile


def test_the_updater_image_has_the_docker_cli_licences() -> None:
    dockerfile = (IMAGES / "updater.Dockerfile").read_text()
    assert "collect-go-licenses /licenses/docker /out/docker" in dockerfile


@pytest.mark.parametrize("image", published_images())
def test_the_list_of_licence_statements_is_copied_with_the_go_script(image: str) -> None:
    dockerfile = (IMAGES / f"{image}.Dockerfile").read_text()
    scripts = dockerfile.count("COPY tools/collect-go-licenses.sh ")
    assert dockerfile.count("COPY tools/go-licence-statements.txt /usr/local/share/franca/") == scripts
