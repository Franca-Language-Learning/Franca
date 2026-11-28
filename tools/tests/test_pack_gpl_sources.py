"""Tests for tools/pack_gpl_sources.py.

tools/gpl-source-bundle.sh writes a folder for each image with the source of its GPL and LGPL packages and a manifest.
Several images share a base image, so most of that source is the same. The packing script puts the source of each
distribution release in one archive, with the union of the images' packages, and writes a manifest for each image that
names the archive its files are in. The folders in these tests are made up.
"""

from __future__ import annotations

import hashlib
import importlib.util
import sys
import tarfile
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[2]


def load_tool() -> ModuleType:
    spec = importlib.util.spec_from_file_location("pack_gpl_sources", ROOT / "tools" / "pack_gpl_sources.py")
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["pack_gpl_sources"] = module
    spec.loader.exec_module(module)
    return module


pack = load_tool()

HEADER = "distribution\trelease\tpackage\tversion\tlicence\tfile\tbytes\tsha256\tchecked with\tdownloaded from"


def image_folder(root: Path, image: str, files: dict[str, bytes], distribution: str = "debian", release: str = "13") -> Path:
    """A folder as tools/gpl-source-bundle.sh writes it, with the given files under <distribution>/<package>/."""
    folder = root / f"franca-{image}-v0.1.0-gpl-source"
    folder.mkdir(parents=True)
    lines = [
        f"# Source of the GPL and LGPL packages in franca-{image} v0.1.0. The files are in the folders named in the file column.",
        HEADER,
    ]
    for relative, data in files.items():
        path = folder / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        package = relative.split("/")[1].split("_")[0]
        digest = hashlib.sha256(data).hexdigest()
        lines.append(
            f"{distribution}\t{release}\t{package}\t1.0-1\tGPL-2.0-only\t{relative}\t{len(data)}\t{digest}\tsize and SHA-256 in the .dsc\thttps://deb.debian.org/{relative}"
        )
    (folder / "MANIFEST.tsv").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (folder / "packages.json").write_text('{"packages": []}\n', encoding="utf-8")
    return folder


BASH = {"debian/bash_1.0-1/bash_1.0-1.dsc": b"made-up dsc", "debian/bash_1.0-1/bash_1.0.orig.tar.xz": b"made-up archive"}
SED = {"debian/sed_1.0-1/sed_1.0-1.dsc": b"made-up sed dsc"}
BUSYBOX = {"alpine/busybox-1.37.0-r19/APKBUILD": b"made-up APKBUILD"}


def test_images_with_the_same_debian_source_share_one_archive(tmp_path: Path) -> None:
    image_folder(tmp_path / "in", "app", BASH)
    image_folder(tmp_path / "in", "backup", {**BASH, **SED})
    image_folder(tmp_path / "in", "caddy", BUSYBOX, "alpine", "3.24")

    pack.pack(tmp_path / "in", "v0.1.0", tmp_path / "out")

    assert sorted(p.name for p in (tmp_path / "out").iterdir()) == [
        "franca-app-v0.1.0-gpl-source.manifest.tsv",
        "franca-backup-v0.1.0-gpl-source.manifest.tsv",
        "franca-caddy-v0.1.0-gpl-source.manifest.tsv",
        "franca-v0.1.0-gpl-source-alpine-3.24.tar",
        "franca-v0.1.0-gpl-source-debian-13.tar",
    ]
    with tarfile.open(tmp_path / "out" / "franca-v0.1.0-gpl-source-debian-13.tar") as archive:
        names = sorted(archive.getnames())
    top = "franca-v0.1.0-gpl-source-debian-13"
    assert names == [
        top,
        f"{top}/MANIFEST.tsv",
        f"{top}/debian",
        f"{top}/debian/bash_1.0-1",
        f"{top}/debian/bash_1.0-1/bash_1.0-1.dsc",
        f"{top}/debian/bash_1.0-1/bash_1.0.orig.tar.xz",
        f"{top}/debian/sed_1.0-1",
        f"{top}/debian/sed_1.0-1/sed_1.0-1.dsc",
        f"{top}/images",
        f"{top}/images/app.packages.json",
        f"{top}/images/backup.packages.json",
    ]


def test_each_image_manifest_lists_its_own_files_and_names_the_archive(tmp_path: Path) -> None:
    image_folder(tmp_path / "in", "app", BASH)
    image_folder(tmp_path / "in", "backup", {**BASH, **SED})

    pack.pack(tmp_path / "in", "v0.1.0", tmp_path / "out")

    lines = (tmp_path / "out" / "franca-app-v0.1.0-gpl-source.manifest.tsv").read_text(encoding="utf-8").splitlines()
    assert lines[0].startswith("# Source of the GPL and LGPL packages in franca-app v0.1.0.")
    assert lines[1] == "archive\t" + HEADER
    assert [line.split("\t")[0] for line in lines[2:]] == ["franca-v0.1.0-gpl-source-debian-13.tar"] * 2
    assert [line.split("\t")[6] for line in lines[2:]] == list(BASH)
    backup = (tmp_path / "out" / "franca-backup-v0.1.0-gpl-source.manifest.tsv").read_text(encoding="utf-8")
    assert "sed_1.0-1.dsc" in backup


def test_the_archive_manifest_names_the_images_of_each_file(tmp_path: Path) -> None:
    image_folder(tmp_path / "in", "app", BASH)
    image_folder(tmp_path / "in", "backup", {**BASH, **SED})

    pack.pack(tmp_path / "in", "v0.1.0", tmp_path / "out")

    with tarfile.open(tmp_path / "out" / "franca-v0.1.0-gpl-source-debian-13.tar") as archive:
        member = archive.extractfile("franca-v0.1.0-gpl-source-debian-13/MANIFEST.tsv")
        assert member is not None
        lines = member.read().decode().splitlines()
    assert lines[1] == "images\t" + HEADER
    assert [line.split("\t")[0] for line in lines[2:]] == ["app backup", "app backup", "backup"]


def test_the_archive_is_the_same_on_each_run(tmp_path: Path) -> None:
    image_folder(tmp_path / "in", "app", BASH)

    pack.pack(tmp_path / "in", "v0.1.0", tmp_path / "first")
    for path in (tmp_path / "in").rglob("*"):
        path.touch()
    pack.pack(tmp_path / "in", "v0.1.0", tmp_path / "second")

    name = "franca-v0.1.0-gpl-source-debian-13.tar"
    assert (tmp_path / "first" / name).read_bytes() == (tmp_path / "second" / name).read_bytes()
    with tarfile.open(tmp_path / "first" / name) as archive:
        assert {(m.mtime, m.uid, m.gid, m.uname, m.gname) for m in archive.getmembers()} == {(0, 0, 0, "", "")}


def test_the_same_file_with_different_content_in_two_images_stops_the_script(tmp_path: Path) -> None:
    image_folder(tmp_path / "in", "app", BASH)
    image_folder(tmp_path / "in", "backup", {**BASH, "debian/bash_1.0-1/bash_1.0-1.dsc": b"another dsc"})

    with pytest.raises(pack.PackError, match=r"bash_1\.0-1\.dsc.*app.*backup"):
        pack.pack(tmp_path / "in", "v0.1.0", tmp_path / "out")


def test_a_file_that_does_not_match_its_manifest_stops_the_script(tmp_path: Path) -> None:
    folder = image_folder(tmp_path / "in", "app", BASH)
    (folder / "debian/bash_1.0-1/bash_1.0.orig.tar.xz").write_bytes(b"changed")

    with pytest.raises(pack.PackError, match=r"bash_1\.0\.orig\.tar\.xz"):
        pack.pack(tmp_path / "in", "v0.1.0", tmp_path / "out")


def test_an_image_with_no_gpl_packages_gets_a_manifest_and_no_archive(tmp_path: Path) -> None:
    image_folder(tmp_path / "in", "status", {})

    pack.pack(tmp_path / "in", "v0.1.0", tmp_path / "out")

    assert sorted(p.name for p in (tmp_path / "out").iterdir()) == ["franca-status-v0.1.0-gpl-source.manifest.tsv"]


def test_the_command_exits_with_1_and_a_message_when_the_folders_do_not_match(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    image_folder(tmp_path / "in", "app", BASH)
    image_folder(tmp_path / "in", "backup", {**BASH, "debian/bash_1.0-1/bash_1.0-1.dsc": b"another dsc"})

    assert pack.main([str(tmp_path / "in"), "--version", "v0.1.0", "--out", str(tmp_path / "out")]) == 1
    assert "bash_1.0-1.dsc" in capsys.readouterr().err


def test_a_folder_with_no_image_folders_is_an_error(tmp_path: Path) -> None:
    (tmp_path / "in").mkdir()

    with pytest.raises(pack.PackError, match="no image folders"):
        pack.pack(tmp_path / "in", "v0.1.0", tmp_path / "out")
