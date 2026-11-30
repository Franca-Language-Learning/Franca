"""Downloads the exact source of the GPL and LGPL packages that tools/list_gpl_packages.py lists for an image.

The source is attached to each Franca release (docs/verifying-releases.md, "Source of the GPL and LGPL packages").

Debian: the .dsc file of the source package at the listed version, and the files named in it, from the pool of
deb.debian.org (the main archive, then the security archive). A version that is no longer there is downloaded from
snapshot.debian.org, whose files are checked against the SHA-1 that snapshot.debian.org names them by. The .dsc must
name the same source package and version, and each file is checked against its size and SHA-256 in the .dsc.

Alpine: the folder of the origin in the aports repository on gitlab.alpinelinux.org, at the commit that the package
was built from, which is the c: line of the package in the image's /lib/apk/db/installed. The folder has the APKBUILD,
the patches, and the install and trigger scripts. The APKBUILD must give the listed pkgver and pkgrel. The remote files
in its source list are downloaded from distfiles.alpinelinux.org, in the folder of the Alpine branch and then in the
edge folder, or from their own address when distfiles does not have them. The edge folder is tried because a package
that was built in edge before the branch was made can be missing from the branch folder, and the own address can refuse
scripts (since 30 November 2026, gitlab.alpinelinux.org answers HTTP 418 to downloads of its /-/archive/ pages). A
file from any of these addresses is used only when it matches its SHA-512 in the APKBUILD. The files in the source list are checked against their SHA-512 in the
APKBUILD's sha512sums. The other files in the folder have no checksum in the APKBUILD. They are checked by the commit
only, and this is noted in the manifest.

When the commit is not known, the APKBUILD is looked up in the history of the Alpine branch (for example
3.23-stable), in the main repository and then in the community repository, up to 500 commits back. The oldest commit
whose pkgver and pkgrel give the listed version is used, because a version is built from the commit that brought it
in. When two such commits name different source files or checksums, the script stops, because it cannot tell which
one was built. A download address that differs between them does not count.

An APKBUILD is a shell script, so its variables are expanded by running it in a shell, given with --apkbuild-shell.
The shell reads the script on standard input. The release workflow runs the image's own shell in a container with no
network (docker run --rm -i --network none --entrypoint sh <image> -s), so the APKBUILD is not run on the runner.
Only the assignments at the top of the APKBUILD are run; its functions are defined and not called.

The script stops with exit code 1 and a message naming the package when the exact source of a package cannot be
found, when a file does not match its checksum, or when a server gives an answer that cannot be read. A file of
another version is not used in its place.

  python3 -I tools/fetch_gpl_sources.py gpl-packages.json --out DIR --manifest MANIFEST.tsv --title "franca-app v0.1.0"

DIR has a folder for each source package: debian/<source>_<version>/ or alpine/<origin>-<version>/. The manifest is
a tab-separated list of the files, with the package, version, licence, size, SHA-256, what the file was checked
against, and the address that it was downloaded from. Only the Python standard library is needed, and the code is
kept to syntax that Python 3.10 reads, so the runner's own Python can run it.

A download that fails with a connection error, a timeout, HTTP 403, 418, 429 or 5xx is tried up to four times, after
waits of 5, 15 and 45 seconds (or the server's Retry-After, up to a minute). Each wait is printed with its reason.
After that, the script stops with a message that names the package and the address. HTTP 404 and 410 count as "not
there", and the next address is tried.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlsplit

# Downloads one address to a file. Returns False when the address does not exist (HTTP 404 or 410).
Download = Callable[[str, Path], bool]

DEBIAN_ARCHIVES = ("https://deb.debian.org/debian/pool/main", "https://deb.debian.org/debian-security/pool/updates/main")
SNAPSHOT = "https://snapshot.debian.org"
GITLAB = "https://gitlab.alpinelinux.org"
APORTS_API = f"{GITLAB}/api/v4/projects/alpine%2Faports/repository/commits"
APORTS_TREE = f"{GITLAB}/api/v4/projects/alpine%2Faports/repository/tree"
# Files in aports are read through GitLab's API, because the /-/raw/ pages are behind a check that refuses scripts
# (HTTP 418 after a redirect).
APORTS_FILES = f"{GITLAB}/api/v4/projects/alpine%2Faports/repository/files"
APORTS_REPOSITORIES = ("main", "community")
# GitLab's API gives up to 100 entries a page. The history of an APKBUILD is read up to 5 pages back.
PAGE_SIZE = 100
MAX_PAGES = 5
COMMIT = re.compile(r"^[0-9a-f]{40}$")
DISTFILES = "https://distfiles.alpinelinux.org/distfiles"
# The folder of distfiles for the packages built in edge, tried after the folder of the branch.
DISTFILES_EDGE = f"{DISTFILES}/edge"
# A file name from a .dsc or an APKBUILD: no folders, and not . or ..
FILE_NAME = re.compile(r"^(?!\.\.?$)[A-Za-z0-9._+~@=,-]+$")
REMOTE_SCHEMES = ("http", "https", "ftp")
DOWNLOAD_TIMEOUT_SECONDS = 120
SHELL_TIMEOUT_SECONDS = 60
TRIES = 4
MAX_WAIT_SECONDS = 60
MISSING = (404, 410)
# Answers that may be gone on a later try. 403 and 418 are given by servers that refuse scripts for a while.
TEMPORARY = (403, 418, 429)
USER_AGENT = "franca-gpl-source (+https://github.com/Franca-Language-Learning/Franca)"
MARKER = "@@franca-apkbuild:"
# The variables printed after an APKBUILD is run, in this order.
APKBUILD_VARIABLES = ("pkgname", "pkgver", "pkgrel", "source", "sha512sums")
MANIFEST_COLUMNS = (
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
)


class SourceNotFound(Exception):
    """The exact source of a package could not be found, or a file did not match its checksum."""


@dataclass(frozen=True)
class Dsc:
    source: str
    version: str
    # (file name, size, SHA-256) of each file of the source package, apart from the .dsc itself.
    files: list[tuple[str, int, str]]


@dataclass(frozen=True)
class Apkbuild:
    pkgver: str
    pkgrel: str
    # (file name, address) of each source file. The address is None for a file in the aports folder.
    sources: list[tuple[str, str | None]]
    sha512: dict[str, str]


@dataclass(frozen=True)
class Fetched:
    """A downloaded file: its path in the package's folder, the address, and what it was checked against."""

    name: str
    address: str
    check: str


@dataclass(frozen=True)
class ManifestRow:
    distribution: str
    release: str
    package: str
    version: str
    licence: str
    file: str
    bytes: int
    sha256: str
    check: str
    address: str


class DownloadFailed(Exception):
    """A download failed after its tries, for a reason other than a missing file."""

    def __init__(self, address: str, reason: str) -> None:
        super().__init__(f"{address}: {reason}")
        self.address = address


def _download_once(address: str, target: Path) -> bool:
    request = urllib.request.Request(address, headers={"User-Agent": USER_AGENT})  # noqa: S310 # the schemes are checked by the callers
    try:
        # nosemgrep: dynamic-urllib-use-detected - the schemes are checked by the callers
        with urllib.request.urlopen(request, timeout=DOWNLOAD_TIMEOUT_SECONDS) as response, target.open("wb") as file:  # noqa: S310
            shutil.copyfileobj(response, file, length=1 << 20)
    except urllib.error.HTTPError as error:
        if error.code in MISSING:
            return False
        raise
    return True


def _wait(attempt: int, error: BaseException) -> float:
    """The wait before the next try: 5, 15 and 45 seconds, or the Retry-After of the answer, up to a minute."""
    retry_after = ""
    if isinstance(error, urllib.error.HTTPError) and error.headers is not None:
        retry_after = str(error.headers.get("Retry-After", ""))
    if retry_after.isdigit():
        return float(min(int(retry_after), MAX_WAIT_SECONDS))
    return float(5 * 3 ** (attempt - 1))


def _wait_and_say_why(address: str, reason: str, attempt: int, error: BaseException, sleep: Callable[[float], None]) -> None:
    wait = _wait(attempt, error)
    print(f"{address}: {reason}; trying again in {wait:.0f} s", file=sys.stderr, flush=True)
    sleep(wait)


def download(address: str, target: Path, sleep: Callable[[float], None] = time.sleep) -> bool:
    """Downloads an address to a file. Returns False for HTTP 404 or 410. A connection error, a timeout, or HTTP
    403, 418, 429 or 5xx is tried again after a wait, up to four tries, and each wait is printed with its reason;
    after that, DownloadFailed is raised with the address and the reason. Servers that protect themselves from
    scripts answer with 403 or 418 for a while."""
    for attempt in range(1, TRIES + 1):
        try:
            return _download_once(address, target)
        except urllib.error.HTTPError as error:
            reason = f"HTTP {error.code} {error.reason}"
            if error.code not in TEMPORARY and error.code < 500:
                raise DownloadFailed(address, reason) from error
            if attempt == TRIES:
                raise DownloadFailed(address, f"{reason}, after {TRIES} tries") from error
            _wait_and_say_why(address, reason, attempt, error, sleep)
        except (urllib.error.URLError, TimeoutError, ConnectionError) as error:
            reason = str(error.reason if isinstance(error, urllib.error.URLError) else error)
            if attempt == TRIES:
                raise DownloadFailed(address, f"{reason}, after {TRIES} tries") from error
            _wait_and_say_why(address, reason, attempt, error, sleep)
    return False


def _hash(path: Path, algorithm: str) -> str:
    digest = hashlib.new(algorithm, usedforsecurity=False) if algorithm == "sha1" else hashlib.new(algorithm)
    with path.open("rb") as file:
        for block in iter(lambda: file.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _check_name(name: str, package: str) -> str:
    if not FILE_NAME.match(name):
        raise SourceNotFound(f"{package}: the file name {name!r} is not a plain file name, so it is not downloaded.")
    return name


def _label(package: dict[str, Any]) -> str:
    return f"{package['distribution']} {package['release']} source package {package['source']} {package['version']}"


# Debian


def pool_prefix(source: str) -> str:
    """The pool folder of a source package: lib and the next letter for libraries, otherwise the first letter."""
    return source[:4] if source.startswith("lib") and len(source) > 3 else source[0]


def parse_dsc(text: str) -> Dsc:
    """Reads the Source, Version and Checksums-Sha256 fields of a .dsc file, clearsigned or not."""
    if text.startswith("-----BEGIN PGP SIGNED MESSAGE-----"):
        text = text.split("\n\n", 1)[1].split("\n-----BEGIN PGP SIGNATURE-----", 1)[0]
    fields: dict[str, list[str]] = {}
    current = ""
    for line in text.splitlines():
        if line[:1] in (" ", "\t") and current:
            fields[current].append(line.strip())
        elif ":" in line:
            current, _, value = line.partition(":")
            fields[current] = [value.strip()] if value.strip() else []
    files = []
    for entry in fields.get("Checksums-Sha256", []):
        sha256, size, name = entry.split()
        files.append((name, int(size), sha256))
    return Dsc(" ".join(fields.get("Source", [])), " ".join(fields.get("Version", [])), files)


def _fetch_dsc_files(
    package: dict[str, Any], folder: Path, download: Download, locate: Callable[[str], Iterator[str]]
) -> list[Fetched] | None:
    """Downloads the .dsc and its files, trying the addresses that locate gives for each file name. Returns the
    files, or None when the .dsc is not found at any of the addresses."""
    source, version = package["source"], package["version"]
    dsc_name = _check_name(f"{source}_{version.split(':', 1)[-1]}.dsc", _label(package))
    dsc_address = _first_found(locate(dsc_name), folder / dsc_name, download)
    if dsc_address is None:
        return None
    dsc = parse_dsc((folder / dsc_name).read_text(encoding="utf-8", errors="replace"))
    if (dsc.source, dsc.version) != (source, version):
        raise SourceNotFound(f"{_label(package)}: {dsc_address} is for {dsc.source} {dsc.version}, not for the version in the image.")
    if not dsc.files:
        raise SourceNotFound(f"{_label(package)}: {dsc_address} lists no files.")
    found = [Fetched(dsc_name, dsc_address, "Source and Version in the .dsc")]
    for name, size, sha256 in dsc.files:
        _check_name(name, _label(package))
        target = folder / name
        address = _first_found(locate(name), target, download)
        if address is None:
            raise SourceNotFound(f"{_label(package)}: {name}, named in {dsc_name}, was not found.")
        if target.stat().st_size != size or _hash(target, "sha256") != sha256:
            raise SourceNotFound(f"{_label(package)}: {name} from {address} does not match the size and SHA-256 in {dsc_name}.")
        found.append(Fetched(name, address, "size and SHA-256 in the .dsc"))
    return found


def _first_found(addresses: Iterator[str], target: Path, download: Download) -> str | None:
    for address in addresses:
        if download(address, target):
            return address
    return None


def _snapshot_files(package: dict[str, Any], folder: Path, download: Download) -> dict[str, str]:
    """The snapshot.debian.org address of each file of the source package, by file name, or {} when the version is
    not there."""
    listing = folder / ".snapshot.json"
    address = f"{SNAPSHOT}/mr/package/{quote(package['source'], safe='')}/{quote(package['version'], safe='')}/srcfiles?fileinfo=1"
    if not download(address, listing):
        return {}
    info = json.loads(listing.read_text(encoding="utf-8"))
    listing.unlink()
    by_name = {}
    for sha1, entries in (info.get("fileinfo") or {}).items():
        for entry in entries:
            by_name[str(entry["name"])] = f"{SNAPSHOT}/file/{sha1}"
    return by_name


def fetch_debian(package: dict[str, Any], folder: Path, download: Download) -> list[Fetched]:
    """Downloads a Debian source package into the folder, and returns its files."""
    prefix = pool_prefix(package["source"])

    def in_archives(name: str) -> Iterator[str]:
        for archive in DEBIAN_ARCHIVES:
            yield f"{archive}/{prefix}/{package['source']}/{name}"

    found = _fetch_dsc_files(package, folder, download, in_archives)
    if found is not None:
        return found
    snapshot = _snapshot_files(package, folder, download)

    def in_snapshot(name: str) -> Iterator[str]:
        if name in snapshot:
            yield snapshot[name]

    found = _fetch_dsc_files(package, folder, download, in_snapshot)
    if found is None:
        raise SourceNotFound(f"{_label(package)}: the source package is not on deb.debian.org or snapshot.debian.org.")
    for file in found:
        sha1 = file.address.rsplit("/", 1)[1]
        if _hash(folder / file.name, "sha1") != sha1:
            raise SourceNotFound(f"{_label(package)}: {file.name} from {file.address} does not match its SHA-1 on snapshot.debian.org.")
    return [Fetched(file.name, file.address, f"{file.check}; SHA-1 on snapshot.debian.org") for file in found]


# Alpine


def evaluate_apkbuild(text: str, shell: Sequence[str], arch: str) -> Apkbuild:
    """Runs the top of an APKBUILD in the given shell, which reads the script on standard input, and reads its
    pkgver, pkgrel, source list and SHA-512 checksums."""
    host = f"{arch}-alpine-linux-musl"
    prologue = f"CARCH='{arch}' CBUILD='{host}' CHOST='{host}' CTARGET='{host}' srcdir=/nonexistent/src startdir=/nonexistent\n"
    epilogue = "".join(f'\nprintf "%s\\n" "{MARKER}{name}" "${name}"' for name in APKBUILD_VARIABLES)
    environment = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": "/nonexistent", "LC_ALL": "C"}
    # nosemgrep: dangerous-subprocess-use-audit - in the pipeline, the image's shell in a container with no network
    result = subprocess.run(  # noqa: S603 # the shell command is given by the workflow
        list(shell),
        input=prologue + text + "\n" + epilogue + "\n",
        capture_output=True,
        text=True,
        timeout=SHELL_TIMEOUT_SECONDS,
        env=environment,
        check=False,
    )
    values: dict[str, list[str]] = {}
    current = None
    for line in result.stdout.splitlines():
        if line.startswith(MARKER):
            current = line[len(MARKER) :]
            values[current] = []
        elif current is not None:
            values[current].append(line)
    if set(values) != set(APKBUILD_VARIABLES):
        raise ValueError(f"the APKBUILD could not be read by {' '.join(shell)}: {result.stderr.strip()[:500]}")
    sources: list[tuple[str, str | None]] = []
    for entry in " ".join(values["source"]).split():
        name, separator, address = entry.partition("::")
        if not separator:
            name, address = "", entry
        if "://" in address:
            sources.append((name or address.rstrip("/").rsplit("/", 1)[-1], address))
        else:
            sources.append((name or address.rsplit("/", 1)[-1], None))
    sha512 = {}
    for line in values["sha512sums"]:
        parts = line.split()
        if len(parts) == 2:
            sha512[parts[1]] = parts[0]
    return Apkbuild(" ".join(values["pkgver"]).strip(), " ".join(values["pkgrel"]).strip(), sources, sha512)


def _literal(text: str, variable: str) -> str | None:
    """The value of a plain assignment such as pkgrel=19 at the start of a line, or None when it uses a variable."""
    match = re.search(rf"^{variable}=([^\s$`\"']+)\s*$", text, re.MULTILINE)
    return match.group(1) if match else None


def _json_pages(address: str, folder: Path, download: Download) -> Iterator[Any]:
    """The entries of a paged GitLab API answer, up to MAX_PAGES pages. Nothing when the address does not exist."""
    listing = folder / ".listing.json"
    for page in range(1, MAX_PAGES + 1):
        if not download(f"{address}&per_page={PAGE_SIZE}&page={page}", listing):
            return
        entries = json.loads(listing.read_text(encoding="utf-8"))
        listing.unlink()
        if not isinstance(entries, list):
            raise ValueError(f"{address} did not give a list")
        yield from entries
        if len(entries) < PAGE_SIZE:
            return


def _read_apkbuild(
    package: dict[str, Any], folder: Path, download: Download, shell: Sequence[str], commit: str, repository: str
) -> tuple[str, Apkbuild] | None:
    """The text and the variables of the APKBUILD of the origin at a commit, or None when it is not there."""
    target = folder / ".APKBUILD"
    if not download(_aports_file(commit, f"{repository}/{package['source']}/APKBUILD"), target):
        return None
    text = target.read_text(encoding="utf-8", errors="replace")
    target.unlink()
    try:
        return text, evaluate_apkbuild(text, shell, package["arch"])
    except (ValueError, OSError, subprocess.TimeoutExpired) as error:
        raise SourceNotFound(f"{_label(package)}: the APKBUILD at aports commit {commit}: {error}") from error


def _apkbuild_at_commit(
    package: dict[str, Any], folder: Path, download: Download, shell: Sequence[str], commit: str
) -> tuple[str, str, Apkbuild]:
    """The aports repository, the text and the variables of the APKBUILD at the commit that the package was built
    from. The APKBUILD must give the listed version."""
    if not COMMIT.match(commit):
        raise SourceNotFound(f"{_label(package)}: {commit!r} is not an aports commit.")
    pkgver, _, pkgrel = package["version"].rpartition("-r")
    for repository in APORTS_REPOSITORIES:
        read = _read_apkbuild(package, folder, download, shell, commit, repository)
        if read is None:
            continue
        text, parsed = read
        if (parsed.pkgver, parsed.pkgrel) != (pkgver, pkgrel):
            raise SourceNotFound(
                f"{_label(package)}: the APKBUILD at aports commit {commit} is for {parsed.pkgver}-r{parsed.pkgrel}, not for the version in the image."
            )
        return repository, text, parsed
    raise SourceNotFound(f"{_label(package)}: aports commit {commit} has no APKBUILD for it in {' or '.join(APORTS_REPOSITORIES)}.")


def _apkbuild_from_history(
    package: dict[str, Any], folder: Path, download: Download, shell: Sequence[str]
) -> tuple[str, str, str, Apkbuild]:
    """The aports repository, the commit, the text and the variables of the APKBUILD of the listed version, when the
    image's package database does not name the commit. The oldest matching commit in the branch history is used."""
    pkgver, _, pkgrel = package["version"].rpartition("-r")
    origin, branch = package["source"], f"{package['release']}-stable"
    for repository in APORTS_REPOSITORIES:
        path = quote(f"{repository}/{origin}/APKBUILD", safe="")
        matches: list[tuple[str, str, Apkbuild]] = []
        for entry in _json_pages(f"{APORTS_API}?ref_name={branch}&path={path}", folder, download):
            commit = str(entry["id"])
            target = folder / ".APKBUILD"
            if not download(_aports_file(commit, f"{repository}/{origin}/APKBUILD"), target):
                continue
            text = target.read_text(encoding="utf-8", errors="replace")
            target.unlink()
            if _literal(text, "pkgrel") not in (None, pkgrel) or _literal(text, "pkgver") not in (None, pkgver):
                continue
            try:
                parsed = evaluate_apkbuild(text, shell, package["arch"])
            except (ValueError, OSError, subprocess.TimeoutExpired) as error:
                raise SourceNotFound(f"{_label(package)}: the APKBUILD at aports commit {commit}: {error}") from error
            if (parsed.pkgver, parsed.pkgrel) == (pkgver, pkgrel):
                matches.append((commit, text, parsed))
        if matches:
            commit, text, oldest = matches[-1]
            # A moved download address with the same files and checksums is the same source; the oldest commit's
            # addresses are used.
            for other, _, parsed in matches[:-1]:
                if ([n for n, _ in parsed.sources], parsed.sha512) != ([n for n, _ in oldest.sources], oldest.sha512):
                    raise SourceNotFound(
                        f"{_label(package)}: aports commits {other} and {commit} both have this version with different "
                        "source files or checksums, so the commit that was built cannot be told."
                    )
            return repository, commit, text, oldest
    raise SourceNotFound(
        f"{_label(package)}: no APKBUILD for this version was found in the last {PAGE_SIZE * MAX_PAGES} commits of "
        f"{branch} in aports ({' or '.join(APORTS_REPOSITORIES)})."
    )


def _aports_file(commit: str, path: str) -> str:
    """The address of a file in aports at a commit, through GitLab's API."""
    return f"{APORTS_FILES}/{quote(path, safe='')}/raw?ref={commit}"


def _fetch_aports_folder(
    package: dict[str, Any], folder: Path, download: Download, commit: str, aports_folder: str, apkbuild: tuple[str, Apkbuild]
) -> list[Fetched]:
    """Downloads the files of the origin's folder in aports at the commit: the APKBUILD, patches, and install and
    trigger scripts. The files in the source list are checked against their SHA-512."""
    text, parsed = apkbuild
    (folder / "APKBUILD").write_text(text, encoding="utf-8")
    found = [Fetched("APKBUILD", _aports_file(commit, f"{aports_folder}/APKBUILD"), f"pkgver and pkgrel; aports commit {commit}")]
    tree = f"{APORTS_TREE}?path={quote(aports_folder, safe='')}&ref={commit}&recursive=true"
    local_sources = {name for name, address in parsed.sources if address is None}
    names = []
    for entry in _json_pages(tree, folder, download):
        path = str(entry["path"])
        if entry.get("type") != "blob" or not path.startswith(f"{aports_folder}/") or path == f"{aports_folder}/APKBUILD":
            continue
        names.append(path[len(aports_folder) + 1 :])
    for name in sorted(names):
        for part in name.split("/"):
            _check_name(part, _label(package))
        target = folder / name
        target.parent.mkdir(parents=True, exist_ok=True)
        address = _aports_file(commit, f"{aports_folder}/{name}")
        if not download(address, target):
            raise SourceNotFound(f"{_label(package)}: {name} is listed in aports commit {commit} but could not be downloaded.")
        if name in local_sources:
            if _hash(target, "sha512") != parsed.sha512.get(name):
                raise SourceNotFound(f"{_label(package)}: {name} from {address} does not match its SHA-512 in the APKBUILD.")
            found.append(Fetched(name, address, "SHA-512 in the APKBUILD"))
        else:
            found.append(Fetched(name, address, f"aports commit {commit}"))
    absent = sorted(local_sources - set(names))
    if absent:
        raise SourceNotFound(
            f"{_label(package)}: {', '.join(absent)}, named in the APKBUILD, not in {aports_folder} at aports commit {commit}."
        )
    return found


def fetch_alpine(package: dict[str, Any], folder: Path, download: Download, shell: Sequence[str]) -> list[Fetched]:
    """Downloads the aports folder and the source archives of an Alpine origin into the folder, and returns its files."""
    commit = str(package.get("commit") or "")
    if commit:
        repository, text, apkbuild = _apkbuild_at_commit(package, folder, download, shell, commit)
        print(f"  aports commit {commit}, from the image's package database", flush=True)
    else:
        repository, commit, text, apkbuild = _apkbuild_from_history(package, folder, download, shell)
        print(f"  aports commit {commit}, the oldest commit of this version in the branch history", flush=True)
    for name, _ in apkbuild.sources:
        _check_name(name, _label(package))
        if name not in apkbuild.sha512:
            raise SourceNotFound(f"{_label(package)}: {name} has no SHA-512 in the APKBUILD's sha512sums.")
    found = _fetch_aports_folder(package, folder, download, commit, f"{repository}/{package['source']}", (text, apkbuild))
    for name, address in apkbuild.sources:
        if address is None:
            continue
        if urlsplit(address).scheme not in REMOTE_SCHEMES:
            raise SourceNotFound(f"{_label(package)}: {name} has the address {address}, which is not http, https or ftp.")
        target = folder / name
        used = None
        problems = []
        for candidate in (f"{DISTFILES}/v{package['release']}/{name}", f"{DISTFILES_EDGE}/{name}", address):
            try:
                if not download(candidate, target):
                    problems.append(f"{candidate}: not found")
                elif _hash(target, "sha512") != apkbuild.sha512[name]:
                    problems.append(f"{candidate}: another SHA-512")
                else:
                    used = candidate
                    break
            except DownloadFailed as error:
                problems.append(str(error))
        if used is None:
            raise SourceNotFound(f"{_label(package)}: {name} was not found with the SHA-512 in the APKBUILD ({'; '.join(problems)}).")
        found.append(Fetched(name, used, "SHA-512 in the APKBUILD"))
    return found


# Bundle


def fetch_sources(packages: list[dict[str, Any]], out: Path, download: Download, shell: Sequence[str]) -> list[ManifestRow]:
    """Downloads the source of each package into out, and returns the manifest rows."""
    rows = []
    for package in packages:
        distribution, source, version = package["distribution"], package["source"], package["version"]
        if distribution == "debian":
            relative = f"debian/{source}_{version.split(':', 1)[-1]}"
        elif distribution == "alpine":
            relative = f"alpine/{source}-{version}"
        else:
            raise SourceNotFound(f"{_label(package)}: the distribution {distribution} is not known.")
        _check_name(relative.split("/", 1)[1], _label(package))
        folder = out / relative
        folder.mkdir(parents=True, exist_ok=True)
        print(f"Downloading the source of {_label(package)}", flush=True)
        try:
            if distribution == "debian":
                found = fetch_debian(package, folder, download)
            else:
                found = fetch_alpine(package, folder, download, shell)
        except DownloadFailed as error:
            raise SourceNotFound(f"{_label(package)}: the download of {error}") from error
        except (ValueError, KeyError, TypeError, OSError) as error:
            # An answer that cannot be read, such as an HTML page in place of JSON or a .dsc line with missing fields.
            raise SourceNotFound(f"{_label(package)}: {error!r}") from error
        for file in found:
            path = folder / file.name
            rows.append(
                ManifestRow(
                    distribution,
                    package["release"],
                    source,
                    version,
                    "; ".join(package["licences"]),
                    f"{relative}/{file.name}",
                    path.stat().st_size,
                    _hash(path, "sha256"),
                    file.check,
                    file.address,
                )
            )
    return rows


def write_manifest(rows: list[ManifestRow], path: Path, title: str) -> None:
    lines = [
        f"# Source of the GPL and LGPL packages in {title}. The files are in the folders named in the file column.",
        "\t".join(MANIFEST_COLUMNS),
    ]
    for row in rows:
        values = (
            row.distribution,
            row.release,
            row.package,
            row.version,
            row.licence,
            row.file,
            str(row.bytes),
            row.sha256,
            row.check,
            row.address,
        )
        lines.append("\t".join(value.replace("\t", " ") for value in values))
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(arguments: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Download the exact source of the GPL and LGPL packages in an image.")
    parser.add_argument("packages", type=Path, help="the JSON file written by tools/list_gpl_packages.py --json")
    parser.add_argument("--out", type=Path, required=True, help="the folder for the source files")
    parser.add_argument("--manifest", type=Path, required=True, help="the manifest to write (tab-separated)")
    parser.add_argument("--title", required=True, help="the image and version, for the first line of the manifest")
    parser.add_argument("--apkbuild-shell", default="sh -s", help="the shell command that runs an APKBUILD read on standard input")
    options = parser.parse_args(arguments)
    packages = json.loads(options.packages.read_text(encoding="utf-8"))["packages"]
    options.out.mkdir(parents=True, exist_ok=True)
    try:
        rows = fetch_sources(packages, options.out, download, shlex.split(options.apkbuild_shell))
    except SourceNotFound as error:
        print(f"The source could not be downloaded. {error}", file=sys.stderr)
        return 1
    write_manifest(rows, options.manifest, options.title)
    total = sum(row.bytes for row in rows)
    print(f"Downloaded {len(rows)} files of {len(packages)} source packages, {total / 1_000_000:.1f} MB.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
