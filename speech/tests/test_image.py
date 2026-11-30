"""Tests of speech/Dockerfile: the test image has the GPL text, the licence files and the source offer (story E09-011).

The built image is checked in the workflow speech-runtime.yml, which lists the licence folder in the job's log.
"""

from __future__ import annotations

import re
from pathlib import Path

SPEECH = Path(__file__).resolve().parents[1]
DOCKERFILE = (SPEECH / "Dockerfile").read_text(encoding="utf-8")
FOLDER = "/usr/share/licenses/franca/"


def final_stage() -> str:
    return re.split(r"^FROM ", DOCKERFILE, flags=re.MULTILINE)[-1]


def test_the_speech_licence_is_the_gpl_version_3() -> None:
    text = (SPEECH / "LICENSE").read_text(encoding="utf-8")

    assert "GNU GENERAL PUBLIC LICENSE" in text
    assert "Version 3, 29 June 2007" in text


def test_the_project_is_licensed_gpl_3_or_later() -> None:
    assert 'license = "GPL-3.0-or-later"' in (SPEECH / "pyproject.toml").read_text(encoding="utf-8")


def test_the_final_stage_copies_the_gpl_text_the_notice_and_the_readme_into_the_licence_folder() -> None:
    stage = final_stage()

    assert f"COPY speech/LICENSE NOTICE {FOLDER}" in stage
    assert f"COPY speech/licence-folder-README.txt {FOLDER}README.txt" in stage


def test_the_final_stage_has_the_source_offer_with_the_commit() -> None:
    stage = final_stage()

    assert f"COPY speech/source-offer.txt {FOLDER}SOURCE.txt" in stage
    assert "FRANCA_COMMIT" in stage


def test_the_source_offer_names_the_gpl_and_lgpl_programs_with_their_source() -> None:
    offer = (SPEECH / "source-offer.txt").read_text(encoding="utf-8")

    for name, address in [
        ("piper-tts 1.8.0", "https://github.com/OHF-Voice/piper1-gpl/tree/v1.8.0"),
        ("espeak-ng", "https://github.com/espeak-ng/espeak-ng/tree/"),
        ("sherpa-onnx and sherpa-onnx-core 2.0.2", "https://github.com/k2-fsa/sherpa-onnx/tree/v2.0.2"),
        ("alsa-lib 1.2.12", "https://www.alsa-project.org/files/pub/lib/alsa-lib-1.2.12.tar.bz2"),
    ]:
        assert name in offer
        assert address in offer


def test_the_source_offer_has_the_versions_in_the_lockfile() -> None:
    lock = (SPEECH / "uv.lock").read_text(encoding="utf-8")
    offer = (SPEECH / "source-offer.txt").read_text(encoding="utf-8")

    for package, in_offer in [("piper-tts", "piper-tts {}"), ("sherpa-onnx", "sherpa-onnx-core {}")]:
        version = re.search(rf'name = "{package}"\nversion = "([^"]+)"', lock)
        assert version, package
        assert in_offer.format(version[1]) in offer


def test_the_python_licence_files_are_collected_and_copied() -> None:
    assert "collect_python_licenses.py /licenses/python" in DOCKERFILE
    assert "--licence-from sherpa-onnx-core=sherpa-onnx" in DOCKERFILE
    assert f"COPY --from=build /licenses/ {FOLDER}" in final_stage()


def test_the_lgpl_text_of_alsa_lib_is_in_the_licence_folder() -> None:
    assert f"/usr/share/common-licenses/LGPL-2.1 {FOLDER}alsa-lib-LGPL-2.1.txt" in final_stage()


def test_the_image_has_no_development_packages_and_runs_as_a_user() -> None:
    assert "uv sync --locked --no-dev" in DOCKERFILE
    assert "USER 10001:10001" in final_stage()


PARAKEET_CREDIT = (
    "Parakeet TDT 0.6B v3 by NVIDIA, CC BY 4.0, https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3,\n"
    "  converted to ONNX int8 by the sherpa-onnx project"
)


def test_parakeet_is_credited_in_the_notice_of_the_installed_system() -> None:
    # NOTICE is copied into the licence folder of each image (decision record 0005, the owner's decision).
    notice = (SPEECH.parent / "NOTICE").read_text(encoding="utf-8")

    assert PARAKEET_CREDIT in notice
