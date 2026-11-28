"""Packs the source of the GPL and LGPL packages of all the images into one archive per distribution release.

tools/gpl-source-bundle.sh writes a folder for each image, franca-<image>-<version>-gpl-source/, with the source
folders, MANIFEST.tsv and packages.json (docs/verifying-releases.md, "Source of the GPL and LGPL packages"). The images
that share a base image have mostly the same source packages, so this script writes the release attachments with one
copy of each file:

  franca-<version>-gpl-source-<distribution>-<release>.tar   the source folders of all the images on that release,
                                                             MANIFEST.tsv with the images of each file, and
                                                             images/<image>.packages.json
  franca-<image>-<version>-gpl-source.manifest.tsv           the image's files, with the archive that each one is in

A file that two images have at the same path has to have the same SHA-256 in both, and each file has to match the
SHA-256 in its image's manifest; otherwise the script stops. The archives are the same on each run with the same
files: the members are sorted by name, with time 0 and owner 0.

  python3 -I tools/pack_gpl_sources.py IN --version v0.1.0 --out OUT

Exit codes: 0 when the attachments were written, 1 when the folders do not match their manifests or each other. Only
the Python standard library is needed, and the code is kept to syntax that Python 3.10 reads, so the runner's own
Python can run it.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import re
import sys
import tarfile
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

FILE_COLUMN = "file"
SHA256_COLUMN = "sha256"


class PackError(Exception):
    """The image folders do not match their manifests, or two images have different files at the same path."""


@dataclass
class ImageFolder:
    image: str
    path: Path
    title: str
    header: list[str]
    rows: list[list[str]]


@dataclass
class ArchiveFile:
    """A file in an archive: the folder it is copied from, its SHA-256, its manifest row and the images that have it."""

    source: Path
    sha256: str
    row: list[str]
    images: list[str] = field(default_factory=list)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for block in iter(lambda: file.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _read_image_folders(folder: Path, version: str) -> list[ImageFolder]:
    pattern = re.compile(rf"^franca-(?P<image>.+)-{re.escape(version)}-gpl-source$")
    found = []
    for path in sorted(folder.iterdir()):
        match = pattern.match(path.name)
        if not match or not path.is_dir():
            continue
        lines = (path / "MANIFEST.tsv").read_text(encoding="utf-8").splitlines()
        if len(lines) < 2 or not lines[0].startswith("#"):
            raise PackError(f"{path / 'MANIFEST.tsv'} has no title line and header.")
        header = lines[1].split("\t")
        rows = [line.split("\t") for line in lines[2:] if line]
        if any(len(row) != len(header) for row in rows) or FILE_COLUMN not in header or SHA256_COLUMN not in header:
            raise PackError(f"{path / 'MANIFEST.tsv'} does not have the columns of its header.")
        found.append(ImageFolder(match["image"], path, lines[0], header, rows))
    if not found:
        raise PackError(f"{folder} has no image folders named franca-<image>-{version}-gpl-source.")
    if len({tuple(image.header) for image in found}) != 1:
        raise PackError("The image manifests have different columns.")
    return found


def _add(archive: tarfile.TarFile, name: str, data: bytes | None = None, source: Path | None = None) -> None:
    """Adds a folder (no data and no source) or a file, with time 0, owner 0 and plain permissions."""
    member = tarfile.TarInfo(name)
    member.mtime = 0
    member.uid = member.gid = 0
    member.uname = member.gname = ""
    if data is None and source is None:
        member.type = tarfile.DIRTYPE
        member.mode = 0o755
        archive.addfile(member)
        return
    member.mode = 0o644
    if source is not None:
        member.size = source.stat().st_size
        with source.open("rb") as file:
            archive.addfile(member, file)
    else:
        assert data is not None
        member.size = len(data)
        archive.addfile(member, io.BytesIO(data))


def _write_archive(path: Path, top: str, files: dict[str, ArchiveFile], extra: dict[str, bytes]) -> None:
    entries: dict[str, ArchiveFile | bytes] = {**files, **extra}
    folders = {top}
    for relative in entries:
        parts = relative.split("/")[:-1]
        folders.update(f"{top}/{'/'.join(parts[: n + 1])}" for n in range(len(parts)))
    with tarfile.open(path, "w", format=tarfile.GNU_FORMAT) as archive:
        for name in sorted(folders | {f"{top}/{relative}" for relative in entries}):
            relative = name[len(top) + 1 :]
            entry = entries.get(relative)
            if name in folders:
                _add(archive, name)
            elif isinstance(entry, ArchiveFile):
                _add(archive, name, source=entry.source)
            else:
                _add(archive, name, data=entry)


def pack(folder: Path, version: str, out: Path) -> list[Path]:
    """Writes the archives and the image manifests to out, and returns their paths."""
    images = _read_image_folders(folder, version)
    header = images[0].header
    file_column, sha_column = header.index(FILE_COLUMN), header.index(SHA256_COLUMN)
    distribution_column, release_column = header.index("distribution"), header.index("release")
    archives: dict[str, dict[str, ArchiveFile]] = {}
    archive_images: dict[str, list[str]] = {}
    image_rows: dict[str, list[list[str]]] = {}
    for image in images:
        image_rows[image.image] = []
        for row in image.rows:
            relative, sha256 = row[file_column], row[sha_column]
            source = image.path / relative
            if relative.startswith("/") or ".." in relative.split("/") or not source.is_file() or _sha256(source) != sha256:
                raise PackError(f"{source} is missing or does not match the SHA-256 in the manifest of {image.image}.")
            name = f"franca-{version}-gpl-source-{row[distribution_column]}-{row[release_column]}.tar"
            files = archives.setdefault(name, {})
            known = files.setdefault(relative, ArchiveFile(source, sha256, row))
            if known.sha256 != sha256:
                raise PackError(f"{relative} differs between the images {', '.join(known.images)} and {image.image}.")
            known.images.append(image.image)
            if image.image not in archive_images.setdefault(name, []):
                archive_images[name].append(image.image)
            image_rows[image.image].append([name, *row])
    out.mkdir(parents=True, exist_ok=True)
    written = []
    for name, files in sorted(archives.items()):
        top = name.removesuffix(".tar")
        manifest = [
            f"# Source of the GPL and LGPL packages in {top}. The images column names the images with each file.",
            "\t".join(["images", *header]),
        ]
        manifest += ["\t".join([" ".join(entry.images), *entry.row]) for _, entry in sorted(files.items())]
        extra = {"MANIFEST.tsv": ("\n".join(manifest) + "\n").encode()}
        by_image = {image.image: image for image in images}
        for image_name in archive_images[name]:
            extra[f"images/{image_name}.packages.json"] = (by_image[image_name].path / "packages.json").read_bytes()
        _write_archive(out / name, top, files, extra)
        written.append(out / name)
    for image in images:
        path = out / f"franca-{image.image}-{version}-gpl-source.manifest.tsv"
        lines = [image.title, "\t".join(["archive", *header]), *("\t".join(row) for row in image_rows[image.image])]
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        written.append(path)
    return written


def main(arguments: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Pack the GPL source folders of the images into one archive per distribution release.")
    parser.add_argument("folder", type=Path, help="the folder with the franca-<image>-<version>-gpl-source folders")
    parser.add_argument("--version", required=True, help="the release version, such as v0.1.0")
    parser.add_argument("--out", type=Path, required=True, help="the folder for the release attachments")
    options = parser.parse_args(arguments)
    try:
        written = pack(options.folder, options.version, options.out)
    except (OSError, PackError) as error:
        print(f"The GPL source could not be packed. {error}", file=sys.stderr)
        return 1
    for path in written:
        print(f"Wrote {path} ({path.stat().st_size / 1_000_000:.1f} MB).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
