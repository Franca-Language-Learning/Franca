"""Tests for tools/collect-alpine-licenses.sh, which copies the licence files of the installed Alpine packages into the
licence folder of the Alpine images.

The script reads the installed packages from apk's database and installs the -doc packages for a moment, because
Alpine puts most licence files there. Here `apk` is a stand-in script that installs a -doc package by copying its files
from a folder that stands in for the Alpine repository, so the tests need no Alpine system and no network.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "collect-alpine-licenses.sh"

STAND_IN_APK = r"""#!/bin/sh
# A stand-in for apk, for the tests of collect-alpine-licenses.sh.
echo "$*" >> "$FAKE_APK/calls.txt"
command="$1"
shift
case "$command" in
    update) [ ! -f "$FAKE_APK/offline" ] || { echo "ERROR: network error" >&2; exit 1; } ;;
    add)
        [ "$1" = "--quiet" ] && shift
        if [ -f "$FAKE_APK/bad-signature" ]; then
            echo "ERROR: $1-1.0-r0: BAD signature" >&2
            exit 1
        fi
        if [ ! -d "$FAKE_APK/repository/$1" ]; then
            printf 'ERROR: unable to select packages:\n  %s (no such package):\n    required by: world[%s]\n' "$1" "$1" >&2
            exit 1
        fi
        cp -R "$FAKE_APK/repository/$1/." "$FAKE_APK/root/"
        echo "$1" >> "$FAKE_APK/installed.txt"
        ;;
    del)
        [ "$1" = "--quiet" ] && shift
        for package in "$@"; do
            echo "$package" >> "$FAKE_APK/removed.txt"
            rm -rf "$FAKE_APK/root/usr/share/licenses/${package%-doc}"
        done
        ;;
    info)
        [ "$1" = "-e" ] && shift
        grep -qx "$1" "$FAKE_APK/installed.txt" 2>/dev/null
        ;;
    *) echo "unexpected: apk $command $*" >&2; exit 2 ;;
esac
"""

INSTALLED = """\
C:Q1aaa=
P:musl
V:1.2.6-r2
A:x86_64
L:MIT
o:musl

P:busybox
V:1.37.0-r30
A:x86_64
L:GPL-2.0-only
o:busybox

P:busybox-binsh
V:1.37.0-r30
A:x86_64
L:GPL-2.0-only
o:busybox

P:libcap2
V:2.77-r0
A:x86_64
L:BSD-3-Clause OR GPL-2.0-only
o:libcap
"""


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


@pytest.fixture
def fake_apk(tmp_path: Path) -> Path:
    root = tmp_path / "fake-apk"
    bin_folder = root / "bin"
    bin_folder.mkdir(parents=True)
    apk = bin_folder / "apk"
    apk.write_text(STAND_IN_APK)
    apk.chmod(0o755)
    write(root / "root" / "lib" / "apk" / "db" / "installed", INSTALLED)
    # Franca's own folder is in the same place in the images, and is not an Alpine package's.
    write(root / "root" / "usr" / "share" / "licenses" / "franca" / "LICENSE", "Apache-2.0\n")
    write(root / "repository" / "musl-doc" / "usr" / "share" / "licenses" / "musl" / "COPYRIGHT", "musl copyright\n")
    write(root / "repository" / "libcap-doc" / "usr" / "share" / "licenses" / "libcap" / "License", "libcap licence\n")
    (root / "repository" / "busybox-doc" / "usr" / "share" / "man").mkdir(parents=True)
    (root / "cache").mkdir()
    write(root / "cache" / "APKINDEX.abc.tar.gz", "index\n")
    return root


def run(fake_apk: Path, out: Path) -> subprocess.CompletedProcess[str]:
    env = {
        "PATH": f"{fake_apk / 'bin'}:/usr/bin:/bin",
        "FAKE_APK": str(fake_apk),
        "APK_ROOT": str(fake_apk / "root"),
        "APK_CACHE_DIR": str(fake_apk / "cache"),
    }
    return subprocess.run(["sh", str(SCRIPT), str(out)], capture_output=True, text=True, env=env, check=False)


def test_the_package_list_names_each_installed_package_with_its_licence(fake_apk: Path, tmp_path: Path) -> None:
    out = tmp_path / "out"

    result = run(fake_apk, out)

    assert result.returncode == 0, result.stdout + result.stderr
    assert (out / "packages.txt").read_text().splitlines() == [
        "busybox 1.37.0-r30: GPL-2.0-only",
        "busybox-binsh 1.37.0-r30: GPL-2.0-only",
        "libcap2 2.77-r0: BSD-3-Clause OR GPL-2.0-only",
        "musl 1.2.6-r2: MIT",
    ]


def test_the_licence_files_of_the_doc_packages_are_copied(fake_apk: Path, tmp_path: Path) -> None:
    out = tmp_path / "out"

    run(fake_apk, out)

    assert (out / "musl" / "COPYRIGHT").read_text() == "musl copyright\n"
    assert (out / "libcap" / "License").read_text() == "libcap licence\n"
    assert not (out / "franca").exists()


def test_the_doc_packages_are_removed_again_with_the_package_index(fake_apk: Path, tmp_path: Path) -> None:
    run(fake_apk, tmp_path / "out")

    assert sorted((fake_apk / "removed.txt").read_text().split()) == ["busybox-doc", "libcap-doc", "musl-doc"]
    assert not (fake_apk / "root" / "usr" / "share" / "licenses" / "musl").exists()
    assert list((fake_apk / "cache").iterdir()) == []


def test_each_origin_is_tried_once(fake_apk: Path, tmp_path: Path) -> None:
    run(fake_apk, tmp_path / "out")

    adds = [line for line in (fake_apk / "calls.txt").read_text().splitlines() if line.startswith("add ")]
    assert sorted(adds) == ["add --quiet busybox-doc", "add --quiet libcap-doc", "add --quiet musl-doc"]


def test_an_origin_without_a_doc_package_is_listed_without_licence_files(fake_apk: Path, tmp_path: Path) -> None:
    write(fake_apk / "root" / "lib" / "apk" / "db" / "installed", INSTALLED + "\nP:scanelf\nV:1.3.8-r1\nL:GPL-2.0-only\no:pax-utils\n")
    out = tmp_path / "out"

    result = run(fake_apk, out)

    assert result.returncode == 0, result.stdout + result.stderr
    assert "scanelf 1.3.8-r1: GPL-2.0-only" in (out / "packages.txt").read_text().splitlines()


def test_a_failed_download_of_the_package_index_fails_the_script(fake_apk: Path, tmp_path: Path) -> None:
    (fake_apk / "offline").touch()

    result = run(fake_apk, tmp_path / "out")

    assert result.returncode != 0


def test_an_error_other_than_a_missing_package_fails_the_script(fake_apk: Path, tmp_path: Path) -> None:
    (fake_apk / "bad-signature").touch()

    result = run(fake_apk, tmp_path / "out")

    assert result.returncode == 1
    assert "BAD signature" in result.stderr
