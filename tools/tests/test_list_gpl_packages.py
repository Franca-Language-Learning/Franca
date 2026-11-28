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
        "LicenseRef-GNU-General-Public-License-v2",
        "LicenseRef-GNU-Lesser-General-Public-License",
        "eCos-2.0",
        "SMAIL-GPL",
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
    assert found.unknown == ["debian tzdata NOASSERTION (tzdata 2025b-4)"]
    assert found.not_listed == ["debian 13 zlib 1:1.3.dfsg-3.1  Zlib"]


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
                "commit": "",
            }
        ],
        "unknown": ["debian tzdata NOASSERTION (tzdata 2025b-4)"],
        "not_listed": [],
    }
    printed = capsys.readouterr().out
    assert "debian 13  bash 5.2.37-2  GPL-3.0-or-later" in printed
    # The warning is shown on the summary page of the workflow run.
    assert "::warning title=No licence in SBOM::debian tzdata NOASSERTION (tzdata 2025b-4)" in printed


def test_the_command_exits_with_2_for_a_file_that_cannot_be_read(tmp_path: Path) -> None:
    broken = tmp_path / "sbom.spdx.json"
    broken.write_text("{not json", encoding="utf-8")

    assert gpl.main([str(broken)]) == 2


# The real SBOM entries of the Debian runtime libraries (review of pull request #50, item M2)

FIXTURE = ROOT / "tools" / "tests" / "fixtures" / "sbom-python-slim-trixie-excerpt.spdx.json"
GCC_TEXT = "LicenseRef-20390f8a6f3b1e4d7cb45dd8652dabb259bbef688cbad839bcdb0b9ba7252f79"
XCRYPT_TEXT = "LicenseRef-5a5e7ca0e9f3f9679977e3a3e9ede45ad92885a3297ea78e766979f9866c5a16"


def real_sbom() -> dict[str, Any]:
    loaded: dict[str, Any] = json.loads(FIXTURE.read_text(encoding="utf-8"))
    return loaded


def test_a_licence_known_by_the_checksum_of_a_copyright_file_with_no_text_is_no_licence() -> None:
    """Syft names a copyright file that it cannot match to SPDX identifiers by its SHA-256, and leaves the text out.
    gcc-14 and libxcrypt were left out of the list because of this, and not listed as unknown either."""
    found = gpl.gpl_packages(real_sbom())

    assert [(p.release, p.source) for p in found.packages] == [("13", "bash"), ("13", "glibc")]
    assert found.unknown == [
        f"debian gcc-14 {GCC_TEXT} (gcc-14-base 14.2.0-19, libgcc-s1 14.2.0-19, libstdc++6 14.2.0-19)",
        f"debian libxcrypt {XCRYPT_TEXT} (libcrypt1 1:4.4.38-1)",
    ]


def test_a_reviewed_licence_is_used_for_a_copyright_file_with_no_text_in_the_sbom() -> None:
    reviewed = {
        ("debian", "gcc-14", GCC_TEXT): "GPL-3.0-or-later WITH GCC-exception-3.1",
        ("debian", "libxcrypt", XCRYPT_TEXT): "LGPL-2.1-or-later",
    }

    found = gpl.gpl_packages(real_sbom(), reviewed=reviewed)

    assert [(p.source, p.version, p.licences) for p in found.packages] == [
        ("bash", "5.2.37-2", [found.packages[0].licences[0]]),
        ("gcc-14", "14.2.0-19", ["GPL-3.0-or-later WITH GCC-exception-3.1"]),
        ("glibc", "2.41-12+deb13u5", [found.packages[2].licences[0]]),
        ("libxcrypt", "1:4.4.38-1", ["LGPL-2.1-or-later"]),
    ]
    assert found.unknown == []


def test_the_reviewed_licences_are_read_from_a_file_with_comments(tmp_path: Path) -> None:
    listing = tmp_path / "reviewed.txt"
    listing.write_text(
        f"# A comment\n\ndebian  gcc-14  {GCC_TEXT}  GPL-3.0-or-later WITH GCC-exception-3.1\n",
        encoding="utf-8",
    )

    assert gpl.read_reviewed(listing) == {("debian", "gcc-14", GCC_TEXT): "GPL-3.0-or-later WITH GCC-exception-3.1"}


def test_a_reviewed_line_without_a_licence_is_an_error(tmp_path: Path) -> None:
    listing = tmp_path / "reviewed.txt"
    listing.write_text(f"debian gcc-14 {GCC_TEXT}\n", encoding="utf-8")

    with pytest.raises(gpl.SbomError, match="line 1"):
        gpl.read_reviewed(listing)


def test_the_reviewed_licences_in_the_repository_can_be_read() -> None:
    reviewed = gpl.read_reviewed(ROOT / "tools" / "gpl_licence_reviewed.txt")

    assert all(licence.strip() for licence in reviewed.values())
    assert reviewed[("debian", "gcc-14", GCC_TEXT)] == "GPL-3.0-or-later WITH GCC-exception-3.1"
    assert reviewed[("debian", "libxcrypt", XCRYPT_TEXT)] == "LGPL-2.1-or-later"


def test_a_licence_text_in_the_sbom_that_names_the_gpl_is_read() -> None:
    document = sbom(
        package(f"pkg:deb/debian/mawk@1.3.4-1?{DEBIAN}", concluded="LicenseRef-" + "c" * 64),
        extracted=[
            {"licenseId": "LicenseRef-" + "c" * 64, "name": "sha256:" + "c" * 64, "extractedText": "see /usr/share/common-licenses/GPL-2"}
        ],
    )

    assert [p.source for p in gpl.gpl_packages(document).packages] == ["mawk"]


# The image's package database


DPKG_STATUS = """Package: libgcc-s1
Status: install ok installed
Architecture: amd64
Source: gcc-14 (14.2.0-19)
Version: 14.2.0-19
Description: GCC support library
 A second line of the description.

Package: libc6
Status: install ok installed
Source: glibc
Version: 2.41-12+deb13u5

Package: bash
Status: install ok installed
Version: 5.2.37-2+b10
Source: bash (5.2.37-2)

Package: tzdata
Status: deinstall ok config-files
Version: 2025b-4
"""

APK_INSTALLED = """C:Q1made-up=
P:busybox
V:1.37.0-r19
A:x86_64
L:GPL-2.0-only
o:busybox
c:0123456789abcdef0123456789abcdef01234567

P:ssl_client
V:1.37.0-r19
L:GPL-2.0-only
o:busybox
c:0123456789abcdef0123456789abcdef01234567

P:musl
V:1.2.5-r10
L:MIT
o:musl
"""


def test_the_dpkg_database_gives_the_installed_source_packages_and_versions() -> None:
    installed = gpl.parse_package_database(DPKG_STATUS)

    assert [(i.distribution, i.name, i.source, i.source_version) for i in installed] == [
        ("debian", "libgcc-s1", "gcc-14", "14.2.0-19"),
        ("debian", "libc6", "glibc", "2.41-12+deb13u5"),
        ("debian", "bash", "bash", "5.2.37-2"),
    ]


def test_the_apk_database_gives_the_origin_and_the_aports_commit() -> None:
    installed = gpl.parse_package_database(APK_INSTALLED)

    assert [(i.distribution, i.name, i.source, i.source_version, i.commit) for i in installed] == [
        ("alpine", "busybox", "busybox", "1.37.0-r19", "0123456789abcdef0123456789abcdef01234567"),
        ("alpine", "ssl_client", "busybox", "1.37.0-r19", "0123456789abcdef0123456789abcdef01234567"),
        ("alpine", "musl", "musl", "1.2.5-r10", ""),
    ]


def test_an_installed_source_package_that_is_not_in_the_sbom_is_reported() -> None:
    installed = gpl.parse_package_database(DPKG_STATUS)

    found = gpl.gpl_packages(real_sbom(), installed=installed)

    assert found.missing == []
    without_bash = {**real_sbom(), "packages": [p for p in real_sbom()["packages"] if p["name"] != "bash"]}
    assert gpl.gpl_packages(without_bash, installed=installed).missing == ["debian bash 5.2.37-2 (bash)"]


def test_the_aports_commit_from_the_package_database_is_added_to_the_alpine_source_package() -> None:
    document = sbom(
        package(f"pkg:apk/alpine/busybox@1.37.0-r19?{ALPINE}&upstream=busybox", "GPL-2.0-only"),
        package(f"pkg:apk/alpine/ssl_client@1.37.0-r19?{ALPINE}&upstream=busybox", "GPL-2.0-only"),
        package(f"pkg:apk/alpine/musl@1.2.5-r10?{ALPINE}&upstream=musl", "MIT"),
    )

    found = gpl.gpl_packages(document, installed=gpl.parse_package_database(APK_INSTALLED))

    assert [(p.source, p.commit) for p in found.packages] == [("busybox", "0123456789abcdef0123456789abcdef01234567")]
    assert found.not_listed == ["alpine 3.23 musl 1.2.5-r10  MIT"]
    assert found.missing == []


def test_the_command_stops_when_the_package_database_has_a_source_package_that_the_sbom_lacks(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    sbom_path = tmp_path / "sbom.spdx.json"
    sbom_path.write_text(json.dumps(sbom(package(f"pkg:deb/debian/libc6@2.41-12+deb13u5?{DEBIAN}&upstream=glibc", "LGPL-2.1-or-later"))))
    database = tmp_path / "status"
    database.write_text(DPKG_STATUS, encoding="utf-8")

    assert gpl.main([str(sbom_path), "--package-database", str(database)]) == 1

    printed = capsys.readouterr().out
    assert "::error title=Package not in SBOM::debian gcc-14 14.2.0-19 (libgcc-s1)" in printed


def test_the_command_stops_on_a_package_with_no_licence_when_asked(tmp_path: Path) -> None:
    sbom_path = tmp_path / "sbom.spdx.json"
    sbom_path.write_text(json.dumps(sbom(package(f"pkg:deb/debian/tzdata@2025b-4?{DEBIAN}"))))
    reviewed = tmp_path / "reviewed.txt"
    reviewed.write_text("debian tzdata NOASSERTION LicenseRef-public-domain\n", encoding="utf-8")

    assert gpl.main([str(sbom_path)]) == 0
    assert gpl.main([str(sbom_path), "--fail-on-unknown"]) == 1
    assert gpl.main([str(sbom_path), "--fail-on-unknown", "--reviewed", str(reviewed)]) == 0


def test_the_os_source_packages_that_are_not_listed_are_printed_with_their_licence(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    sbom_path = tmp_path / "sbom.spdx.json"
    sbom_path.write_text(json.dumps(sbom(package(f"pkg:deb/debian/zlib1g@1%3A1.3.dfsg-3.1?{DEBIAN}&upstream=zlib", "Zlib"))))

    assert gpl.main([str(sbom_path)]) == 0

    assert "debian 13 zlib 1:1.3.dfsg-3.1  Zlib" in capsys.readouterr().out


# A copyright file named by its checksum next to a licence that was read (second review of pull request #50, R2 and R3)

CHECKSUM = "LicenseRef-" + "d" * 64
CHECKSUM_INFO = [{"licenseId": CHECKSUM, "name": "sha256:" + "d" * 64, "extractedText": "NOASSERTION"}]


def test_a_named_licence_next_to_a_copyright_file_with_no_text_is_not_enough() -> None:
    """MIT may cover one part of the package, and the copyright file that Syft could not read may name the GPL."""
    document = sbom(package(f"pkg:deb/debian/made-up@1.0-1?{DEBIAN}", f"MIT AND {CHECKSUM}"), extracted=CHECKSUM_INFO)

    found = gpl.gpl_packages(document)

    assert found.packages == []
    assert found.not_listed == []
    assert found.unknown == [f"debian made-up {CHECKSUM} (made-up 1.0-1)"]


def test_a_reviewed_licence_completes_a_named_licence_next_to_a_copyright_file_with_no_text() -> None:
    document = sbom(package(f"pkg:deb/debian/made-up@1.0-1?{DEBIAN}", f"MIT AND {CHECKSUM}"), extracted=CHECKSUM_INFO)

    found = gpl.gpl_packages(document, reviewed={("debian", "made-up", CHECKSUM): "GPL-2.0-or-later"})

    assert [(p.source, p.licences) for p in found.packages] == [("made-up", [f"(MIT AND {CHECKSUM}) AND (GPL-2.0-or-later)"])]
    assert found.unknown == []


def test_a_gpl_licence_next_to_a_copyright_file_with_no_text_is_listed_without_a_review() -> None:
    document = sbom(package(f"pkg:deb/debian/made-up@1.0-1?{DEBIAN}", f"GPL-2.0-only AND {CHECKSUM}"), extracted=CHECKSUM_INFO)

    found = gpl.gpl_packages(document)

    assert [p.source for p in found.packages] == ["made-up"]
    assert found.unknown == []


def test_the_declared_and_the_concluded_licences_are_read_together() -> None:
    """Syft writes the licences that it read in a copyright file as declared, and the checksum reference as concluded."""
    document = sbom(package(f"pkg:deb/debian/made-up@1.0-1?{DEBIAN}", declared="MIT", concluded=CHECKSUM), extracted=CHECKSUM_INFO)

    assert gpl.gpl_packages(document).unknown == [f"debian made-up {CHECKSUM} (made-up 1.0-1)"]
    concluded_gpl = sbom(package(f"pkg:deb/debian/sed@4.9-2?{DEBIAN}", declared="MIT", concluded="GPL-3.0-or-later"))
    assert [p.licences for p in gpl.gpl_packages(concluded_gpl).packages] == [["(MIT) AND (GPL-3.0-or-later)"]]


def test_a_package_with_two_unread_copyright_files_can_be_reviewed(tmp_path: Path) -> None:
    """The references are joined with +, so that the key is one field in the reviewed list."""
    other = "LicenseRef-" + "e" * 64
    extracted = [*CHECKSUM_INFO, {"licenseId": other, "name": "sha256:" + "e" * 64, "extractedText": "NOASSERTION"}]
    document = sbom(package(f"pkg:deb/debian/made-up@1.0-1?{DEBIAN}", declared=other, concluded=CHECKSUM), extracted=extracted)
    key = f"{CHECKSUM}+{other}"

    assert gpl.gpl_packages(document).unknown == [f"debian made-up {key} (made-up 1.0-1)"]
    listing = tmp_path / "reviewed.txt"
    listing.write_text(f"debian made-up {key} GPL-2.0-only\n", encoding="utf-8")
    found = gpl.gpl_packages(document, reviewed=gpl.read_reviewed(listing))
    assert [(p.source, p.licences) for p in found.packages] == [("made-up", ["GPL-2.0-only"])]
