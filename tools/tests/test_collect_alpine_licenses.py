"""Tests for tools/collect-alpine-licenses.sh, which lists the installed Alpine packages with their licences in the
licence folder of the Alpine images.

The script reads the installed packages from apk's database and copies any licence files in /usr/share/licenses/. It
installs no packages. Here a folder stands in for the image's file system, and `apk` is a stand-in script that records
any call, so the tests need no Alpine system and no network.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "collect-alpine-licenses.sh"

STAND_IN_APK = r"""#!/bin/sh
# A stand-in for apk, for the tests of collect-alpine-licenses.sh. The script is not expected to call it.
echo "$*" >> "$FAKE_APK/calls.txt"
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
    return root


def run(fake_apk: Path, out: Path) -> subprocess.CompletedProcess[str]:
    env = {"PATH": f"{fake_apk / 'bin'}:/usr/bin:/bin", "FAKE_APK": str(fake_apk), "APK_ROOT": str(fake_apk / "root")}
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


def test_licence_files_installed_with_a_package_are_copied(fake_apk: Path, tmp_path: Path) -> None:
    write(fake_apk / "root" / "usr" / "share" / "licenses" / "libcap" / "License", "libcap licence\n")
    out = tmp_path / "out"

    result = run(fake_apk, out)

    assert result.returncode == 0, result.stdout + result.stderr
    assert (out / "libcap" / "License").read_text() == "libcap licence\n"
    assert not (out / "franca").exists()


def test_without_licence_files_the_folder_has_the_package_list_alone(fake_apk: Path, tmp_path: Path) -> None:
    out = tmp_path / "out"

    run(fake_apk, out)

    assert [p.name for p in out.iterdir()] == ["packages.txt"]


def test_no_packages_are_installed_or_downloaded(fake_apk: Path, tmp_path: Path) -> None:
    run(fake_apk, tmp_path / "out")

    assert not (fake_apk / "calls.txt").exists()


def test_a_missing_package_database_stops_the_script(fake_apk: Path, tmp_path: Path) -> None:
    database = fake_apk / "root" / "lib" / "apk" / "db" / "installed"
    database.unlink()

    result = run(fake_apk, tmp_path / "out")

    assert result.returncode == 1
    assert str(database) in result.stderr


def test_an_empty_package_database_stops_the_script(fake_apk: Path, tmp_path: Path) -> None:
    database = fake_apk / "root" / "lib" / "apk" / "db" / "installed"
    database.write_text("")

    result = run(fake_apk, tmp_path / "out")

    assert result.returncode == 1
    assert str(database) in result.stderr
