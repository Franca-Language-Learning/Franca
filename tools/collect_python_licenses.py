"""Copies the licence files of the installed Python packages into a folder, for the app image's licence folder.

    python -I tools/collect_python_licenses.py OUT [--path SITE_PACKAGES ...]

Run it with the Python of the environment whose packages are collected (in app.Dockerfile, /app/.venv/bin/python).
With --path, the given site-packages folders are read instead. The licence files are taken from each package's
.dist-info folder: the files under licenses/ (core metadata 2.4) and the licence, copying, notice and authors files
next to METADATA (older metadata). A licenses file next to METADATA is copied too, such as LICENSES_SOURCES in a spaCy
pipeline, which has the licences of the pipeline's training data. Each package's files go to OUT/<name>-<version>/, and OUT/packages.txt lists the
packages with the licence named in their metadata.

Some wheels contain compiled code from other projects, such as OpenSSL and Rust libraries in cryptography, which is
listed in an SBOM in .dist-info/sboms/ (core metadata 2.5, PEP 770). The SBOMs are copied to OUT/<name>-<version>/sboms/,
and this is noted on the package's line in packages.txt. The SBOMs name the licences of those libraries, but the wheels do not
have their licence texts.

The collection stops with exit code 1 if a package has no licence file, because its notice would be missing from the
image. A package whose wheel has no licence file, but which is built from the same source as another installed package,
can be given that package's files with --licence-from NAME=OTHER, for example sherpa-onnx-core=sherpa-onnx in the
speech image. A package that has its licence file somewhere else, such as onnxruntime in its package folder, can be
given the file with --licence-file NAME=PATH. Both are for packages whose licence a person has read. The collection
stops when the two packages of --licence-from have other versions, when a named file is empty, or when a name in
either option is not used, because the package is not installed or has a licence file of its own. Only the Python
standard library is used.
"""

from __future__ import annotations

import argparse
import re
import shutil
import sys
from collections.abc import Iterable, Mapping, Sequence
from importlib.metadata import Distribution, distributions
from pathlib import Path, PurePosixPath

LICENCE_FILE = re.compile(r"^(licen[cs]es?|copying|notice|authors|copyright)([.\-_].*)?$", re.IGNORECASE)
LICENCE_CLASSIFIER_PREFIX = "License :: "
SBOM_FOLDER = "sboms"
NO_LICENCE_NAME = "see the licence files"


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
    return " / ".join(classifiers) or NO_LICENCE_NAME


def normalised(name: str) -> str:
    """A package name as pip compares names (PEP 503): lower case, with runs of -, _ and . as one -."""
    return re.sub(r"[-_.]+", "-", name).lower()


def collect(
    paths: Iterable[str] | None,
    out: Path,
    licence_from: Mapping[str, str] | None = None,
    licence_files_for: Mapping[str, Sequence[Path]] | None = None,
) -> None:
    """Copies the licence files of the packages found on the given paths (or on sys.path) into out.

    For a package with no licence file in .dist-info, licence_from names the installed package whose files it takes,
    and licence_files_for names its licence files on disk.
    """
    found = sorted(distributions(path=list(paths)) if paths is not None else distributions(), key=lambda d: d.metadata["Name"].lower())
    by_name = {normalised(distribution.metadata["Name"]): distribution for distribution in found}
    sources = {normalised(name): normalised(other) for name, other in (licence_from or {}).items()}
    named_files = {normalised(name): list(files) for name, files in (licence_files_for or {}).items()}
    lines: list[str] = []
    missing: list[str] = []
    problems: list[str] = []
    used: set[str] = set()
    for distribution in found:
        name, version = distribution.metadata["Name"], distribution.version
        key = normalised(name)
        files = licence_files(distribution)
        licence = licence_name(distribution)
        source_note = ""
        if not files and key in sources and sources[key] in by_name:
            used.add(key)
            other = by_name[sources[key]]
            if other.version != version:
                problems.append(
                    f"{name} {version} cannot take the licence files of {other.metadata['Name']} {other.version}, another version"
                )
                continue
            files = licence_files(other)
            source_note = f" (the licence files of {other.metadata['Name']}, which is built from the same source)"
            if licence == NO_LICENCE_NAME:
                licence = licence_name(other)
        elif not files and key in named_files:
            used.add(key)
            empty = [str(path) for path in named_files[key] if path.stat().st_size == 0]
            if empty:
                problems.append(f"the licence file named for {name} is empty: {', '.join(empty)}")
                continue
            files = [(PurePosixPath(path.name), path) for path in named_files[key]]
            source_note = " (licence files named in the image build)"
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
        lines.append(f"{name} {version}: {licence}{source_note}{sbom_note}")
    unused = sorted((set(sources) | set(named_files)) - used)
    if unused:
        problems.append(
            "these --licence-from or --licence-file names were not used, because the package is not installed or has its"
            " own licence file: " + ", ".join(unused)
        )
    if missing:
        problems.append("these packages have no licence file: " + ", ".join(missing))
    if problems:
        raise MissingLicenceError("; ".join(problems))
    out.mkdir(parents=True, exist_ok=True)
    (out / "packages.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("out", type=Path, help="the folder to write the licence files to")
    parser.add_argument("--path", action="append", help="a site-packages folder to read instead of sys.path")
    parser.add_argument(
        "--licence-from",
        action="append",
        default=[],
        metavar="NAME=OTHER",
        help="use the licence files of OTHER for NAME, a package built from the same source whose wheel has none",
    )
    parser.add_argument(
        "--licence-file",
        action="append",
        default=[],
        metavar="NAME=PATH",
        help="a licence file of NAME, a package whose wheel has none in .dist-info (can be given more than once)",
    )
    arguments = parser.parse_args(argv)
    try:
        pairs = [entry.split("=", 1) for entry in arguments.licence_from + arguments.licence_file]
        if any(len(pair) != 2 for pair in pairs):
            parser.error("--licence-from and --licence-file take NAME=VALUE")
        named: dict[str, list[Path]] = {}
        for name, path in pairs[len(arguments.licence_from) :]:
            named.setdefault(name, []).append(Path(path))
        collect(arguments.path, arguments.out, dict(pairs[: len(arguments.licence_from)]), named)
    except MissingLicenceError as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
