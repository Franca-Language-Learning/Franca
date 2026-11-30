"""Tests for tools/fetch_gpl_sources.py.

The script downloads the exact source of the GPL and LGPL packages that tools/list_gpl_packages.py lists for an image:
the Debian source package files at the listed version, and for Alpine the APKBUILD, the patches and the source
archives at the listed version. Each file is checked against the checksums in the .dsc or the APKBUILD, and the script
stops, naming the package, when the exact source is not found. The archives, .dsc files and APKBUILDs in these tests
are made up, and the downloads are answered from a dictionary.
"""

from __future__ import annotations

import email.message
import hashlib
import importlib.util
import io
import json
import re
import sys
import urllib.error
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[2]


def load_tool() -> ModuleType:
    spec = importlib.util.spec_from_file_location("fetch_gpl_sources", ROOT / "tools" / "fetch_gpl_sources.py")
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["fetch_gpl_sources"] = module
    spec.loader.exec_module(module)
    return module


fetch = load_tool()

SHELL = ["sh", "-s"]


class FakeWeb:
    """Answers downloads from a dictionary of address to content. A missing address is a 404."""

    def __init__(self, files: dict[str, bytes]) -> None:
        self.files = files
        self.requested: list[str] = []

    def __call__(self, address: str, target: Path) -> bool:
        self.requested.append(address)
        if address not in self.files:
            return False
        target.write_bytes(self.files[address])
        return True


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha1(data: bytes) -> str:
    return hashlib.sha1(data, usedforsecurity=False).hexdigest()


def sha512(data: bytes) -> str:
    return hashlib.sha512(data).hexdigest()


def debian_package(source: str = "bash", version: str = "5.2.37-2", licence: str = "GPL-3.0-or-later") -> dict[str, Any]:
    return {
        "distribution": "debian",
        "release": "13",
        "source": source,
        "version": version,
        "arch": "amd64",
        "licences": [licence],
        "binaries": [f"{source} {version}"],
    }


def alpine_package(source: str = "busybox", version: str = "1.37.0-r19", licence: str = "GPL-2.0-only") -> dict[str, Any]:
    return {
        "distribution": "alpine",
        "release": "3.23",
        "source": source,
        "version": version,
        "arch": "x86_64",
        "licences": [licence],
        "binaries": [f"{source} {version}"],
    }


ORIG = b"made-up upstream archive"
DEBIAN_PART = b"made-up debian folder"


def dsc(source: str, version: str, files: dict[str, bytes], signed: bool = True) -> bytes:
    """A .dsc file for the given files, clearsigned like the ones in the Debian archive."""
    lines = ["Format: 3.0 (quilt)", f"Source: {source}", "Binary: example", f"Version: {version}", "Checksums-Sha256:"]
    lines += [f" {sha256(data)} {len(data)} {name}" for name, data in files.items()]
    body = "\n".join(lines) + "\n"
    if signed:
        body = f"-----BEGIN PGP SIGNED MESSAGE-----\nHash: SHA512\n\n{body}\n-----BEGIN PGP SIGNATURE-----\nmade-up\n-----END PGP SIGNATURE-----\n"
    return body.encode()


BASH_FILES = {"bash_5.2.37.orig.tar.xz": ORIG, "bash_5.2.37-2.debian.tar.xz": DEBIAN_PART}
POOL = "https://deb.debian.org/debian/pool/main/b/bash/"


# Debian


@pytest.mark.parametrize(("source", "prefix"), [("bash", "b"), ("glibc", "g"), ("libgcrypt20", "libg"), ("lib", "l")])
def test_the_pool_folder_is_the_first_letter_or_lib_and_the_next_letter(source: str, prefix: str) -> None:
    assert fetch.pool_prefix(source) == prefix


def test_a_dsc_file_is_read_with_or_without_its_signature() -> None:
    for signed in (True, False):
        parsed = fetch.parse_dsc(dsc("bash", "5.2.37-2", BASH_FILES, signed=signed).decode())
        assert (parsed.source, parsed.version) == ("bash", "5.2.37-2")
        assert parsed.files == [(name, len(data), sha256(data)) for name, data in BASH_FILES.items()]


def test_the_debian_source_is_downloaded_from_the_pool_and_checked(tmp_path: Path) -> None:
    web = FakeWeb({POOL + "bash_5.2.37-2.dsc": dsc("bash", "5.2.37-2", BASH_FILES), **{POOL + n: d for n, d in BASH_FILES.items()}})

    rows = fetch.fetch_sources([debian_package()], tmp_path, web, SHELL)

    folder = tmp_path / "debian" / "bash_5.2.37-2"
    assert sorted(p.name for p in folder.iterdir()) == ["bash_5.2.37-2.debian.tar.xz", "bash_5.2.37-2.dsc", "bash_5.2.37.orig.tar.xz"]
    assert (folder / "bash_5.2.37.orig.tar.xz").read_bytes() == ORIG
    assert [row.file for row in rows] == [
        "debian/bash_5.2.37-2/bash_5.2.37-2.dsc",
        "debian/bash_5.2.37-2/bash_5.2.37.orig.tar.xz",
        "debian/bash_5.2.37-2/bash_5.2.37-2.debian.tar.xz",
    ]
    assert rows[1].sha256 == sha256(ORIG)
    assert rows[1].licence == "GPL-3.0-or-later"
    assert rows[1].address == POOL + "bash_5.2.37.orig.tar.xz"


def test_the_epoch_is_left_out_of_the_file_names(tmp_path: Path) -> None:
    files = {"gcc-14_14.2.0.orig.tar.gz": ORIG, "gcc-14_14.2.0-19.diff.gz": DEBIAN_PART}
    pool = "https://deb.debian.org/debian/pool/main/g/gcc-14/"
    web = FakeWeb({pool + "gcc-14_14.2.0-19.dsc": dsc("gcc-14", "1:14.2.0-19", files), **{pool + n: d for n, d in files.items()}})

    rows = fetch.fetch_sources([debian_package("gcc-14", "1:14.2.0-19")], tmp_path, web, SHELL)

    assert rows[0].file == "debian/gcc-14_14.2.0-19/gcc-14_14.2.0-19.dsc"
    assert rows[0].version == "1:14.2.0-19"


def test_a_security_update_is_downloaded_from_the_security_archive(tmp_path: Path) -> None:
    security = "https://deb.debian.org/debian-security/pool/updates/main/b/bash/"
    web = FakeWeb({security + "bash_5.2.37-2.dsc": dsc("bash", "5.2.37-2", BASH_FILES), **{security + n: d for n, d in BASH_FILES.items()}})

    rows = fetch.fetch_sources([debian_package()], tmp_path, web, SHELL)

    assert {row.address.rsplit("/", 1)[0] + "/" for row in rows} == {security}


def test_a_version_that_is_no_longer_in_the_archive_is_downloaded_from_the_snapshot_archive(tmp_path: Path) -> None:
    dsc_data = dsc("bash", "5.2.37-2", BASH_FILES)
    all_files = {"bash_5.2.37-2.dsc": dsc_data, **BASH_FILES}
    fileinfo = {sha1(data): [{"name": name, "archive_name": "debian", "path": "/pool/main/b/bash"}] for name, data in all_files.items()}
    snapshot = {"result": [{"hash": h} for h in fileinfo], "fileinfo": fileinfo}
    web = FakeWeb(
        {
            "https://snapshot.debian.org/mr/package/bash/5.2.37-2/srcfiles?fileinfo=1": json.dumps(snapshot).encode(),
            **{f"https://snapshot.debian.org/file/{sha1(data)}": data for data in all_files.values()},
        }
    )

    rows = fetch.fetch_sources([debian_package()], tmp_path, web, SHELL)

    assert [row.file.rsplit("/", 1)[1] for row in rows] == list(all_files)
    assert (tmp_path / "debian" / "bash_5.2.37-2" / "bash_5.2.37-2.debian.tar.xz").read_bytes() == DEBIAN_PART


def test_a_version_that_is_in_no_archive_stops_the_script_with_the_package_name(tmp_path: Path) -> None:
    with pytest.raises(fetch.SourceNotFound, match=r"bash 5\.2\.37-2"):
        fetch.fetch_sources([debian_package()], tmp_path, FakeWeb({}), SHELL)


def test_a_dsc_for_another_version_is_not_used(tmp_path: Path) -> None:
    web = FakeWeb({POOL + "bash_5.2.37-2.dsc": dsc("bash", "5.2.37-1", BASH_FILES), **{POOL + n: d for n, d in BASH_FILES.items()}})

    with pytest.raises(fetch.SourceNotFound, match=r"bash 5\.2\.37-2.*5\.2\.37-1"):
        fetch.fetch_sources([debian_package()], tmp_path, web, SHELL)


def test_a_file_whose_checksum_differs_from_the_dsc_stops_the_script(tmp_path: Path) -> None:
    web = FakeWeb(
        {
            POOL + "bash_5.2.37-2.dsc": dsc("bash", "5.2.37-2", BASH_FILES),
            POOL + "bash_5.2.37.orig.tar.xz": b"another archive",
            POOL + "bash_5.2.37-2.debian.tar.xz": DEBIAN_PART,
        }
    )

    with pytest.raises(fetch.SourceNotFound, match=r"bash 5\.2\.37-2.*bash_5\.2\.37\.orig\.tar\.xz"):
        fetch.fetch_sources([debian_package()], tmp_path, web, SHELL)


def test_a_file_name_with_a_path_in_the_dsc_is_refused(tmp_path: Path) -> None:
    files = {"../../evil": ORIG}
    web = FakeWeb({POOL + "bash_5.2.37-2.dsc": dsc("bash", "5.2.37-2", files)})

    with pytest.raises(fetch.SourceNotFound, match="evil"):
        fetch.fetch_sources([debian_package()], tmp_path, web, SHELL)
    assert not (tmp_path.parent / "evil").exists()


# Alpine

TARBALL = b"made-up busybox tarball"
PATCH = b"--- a/made-up.c\n+++ b/made-up.c\n"
CONFIG = b"CONFIG_MADE_UP=y\n"
POST_INSTALL = b"#!/bin/sh\nmade-up post-install script\n"
TRIGGER = b"#!/bin/sh\nmade-up trigger\n"
API = "https://gitlab.alpinelinux.org/api/v4/projects/alpine%2Faports/repository/"
FILES_API = API + "files/"


def commits(repository: str = "main", page: int = 1) -> str:
    return f"{API}commits?ref_name=3.23-stable&path={repository}%2Fbusybox%2FAPKBUILD&per_page=100&page={page}"


def tree(commit: str, repository: str = "main") -> str:
    return f"{API}tree?path={repository}%2Fbusybox&ref={commit}&recursive=true&per_page=100&page=1"


def aports_file(commit: str, path: str) -> str:
    """The address of a file in aports at a commit, through GitLab's API. The /-/raw/ pages are behind a check that
    refuses scripts (HTTP 418)."""
    return f"{FILES_API}{path.replace('/', '%2F')}/raw?ref={commit}"


NEW = "a" * 40
OLD = "b" * 40
BUILT = "c" * 40
DISTFILE = "https://distfiles.alpinelinux.org/distfiles/v3.23/busybox-1.37.0.tar.bz2"


def apkbuild(pkgrel: int, tarball: bytes = TARBALL, comment: str = "") -> bytes:
    """A made-up APKBUILD with a remote archive, a patch, a renamed download, a file for one architecture and an
    install script."""
    return f"""# Maintainer: made up{comment}
pkgname=busybox
pkgver=1.37.0
pkgrel={pkgrel}
_minor=${{pkgver%.*}}
url="https://busybox.net"
license="GPL-2.0-only"
install="$pkgname.post-install"
triggers="$pkgname.trigger=/bin:/usr/bin"
source="https://busybox.net/downloads/busybox-$pkgver.tar.bz2
	0001-made-up.patch
	"
case "$CARCH" in
x86_64) source="$source busyboxconfig::https://example.org/config-$_minor" ;;
esac

build() {{
	make
}}

sha512sums="
{sha512(tarball)}  busybox-1.37.0.tar.bz2
{sha512(PATCH)}  0001-made-up.patch
{sha512(CONFIG)}  busyboxconfig
"
""".encode()


def folder_files(commit: str, text: bytes, repository: str = "main") -> dict[str, bytes]:
    """The aports folder of busybox at a commit: its tree listing and its files."""
    files = {"APKBUILD": text, "0001-made-up.patch": PATCH, "busybox.post-install": POST_INSTALL, "busybox.trigger": TRIGGER}
    listing = [{"type": "blob", "name": name, "path": f"{repository}/busybox/{name}"} for name in files]
    return {
        tree(commit, repository): json.dumps(listing).encode(),
        **{aports_file(commit, f"{repository}/busybox/{name}"): data for name, data in files.items()},
    }


def alpine_web(extra: dict[str, bytes] | None = None) -> FakeWeb:
    """aports with the APKBUILD of r19 at BUILT (the commit in the package database) and OLD, and of r20 at NEW."""
    return FakeWeb(
        {
            commits(): json.dumps([{"id": NEW}, {"id": OLD}]).encode(),
            **folder_files(NEW, apkbuild(20)),
            **folder_files(OLD, apkbuild(19)),
            **folder_files(BUILT, apkbuild(19)),
            DISTFILE: TARBALL,
            "https://example.org/config-1.37": CONFIG,
            **(extra or {}),
        }
    )


def built_package(version: str = "1.37.0-r19", commit: str = BUILT) -> dict[str, Any]:
    return {**alpine_package(version=version), "commit": commit}


def test_an_apkbuild_is_read_by_a_shell_with_its_variables_expanded() -> None:
    parsed = fetch.evaluate_apkbuild(apkbuild(19).decode(), SHELL, "x86_64")

    assert (parsed.pkgver, parsed.pkgrel) == ("1.37.0", "19")
    assert parsed.sources == [
        ("busybox-1.37.0.tar.bz2", "https://busybox.net/downloads/busybox-1.37.0.tar.bz2"),
        ("0001-made-up.patch", None),
        ("busyboxconfig", "https://example.org/config-1.37"),
    ]
    assert parsed.sha512["0001-made-up.patch"] == sha512(PATCH)


def test_the_aports_folder_is_downloaded_at_the_commit_that_the_package_was_built_from(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    web = alpine_web()

    rows = fetch.fetch_sources([built_package()], tmp_path, web, SHELL)

    assert f"aports commit {BUILT}, from the image's package database" in capsys.readouterr().out
    folder = tmp_path / "alpine" / "busybox-1.37.0-r19"
    assert sorted(p.name for p in folder.iterdir()) == [
        "0001-made-up.patch",
        "APKBUILD",
        "busybox-1.37.0.tar.bz2",
        "busybox.post-install",
        "busybox.trigger",
        "busyboxconfig",
    ]
    assert [(row.file.rsplit("/", 1)[1], row.check, row.address) for row in rows] == [
        ("APKBUILD", f"pkgver and pkgrel; aports commit {BUILT}", aports_file(BUILT, "main/busybox/APKBUILD")),
        ("0001-made-up.patch", "SHA-512 in the APKBUILD", aports_file(BUILT, "main/busybox/0001-made-up.patch")),
        ("busybox.post-install", f"aports commit {BUILT}", aports_file(BUILT, "main/busybox/busybox.post-install")),
        ("busybox.trigger", f"aports commit {BUILT}", aports_file(BUILT, "main/busybox/busybox.trigger")),
        ("busybox-1.37.0.tar.bz2", "SHA-512 in the APKBUILD", DISTFILE),
        ("busyboxconfig", "SHA-512 in the APKBUILD", "https://example.org/config-1.37"),
    ]
    # The commit is known, so the history is not read.
    assert not any("/commits?" in address for address in web.requested)
    assert not list(folder.glob(".*"))


def test_an_apkbuild_at_the_build_commit_with_another_version_stops_the_script(tmp_path: Path) -> None:
    with pytest.raises(fetch.SourceNotFound, match=rf"busybox 1\.37\.0-r19.*{NEW}.*1\.37\.0-r20"):
        fetch.fetch_sources([built_package(commit=NEW)], tmp_path, alpine_web(), SHELL)


def test_a_build_commit_that_is_not_a_commit_id_is_refused(tmp_path: Path) -> None:
    with pytest.raises(fetch.SourceNotFound, match="not an aports commit"):
        fetch.fetch_sources([built_package(commit="../../evil")], tmp_path, alpine_web(), SHELL)


def test_a_package_in_the_community_repository_is_found_there(tmp_path: Path) -> None:
    web = FakeWeb({**folder_files(BUILT, apkbuild(19), "community"), DISTFILE: TARBALL, "https://example.org/config-1.37": CONFIG})

    rows = fetch.fetch_sources([built_package()], tmp_path, web, SHELL)

    assert rows[0].address == aports_file(BUILT, "community/busybox/APKBUILD")


def test_without_the_commit_the_oldest_commit_of_the_version_in_the_branch_history_is_used(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A version is built from the commit that brought it in. Later commits with the same version, such as a new
    maintainer line, are not built."""
    later = "d" * 40
    web = alpine_web(
        {
            commits(): json.dumps([{"id": NEW}, {"id": later}, {"id": OLD}]).encode(),
            **folder_files(later, apkbuild(19, comment=" (a later commit)")),
        }
    )

    rows = fetch.fetch_sources([alpine_package()], tmp_path, web, SHELL)

    assert rows[0].address == aports_file(OLD, "main/busybox/APKBUILD")
    assert f"aports commit {OLD}, the oldest commit of this version in the branch history" in capsys.readouterr().out


def test_two_commits_of_the_version_with_different_checksums_stop_the_script(tmp_path: Path) -> None:
    """A tarball that upstream rolled again gets a new checksum in a later commit with the same version. The built
    tarball is the old one, so the script cannot tell which source is in the image."""
    rerolled = "e" * 40
    web = alpine_web(
        {
            commits(): json.dumps([{"id": rerolled}, {"id": OLD}]).encode(),
            **folder_files(rerolled, apkbuild(19, tarball=b"rolled again")),
            "https://busybox.net/downloads/busybox-1.37.0.tar.bz2": b"rolled again",
        }
    )

    with pytest.raises(fetch.SourceNotFound, match=rf"busybox 1\.37\.0-r19.*{rerolled}.*{OLD}"):
        fetch.fetch_sources([alpine_package()], tmp_path, web, SHELL)


def test_two_commits_of_the_version_that_differ_only_in_a_download_address_give_the_oldest(tmp_path: Path) -> None:
    """A moved upstream address with the same files and checksums is the same source."""
    moved = "f" * 40
    text = apkbuild(19).replace(b"https://busybox.net/downloads/", b"https://mirror.example.org/busybox/")
    web = alpine_web({commits(): json.dumps([{"id": moved}, {"id": OLD}]).encode(), **folder_files(moved, text)})

    rows = fetch.fetch_sources([alpine_package()], tmp_path, web, SHELL)

    assert rows[0].address == aports_file(OLD, "main/busybox/APKBUILD")


def test_the_branch_history_is_read_on_later_pages(tmp_path: Path) -> None:
    others = [{"id": f"{n:040x}"} for n in range(100)]
    web = alpine_web({commits(): json.dumps(others).encode(), commits(page=2): json.dumps([{"id": OLD}]).encode()})

    rows = fetch.fetch_sources([alpine_package()], tmp_path, web, SHELL)

    assert rows[0].address == aports_file(OLD, "main/busybox/APKBUILD")


def test_an_alpine_version_that_is_not_in_the_branch_history_stops_the_script(tmp_path: Path) -> None:
    with pytest.raises(fetch.SourceNotFound, match=r"busybox 1\.37\.0-r18"):
        fetch.fetch_sources([alpine_package(version="1.37.0-r18")], tmp_path, alpine_web(), SHELL)


def test_an_archive_whose_checksum_differs_from_the_apkbuild_stops_the_script(tmp_path: Path) -> None:
    web = alpine_web({DISTFILE: b"another tarball"})

    with pytest.raises(fetch.SourceNotFound, match=r"busybox 1\.37\.0-r19.*busybox-1\.37\.0\.tar\.bz2"):
        fetch.fetch_sources([built_package()], tmp_path, web, SHELL)


def test_an_archive_that_is_not_in_distfiles_is_downloaded_from_its_own_address(tmp_path: Path) -> None:
    web = alpine_web()
    del web.files[DISTFILE]
    web.files["https://busybox.net/downloads/busybox-1.37.0.tar.bz2"] = TARBALL

    rows = fetch.fetch_sources([built_package()], tmp_path, web, SHELL)

    assert rows[4].address == "https://busybox.net/downloads/busybox-1.37.0.tar.bz2"


EDGE_DISTFILE = "https://distfiles.alpinelinux.org/distfiles/edge/busybox-1.37.0.tar.bz2"


def test_an_archive_that_is_not_in_the_branch_folder_of_distfiles_is_downloaded_from_its_edge_folder(tmp_path: Path) -> None:
    # The branch folder of distfiles may not have an archive that was downloaded when the package was built in edge,
    # and the archive's own address may refuse scripts (gitlab.alpinelinux.org answers HTTP 418).
    web = alpine_web({EDGE_DISTFILE: TARBALL})
    del web.files[DISTFILE]

    rows = fetch.fetch_sources([built_package()], tmp_path, web, SHELL)

    assert rows[4].address == EDGE_DISTFILE
    assert "https://busybox.net/downloads/busybox-1.37.0.tar.bz2" not in web.requested


def test_an_archive_in_the_edge_folder_of_distfiles_with_another_checksum_is_not_used(tmp_path: Path) -> None:
    web = alpine_web({EDGE_DISTFILE: b"another tarball", "https://busybox.net/downloads/busybox-1.37.0.tar.bz2": TARBALL})
    del web.files[DISTFILE]

    rows = fetch.fetch_sources([built_package()], tmp_path, web, SHELL)

    assert rows[4].address == "https://busybox.net/downloads/busybox-1.37.0.tar.bz2"
    assert (tmp_path / "alpine" / "busybox-1.37.0-r19" / "busybox-1.37.0.tar.bz2").read_bytes() == TARBALL


def test_a_source_file_with_no_checksum_in_the_apkbuild_stops_the_script(tmp_path: Path) -> None:
    text = apkbuild(19).decode().replace(f"{sha512(PATCH)}  0001-made-up.patch\n", "")

    with pytest.raises(fetch.SourceNotFound, match=r"0001-made-up\.patch"):
        fetch.fetch_sources([built_package()], tmp_path, alpine_web(folder_files(BUILT, text.encode())), SHELL)


def test_a_patch_that_is_not_in_the_aports_folder_stops_the_script(tmp_path: Path) -> None:
    web = alpine_web()
    listing = [entry for entry in json.loads(web.files[tree(BUILT)]) if entry["name"] != "0001-made-up.patch"]
    web.files[tree(BUILT)] = json.dumps(listing).encode()

    with pytest.raises(fetch.SourceNotFound, match=r"0001-made-up\.patch.*not in main/busybox"):
        fetch.fetch_sources([built_package()], tmp_path, web, SHELL)


def test_an_answer_that_cannot_be_read_stops_the_script_with_the_package_name(tmp_path: Path) -> None:
    web = alpine_web({commits(): b"<html>a page for people</html>"})

    with pytest.raises(fetch.SourceNotFound, match=r"busybox 1\.37\.0-r19.*JSONDecodeError"):
        fetch.fetch_sources([alpine_package()], tmp_path, web, SHELL)


def test_a_truncated_dsc_stops_the_script_with_the_package_name(tmp_path: Path) -> None:
    truncated = dsc("bash", "5.2.37-2", BASH_FILES, signed=False).replace(f" {len(ORIG)} bash_5.2.37.orig.tar.xz".encode(), b"")
    web = FakeWeb({POOL + "bash_5.2.37-2.dsc": truncated})

    with pytest.raises(fetch.SourceNotFound, match=r"bash 5\.2\.37-2.*ValueError"):
        fetch.fetch_sources([debian_package()], tmp_path, web, SHELL)


# Manifest and command


def test_the_manifest_lists_each_file_with_its_package_licence_and_checksum(tmp_path: Path) -> None:
    web = FakeWeb({POOL + "bash_5.2.37-2.dsc": dsc("bash", "5.2.37-2", BASH_FILES), **{POOL + n: d for n, d in BASH_FILES.items()}})
    rows = fetch.fetch_sources([debian_package()], tmp_path / "out", web, SHELL)

    fetch.write_manifest(rows, tmp_path / "manifest.tsv", "franca-app 0.1.0")

    lines = (tmp_path / "manifest.tsv").read_text(encoding="utf-8").splitlines()
    assert lines[0].startswith("# Source of the GPL and LGPL packages in franca-app 0.1.0")
    header = lines[1].split("\t")
    assert header == [
        "distribution",
        "release",
        "package",
        "version",
        "licence",
        "file",
        "bytes",
        "sha256",
        "checked with",
        "downloaded from",
    ]
    orig = dict(zip(header, lines[3].split("\t"), strict=True))
    assert orig == {
        "distribution": "debian",
        "release": "13",
        "package": "bash",
        "version": "5.2.37-2",
        "licence": "GPL-3.0-or-later",
        "file": "debian/bash_5.2.37-2/bash_5.2.37.orig.tar.xz",
        "bytes": str(len(ORIG)),
        "sha256": sha256(ORIG),
        "checked with": "size and SHA-256 in the .dsc",
        "downloaded from": POOL + "bash_5.2.37.orig.tar.xz",
    }


def test_the_command_exits_with_1_and_names_the_package_when_a_source_is_not_found(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    listed = tmp_path / "gpl.json"
    listed.write_text(json.dumps({"packages": [debian_package()], "unknown": []}), encoding="utf-8")
    monkeypatch.setattr(fetch, "download", FakeWeb({}))

    status = fetch.main([str(listed), "--out", str(tmp_path / "out"), "--manifest", str(tmp_path / "m.tsv"), "--title", "franca-app"])

    assert status == 1
    assert "bash 5.2.37-2" in capsys.readouterr().err
    assert not (tmp_path / "m.tsv").exists()


# Download errors


class RefusingWeb(FakeWeb):
    """Raises the given HTTP error for one address, as urllib does, and answers the others from the dictionary."""

    def __init__(self, files: dict[str, bytes], refused: str, code: int) -> None:
        super().__init__(files)
        self.refused = refused
        self.code = code

    def __call__(self, address: str, target: Path) -> bool:
        if address == self.refused:
            raise fetch.DownloadFailed(address, f"HTTP {self.code}")
        return super().__call__(address, target)


def test_a_refused_download_stops_the_script_with_the_package_and_the_address(tmp_path: Path) -> None:
    patch = aports_file(BUILT, "main/busybox/0001-made-up.patch")
    web = RefusingWeb(alpine_web().files, patch, 418)

    with pytest.raises(fetch.SourceNotFound, match=rf"busybox 1\.37\.0-r19.*{re.escape(patch)}.*HTTP 418"):
        fetch.fetch_sources([built_package()], tmp_path, web, SHELL)


class FakeOpener:
    """Stands in for urllib's urlopen: raises the queued errors in turn, then gives the content."""

    def __init__(self, errors: list[BaseException], content: bytes = b"content") -> None:
        self.errors = errors
        self.content = content
        self.calls = 0

    def __call__(self, request: Any, timeout: float) -> io.BytesIO:
        self.calls += 1
        if self.errors:
            raise self.errors.pop(0)
        return io.BytesIO(self.content)


def http_error(code: int, retry_after: str | None = None) -> urllib.error.HTTPError:
    headers = email.message.Message()
    if retry_after is not None:
        headers["Retry-After"] = retry_after
    return urllib.error.HTTPError("https://example.org/file", code, "refused", headers, io.BytesIO())


@pytest.mark.parametrize("code", [403, 418, 429, 503])
def test_a_temporary_refusal_is_tried_again_after_a_wait(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], code: int
) -> None:
    opener = FakeOpener([http_error(code), http_error(code)])
    monkeypatch.setattr(fetch.urllib.request, "urlopen", opener)
    waits: list[float] = []

    assert fetch.download("https://example.org/file", tmp_path / "file", sleep=waits.append)

    assert (tmp_path / "file").read_bytes() == b"content"
    assert opener.calls == 3
    assert waits == [5, 15]
    # Each wait is in the log with its reason.
    assert f"https://example.org/file: HTTP {code} refused; trying again in 5 s" in capsys.readouterr().err


def test_the_wait_named_in_retry_after_is_used_up_to_a_minute(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(fetch.urllib.request, "urlopen", FakeOpener([http_error(429, "30"), http_error(429, "3600")]))
    waits: list[float] = []

    fetch.download("https://example.org/file", tmp_path / "file", sleep=waits.append)

    assert waits == [30, 60]


def test_a_refusal_that_lasts_is_reported_with_the_address(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(fetch.urllib.request, "urlopen", FakeOpener([http_error(418)] * 4))

    with pytest.raises(fetch.DownloadFailed, match=r"https://example\.org/file.*HTTP 418"):
        fetch.download("https://example.org/file", tmp_path / "file", sleep=lambda _: None)


def test_a_missing_file_is_not_tried_again(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    opener = FakeOpener([http_error(404)])
    monkeypatch.setattr(fetch.urllib.request, "urlopen", opener)

    assert not fetch.download("https://example.org/file", tmp_path / "file", sleep=lambda _: None)
    assert opener.calls == 1
    assert not (tmp_path / "file").exists()


def test_a_connection_error_is_reported_with_the_address(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(fetch.urllib.request, "urlopen", FakeOpener([urllib.error.URLError("no route")] * 4))

    with pytest.raises(fetch.DownloadFailed, match=r"https://example\.org/file.*no route"):
        fetch.download("https://example.org/file", tmp_path / "file", sleep=lambda _: None)
