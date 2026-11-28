"""Tests for tools/list_gpl_packages.py.

The source of the GPL and LGPL packages in Franca's published images is attached to each release, so that the
licences' source requirements are met without a written offer (owner's decision of 28 November 2026). The script reads
an image's SPDX SBOM, as Syft writes it, and lists the Debian and Alpine source packages whose licence is GPL, LGPL or
AGPL, with the exact source version. The SBOM data in these tests is made up.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[2]


def load_tool() -> ModuleType:
    spec = importlib.util.spec_from_file_location("list_gpl_packages", ROOT / "tools" / "list_gpl_packages.py")
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["list_gpl_packages"] = module
    spec.loader.exec_module(module)
    return module


gpl = load_tool()


def package(purl: str, declared: str = "NOASSERTION", concluded: str = "NOASSERTION") -> dict[str, Any]:
    """A package entry as Syft writes it in SPDX JSON, with its purl and licence fields."""
    name = purl.split("/")[-1].split("@")[0]
    return {
        "name": name,
        "SPDXID": f"SPDXRef-Package-{name}",
        "versionInfo": purl.split("@")[1].split("?")[0],
        "licenseConcluded": concluded,
        "licenseDeclared": declared,
        "externalRefs": [
            {"referenceCategory": "SECURITY", "referenceType": "cpe23Type", "referenceLocator": f"cpe:2.3:a:{name}:{name}:1:*:*:*:*:*:*:*"},
            {"referenceCategory": "PACKAGE-MANAGER", "referenceType": "purl", "referenceLocator": purl},
        ],
    }


def sbom(*packages: dict[str, Any], extracted: list[dict[str, str]] | None = None) -> dict[str, Any]:
    document: dict[str, Any] = {"spdxVersion": "SPDX-2.3", "name": "franca/app", "packages": list(packages)}
    if extracted is not None:
        document["hasExtractedLicensingInfos"] = extracted
    return document


DEBIAN = "arch=amd64&distro=debian-13"
ALPINE = "arch=x86_64&distro=alpine-3.23.0"


@pytest.mark.parametrize(
    "expression",
    [
        "GPL-2.0-only",
        "GPL-3.0-or-later",
        "LGPL-2.1-or-later",
        "AGPL-3.0-only",
        "GPL-2.0+",
        "MIT AND GPL-2.0-only",
        "(MIT OR LGPL-2.1-only)",
        "GPL-3.0-or-later WITH GCC-exception-3.1",
        "LicenseRef-GPL-2",
        "LicenseRef-GPLv2",
        "LicenseRef-LGPL-2.1+",
        "LicenseRef-GPL",
        "LicenseRef-GNU-GPL-2",
    ],
)
def test_gpl_family_licences_are_found_in_any_form(expression: str) -> None:
    assert gpl.is_gpl_family(expression)


@pytest.mark.parametrize(
    "expression",
    ["MIT", "BSD-3-Clause AND Zlib", "GFDL-1.3-or-later", "LicenseRef-public-domain", "NOASSERTION", "NONE", "", "LicenseRef-LGPLLR"],
)
def test_other_licences_are_not_gpl(expression: str) -> None:
    assert not gpl.is_gpl_family(expression)


def test_debian_packages_are_grouped_by_source_package_with_the_source_version() -> None:
    document = sbom(
        package(f"pkg:deb/debian/libc6@2.41-12+b1?{DEBIAN}&upstream=glibc%402.41-12", "GPL-2.0-or-later AND LGPL-2.1-or-later"),
        package(f"pkg:deb/debian/libc-bin@2.41-12+b1?{DEBIAN}&upstream=glibc%402.41-12", "LGPL-2.1-or-later"),
        package(f"pkg:deb/debian/bash@5.2.37-2?{DEBIAN}", "GPL-3.0-or-later"),
    )

    found = gpl.gpl_packages(document)

    assert [(p.distribution, p.release, p.source, p.version) for p in found.packages] == [
        ("debian", "13", "bash", "5.2.37-2"),
        ("debian", "13", "glibc", "2.41-12"),
    ]
    glibc = found.packages[1]
    assert glibc.licences == ["GPL-2.0-or-later AND LGPL-2.1-or-later", "LGPL-2.1-or-later"]
    assert glibc.binaries == ["libc-bin 2.41-12+b1", "libc6 2.41-12+b1"]
    assert glibc.arch == "amd64"


def test_a_source_package_without_a_version_in_the_purl_has_the_binary_package_version() -> None:
    document = sbom(package(f"pkg:deb/debian/libgcc-s1@1%3A14.2.0-19?{DEBIAN}&upstream=gcc-14", "GPL-3.0-or-later WITH GCC-exception-3.1"))

    [found] = gpl.gpl_packages(document).packages

    assert (found.source, found.version) == ("gcc-14", "1:14.2.0-19")


def test_alpine_packages_are_grouped_by_origin_with_the_alpine_branch() -> None:
    document = sbom(
        package(f"pkg:apk/alpine/busybox@1.37.0-r19?{ALPINE}&upstream=busybox", "GPL-2.0-only"),
        package(f"pkg:apk/alpine/ssl_client@1.37.0-r19?{ALPINE}&upstream=busybox", "GPL-2.0-only"),
        package(f"pkg:apk/alpine/musl@1.2.5-r10?{ALPINE}&upstream=musl", "MIT"),
    )

    [found] = gpl.gpl_packages(document).packages

    assert (found.distribution, found.release, found.source, found.version, found.arch) == (
        "alpine",
        "3.23",
        "busybox",
        "1.37.0-r19",
        "x86_64",
    )
    assert found.binaries == ["busybox 1.37.0-r19", "ssl_client 1.37.0-r19"]


def test_packages_that_are_not_os_packages_are_left_out() -> None:
    document = sbom(
        package("pkg:pypi/some-gpl-package@1.0", "GPL-3.0-only"),
        package("pkg:golang/example.com/module@v1.0.0", "GPL-2.0-only"),
    )

    assert gpl.gpl_packages(document).packages == []


def test_the_concluded_licence_is_read_when_there_is_no_declared_licence() -> None:
    document = sbom(package(f"pkg:deb/debian/sed@4.9-2?{DEBIAN}", concluded="GPL-3.0-or-later"))

    assert [p.source for p in gpl.gpl_packages(document).packages] == ["sed"]


def test_a_licence_reference_is_read_by_the_name_in_the_extracted_licence_information() -> None:
    document = sbom(
        package(f"pkg:deb/debian/mawk@1.3.4-1?{DEBIAN}", "LicenseRef-1a2b3c"),
        extracted=[{"licenseId": "LicenseRef-1a2b3c", "name": "GPL-2", "extractedText": "GPL-2"}],
    )

    assert [p.source for p in gpl.gpl_packages(document).packages] == ["mawk"]


def test_os_packages_with_no_licence_in_the_sbom_are_listed_apart() -> None:
    document = sbom(
        package(f"pkg:deb/debian/tzdata@2025b-4?{DEBIAN}"),
        package(f"pkg:deb/debian/zlib1g@1%3A1.3.dfsg-3.1?{DEBIAN}&upstream=zlib%401%3A1.3.dfsg-3.1", "Zlib"),
    )

    found = gpl.gpl_packages(document)

    assert found.packages == []
    assert found.unknown == ["tzdata 2025b-4"]


def test_a_purl_with_no_distro_qualifier_is_an_error() -> None:
    document = sbom(package("pkg:deb/debian/bash@5.2.37-2?arch=amd64", "GPL-3.0-or-later"))

    with pytest.raises(gpl.SbomError, match="bash"):
        gpl.gpl_packages(document)


def test_a_file_that_is_not_an_spdx_document_is_an_error() -> None:
    with pytest.raises(gpl.SbomError, match="packages"):
        gpl.gpl_packages({"bomFormat": "CycloneDX"})


def test_the_command_writes_the_list_as_json_and_prints_it(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    sbom_path = tmp_path / "sbom.spdx.json"
    sbom_path.write_text(
        json.dumps(
            sbom(package(f"pkg:deb/debian/bash@5.2.37-2?{DEBIAN}", "GPL-3.0-or-later"), package(f"pkg:deb/debian/tzdata@2025b-4?{DEBIAN}"))
        ),
        encoding="utf-8",
    )
    output = tmp_path / "gpl.json"

    assert gpl.main([str(sbom_path), "--json", str(output)]) == 0

    written = json.loads(output.read_text(encoding="utf-8"))
    assert written == {
        "packages": [
            {
                "distribution": "debian",
                "release": "13",
                "source": "bash",
                "version": "5.2.37-2",
                "arch": "amd64",
                "licences": ["GPL-3.0-or-later"],
                "binaries": ["bash 5.2.37-2"],
            }
        ],
        "unknown": ["tzdata 2025b-4"],
    }
    printed = capsys.readouterr().out
    assert "debian 13  bash 5.2.37-2  GPL-3.0-or-later" in printed
    assert "tzdata 2025b-4" in printed


def test_the_command_exits_with_2_for_a_file_that_cannot_be_read(tmp_path: Path) -> None:
    broken = tmp_path / "sbom.spdx.json"
    broken.write_text("{not json", encoding="utf-8")

    assert gpl.main([str(broken)]) == 2
