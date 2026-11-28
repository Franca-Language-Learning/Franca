"""Copies the licence files of the installed Python packages into a folder, for the app image's licence folder.

    python -I tools/collect_python_licenses.py OUT [--path SITE_PACKAGES ...]

Run it with the Python of the environment whose packages are collected (in app.Dockerfile, /app/.venv/bin/python).
With --path, the given site-packages folders are read instead. The licence files are taken from each package's
.dist-info folder: the files under licenses/ (core metadata 2.4) and the licence, copying, notice and authors files
next to METADATA (older metadata). Each package's files go to OUT/<name>-<version>/, and OUT/packages.txt lists the
packages with the licence named in their metadata.

Some wheels contain compiled code from other projects, such as OpenSSL and Rust libraries in cryptography, which is
listed in an SBOM in .dist-info/sboms/ (core metadata 2.5, PEP 770). The SBOMs are copied to OUT/<name>-<version>/sboms/,
and this is noted on the package's line in packages.txt. The SBOMs name the licences of those libraries, but the wheels do not
have their licence texts.

The collection stops with exit code 1 if a package has no licence file, because its notice would be missing from the
image. Only the Python standard library is used.
"""

from __future__ import annotations

import argparse
import re
import shutil
import sys
from collections.abc import Iterable
from importlib.metadata import Distribution, distributions
from pathlib import Path, PurePosixPath

LICENCE_FILE = re.compile(r"^(licen[cs]e|copying|notice|authors|copyright)([.\-_].*)?$", re.IGNORECASE)
LICENCE_CLASSIFIER_PREFIX = "License :: "
SBOM_FOLDER = "sboms"


class MissingLicenceError(Exception):
    """Raised when installed packages have no licence file."""


def licence_files(distribution: Distribution) -> list[tuple[PurePosixPath, Path]]:
    """Returns the licence files of a package as (path in the output folder, path on disk) pairs."""
    found = []
    for entry in distribution.files or []:
        parts = PurePosixPath(entry).parts
        if not parts[0].endswith(".dist-info"):
            continue
        if len(parts) > 2 and parts[1] == "licenses":
            relative = PurePosixPath(*parts[2:])
        elif len(parts) == 2 and LICENCE_FILE.match(parts[1]):
            relative = PurePosixPath(parts[1])
        else:
            continue
        found.append((relative, Path(str(entry.locate()))))
    return sorted(found)


def sbom_files(distribution: Distribution) -> list[tuple[PurePosixPath, Path]]:
    """Returns the SBOMs in a package's .dist-info/sboms/ as (path in the output folder, path on disk) pairs."""
    found = []
    for entry in distribution.files or []:
        parts = PurePosixPath(entry).parts
        if len(parts) > 2 and parts[0].endswith(".dist-info") and parts[1] == SBOM_FOLDER:
            found.append((PurePosixPath(*parts[1:]), Path(str(entry.locate()))))
    return sorted(found)


def licence_name(distribution: Distribution) -> str:
    """The licence named in a package's metadata: the SPDX expression, the License field or the classifiers."""
    metadata = distribution.metadata
    expression = metadata.get("License-Expression")
    if expression:
        return str(expression)
    licence = metadata.get("License")
    if licence and "\n" not in licence and len(licence) <= 100:
        return str(licence)
    classifiers = [str(c).rsplit(" :: ", 1)[-1] for c in metadata.get_all("Classifier") or [] if c.startswith(LICENCE_CLASSIFIER_PREFIX)]
    return " / ".join(classifiers) or "see the licence files"


def collect(paths: Iterable[str] | None, out: Path) -> None:
    """Copies the licence files of the packages found on the given paths (or on sys.path) into out."""
    found = distributions(path=list(paths)) if paths is not None else distributions()
    lines: list[str] = []
    missing: list[str] = []
    for distribution in sorted(found, key=lambda d: d.metadata["Name"].lower()):
        name, version = distribution.metadata["Name"], distribution.version
        files = licence_files(distribution)
        if not files:
            missing.append(f"{name} {version}")
            continue
        sboms = sbom_files(distribution)
        folder = out / f"{name}-{version}"
        for relative, source in files + sboms:
            target = folder / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
        sbom_note = f" (compiled libraries listed in {SBOM_FOLDER}/)" if sboms else ""
        lines.append(f"{name} {version}: {licence_name(distribution)}{sbom_note}")
    if missing:
        raise MissingLicenceError("These packages have no licence file: " + ", ".join(missing))
    out.mkdir(parents=True, exist_ok=True)
    (out / "packages.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("out", type=Path, help="the folder to write the licence files to")
    parser.add_argument("--path", action="append", help="a site-packages folder to read instead of sys.path")
    arguments = parser.parse_args(argv)
    try:
        collect(arguments.path, arguments.out)
    except MissingLicenceError as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
