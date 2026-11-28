"""Lists the Debian and Alpine source packages under the GPL, LGPL or AGPL in an image's SPDX SBOM.

The source of these packages is attached to each Franca release (docs/verifying-releases.md, "Source of the GPL and LGPL
packages"). This script reads the SBOM that Syft writes for an image (spdx-json) and finds the OS packages, the packages
whose purl starts with pkg:deb/ or pkg:apk/. A package is listed when its declared and concluded licences, read
together, name a GPL, LGPL or AGPL licence of any version, alone or in a combined expression (AND, OR, WITH). Licences
that Syft could not match to an SPDX identifier are written as LicenseRef-<name>, and those are read by their name and
by their text in the SBOM. Exceptions such as the GCC Runtime Library Exception do not matter: the package is listed.

Syft names a Debian copyright file that it cannot match to SPDX identifiers by its SHA-256, as
LicenseRef-<SHA-256>, and leaves its text out of the SBOM. That is no licence information, so such a package is
treated like a package with no licence, also when other licences of the package were read and none of them is in the
GPL family. Its licence can be read from the copyright file by a person and written in
tools/gpl_licence_reviewed.txt, with the LicenseRef, so that a changed copyright file needs a new review.

The packages are grouped by source package, with the exact source version:

  - Debian: the source package is the purl's upstream qualifier, written by Syft as <source> or <source>@<version>.
    With no version there, the source version is the binary package's version. With no upstream qualifier, the
    source package has the binary package's name and version.
  - Alpine: the source package is the origin (the upstream qualifier), and its version is the package's version.

OS packages with no licence in the SBOM, and no reviewed licence, are listed apart under "unknown", and each one is
printed as a GitHub warning. The OS source packages that are not listed are printed with their licences, so that the
decision for each one is in the log.

With --package-database, the image's /var/lib/dpkg/status or /lib/apk/db/installed is read as well. Each installed
source package, at its source version, has to be in the SBOM; a missing one is an error. For Alpine, the aports
commit that each package was built from (the c: line) is added to the list for tools/fetch_gpl_sources.py.

  python3 -I tools/list_gpl_packages.py sbom.spdx.json [--json gpl-packages.json] [--package-database FILE]
      [--reviewed tools/gpl_licence_reviewed.txt] [--fail-on-unknown]

The list is printed, and with --json it is written as JSON for tools/fetch_gpl_sources.py. Exit codes: 0 when the
SBOM was read and the checks passed, 1 when an installed source package is missing from the SBOM or, with
--fail-on-unknown, when a package has no licence, and 2 when a file could not be read or a package's purl has no
distro qualifier. Only the Python standard library is needed, and the code is kept to syntax that Python 3.10 reads,
so the runner's own Python can run it.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections.abc import Iterator, Sequence
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import unquote

NO_LICENCE = {"", "NOASSERTION", "NONE"}
OPERATORS = {"AND", "OR", "WITH"}
LICENCE_REF = "LicenseRef-"
# A GPL, LGPL or AGPL licence identifier, such as GPL-2.0-only, GPL-2+, GPLv3, LGPL-2.1 or GNU-GPL-2, in lower case.
GPL_IDENTIFIER = re.compile(r"^(?:gnu[-_. ]?)?[al]?gpl(?:v?\d|[-_.+ ]|$)")
# The licence's name, in lower case, with hyphens, underscores and dots read as spaces.
GPL_NAME = re.compile(r"\b(?:lesser |library |affero )?general public licen[cs]e\b")
# A GPL, LGPL or AGPL identifier as a word in a licence text, such as /usr/share/common-licenses/GPL-2.
GPL_WORD = re.compile(r"(?<![a-z0-9])(?:gnu[-_ ]?)?[al]?gpl(?:v?\d|-|(?![a-z0-9]))")
# SPDX identifiers of GPL-family licences that the patterns above do not find, in lower case.
OTHER_GPL_FAMILY = {"ecos-2.0", "smail-gpl", "wxwindows"}
# The name that Syft gives a licence text that it identifies by its SHA-256 only.
CHECKSUM_NAME = re.compile(r"^sha256:[0-9a-f]{64}$")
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
    # The aports commit that an Alpine package was built from, from the image's package database; "" when not known.
    commit: str = ""


@dataclass(frozen=True)
class Installed:
    """A binary package in the image's package database, with its source package and source version."""

    distribution: str
    name: str
    version: str
    source: str
    source_version: str
    commit: str = ""


@dataclass
class Findings:
    packages: list[SourcePackage]
    # "<distribution> <source> <licence reference> (<binary> <version>, ...)" for packages with no licence.
    unknown: list[str]
    # "<distribution> <release> <source> <version>  <licence>" for the OS source packages that are not listed.
    not_listed: list[str] = field(default_factory=list)
    # "<distribution> <source> <version> (<binary>, ...)" for installed source packages that are not in the SBOM.
    missing: list[str] = field(default_factory=list)


# The licence of a source package, written by a person, by (distribution, source package, licence reference in the
# SBOM). The reference is NOASSERTION for a package with no licence at all.
Reviewed = dict[tuple[str, str, str], str]
# The name and the text of each LicenseRef in the SBOM's extracted licence information.
LicenceTexts = dict[str, tuple[str, str]]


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


def _names_gpl(identifier: str) -> bool:
    lower = identifier.lower()
    return bool(GPL_IDENTIFIER.match(lower) or lower in OTHER_GPL_FAMILY or GPL_NAME.search(re.sub(r"[-_.]+", " ", lower)))


def _text_names_gpl(text: str) -> bool:
    lower = text.lower()
    return bool(GPL_WORD.search(lower) or GPL_NAME.search(re.sub(r"[-_.]+", " ", lower)))


def is_gpl_family(expression: str, texts: LicenceTexts | None = None) -> bool:
    """True when the expression names a GPL, LGPL or AGPL licence. A LicenseRef- identifier is also read by its name
    and its text in the SBOM's extracted licence information, given in texts."""
    if expression.strip() in NO_LICENCE:
        return False
    for licence in _licence_ids(expression):
        if _names_gpl(licence.removeprefix(LICENCE_REF)):
            return True
        name, text = (texts or {}).get(licence, ("", ""))
        if (name and _names_gpl(name)) or (text not in NO_LICENCE and _text_names_gpl(text)):
            return True
    return False


def has_licence_information(expression: str, texts: LicenceTexts) -> bool:
    """False for no licence, and for a licence that is only LicenseRefs to copyright files that Syft names by their
    SHA-256 and whose text is not in the SBOM."""
    if expression.strip() in NO_LICENCE:
        return False
    for licence in _licence_ids(expression):
        name, text = texts.get(licence, ("", ""))
        if not (licence.startswith(LICENCE_REF) and CHECKSUM_NAME.match(name) and text.strip() in NO_LICENCE):
            return True
    return False


def unread_copyright_files(expression: str, texts: LicenceTexts) -> list[str]:
    """The LicenseRefs in the expression to copyright files that Syft names by their SHA-256 only, with no text."""
    unread = []
    for licence in _licence_ids(expression):
        name, text = texts.get(licence, ("", ""))
        if licence.startswith(LICENCE_REF) and CHECKSUM_NAME.match(name) and text.strip() in NO_LICENCE and licence not in unread:
            unread.append(licence)
    return sorted(unread)


def read_reviewed(path: Path) -> Reviewed:
    """Reads tools/gpl_licence_reviewed.txt: distribution, source package, licence reference and the licence, on one
    line, separated by spaces. Several licence references of one package are joined with +. Lines starting with # are
    comments."""
    reviewed: Reviewed = {}
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        parts = line.split(None, 3)
        if len(parts) != 4:
            raise SbomError(f"{path}, line {number}: expected the distribution, source package, licence reference and licence.")
        reviewed[(parts[0], parts[1], parts[2])] = parts[3].strip()
    return reviewed


def _stanzas(text: str) -> Iterator[dict[str, str]]:
    """The records of a dpkg status file or an apk database, separated by empty lines. Continuation lines are left out."""
    record: dict[str, str] = {}
    for line in text.splitlines() + [""]:
        if not line.strip():
            if record:
                yield record
            record = {}
        elif line[:1] not in (" ", "\t") and ":" in line:
            key, _, value = line.partition(":")
            record[key] = value.strip()


def parse_package_database(text: str) -> list[Installed]:
    """The installed packages in a dpkg status file (/var/lib/dpkg/status) or an apk database (/lib/apk/db/installed)."""
    installed = []
    for record in _stanzas(text):
        if "Package" in record:
            if not record.get("Status", "").endswith(" installed"):
                continue
            source, _, source_version = record.get("Source", record["Package"]).partition(" ")
            version = record.get("Version", "")
            installed.append(Installed("debian", record["Package"], version, source, source_version.strip("()") or version))
        elif "P" in record:
            version = record.get("V", "")
            installed.append(Installed("alpine", record["P"], version, record.get("o") or record["P"], version, record.get("c", "")))
    return installed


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
    """The release from a distro qualifier: 13 from debian-13 or debian-13.8 (the point releases of Debian 13 share
    one archive), and the branch 3.23 from alpine-3.23.0."""
    prefix = f"{distribution}-"
    if not distro.startswith(prefix):
        raise SbomError(f"The purl {purl} has no distro qualifier for {distribution}, so the source release is not known.")
    release = distro.removeprefix(prefix)
    return ".".join(release.split(".")[:2]) if distribution == "alpine" else release.split(".")[0]


def _purl(entry: dict[str, Any]) -> str | None:
    for reference in entry.get("externalRefs") or []:
        if reference.get("referenceType") == "purl":
            return str(reference.get("referenceLocator", ""))
    return None


def _licence(entry: dict[str, Any]) -> str:
    """The declared and the concluded licence of an SBOM entry, joined with AND when both have a value."""
    values = [str(entry.get(key) or "").strip() for key in ("licenseDeclared", "licenseConcluded")]
    values = [value for value in values if value not in NO_LICENCE]
    if len(values) == 2 and values[0] != values[1]:
        return " AND ".join(f"({value})" for value in values)
    return values[0] if values else ""


def gpl_packages(document: dict[str, Any], installed: list[Installed] | None = None, reviewed: Reviewed | None = None) -> Findings:
    """The GPL-family source packages in an SPDX document, sorted by distribution and name, the OS packages that have
    no licence in it, and the OS source packages that are not listed. With the image's installed packages, the
    installed source packages that are missing from the SBOM are given too, and Alpine packages get their aports
    commit. A package with no licence information gets its licence from reviewed, when it is there."""
    if not isinstance(document.get("packages"), list):
        raise SbomError("The file is not an SPDX JSON document: it has no list of packages.")
    texts: LicenceTexts = {
        str(info.get("licenseId")): (str(info.get("name") or ""), str(info.get("extractedText") or ""))
        for info in document.get("hasExtractedLicensingInfos") or []
    }
    commits = {(i.distribution, i.source, i.source_version): i.commit for i in installed or [] if i.commit}
    sources: dict[tuple[str, str, str, str], SourcePackage] = {}
    others: dict[tuple[str, str, str, str], set[str]] = {}
    unknown: dict[tuple[str, str, str], list[str]] = {}
    in_sbom: set[tuple[str, str, str]] = set()
    for entry in document["packages"]:
        purl = _purl(entry)
        if purl is None:
            continue
        kind, name, version, qualifiers = _parse_purl(purl)
        distribution = DISTRIBUTIONS.get(kind)
        if distribution is None:
            continue
        release = _release(distribution, qualifiers.get("distro", ""), purl)
        upstream = qualifiers.get("upstream", "")
        source, _, source_version = upstream.partition("@")
        key = (distribution, release, source or name, source_version or version)
        in_sbom.add((distribution, key[2], key[3]))
        licence = _licence(entry)
        readable = has_licence_information(licence, texts)
        unread = unread_copyright_files(licence, texts)
        if not readable or (unread and not is_gpl_family(licence, texts)):
            # Several references are joined with + so that the key stays one field in the reviewed list.
            reference = "+".join(unread) or licence or "NOASSERTION"
            licence_from_review = (reviewed or {}).get((distribution, key[2], reference), "")
            if not licence_from_review:
                unknown.setdefault((distribution, key[2], reference), []).append(f"{name} {version}")
                continue
            licence = f"({licence}) AND ({licence_from_review})" if readable else licence_from_review
        if not is_gpl_family(licence, texts):
            others.setdefault(key, set()).add(licence)
            continue
        found = sources.setdefault(
            key, SourcePackage(*key, arch=qualifiers.get("arch", ""), commit=commits.get((distribution, key[2], key[3]), ""))
        )
        if licence not in found.licences:
            found.licences.append(licence)
        found.binaries.append(f"{name} {version}")
    packages = sorted(sources.values(), key=lambda p: (p.distribution, p.release, p.source, p.version))
    for found in packages:
        found.licences.sort()
        found.binaries.sort()
    not_listed = [
        f"{d} {r} {s} {v}  {'; '.join(sorted(licences))}"
        for (d, r, s, v), licences in sorted(others.items())
        if (d, r, s, v) not in sources
    ]
    missing: dict[tuple[str, str, str], list[str]] = {}
    for package in installed or []:
        if (package.distribution, package.source, package.source_version) not in in_sbom:
            missing.setdefault((package.distribution, package.source, package.source_version), []).append(package.name)
    return Findings(
        packages,
        [f"{d} {s} {reference} ({', '.join(sorted(binaries))})" for (d, s, reference), binaries in sorted(unknown.items())],
        not_listed,
        [f"{d} {s} {v} ({', '.join(sorted(names))})" for (d, s, v), names in sorted(missing.items())],
    )


def main(arguments: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="List the GPL, LGPL and AGPL source packages in an image's SPDX SBOM.")
    parser.add_argument("sbom", type=Path, help="the SBOM, in SPDX JSON as Syft writes it")
    parser.add_argument("--json", type=Path, help="write the list to this file as JSON")
    parser.add_argument("--package-database", type=Path, help="the image's /var/lib/dpkg/status or /lib/apk/db/installed")
    parser.add_argument("--reviewed", type=Path, help="licences read by a person (tools/gpl_licence_reviewed.txt)")
    parser.add_argument("--fail-on-unknown", action="store_true", help="exit with 1 when a package has no licence")
    options = parser.parse_args(arguments)
    try:
        installed = parse_package_database(options.package_database.read_text(encoding="utf-8")) if options.package_database else None
        reviewed = read_reviewed(options.reviewed) if options.reviewed else None
        findings = gpl_packages(json.loads(options.sbom.read_text(encoding="utf-8")), installed, reviewed)
    except (OSError, ValueError, SbomError) as error:
        print(f"{options.sbom} could not be read: {error}", file=sys.stderr)
        return 2
    print(f"GPL, LGPL and AGPL source packages in {options.sbom}: {len(findings.packages)}")
    for found in findings.packages:
        print(f"  {found.distribution} {found.release}  {found.source} {found.version}  {'; '.join(found.licences)}")
    print(f"OS source packages that are not listed, with their licences: {len(findings.not_listed)}")
    for line in findings.not_listed:
        print(f"  {line}")
    status = 0
    if findings.unknown:
        print(f"OS packages with no licence in the SBOM and none in the reviewed list: {len(findings.unknown)}")
        for line in findings.unknown:
            print(f"::warning title=No licence in SBOM::{line}")
        if options.fail_on_unknown:
            print("Read their licences in the image's copyright files and add them to tools/gpl_licence_reviewed.txt.")
            status = 1
    if installed is not None:
        print(f"Packages in the image's package database: {len(installed)}. Source packages missing from the SBOM: {len(findings.missing)}")
        for line in findings.missing:
            print(f"::error title=Package not in SBOM::{line}")
        if findings.missing:
            status = 1
    if options.json:
        written = {
            "packages": [asdict(found) for found in findings.packages],
            "unknown": findings.unknown,
            "not_listed": findings.not_listed,
        }
        options.json.write_text(json.dumps(written, indent=2) + "\n", encoding="utf-8")
    return status


if __name__ == "__main__":
    sys.exit(main())
