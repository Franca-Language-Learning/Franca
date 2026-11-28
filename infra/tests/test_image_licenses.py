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


def stage_name(stage: str) -> str | None:
    """The name after AS in a stage's FROM line, or None for a stage without a name."""
    from_line = stage.splitlines()[0].split()
    return from_line[-1] if len(from_line) > 2 and from_line[-2].upper() == "AS" else None


def instructions(stage: str) -> list[str]:
    """The instructions of a stage, with continued lines joined and comment lines left out."""
    joined: list[str] = []
    current = ""
    for line in stage.splitlines():
        if line.lstrip().startswith("#") or not line.strip():
            continue
        current += line.rstrip().removesuffix("\\") + " "
        if not line.rstrip().endswith("\\"):
            joined.append(" ".join(current.split()))
            current = ""
    return joined


# A stage whose files may be copied into a final stage, because the licences of what it builds are collected there:
# Go programs (collect-go-licenses), the app's Python packages (collect_python_licenses.py) or the web client, whose
# build writes THIRD-PARTY-LICENSES.txt.
LICENCE_STEP = re.compile(r"\bcollect-go-licenses /licenses/|\bcollect_python_licenses\.py /licenses/|pnpm --filter @franca/client build")
# A RUN instruction that downloads with curl or wget, or an ADD of an address. HEALTHCHECK commands are not downloads.
DOWNLOAD = re.compile(r"^RUN\b.*\b(?:curl|wget)\b[^;&|]*\bhttps?://|^ADD\s+(?:--\S+\s+)*https?://")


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


@pytest.mark.parametrize("image", published_images())
def test_each_file_copied_into_the_final_stage_from_another_stage_has_its_licences_collected(image: str) -> None:
    """A program copied from another image, or from a stage that does not collect its licences, would have no notices."""
    dockerfile = (IMAGES / f"{image}.Dockerfile").read_text()
    *build_stages, final_stage = stages(dockerfile)
    collecting = {stage_name(stage) for stage in build_stages if LICENCE_STEP.search(stage)}
    for instruction in instructions(final_stage):
        source = re.match(r"COPY\s+(?:--\S+\s+)*--from=(\S+)", instruction)
        if source:
            assert source[1] in collecting, (
                f"{image}.Dockerfile copies files from {source[1]} into its final stage, and their licences are not "
                "collected there. Build the program in a stage that collects its licences."
            )


def uncollected_programs(dockerfile: str) -> list[str]:
    """The programs copied into the final stage from a build stage that has no collect-go-licenses call for them.

    A program is a file copied from /out/ or from a bin folder. Counting Go builds is not enough, because a program made
    with `go install`, or a second program in a stage that collects the licences of another, would not be noticed.
    """
    *build_stages, final_stage = stages(dockerfile)
    by_name = {stage_name(stage): "\n".join(instructions(stage)) for stage in build_stages}
    missing: list[str] = []
    for instruction in instructions(final_stage):
        copy = re.match(r"COPY\s+(?:--\S+\s+)*--from=(\S+)\s+(.*)", instruction)
        if not copy or copy[1] not in by_name:
            continue
        *sources, _destination = copy[2].split()
        for source in sources:
            if not re.match(r"/out/|.*/bin/", source):
                continue
            if not re.search(rf"\bcollect-go-licenses /licenses/\S+ {re.escape(source)}(?:\s|$)", by_name[copy[1]]):
                missing.append(f"{copy[1]}:{source}")
    return missing


@pytest.mark.parametrize("image", published_images())
def test_each_program_copied_into_the_final_stage_has_its_own_licence_step(image: str) -> None:
    missing = uncollected_programs((IMAGES / f"{image}.Dockerfile").read_text())
    assert not missing, f"{image}.Dockerfile copies programs whose licences are not collected: {', '.join(missing)}"


def test_a_second_program_in_a_collecting_stage_is_noticed() -> None:
    dockerfile = (
        "FROM golang AS tools\n"
        "RUN go build -o /out/one ./cmd/one && go install example.com/two@v1.0.0\n"
        "RUN collect-go-licenses /licenses/one /out/one /src/one\n"
        "FROM debian\n"
        "COPY --from=tools /out/one /usr/local/bin/one\n"
        "COPY --from=tools /go/bin/two /usr/local/bin/two\n"
        "COPY --from=tools /licenses/ /usr/share/licenses/franca/\n"
    )

    assert uncollected_programs(dockerfile) == ["tools:/go/bin/two"]


@pytest.mark.parametrize("image", published_images())
def test_nothing_is_downloaded_into_the_final_stage_without_a_licence_step(image: str) -> None:
    final_stage = stages((IMAGES / f"{image}.Dockerfile").read_text())[-1]
    for instruction in instructions(final_stage):
        if DOWNLOAD.search(instruction):
            assert LICENCE_FOLDER in instruction, (
                f"{image}.Dockerfile downloads a file in its final stage, and the same instruction does not put its "
                f"licence in {LICENCE_FOLDER}: {instruction}"
            )


def test_the_updater_image_has_the_docker_command_built_with_its_licences() -> None:
    dockerfile = (IMAGES / "updater.Dockerfile").read_text()
    assert "collect-go-licenses /licenses/docker /out/docker /src/docker-cli" in dockerfile
    assert "COPY --from=tools /out/docker /usr/local/bin/docker" in dockerfile


def test_the_version_stamps_of_the_docker_command_are_read_from_the_checkout() -> None:
    """Renovate updates the tag and the commit of docker/cli, and a version typed into the build flags would be left behind."""
    dockerfile = (IMAGES / "updater.Dockerfile").read_text()
    # Without a pipe, a failed git describe stops the build instead of leaving the version empty.
    assert 'tag="$(git describe --tags --exact-match)"' in dockerfile
    assert "github.com/docker/cli/cli/version.Version=${tag#v}" in dockerfile
    assert "github.com/docker/cli/cli/version.GitCommit=$(git rev-parse --short HEAD)" in dockerfile


@pytest.mark.parametrize("image", published_images())
def test_the_main_module_is_left_out_of_the_go_licences_only_for_caddy(image: str) -> None:
    """xcaddy builds Caddy from a stand-in main module. Any other program's own licence is in its main module."""
    dockerfile = (IMAGES / f"{image}.Dockerfile").read_text()
    for call in re.findall(r"\bcollect-go-licenses (/licenses/\S+ \S+ \S+)", dockerfile):
        out, _program, main = call.split()
        if main == "-":
            assert (image, out) == ("caddy", "/licenses/caddy"), f"{image}.Dockerfile leaves out the main module of {out}"


@pytest.mark.parametrize("image", published_images())
def test_an_alpine_image_has_the_licences_of_its_packages_after_the_last_apk_command(image: str) -> None:
    final_stage = stages((IMAGES / f"{image}.Dockerfile").read_text())[-1]
    steps = instructions(final_stage)
    apk = [index for index, instruction in enumerate(steps) if re.search(r"\bapk (?:add|upgrade)\b", instruction)]
    if not apk:
        pytest.skip(f"{image} is not an Alpine image")
    collection = [index for index, instruction in enumerate(steps) if f"collect-alpine-licenses.sh {LICENCE_FOLDER}alpine" in instruction]
    assert collection, f"{image}.Dockerfile does not collect the licences of its Alpine packages"
    assert collection[-1] > apk[-1], f"{image}.Dockerfile has an apk command after the licences of its packages are collected"


def test_the_bundle_test_checks_the_licence_folder_of_each_published_image() -> None:
    bundle_test = (ROOT / "infra" / "tests" / "test-bundle.sh").read_text()
    block = re.search(r"declare -A licence_lists=\((.*?)\n\)", bundle_test, flags=re.DOTALL)
    assert block, "test-bundle.sh has no licence_lists"
    assert sorted(re.findall(r"\[(\w+)\]=", block[1])) == sorted(published_images())


@pytest.mark.parametrize("image", published_images())
def test_the_list_of_licence_statements_is_copied_with_the_go_script(image: str) -> None:
    dockerfile = (IMAGES / f"{image}.Dockerfile").read_text()
    scripts = dockerfile.count("COPY tools/collect-go-licenses.sh ")
    assert dockerfile.count("COPY tools/go-licence-statements.txt /usr/local/share/franca/") == scripts
