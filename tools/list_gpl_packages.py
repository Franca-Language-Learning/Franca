"""Lists the Debian and Alpine source packages under the GPL, LGPL or AGPL in an image's SPDX SBOM.

The source of these packages is attached to each Franca release (docs/verifying-releases.md, "Source of the GPL and
LGPL packages"). This script reads the SBOM that Syft writes for an image (spdx-json) and finds the OS packages, the
packages whose purl starts with pkg:deb/ or pkg:apk/. A package is listed when its declared or concluded licence
names a GPL, LGPL or AGPL licence of any version, alone or in a combined expression (AND, OR, WITH). Licences that
Syft could not match to an SPDX identifier are written as LicenseRef-<name>, and those are read by their name.

The packages are grouped by source package, with the exact source version:

  - Debian: the source package is the purl's upstream qualifier, written by Syft as <source> or <source>@<version>.
    With no version there, the source version is the binary package's version. With no upstream qualifier, the
    source package has the binary package's name and version.
  - Alpine: the source package is the origin (the upstream qualifier), and its version is the package's version.

OS packages with no licence in the SBOM are listed apart, under "unknown", so that a reviewer can check them.

  python3 -I tools/list_gpl_packages.py sbom.spdx.json [--json gpl-packages.json]

The list is printed, and with --json it is written as JSON for tools/fetch_gpl_sources.py. Exit codes: 0 when the
SBOM was read, 2 when it could not be read or a package's purl has no distro qualifier. Only the Python standard
library is needed, and the code is kept to syntax that Python 3.10 reads, so the runner's own Python can run it.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections.abc import Sequence
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import unquote

NO_LICENCE = {"", "NOASSERTION", "NONE"}
OPERATORS = {"AND", "OR", "WITH"}
LICENCE_REF = "LicenseRef-"
# A GPL, LGPL or AGPL licence identifier, such as GPL-2.0-only, GPL-2+, GPLv3, LGPL-2.1 or GNU-GPL-2, in lower case.
GPL_IDENTIFIER = re.compile(r"^(?:gnu[-_. ]?)?[al]?gpl(?:v?\d|[-_.+ ]|$)")
GPL_NAME = re.compile(r"\b(?:lesser |library |affero )?general public licen[cs]e\b")
DISTRIBUTIONS = {"deb": "debian", "apk": "alpine"}


class SbomError(Exception):
    """The SBOM could not be read, or a package in it has a purl that the source cannot be found from."""


@dataclass
class SourcePackage:
    """A source package with one or more binary packages in the image."""

    distribution: str
    release: str
    source: str
    version: str
    arch: str
    licences: list[str] = field(default_factory=list)
    binaries: list[str] = field(default_factory=list)


@dataclass
class Findings:
    packages: list[SourcePackage]
    unknown: list[str]


def _licence_ids(expression: str) -> list[str]:
    """The licence identifiers in an SPDX expression, without the operators and the exceptions after WITH."""
    ids: list[str] = []
    after_with = False
    for token in re.split(r"[\s()]+", expression):
        if not token:
            continue
        if token.upper() in OPERATORS:
            after_with = token.upper() == "WITH"
            continue
        if not after_with:
            ids.append(token)
        after_with = False
    return ids


def is_gpl_family(expression: str, names: dict[str, str] | None = None) -> bool:
    """True when the expression names a GPL, LGPL or AGPL licence. A LicenseRef- identifier is also read by its name
    in the SBOM's extracted licence information, given in names."""
    if expression.strip() in NO_LICENCE:
        return False
    for licence in _licence_ids(expression):
        candidates = [licence.removeprefix(LICENCE_REF)]
        if names and licence in names:
            candidates.append(names[licence])
        for candidate in candidates:
            lower = candidate.lower()
            if GPL_IDENTIFIER.match(lower) or GPL_NAME.search(lower):
                return True
    return False


def _parse_purl(purl: str) -> tuple[str, str, str, dict[str, str]]:
    """The type, name, version and qualifiers of a purl such as pkg:deb/debian/bash@5.2.37-2?arch=amd64."""
    without_subpath = purl.split("#", 1)[0]
    path, _, query = without_subpath.partition("?")
    kind, _, rest = path.removeprefix("pkg:").partition("/")
    name_part, _, version = rest.rpartition("@") if "@" in rest else (rest, "", "")
    qualifiers = {}
    for pair in filter(None, query.split("&")):
        key, _, value = pair.partition("=")
        qualifiers[key] = unquote(value)
    return kind, unquote(name_part.split("/")[-1]), unquote(version), qualifiers


def _release(distribution: str, distro: str, purl: str) -> str:
    """The release from a distro qualifier: 13 from debian-13, and the branch 3.23 from alpine-3.23.0."""
    prefix = f"{distribution}-"
    if not distro.startswith(prefix):
        raise SbomError(f"The purl {purl} has no distro qualifier for {distribution}, so the source release is not known.")
    release = distro.removeprefix(prefix)
    return ".".join(release.split(".")[:2]) if distribution == "alpine" else release


def _purl(entry: dict[str, Any]) -> str | None:
    for reference in entry.get("externalRefs") or []:
        if reference.get("referenceType") == "purl":
            return str(reference.get("referenceLocator", ""))
    return None


def _declared_licence(entry: dict[str, Any]) -> str:
    for key in ("licenseDeclared", "licenseConcluded"):
        value = str(entry.get(key) or "").strip()
        if value not in NO_LICENCE:
            return value
    return ""


def gpl_packages(document: dict[str, Any]) -> Findings:
    """The GPL-family source packages in an SPDX document, sorted by distribution and name, and the OS packages
    that have no licence in it."""
    if not isinstance(document.get("packages"), list):
        raise SbomError("The file is not an SPDX JSON document: it has no list of packages.")
    names = {
        str(info.get("licenseId")): str(info.get("name") or info.get("extractedText") or "")
        for info in document.get("hasExtractedLicensingInfos") or []
    }
    sources: dict[tuple[str, str, str, str], SourcePackage] = {}
    unknown: set[str] = set()
    for entry in document["packages"]:
        purl = _purl(entry)
        if purl is None:
            continue
        kind, name, version, qualifiers = _parse_purl(purl)
        distribution = DISTRIBUTIONS.get(kind)
        if distribution is None:
            continue
        licence = _declared_licence(entry)
        if not licence:
            unknown.add(f"{name} {version}")
            continue
        if not is_gpl_family(licence, names):
            continue
        release = _release(distribution, qualifiers.get("distro", ""), purl)
        upstream = qualifiers.get("upstream", "")
        source, _, source_version = upstream.partition("@")
        key = (distribution, release, source or name, source_version or version)
        found = sources.setdefault(key, SourcePackage(*key, arch=qualifiers.get("arch", "")))
        if licence not in found.licences:
            found.licences.append(licence)
        found.binaries.append(f"{name} {version}")
    packages = sorted(sources.values(), key=lambda p: (p.distribution, p.release, p.source, p.version))
    for found in packages:
        found.licences.sort()
        found.binaries.sort()
    return Findings(packages, sorted(unknown))


def main(arguments: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="List the GPL, LGPL and AGPL source packages in an image's SPDX SBOM.")
    parser.add_argument("sbom", type=Path, help="the SBOM, in SPDX JSON as Syft writes it")
    parser.add_argument("--json", type=Path, help="write the list to this file as JSON")
    options = parser.parse_args(arguments)
    try:
        findings = gpl_packages(json.loads(options.sbom.read_text(encoding="utf-8")))
    except (OSError, ValueError, SbomError) as error:
        print(f"{options.sbom} could not be read: {error}", file=sys.stderr)
        return 2
    print(f"GPL, LGPL and AGPL source packages in {options.sbom}: {len(findings.packages)}")
    for found in findings.packages:
        print(f"  {found.distribution} {found.release}  {found.source} {found.version}  {'; '.join(found.licences)}")
    if findings.unknown:
        print(f"OS packages with no licence in the SBOM, to be checked by hand: {len(findings.unknown)}")
        for name in findings.unknown:
            print(f"  {name}")
    if options.json:
        written = {"packages": [asdict(found) for found in findings.packages], "unknown": findings.unknown}
        options.json.write_text(json.dumps(written, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
