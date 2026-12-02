"""Tests for tools/collect_python_licenses.py, which copies the licence files of the installed Python packages into
the app image's licence folder.

The tests write small .dist-info folders of the kinds that installers leave: licence files under licenses/ (core
metadata 2.4, PEP 639), licence files next to METADATA (older metadata), and a package with no licence file.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOLS))

import collect_python_licenses  # noqa: E402


def write_distribution(site: Path, name: str, version: str, metadata_lines: list[str], files: dict[str, str]) -> Path:
    """Writes a .dist-info folder with METADATA, the given files and a RECORD that lists them."""
    info = site / f"{name.replace('-', '_')}-{version}.dist-info"
    info.mkdir(parents=True)
    metadata = "\n".join(["Metadata-Version: 2.4", f"Name: {name}", f"Version: {version}", *metadata_lines]) + "\n"
    (info / "METADATA").write_text(metadata)
    record = [f"{info.name}/METADATA,,"]
    for relative, text in files.items():
        path = info / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        record.append(f"{info.name}/{relative},,")
    record.append(f"{info.name}/RECORD,,")
    (info / "RECORD").write_text("\n".join(record) + "\n")
    return info


@pytest.fixture
def site(tmp_path: Path) -> Path:
    path = tmp_path / "site-packages"
    path.mkdir()
    return path


def test_licence_files_under_licenses_are_copied(site: Path, tmp_path: Path) -> None:
    write_distribution(
        site,
        "fastapi",
        "0.165.0",
        ["License-Expression: MIT", "License-File: LICENSE"],
        {"licenses/LICENSE": "The MIT License (MIT)\n\nCopyright (c) 2018 Sebastián Ramírez\n"},
    )
    out = tmp_path / "out"

    collect_python_licenses.collect([str(site)], out)

    assert (out / "fastapi-0.165.0" / "LICENSE").read_text().startswith("The MIT License")


def test_licence_files_next_to_metadata_are_copied(site: Path, tmp_path: Path) -> None:
    write_distribution(
        site,
        "pyyaml",
        "6.0.3",
        ["License: MIT"],
        {"LICENSE": "Copyright (c) 2017-2021 Ingy döt Net\n", "top_level.txt": "yaml\n", "AUTHORS": "Kirill Simonov\n"},
    )
    out = tmp_path / "out"

    collect_python_licenses.collect([str(site)], out)

    assert sorted(p.name for p in (out / "pyyaml-6.0.3").iterdir()) == ["AUTHORS", "LICENSE"]


def test_a_licenses_sources_file_next_to_metadata_is_copied(site: Path, tmp_path: Path) -> None:
    # spaCy's pipelines, such as nl_core_news_sm, have the licences of their training data in LICENSES_SOURCES.
    write_distribution(
        site,
        "fx-pipeline",
        "1.0.0",
        ["License: CC BY-SA 4.0", "License-File: LICENSE", "License-File: LICENSES_SOURCES"],
        {"LICENSE": "Fixture licence.\n", "LICENSES_SOURCES": "Fixture corpus, fixture licence.\n"},
    )
    out = tmp_path / "out"

    collect_python_licenses.collect([str(site)], out)

    assert sorted(p.name for p in (out / "fx-pipeline-1.0.0").iterdir()) == ["LICENSE", "LICENSES_SOURCES"]


def test_files_in_subfolders_of_licenses_keep_their_paths(site: Path, tmp_path: Path) -> None:
    write_distribution(
        site,
        "cryptography",
        "50.0.2",
        ["License-Expression: Apache-2.0 OR BSD-3-Clause"],
        {"licenses/LICENSE": "dual\n", "licenses/vendor/openssl/LICENSE.txt": "OpenSSL\n"},
    )
    out = tmp_path / "out"

    collect_python_licenses.collect([str(site)], out)

    assert (out / "cryptography-50.0.2" / "vendor" / "openssl" / "LICENSE.txt").read_text() == "OpenSSL\n"


def test_the_sboms_of_a_package_are_copied_with_its_licence_files(site: Path, tmp_path: Path) -> None:
    # Wheels with compiled code, such as cryptography with OpenSSL and its Rust libraries, list that code in a CycloneDX
    # SBOM in .dist-info/sboms/ (core metadata 2.5, PEP 770).
    write_distribution(
        site,
        "cryptography",
        "50.0.2",
        ["License-Expression: Apache-2.0 OR BSD-3-Clause"],
        {"licenses/LICENSE": "dual\n", "sboms/cryptography.cdx.json": '{"bomFormat": "CycloneDX"}\n'},
    )
    out = tmp_path / "out"

    collect_python_licenses.collect([str(site)], out)

    assert (out / "cryptography-50.0.2" / "sboms" / "cryptography.cdx.json").read_text() == '{"bomFormat": "CycloneDX"}\n'
    assert (out / "packages.txt").read_text() == "cryptography 50.0.2: Apache-2.0 OR BSD-3-Clause (compiled libraries listed in sboms/)\n"


def test_a_package_with_an_sbom_and_no_licence_file_stops_the_collection(site: Path, tmp_path: Path) -> None:
    write_distribution(site, "bare", "1.0", [], {"sboms/bare.cdx.json": "{}\n"})

    with pytest.raises(collect_python_licenses.MissingLicenceError, match=r"bare 1\.0"):
        collect_python_licenses.collect([str(site)], tmp_path / "out")


def test_the_package_list_names_each_package_with_its_licence(site: Path, tmp_path: Path) -> None:
    write_distribution(site, "b-package", "1.0", ["License-Expression: MIT"], {"licenses/LICENSE": "b\n"})
    write_distribution(
        site,
        "a-package",
        "2.0",
        ["Classifier: License :: OSI Approved :: BSD License"],
        {"LICENSE.txt": "a\n"},
    )
    out = tmp_path / "out"

    collect_python_licenses.collect([str(site)], out)

    assert (out / "packages.txt").read_text().splitlines() == [
        "a-package 2.0: BSD License",
        "b-package 1.0: MIT",
    ]


def test_a_package_without_a_licence_file_stops_the_collection(site: Path, tmp_path: Path) -> None:
    write_distribution(site, "bare", "1.0", ["License: MIT"], {"top_level.txt": "bare\n"})

    with pytest.raises(collect_python_licenses.MissingLicenceError, match=r"bare 1\.0"):
        collect_python_licenses.collect([str(site)], tmp_path / "out")


def test_the_command_line_writes_the_folder(site: Path, tmp_path: Path) -> None:
    write_distribution(site, "idna", "3.20", ["License-Expression: BSD-3-Clause"], {"licenses/LICENSE.md": "idna\n"})
    out = tmp_path / "out"

    result = subprocess.run(
        [sys.executable, "-I", str(TOOLS / "collect_python_licenses.py"), str(out), "--path", str(site)],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert (out / "idna-3.20" / "LICENSE.md").is_file()


def test_the_command_line_fails_on_a_package_without_a_licence_file(site: Path, tmp_path: Path) -> None:
    write_distribution(site, "bare", "1.0", [], {})

    result = subprocess.run(
        [sys.executable, "-I", str(TOOLS / "collect_python_licenses.py"), str(tmp_path / "out"), "--path", str(site)],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 1
    assert "bare 1.0" in result.stderr


# --- A package whose wheel has no licence file, built from the same source as another package
#
# sherpa-onnx-core, in the speech image, has the compiled libraries of sherpa-onnx and no licence file. Its licence is
# that of sherpa-onnx, which is built from the same source and has the file. With --licence-from, the other package's
# files are copied for it, and packages.txt says where they came from.


def test_a_package_can_take_the_licence_files_of_another_package(site: Path, tmp_path: Path) -> None:
    write_distribution(site, "tool", "2.0", ["License: Apache licensed"], {"licenses/LICENSE": "Apache License\n"})
    write_distribution(site, "tool-core", "2.0", [], {})
    out = tmp_path / "out"

    collect_python_licenses.collect([str(site)], out, licence_from={"tool-core": "tool"})

    assert (out / "tool-core-2.0" / "LICENSE").read_text() == "Apache License\n"
    lines = (out / "packages.txt").read_text().splitlines()
    assert "tool-core 2.0: Apache licensed (the licence files of tool, which is built from the same source)" in lines


def test_package_names_are_matched_as_pip_matches_them(site: Path, tmp_path: Path) -> None:
    write_distribution(site, "tool_one", "2.0", ["License: Apache licensed"], {"licenses/LICENSE": "Apache License\n"})
    write_distribution(site, "tool-one-core", "2.0", [], {})
    out = tmp_path / "out"

    collect_python_licenses.collect([str(site)], out, licence_from={"Tool.One_Core": "tool-one"})

    assert (out / "tool-one-core-2.0" / "LICENSE").is_file()


def test_a_licence_file_can_be_named_for_a_package_whose_wheel_has_none(site: Path, tmp_path: Path) -> None:
    # onnxruntime, for example, has its LICENSE in the package folder and not in .dist-info.
    write_distribution(site, "runtime", "1.0", ["License: MIT License"], {})
    licence = tmp_path / "LICENSE"
    licence.write_text("MIT License\n")
    notices = tmp_path / "ThirdPartyNotices.txt"
    notices.write_text("Notices\n")
    out = tmp_path / "out"

    collect_python_licenses.collect([str(site)], out, licence_files_for={"runtime": [licence, notices]})

    assert (out / "runtime-1.0" / "LICENSE").read_text() == "MIT License\n"
    assert (out / "runtime-1.0" / "ThirdPartyNotices.txt").is_file()
    assert "runtime 1.0: MIT License (licence files named in the image build)" in (out / "packages.txt").read_text().splitlines()


def test_licence_from_a_package_that_is_not_installed_stops_the_collection(site: Path, tmp_path: Path) -> None:
    write_distribution(site, "tool-core", "2.0", [], {})

    with pytest.raises(collect_python_licenses.MissingLicenceError, match="tool-core"):
        collect_python_licenses.collect([str(site)], tmp_path / "out", licence_from={"tool-core": "tool"})


def test_licence_from_on_the_command_line(site: Path, tmp_path: Path) -> None:
    write_distribution(site, "tool", "2.0", ["License-Expression: Apache-2.0"], {"licenses/LICENSE": "Apache License\n"})
    write_distribution(site, "tool-core", "2.0", [], {})
    write_distribution(site, "runtime", "1.0", [], {})
    licence = tmp_path / "LICENSE"
    licence.write_text("MIT License\n")
    out = tmp_path / "out"

    result = subprocess.run(
        [
            sys.executable,
            "-I",
            str(TOOLS / "collect_python_licenses.py"),
            str(out),
            "--path",
            str(site),
            "--licence-from",
            "tool-core=tool",
            "--licence-file",
            f"runtime={licence}",
        ],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert (out / "tool-core-2.0" / "LICENSE").is_file()
    assert (out / "runtime-1.0" / "LICENSE").is_file()


def test_licence_from_a_package_of_another_version_stops_the_collection(site: Path, tmp_path: Path) -> None:
    write_distribution(site, "tool", "2.0", ["License-Expression: Apache-2.0"], {"licenses/LICENSE": "Apache License\n"})
    write_distribution(site, "tool-core", "9.9", [], {})

    with pytest.raises(collect_python_licenses.MissingLicenceError, match="tool-core 9.9.*tool 2.0"):
        collect_python_licenses.collect([str(site)], tmp_path / "out", licence_from={"tool-core": "tool"})


def test_an_empty_named_licence_file_stops_the_collection(site: Path, tmp_path: Path) -> None:
    write_distribution(site, "runtime", "1.0", ["License: MIT License"], {})
    empty = tmp_path / "LICENSE"
    empty.write_text("")

    with pytest.raises(collect_python_licenses.MissingLicenceError, match="empty"):
        collect_python_licenses.collect([str(site)], tmp_path / "out", licence_files_for={"runtime": [empty]})


def test_an_option_for_a_package_that_is_not_installed_stops_the_collection(site: Path, tmp_path: Path) -> None:
    write_distribution(site, "tool", "2.0", ["License-Expression: Apache-2.0"], {"licenses/LICENSE": "Apache License\n"})
    licence = tmp_path / "LICENSE"
    licence.write_text("MIT License\n")

    with pytest.raises(collect_python_licenses.MissingLicenceError, match="not-installed.*runtime"):
        collect_python_licenses.collect(
            [str(site)], tmp_path / "out", licence_from={"not-installed": "tool"}, licence_files_for={"runtime": [licence]}
        )


def test_an_option_for_a_package_with_its_own_licence_file_stops_the_collection(site: Path, tmp_path: Path) -> None:
    # The option would not be used, so it is probably out of date.
    write_distribution(site, "runtime", "1.0", ["License: MIT License"], {"licenses/LICENSE": "MIT License\n"})
    licence = tmp_path / "OTHER"
    licence.write_text("Other\n")

    with pytest.raises(collect_python_licenses.MissingLicenceError, match="runtime"):
        collect_python_licenses.collect([str(site)], tmp_path / "out", licence_files_for={"runtime": [licence]})


def test_licence_from_keeps_the_sboms_of_the_package_itself(site: Path, tmp_path: Path) -> None:
    write_distribution(site, "tool", "2.0", ["License-Expression: Apache-2.0"], {"licenses/LICENSE": "Apache License\n"})
    write_distribution(site, "tool-core", "2.0", [], {"sboms/core.cdx.json": "{}\n"})
    out = tmp_path / "out"

    collect_python_licenses.collect([str(site)], out, licence_from={"tool-core": "tool"})

    assert (out / "tool-core-2.0" / "sboms" / "core.cdx.json").is_file()
