"""Content guard: keeps material from the owner's sources, media, learner data and secrets out of the public repository
(story E01-014).

Franca's code and its own writing are public, and the material taken from the owner's sources is private (decision
records 0001 and 0007, docs/repository-split.md). Anything pushed to a public repository can be copied before it is
removed. The pre-push hook is what prevents a leak; the pipeline check finds one after the push, when the file is
already public.

  pre-commit hook   python3 -I tools/content_guard.py --staged
  pre-push hook     python3 -I tools/content_guard.py --push REMOTE   (Git passes the refs on standard input)
  pipeline          python3 -I tools/content_guard.py --ci            (reads the GitHub event)
  scripts/check     python3 -I tools/content_guard.py --index
  whole history     python3 -I tools/content_guard.py --history
  list of commits   python3 -I tools/content_guard.py --commits FILE  (each commit against origin/main)

The push, pipeline, history and commit-list checks look at every file version in every new commit, under every path
it had, so a file that was added and removed again is found. The history check reads every ref in the checkout; the
weekly run in the pipeline fetches the heads of pull requests (refs/pull/*/head) first, so that a pull request that
was not merged is checked too. The guard uses the Python standard library only and is run with -I, so PYTHONPATH,
the user's site folder and files in the current folder are not loaded.

Fingerprints of the private repository are HMAC-SHA-256 values made with a key that is kept out of this
repository (see docs/repository-split.md). They are made from the files in the Git index of franca-content, apart
from the files listed in NOT_FINGERPRINTED and NOT_FINGERPRINTED_NAMES, which are not fingerprinted. So the copy
check finds text that is in franca-content. Text that was written somewhere else, such as Dutch examples written for
Franca, has no fingerprint and is not refused; under decision record 0007 it may be public. A paraphrase close to a
source counts as source material and is kept in franca-content, but the guard cannot find it, and it cannot find text
from one of the owner's sources that is not in franca-content. Values of a file in TOOLING_PATHS that are also
values of a file outside packs/ in origin/main of a checkout of this repository are left out, and the paths are printed. One comment line of any other file is left out in the same way when it is
also in packs/fixture/. The refresh stops when any other file of franca-content has text in origin/main. To refresh
the fingerprints, run git fetch in the checkout of this repository, then run this in the top folder of a checkout of
franca-content:
  python3 -I <franca>/tools/content_guard.py --fingerprint . --public <franca> --output <franca>/tools/content-fingerprints.txt
"""

from __future__ import annotations

import argparse
import codecs
import fnmatch
import hashlib
import hmac
import json
import os
import re
import subprocess
import sys
import tempfile
import unicodedata
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_FINGERPRINTS = HERE / "content-fingerprints.txt"
ALLOWED_MEDIA_FILE = HERE / "content-guard-allowed-media.txt"
KEY_FILE = Path.home() / ".config" / "franca" / "fingerprint-key"
MAX_BYTES = 2 * 1024 * 1024
MIN_LINE_CHARS = 40
MIN_FILE_BYTES = 64  # smaller files (empty files, one-line stubs) are too common to fingerprint
# Files in the private repository that are not fingerprinted, as paths from the root of its checkout. A path that
# ends in a slash is a folder with everything under it. The keys in secrets/ are not content. Lines that are the same
# as lines in this repository, such as the line that pins an action in a workflow, are left out with --public.
NOT_FINGERPRINTED = ("secrets/",)
# File names that are not fingerprinted in whatever folder they are in. The fixture pack in this repository has a copy
# of the real planner settings for the tests, and the guard would refuse that copy.
NOT_FINGERPRINTED_NAMES = {"course-config.yaml"}
# The first line of a fingerprint file written by --fingerprint.
FINGERPRINT_HEADER = "# Fingerprints of the private repository franca-content, made by  tools/content_guard.py --fingerprint"
# A fingerprint file without values must have this line, so that an emptied file is not read as "no fingerprints".
NO_FINGERPRINTS_LINE = "# No fingerprints"
ZERO_SHA = "0" * 40
GITLINK_MODE = "160000"
SYMLINK_MODE = "120000"
FILE_MODES = {"100644", "100755"}
LFS_POINTER = b"version https://git-lfs"  # the first bytes of a Git LFS pointer file
# The layout of a Git LFS pointer file, from the Git LFS specification. A text file that only starts with LFS_POINTER
# is not a pointer.
LFS_POINTER_FORMAT = re.compile(
    rb"\Aversion https://git-lfs\.github\.com/spec/v1\n"
    rb"(?:ext-[0-9]-[a-z0-9]+ sha256:[0-9a-f]{64}\n)*"
    rb"oid sha256:[0-9a-f]{64}\nsize [0-9]+\n\Z"
)
LFS_POINTER_MAX_BYTES = 1024  # pointer files are about 130 bytes
# The full name of the ref, because Git finds a local branch or tag called origin/main before the remote-tracking ref.
DEFAULT_PUBLIC_REF = "refs/remotes/origin/main"
# Files of franca-content that may have text that is also in franca outside packs/, as paths from the top of its
# checkout. A path that ends in a slash is a folder with everything under it. Course text can be in any folder of
# franca-content, so the refresh stops when any other file has text in the public commit (one comment line in the
# fixture pack is accepted). The list is used only when a value is in both repositories. The files on it are
# fingerprinted like the others.
TOOLING_PATHS = (
    ".github/workflows/",
    ".github/renovate.json",
    "pyproject.toml",
    "uv.lock",
    "renovate.json",
    ".gitattributes",
    ".gitignore",
)
# Variables with the path of a repository or an index for Git. Git hooks run with these variables. If they were passed
# on to Git, the files of the hook's repository would be read in place of franca-content or the public checkout.
GIT_REPOSITORY_VARIABLES = frozenset(
    {
        "GIT_DIR",
        "GIT_WORK_TREE",
        "GIT_INDEX_FILE",
        "GIT_COMMON_DIR",
        "GIT_OBJECT_DIRECTORY",
        "GIT_ALTERNATE_OBJECT_DIRECTORIES",
        "GIT_NAMESPACE",
    }
)
MARKER = "franca:" + "private"  # files in the private repository have this marker; in two parts so this file has not

# Folders that hold private material. Those in ROOT_ONLY are refused at the top of the repository only, because
# names such as "media" are also normal folder names in code (a media player component, for example).
PRIVATE_FOLDERS_ANYWHERE = {"packs", "harvest", "learner-data", "backups", "secrets"}
PRIVATE_FOLDERS_ROOT_ONLY = {"content", "media"}
PUBLIC_PREFIXES = ("packs/fixture/",)  # the made-up pack for the tests
PUBLIC_PATHS = {"packs/claude.md"}  # the notes about the packs folder (paths in lower case)
PRIVATE_EXTENSIONS = {".sqlite", ".sqlite3", ".db", ".db-wal", ".db-shm", ".db-journal", ".pem", ".key", ".crt", ".cer", ".p12", ".pfx"}
PRIVATE_NAMES = {".gitmodules", ".envrc"}
PUBLIC_ENV_NAMES = {".env.example"}

MEDIA_EXTENSIONS = {
    # pictures
    ".jpg", ".jpeg", ".png", ".webp", ".gif", ".avif", ".heic", ".heif", ".tif", ".tiff", ".bmp", ".ico",
    # sound
    ".mp3", ".wav", ".ogg", ".oga", ".opus", ".flac", ".m4a", ".aac", ".wma",
    # video and subtitles
    ".mp4", ".m4v", ".webm", ".mkv", ".mov", ".avi", ".srt", ".vtt", ".ass", ".ssa",
    # books and office documents
    ".epub", ".mobi", ".azw3", ".pdf", ".docx", ".doc", ".odt", ".pptx", ".xlsx", ".xls", ".ods",
    # archives, which can hold any of the above
    ".zip", ".7z", ".rar", ".tar", ".gz", ".tgz", ".bz2", ".xz", ".zst", ".whl",
}  # fmt: skip

# The first bytes that an allowed media file must start with, so a file in an allowed folder is what its name says.
ALLOWED_MEDIA_SIGNATURES = {".png": b"\x89PNG\r\n\x1a\n", ".ico": b"\x00\x00\x01\x00"}

# The number of bytes at the start of a file that are looked at to tell text from binary data. Git looks at the same
# number of bytes for its own check (buffer_is_binary in Git's xdiff-interface.c).
TEXT_CHECK_BYTES = 8000
# The byte order marks that UTF-16 text can start with. UTF-16 text has NUL bytes, so it is told from binary data by these.
UTF16_BOMS = (codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)
# The one text type that _magic names.
WEBVTT = "WebVTT subtitles"
# File names whose lines are not fingerprinted, in whatever folder they are in. The lines of the package files change
# when packages are updated in either repository, and the lines of the Git files are common settings. With line values,
# a later package update or change of settings in franca could be refused. The whole file still has a value.
NO_LINE_VALUES_NAMES = frozenset({"uv.lock", "pyproject.toml", ".gitignore", ".gitattributes"})
# Licence files, by their name up to the first dot, so LICENSE, LICENSE.md and COPYING.LESSER are all licence files.
# Their lines are not fingerprinted either, because licence texts are standard text that is in franca as well.
NO_LINE_VALUES_LICENCE_NAMES = frozenset({"LICENSE", "LICENCE", "NOTICE", "COPYING"})

# Common secret formats. Each pattern needs the characters that follow the prefix, so this file does not match itself.
SECRET_PATTERNS = {
    "an Anthropic API key": re.compile(rb"sk-ant-[A-Za-z0-9_-]{20,}"),
    "a GitHub token": re.compile(rb"\b(?:gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{40,})"),
    "an AWS access key": re.compile(rb"\bAKIA[0-9A-Z]{16}\b"),
    "a Google API key": re.compile(rb"\bAIza[0-9A-Za-z_-]{35}"),
    "a Google OAuth client secret": re.compile(rb"\bGOCSPX-[A-Za-z0-9_-]{20,}"),
    "a Slack token": re.compile(rb"\bxox[baprs]-[A-Za-z0-9-]{10,}"),
    "a Tailscale key": re.compile(rb"\btskey-(?:auth|api|client)-[A-Za-z0-9-]{10,}"),
    "a private key": re.compile(rb"-----BEGIN (?:[A-Z]+ )*PRIVATE KEY-----"),
}


class GuardError(Exception):
    """A problem that stops the guard from checking, as opposed to a file that fails the check."""


class MissingKeyError(GuardError):
    """The fingerprint file has values and there is no key. Pull requests from forks have no key."""


# --- rules for one file version


def _magic(data: bytes) -> str | None:
    """The media, archive or database type that the first bytes show, whatever the file is called."""
    head = data[:16]
    checks = [
        (head.startswith(b"\xff\xd8\xff"), "JPEG picture"),
        (head.startswith(b"\x89PNG\r\n\x1a\n"), "PNG picture"),
        (head.startswith((b"GIF87a", b"GIF89a")), "GIF picture"),
        (head[:4] == b"RIFF" and head[8:12] == b"WEBP", "WebP picture"),
        (head[:4] == b"RIFF" and head[8:12] == b"WAVE", "WAV sound"),
        (head[:4] == b"RIFF" and head[8:12] == b"AVI ", "AVI video"),
        (head.startswith(b"ID3") or head[:2] in (b"\xff\xfb", b"\xff\xf3", b"\xff\xf2"), "MP3 sound"),
        (head[:2] in (b"\xff\xf1", b"\xff\xf9"), "AAC sound"),
        (head.startswith(b"OggS"), "Ogg sound"),
        (head.startswith(b"fLaC"), "FLAC sound"),
        (head[4:8] == b"ftyp", "MP4, M4A, HEIC or AVIF media"),
        (head.startswith(b"\x1a\x45\xdf\xa3"), "WebM or Matroska video"),
        (head.startswith(b"%PDF"), "PDF document"),
        (head.startswith(b"PK\x03\x04"), "ZIP archive (also EPUB, Office documents and wheels)"),
        (head.startswith(b"7z\xbc\xaf\x27\x1c"), "7-Zip archive"),
        (head.startswith(b"Rar!\x1a\x07"), "RAR archive"),
        (head.startswith(b"\x1f\x8b"), "gzip archive"),
        (head.startswith(b"BZh"), "bzip2 archive"),
        (head.startswith(b"\xfd7zXZ\x00"), "xz archive"),
        (head.startswith(b"\x28\xb5\x2f\xfd"), "Zstandard archive"),
        (data[257:262] == b"ustar", "tar archive"),
        (head.startswith(b"SQLite format 3\x00"), "SQLite database"),
        (head.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"), "old Office document"),
        (head.startswith((b"II*\x00", b"MM\x00*")), "TIFF picture"),
        (head.startswith((b"WEBVTT", b"\xef\xbb\xbfWEBVTT")), WEBVTT),
    ]
    return next((name for hit, name in checks if hit), None)


def _glob(path: str, pattern: str) -> bool:
    """fnmatch for each folder level, so * does not match across a slash."""
    parts, pattern_parts = path.split("/"), pattern.split("/")
    return len(parts) == len(pattern_parts) and all(fnmatch.fnmatchcase(p, q) for p, q in zip(parts, pattern_parts, strict=True))


def _allowed_media_patterns() -> list[str]:
    if not ALLOWED_MEDIA_FILE.exists():
        return []
    lines = ALLOWED_MEDIA_FILE.read_text(encoding="utf-8").splitlines()
    return [line.strip().lower() for line in lines if line.strip() and not line.startswith("#")]


def _private_path(lower: str) -> bool:
    if lower.startswith(PUBLIC_PREFIXES) or lower in PUBLIC_PATHS:
        return False
    parts = lower.split("/")
    name = parts[-1]
    folders = parts[:-1]
    if folders and folders[0] in PRIVATE_FOLDERS_ROOT_ONLY:
        return True
    if PRIVATE_FOLDERS_ANYWHERE.intersection(folders):
        return True
    if name in PRIVATE_NAMES or Path(name).suffix in PRIVATE_EXTENSIONS:
        return True
    is_env = name == ".env" or name.startswith(".env.") or name.endswith(".env")
    return is_env and name not in PUBLIC_ENV_NAMES


def _media_problems(path: str, lower: str, data: bytes) -> list[str]:
    suffix = Path(lower).suffix
    if any(_glob(lower, p) for p in _allowed_media_patterns()):
        signature = ALLOWED_MEDIA_SIGNATURES.get(suffix)
        if signature and data.startswith(signature):
            return []
        return [f"the file is in a folder allowed for icons, but it is not a {suffix or 'picture'} file"]
    if suffix in MEDIA_EXTENSIONS:
        return [f"media, document and archive files ({suffix}) are kept in the private repository"]
    kind = _magic(data)
    if kind:
        return [f"the file is media, a document, an archive or a database ({kind}), whatever its name"]
    if suffix == ".svg" and re.search(rb"data:[^,\"'>]*;base64,", data, re.IGNORECASE):
        return ["the SVG file has an embedded picture (a data: URI)"]
    if data.startswith(b"version https://git-lfs"):
        return ["the file is a Git LFS pointer, so its content would go to the public LFS store"]
    return []


def check_text(data: bytes, fingerprints: Fingerprints) -> list[str]:
    """Problems in the text of a file, or of a commit or tag message."""
    problems: list[str] = []
    if MARKER.encode() in data:
        problems.append(f"it has the private-content marker ({MARKER})")
    problems += [f"it has what looks like {name}" for name, pattern in SECRET_PATTERNS.items() if pattern.search(data)]
    return problems + fingerprints.problems(data)


def check_path(path: str) -> list[str]:
    if _private_path(path.lower()):
        return ["this folder or file type is kept in the private repository or on the PC"]
    return []


def too_large() -> str:
    return f"the file is larger than {MAX_BYTES // (1024 * 1024)} MB"


def check_file(path: str, data: bytes, fingerprints: Fingerprints) -> list[str]:
    """Reasons why this file version must not go into the public repository; empty when it may."""
    problems = check_path(path) + _media_problems(path, path.lower(), data)
    if len(data) > MAX_BYTES:
        problems.append(too_large())
    return problems + check_text(data, fingerprints)


# --- fingerprints of the private repository


def _normalise(line: str) -> str:
    """A line in NFC form, with its runs of white space made into one space, without NUL characters, in lower case.

    The NUL characters are left out because a UTF-16 file read as UTF-8 has one next to each character, which would
    make a short line count as long.
    """
    return " ".join(unicodedata.normalize("NFC", line.replace("\0", "")).split()).casefold()


YAML_KEY_OR_DASH = re.compile(r"^\s*(?:-\s+)?(?:[\w.-]+:\s+)?")
QUOTED = re.compile(rf"\"([^\"]{{{MIN_LINE_CHARS},}})\"|'([^']{{{MIN_LINE_CHARS},}})'")


def _line_variants(line: str) -> list[str]:
    """A line, its value without a YAML key or list dash, and long quoted strings in it.

    So a sentence from a pack file is found when it is pasted into code as a string, and the other way round.
    """
    parts = [line, YAML_KEY_OR_DASH.sub("", line, count=1)]
    parts += [a or b for a, b in QUOTED.findall(line)]
    parts += [part.strip().strip("\"'") for part in list(parts)]
    return [text for part in parts if len(text := _normalise(part)) >= MIN_LINE_CHARS]


@dataclass(frozen=True)
class Fingerprints:
    """HMAC values of the private files and of their long lines. Without the key, the values show nothing."""

    key: bytes
    values: frozenset[str]

    def _mac(self, kind: str, data: bytes) -> str:
        return f"{kind}:" + hmac.new(self.key, data, hashlib.sha256).hexdigest()[:24]

    def of_file(self, data: bytes) -> str:
        return self._mac("file", data)

    def of_line(self, line: str) -> set[str]:
        return {self._mac("line", text.encode("utf-8")) for text in _line_variants(line)}

    def problems(self, data: bytes) -> list[str]:
        if not self.values:
            return []
        if len(data) >= MIN_FILE_BYTES and self.of_file(data) in self.values:
            return ["it is a copy of a file in the private repository"]
        for number, line in enumerate(data.decode("utf-8", errors="replace").splitlines(), start=1):
            if self.of_line(line) & self.values:
                return [f"line {number} is a copy of a line in the private repository"]
        return []


NO_FINGERPRINTS = Fingerprints(key=b"", values=frozenset())


def read_key(environ: dict[str, str] | None = None) -> bytes | None:
    """The fingerprint key, from FRANCA_FINGERPRINT_KEY or from the key file. None when there is none."""
    env = os.environ if environ is None else environ
    if env.get("FRANCA_FINGERPRINT_KEY"):
        return env["FRANCA_FINGERPRINT_KEY"].strip().encode()
    key_file = Path(env.get("FRANCA_FINGERPRINT_KEY_FILE", str(KEY_FILE)))
    if key_file.is_file():
        return key_file.read_text(encoding="utf-8").strip().encode()
    return None


def load_fingerprints(path: Path, key: bytes | None, values_expected: bool = False) -> Fingerprints:
    """The fingerprints in a fingerprint file.

    A file without values is accepted when it has the line NO_FINGERPRINTS_LINE and values are not expected, as in
    the tests. An empty file is an error, because the file is emptied when a refresh with a shell redirect stops.
    """
    if not path.exists():
        raise GuardError(f"The fingerprint file {path} is missing.")
    lines = path.read_text(encoding="utf-8").splitlines()
    values = frozenset(line.strip() for line in lines if line.strip() and not line.startswith("#"))
    if not values:
        if not values_expected and any(line.startswith(NO_FINGERPRINTS_LINE) for line in lines):
            return NO_FINGERPRINTS
        raise GuardError(
            f"The fingerprint file {path} has no values. It may have been emptied by a refresh that stopped. Restore it with"
            f"  git restore {path}  and refresh it with the command in docs/repository-split.md."
        )
    if not key:
        raise MissingKeyError(
            "The fingerprint key is missing, so files cannot be compared with the private repository. Put the key in"
            f" {KEY_FILE} or in the variable FRANCA_FINGERPRINT_KEY (see docs/repository-split.md)."
        )
    return Fingerprints(key=key, values=values)


def is_fingerprinted(path: str) -> bool:
    """Whether a file of the private repository is fingerprinted, by its path from the root of the checkout.

    A path with an empty, "." or ".." part is fingerprinted, so a path such as secrets/../packs/x is not skipped as
    part of secrets/. Names are compared with their case, as Git records them in the index.
    """
    parts = path.split("/")
    if any(part in ("", ".", "..") for part in parts):
        return True
    if parts[-1] in NOT_FINGERPRINTED_NAMES:
        return False
    return not any(path.startswith(rule) if rule.endswith("/") else path == rule for rule in NOT_FINGERPRINTED)


def _matches_tooling_rule(path: str, rule: str) -> bool:
    return path.startswith(rule) if rule.endswith("/") else path == rule


def is_tooling(path: str) -> bool:
    """Whether a file of the private repository is in TOOLING_PATHS, by its path from the root of the checkout.

    Names are compared with their case, so .GITHUB/ is not .github/.
    """
    return any(_matches_tooling_rule(path, rule) for rule in TOOLING_PATHS)


def differs_from_tooling_only_in_case(path: str) -> bool:
    """Whether a path is not in TOOLING_PATHS but would be if the case of its letters were ignored, such as
    .GITHUB/workflows/check.yml or PyProject.toml."""
    return not is_tooling(path) and any(_matches_tooling_rule(path.casefold(), rule.casefold()) for rule in TOOLING_PATHS)


def _git_env() -> dict[str, str]:
    """The environment for Git commands in another checkout, without the variables in GIT_REPOSITORY_VARIABLES."""
    return {name: value for name, value in os.environ.items() if name not in GIT_REPOSITORY_VARIABLES}


def _check_top_folder(root: Path, hint: str) -> None:
    """Stops with a GuardError when root is not the top folder of a Git checkout. hint is added to the message."""
    try:
        top = _decode(_git("-C", str(root), "rev-parse", "--show-toplevel", env=_git_env())).strip()
    except GuardError as error:
        raise GuardError(f"{root} is not a Git checkout, or Git cannot read it ({error}). {hint}") from None
    if Path(top).resolve() != root.resolve():
        raise GuardError(f"{root} is not the top folder of its Git checkout. Run the command in the folder {top}.")


def checkout_entries(root: Path, hint: str) -> list[Entry]:
    """The files in the Git index of a checkout, read from its top folder.

    Stops with a GuardError when root is not the top folder of a Git checkout, when the index has a submodule or a
    merge conflict, or when it has an entry that is neither a file nor a link. hint is the advice that is added to the
    message when root is not a Git checkout.
    """
    _check_top_folder(root, hint)
    entries: list[Entry] = []
    submodules, conflicts, others = [], [], []
    for entry, stage in _stage_entries(_git("-C", str(root), "ls-files", "--stage", "-z", env=_git_env())):
        if stage != "0":
            conflicts.append(entry.path)
        elif entry.mode == GITLINK_MODE:
            submodules.append(entry.path)
        elif entry.mode in FILE_MODES or entry.mode == SYMLINK_MODE:
            entries.append(entry)
        else:
            others.append(f"{entry.path} (mode {entry.mode})")
    if submodules:
        raise GuardError(
            f"The checkout {root} has submodules: {', '.join(submodules)}. Their files are in another repository, so"
            " they cannot be fingerprinted. Put the files in franca-content itself, then run the command again."
        )
    if conflicts:
        raise GuardError(f"These files in {root} have a merge conflict: {', '.join(sorted(set(conflicts)))}. Finish the merge first.")
    if others:
        raise GuardError(f"These entries in the index of {root} are not files: {', '.join(others)}.")
    return entries


def unstaged_changes(root: Path) -> list[str]:
    """Tracked files whose version in the work tree is not the version in the index, so it is not fingerprinted."""
    listing = _git("-C", str(root), "diff", "--name-only", "-z", env=_git_env())
    return sorted(_decode(path) for path in listing.split(b"\0") if path)


def untracked_files(root: Path) -> list[str]:
    """Files in the work tree that Git does not track and does not ignore, so they are not fingerprinted."""
    listing = _git("-C", str(root), "ls-files", "--others", "--exclude-standard", "-z", env=_git_env())
    return sorted(_decode(path) for path in listing.split(b"\0") if path)


def lfs_paths(root: Path, paths: Iterable[str]) -> set[str]:
    """The paths that use the Git LFS filter, from the attributes in the index of a checkout (git check-attr --cached)."""
    names = b"".join(path.encode("utf-8", "surrogateescape") + b"\0" for path in paths)
    listing = _git("-C", str(root), "check-attr", "--cached", "-z", "--stdin", "filter", stdin=names, env=_git_env())
    fields = listing.split(b"\0")
    return {_decode(path) for path, _attribute, value in zip(fields[0::3], fields[1::3], fields[2::3], strict=False) if value == b"lfs"}


def _pointer_like(data: bytes) -> bool:
    """Whether data looks like a Git LFS pointer in any version of the layout: a short text with a version line and
    an oid line."""
    return len(data) < LFS_POINTER_MAX_BYTES and data.startswith(b"version ") and b"\noid " in data


def _lfs_content(root: Path, path: str, pointer: bytes) -> bytes | None:
    """The content of a file stored with Git LFS, from git lfs smudge. None when it cannot be read.

    git lfs smudge gives back a blob that is not a pointer as it is, so a file that was committed before its path used
    Git LFS is read as its content. A pointer that Git LFS does not know is given back as it is too, so a result that
    looks like a pointer counts as not read.
    """
    command = ["git", *GIT_SETTINGS, "-C", str(root), "lfs", "smudge", "--", path]
    try:
        # nosemgrep: dangerous-subprocess-use-audit - git with arguments from this script, run without a shell
        result = subprocess.run(command, input=pointer, capture_output=True, env={**_git_env(), "GIT_TERMINAL_PROMPT": "0"}, timeout=600)
    except OSError:  # git is missing
        return None
    except subprocess.TimeoutExpired:
        return None
    if result.returncode != 0 or result.stdout.startswith(LFS_POINTER) or _pointer_like(result.stdout):
        return None
    return result.stdout


def _checkout_blobs(root: Path, shas: Iterable[str]) -> Iterator[tuple[str, bytes]]:
    """Reads files from the object store of a checkout, one at a time, so that large media files are not all in memory
    at once. git cat-file sends each object as soon as it is asked for."""
    command = ["git", *GIT_SETTINGS, "-C", str(root), "cat-file", "--batch"]
    # nosemgrep: dangerous-subprocess-use-audit - git with arguments from this script, run without a shell
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=_git_env()) as process:
        assert process.stdin is not None and process.stdout is not None
        for sha in dict.fromkeys(shas):
            process.stdin.write(f"{sha}\n".encode())
            process.stdin.flush()
            header = process.stdout.readline().split()
            if len(header) < 3 or header[1] == b"missing":
                raise GuardError(f"object {sha} could not be read from {root}")
            data = process.stdout.read(int(header[2]))
            process.stdout.read(1)  # the newline after each object
            yield sha, data
        process.stdin.close()


def fingerprint_sources(root: Path, key: bytes) -> dict[str, set[str]]:
    """The fingerprint values of the files in the Git index of a checkout of the private repository, each with the
    paths it came from.

    The files in NOT_FINGERPRINTED and NOT_FINGERPRINTED_NAMES are not fingerprinted. A file of MIN_FILE_BYTES or more
    has a value for the whole file, and a file whose content is text (see looks_like_text) has values for its lines
    too, whatever its extension, unless it is a file without line values (see has_no_line_values). Links are not followed. The version in the
    index is read, so a file that is not in the work tree because of a sparse checkout, or that was deleted from it, is
    still fingerprinted. For a file stored with Git LFS, the content is read with git lfs smudge.
    """
    entries = checkout_entries(root, "Run the command in a checkout of franca-content.")
    return _values_of(root, [e for e in entries if e.mode != SYMLINK_MODE and is_fingerprinted(e.path)], key, private=True)


def _file_contents(root: Path, entries: list[Entry], *, private: bool) -> Iterator[tuple[list[str], bytes]]:
    """The content of these files of a checkout, each with the paths that have it.

    For the private repository, a file is read with git lfs smudge when its path uses the Git LFS filter, whatever
    the blob in the index looks like, and when the blob is a Git LFS pointer. Stops with a GuardError, after the other
    files are read, when the content of a Git LFS file cannot be read.
    """
    paths_by_sha: dict[str, list[str]] = {}
    for entry in entries:
        paths_by_sha.setdefault(entry.sha, []).append(entry.path)
    with_lfs_filter = lfs_paths(root, [entry.path for entry in entries]) if private and entries else set()
    unreadable: list[str] = []
    for sha, blob in _checkout_blobs(root, paths_by_sha):
        data: bytes | None = blob
        lfs_path = next((path for path in paths_by_sha[sha] if path in with_lfs_filter), None)
        if lfs_path is None and private and len(blob) < LFS_POINTER_MAX_BYTES and LFS_POINTER_FORMAT.match(blob):
            lfs_path = paths_by_sha[sha][0]
        if lfs_path is not None:
            data = _lfs_content(root, lfs_path, blob)
        if data is None:
            unreadable += paths_by_sha[sha]
        else:
            yield paths_by_sha[sha], data
    if unreadable:
        raise GuardError(
            f"These files are stored with Git LFS and their content cannot be read: {', '.join(sorted(unreadable))}."
            " Install Git LFS and run  git lfs pull  in the checkout, then run the command again."
        )


def looks_like_text(data: bytes) -> bool:
    """Whether data is text, by its content.

    Data that _magic names as media, a document, an archive or a database is binary. UTF-16 text with a byte order
    mark is text (see _is_utf16_text). Other data is text by the rule Git uses: there is no NUL byte in the first
    TEXT_CHECK_BYTES bytes. The extension is not looked at, so a subtitle file or a file without an extension counts as
    text. Text in Windows-1252 counts as text. UTF-16 text without a byte order mark has NUL bytes and counts as binary.
    """
    if _magic(data) not in (None, WEBVTT):
        return False
    return _is_utf16_text(data) or b"\0" not in data[:TEXT_CHECK_BYTES]


def _is_utf16_text(data: bytes) -> bool:
    """Whether data starts with a UTF-16 byte order mark and its first TEXT_CHECK_BYTES bytes are UTF-16 text without
    NUL characters. Binary data and UTF-32 text can start with the same two bytes, and they are not UTF-16 text."""
    if not data.startswith(UTF16_BOMS):
        return False
    try:
        text = codecs.getincrementaldecoder("utf-16")().decode(data[:TEXT_CHECK_BYTES], final=False)
    except UnicodeDecodeError:
        return False
    return "\0" not in text


def _is_utf8(data: bytes) -> bool:
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        return False
    return True


def _text_lines(data: bytes) -> list[str]:
    """The lines of a text file, in each form in which a copy of a private line may be found in franca.

    The check of franca reads files as UTF-8 with replacement characters, so the lines read that way are found when
    they are copied byte for byte. A UTF-16 file is read as UTF-16 as well, and a line that is not valid UTF-8 is read
    as Windows-1252 as well, so a line that is saved again as UTF-8 is found too. The other lines of a file that is
    mostly UTF-8 are not read again, so they have no extra values.
    """
    lines = data.decode("utf-8", errors="replace").splitlines()
    if _is_utf16_text(data):
        lines += data.decode("utf-16", errors="replace").splitlines()
    elif not _is_utf8(data):
        lines += [line for raw in data.splitlines() if not _is_utf8(raw) for line in raw.decode("cp1252", errors="replace").splitlines()]
    return lines


def has_no_line_values(path: str) -> bool:
    """Whether a file of the private repository has no line values because of its name, in whatever folder it is in:
    its name is in NO_LINE_VALUES_NAMES, or its name up to the first dot is in NO_LINE_VALUES_LICENCE_NAMES. Names are
    compared with their case."""
    name = Path(path).name
    return name in NO_LINE_VALUES_NAMES or name.partition(".")[0] in NO_LINE_VALUES_LICENCE_NAMES


def _has_line_values(path: str, data: bytes, *, private: bool) -> bool:
    """Whether the lines of a file are fingerprinted. For the private repository, the lines of a file are fingerprinted
    when its content is text and has_no_line_values is False for its path. For the public checkout, the lines of all
    files are fingerprinted, because the guard checks the lines of any file in franca."""
    return not private or (not has_no_line_values(path) and looks_like_text(data))


def _values_of(root: Path, entries: list[Entry], key: bytes, *, private: bool) -> dict[str, set[str]]:
    """The fingerprint values of these files of a checkout, each with the paths it came from."""
    prints = Fingerprints(key=key, values=frozenset())
    sources: dict[str, set[str]] = {}
    for paths, data in _file_contents(root, entries, private=private):
        file_values = {prints.of_file(data)} if len(data) >= MIN_FILE_BYTES else set()
        line_values: set[str] | None = None
        for path in paths:
            values = set(file_values)
            if _has_line_values(path, data, private=private):
                if line_values is None:
                    line_values = {v for line in _text_lines(data) for v in prints.of_line(line)}
                values |= line_values
            for value in values:
                sources.setdefault(value, set()).add(path)
    return sources


def is_yaml_comment(path: str, line: str) -> bool:
    """Whether a line of a file is a YAML comment: the file is a YAML file and the line starts with # in the first
    column. A line that starts with # after spaces can be text in a block scalar, so it is not counted as a comment."""
    return Path(path).suffix.lower() in (".yaml", ".yml") and line.startswith("#")


@dataclass(frozen=True)
class MatchedLines:
    """The lines of a private file that have one of the values it shares with public files."""

    count: int  # lines with the same values are counted once
    comments_only: bool  # whether all of these lines are YAML comments


def matched_lines(root: Path, values_by_path: dict[str, set[str]], key: bytes) -> dict[str, MatchedLines]:
    """For files of a checkout of the private repository, the lines that have one of the given values.

    A line has more than one value (see _line_variants), so the values are counted by the line they came from. For a
    file whose lines are not fingerprinted, the count is 0.
    """
    entries = [e for e in checkout_entries(root, "Run the command in a checkout of franca-content.") if e.path in values_by_path]
    prints = Fingerprints(key=key, values=frozenset())
    result: dict[str, MatchedLines] = {}
    for paths, data in _file_contents(root, entries, private=True):
        lines = _text_lines(data)
        for path in paths:
            if not _has_line_values(path, data, private=True):
                result[path] = MatchedLines(count=0, comments_only=False)
                continue
            wanted = values_by_path[path]
            matched = [(line, frozenset(hit)) for line in lines if (hit := prints.of_line(line) & wanted)]
            result[path] = MatchedLines(
                count=len({hit for _line, hit in matched}), comments_only=all(is_yaml_comment(path, line) for line, _hit in matched)
            )
    return result


def make_fingerprints(content_root: Path, key: bytes) -> set[str]:
    """Fingerprints of the files in the Git index of a checkout of the private repository, and of their long lines.

    Files in NOT_FINGERPRINTED and NOT_FINGERPRINTED_NAMES are not fingerprinted. Links are not followed. Stops with a
    GuardError in the cases listed in checkout_entries.
    """
    return set(fingerprint_sources(content_root, key))


@dataclass(frozen=True)
class LeftOut:
    """A public file and a private file that have the same text, and the values they have in common."""

    public_path: str
    private_path: str
    values: frozenset[str]

    @property
    def whole_file(self) -> bool:
        """Whether the two files are the same."""
        return any(value.startswith("file:") for value in self.values)

    @property
    def tooling(self) -> bool:
        """Whether the private file is in TOOLING_PATHS and the public file is outside packs/. A match between such
        files is expected."""
        return is_tooling(self.private_path) and not self.public_path.lower().startswith("packs/")

    @property
    def in_fixture_pack(self) -> bool:
        """Whether the public file is in the made-up pack for the tests."""
        return self.public_path.lower().startswith(PUBLIC_PREFIXES)

    def describe(self) -> str:
        if self.whole_file:
            return f"{self.public_path} is a copy of {self.private_path}"
        return f"{self.public_path} has lines that are in {self.private_path}"


def leave_out_public(private: dict[str, set[str]], public: dict[str, set[str]]) -> tuple[set[str], list[LeftOut]]:
    """The private values that are not public, and the pairs of a public and a private path that have values in common."""
    shared = private.keys() & public.keys()
    pairs: dict[tuple[str, str], set[str]] = {}
    for value in shared:
        for pair in ((public_path, private_path) for public_path in public[value] for private_path in private[value]):
            pairs.setdefault(pair, set()).add(value)
    left_out = [LeftOut(public_path, private_path, frozenset(values)) for (public_path, private_path), values in sorted(pairs.items())]
    return set(private.keys() - shared), left_out


def unexpected_matches(content_root: Path, left_out: list[LeftOut], key: bytes) -> list[LeftOut]:
    """The pairs for which the refresh stops.

    These are the pairs of a private file outside TOOLING_PATHS and a public file outside packs/fixture/, and the pairs
    of a file in TOOLING_PATHS and a file in packs/. A file outside TOOLING_PATHS may have one comment line in the
    fixture pack, such as the schema comment at the top of a lesson. Its pairs with the fixture pack are in the result
    when the fixture pack has more of the file than that one comment line. The lines are counted over all the files of
    the fixture pack.
    """
    fixture_values: dict[str, set[str]] = {}
    for item in left_out:
        if not item.tooling and item.in_fixture_pack:
            fixture_values.setdefault(item.private_path, set()).update(item.values)
    lines = matched_lines(content_root, fixture_values, key) if fixture_values else {}
    too_much = set()
    for path, values in fixture_values.items():
        matched = lines.get(path, MatchedLines(count=0, comments_only=False))
        if matched.count != 1 or not matched.comments_only or any(value.startswith("file:") for value in values):
            too_much.add(path)
    return [item for item in left_out if not item.tooling and (not item.in_fixture_pack or item.private_path in too_much)]


def write_fingerprint_file(path: Path, values: set[str]) -> None:
    """Writes the values to a temporary file next to path and then renames it, so a run that stops does not change path."""
    text = FINGERPRINT_HEADER + "\n" + "".join(f"{value}\n" for value in sorted(values))
    descriptor, temporary = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as file:
            file.write(text)
        os.chmod(temporary, path.stat().st_mode & 0o777 if path.exists() else 0o644)
        os.replace(temporary, path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise


def _ref_entries(root: Path, ref: str) -> tuple[str, list[Entry]]:
    """The commit that a ref of a checkout points to, and the files in it. Stops with a GuardError when the commit
    cannot be read."""
    try:
        commit = _decode(_git("-C", str(root), "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}", env=_git_env())).strip()
    except GuardError:
        raise GuardError(
            f"The commit {ref} cannot be read in {root}. Run  git fetch  in that checkout, or give another commit with --public-ref."
        ) from None
    entries = []
    for record in _git("-C", str(root), "ls-tree", "-r", "-z", "--full-tree", commit, env=_git_env()).split(b"\0"):
        if record:
            meta, _, path = record.partition(b"\t")
            mode, _type, sha = meta.split()
            entries.append(Entry(path=_decode(path), mode=mode.decode(), sha=sha.decode()))
    return commit, entries


def _remote_description(root: Path, ref: str) -> str:
    """A sentence with the URL of the remote of a remote-tracking ref (origin for other refs), without a user name or
    password in it."""
    parts = ref.split("/")
    name = parts[2] if len(parts) > 3 and parts[:2] == ["refs", "remotes"] else "origin"
    try:
        url = _decode(_git("-C", str(root), "config", "--get", f"remote.{name}.url", env=_git_env())).strip()
    except GuardError:  # git config exits with 1 when the setting is missing
        url = ""
    if not url:
        return f"Remote {name} has no URL."
    # Up to the last @ before the first /, so that no part of a password with a plain @ in it is printed.
    return f"The URL of remote {name} is {re.sub(r'(?<=://)[^/]*@', '', url)}."


def _first_commits(root: Path, *revisions: str) -> set[str]:
    """The commits without a parent that these revisions start from."""
    return set(_decode(_git("-C", str(root), "rev-list", "--max-parents=0", *revisions, "--", env=_git_env())).split())


def public_sources(public_root: Path, public_ref: str, content_root: Path, key: bytes) -> dict[str, set[str]]:
    """The fingerprint values of the files in a commit of a checkout of franca, such as origin/main.

    The commit is read and not the index, so a copy that is staged or committed only in the local checkout does not
    count as public. The commit and the URL of the remote are printed. Before any file is read, the checkout is
    checked: it has to be a checkout of franca, with tools/content_guard.py and no file that the guard keeps out of
    franca, and it must not start from the same first commit as HEAD of franca-content. So a clone or worktree of
    franca-content is refused.
    """
    hint = "Give --public the path of a checkout of franca."
    _check_top_folder(public_root, hint)
    if _same_checkout(content_root, public_root):
        raise GuardError(f"{public_root} is the same checkout as {content_root}. {hint}")
    commit, entries = _ref_entries(public_root, public_ref)
    print(
        f"The public values are read from {public_ref} in {public_root}, commit {commit}. {_remote_description(public_root, public_ref)}",
        file=sys.stderr,
    )
    paths = [entry.path for entry in entries]
    if "tools/content_guard.py" not in paths:
        raise GuardError(f"{public_root} is not a checkout of franca: tools/content_guard.py is not in {public_ref}. {hint}")
    kept_out = [entry.path for entry in entries if entry.mode == GITLINK_MODE or _private_path(entry.path.lower())]
    if kept_out:
        raise GuardError(
            f"{public_ref} in {public_root} has files that the guard keeps out of franca: {', '.join(kept_out[:10])}"
            f"{f' and {len(kept_out) - 10} more' if len(kept_out) > 10 else ''}. It may be a copy of franca-content. {hint}"
        )
    if _first_commits(public_root, commit) & _first_commits(content_root, "HEAD"):
        raise GuardError(
            f"{public_root} and {content_root} start from the same first commit. Either --public is a copy of"
            " franca-content, or franca-content has history from franca. In the first case, give --public the path of a"
            " checkout of franca. In the second case, tell the product owner."
        )
    return _values_of(public_root, [e for e in entries if e.mode != SYMLINK_MODE], key, private=False)


def refresh_fingerprints(
    content_root: Path, public_root: Path | None, output: Path | None, key: bytes, public_ref: str = DEFAULT_PUBLIC_REF
) -> None:
    """Makes the fingerprints of franca-content, leaves out the values that are in the public commit, and writes them
    to output, or to standard output when output is None. Messages for the person running it go to standard error.

    Stops without writing when a file of franca-content that may be course material has text in the public commit
    (see unexpected_matches).
    """
    public = public_sources(public_root, public_ref, content_root, key) if public_root is not None else {}
    if public_root is not None:
        _stop_on_tooling_paths_in_other_case(content_root)
    private = fingerprint_sources(content_root, key)
    if not private:
        raise GuardError(
            "No files were fingerprinted. Check that the folder is a checkout of franca-content and that its files are added to Git."
        )
    values, left_out = leave_out_public(private, public)
    if stops := unexpected_matches(content_root, left_out, key):
        raise GuardError(
            f"The refresh stopped, because files in {public_ref} have text from files of franca-content that may be"
            " course material (public path first):\n"
            + "".join(f"  {item.describe()}\n" for item in stops)
            + "Only the files in TOOLING_PATHS in tools/content_guard.py may have text that is also in franca outside"
            " packs/. A file of franca-content may have one comment line in packs/fixture/ and nothing more. Send this"
            " list of paths to the product owner, without any text from the files. The fingerprint file was not changed."
        )
    for heading, items in (
        (
            "the same file or line is in franca and in a tooling file of franca-content (TOOLING_PATHS)",
            [item for item in left_out if item.tooling],
        ),
        ("one comment line of a file of franca-content is in the fixture pack", [item for item in left_out if not item.tooling]),
    ):
        if items:
            print(f"Values left out because {heading} (public path first):", file=sys.stderr)
            for item in items:
                print(f"  {item.describe()}", file=sys.stderr)
    if not values:
        raise GuardError(
            "All the values are also in the public checkout. Check that the folder given with --public is a checkout of"
            " franca and not of franca-content."
        )
    if changed := unstaged_changes(content_root):
        print(
            "The versions in the Git index are fingerprinted. These files have changes that are not staged, so the changes"
            f" are not fingerprinted: {', '.join(changed)}. Commit them in franca-content and run the command again.",
            file=sys.stderr,
        )
    if new := untracked_files(content_root):
        print(
            f"These files are not added to Git, so they are not fingerprinted: {', '.join(new)}."
            " Commit them in franca-content and run the command again.",
            file=sys.stderr,
        )
    if output is None:
        print(FINGERPRINT_HEADER)
        print("\n".join(sorted(values)))
    else:
        write_fingerprint_file(output, values)
        print(f"{len(values)} values were written to {output}.", file=sys.stderr)


def _stop_on_tooling_paths_in_other_case(content_root: Path) -> None:
    """Stops with a GuardError when a file of franca-content has a path that differs from a path in TOOLING_PATHS only
    in the case of its letters. Such a file is not on the list, and on a file system that ignores case it can be mixed
    up with a file that is."""
    entries = checkout_entries(content_root, "Run the command in a checkout of franca-content.")
    odd = sorted(entry.path for entry in entries if differs_from_tooling_only_in_case(entry.path))
    if odd:
        raise GuardError(
            f"These files of franca-content have a path that differs from a path in TOOLING_PATHS only in case: {', '.join(odd)}."
            " Rename them in franca-content, or tell the product owner. The fingerprint file was not changed."
        )


def _same_checkout(a: Path, b: Path) -> bool:
    def top(root: Path) -> Path:
        return Path(_decode(_git("-C", str(root), "rev-parse", "--show-toplevel", env=_git_env())).strip()).resolve()

    try:
        return top(a) == top(b)
    except GuardError:
        return False


# --- reading file versions from Git


@dataclass(frozen=True)
class Entry:
    """One file version under one path. mode 160000 is a submodule; sha is then a commit, not a file."""

    path: str
    mode: str
    sha: str


@dataclass(frozen=True)
class Message:
    """The text of a commit or an annotated tag, which is public once pushed."""

    label: str
    text: bytes


# Settings that change the output that the guard parses are fixed, whatever the user's Git configuration says.
GIT_SETTINGS = ["-c", "log.diffMerges=separate", "-c", "log.showSignature=false", "-c", "core.quotePath=false"]


def _git(*args: str, stdin: bytes | None = None, env: dict[str, str] | None = None) -> bytes:
    result = subprocess.run(["git", *GIT_SETTINGS, *args], input=stdin, capture_output=True, env=env)
    if result.returncode != 0:
        message = result.stderr.decode("utf-8", errors="replace").strip()
        raise GuardError(f"git {' '.join(args[:3])} failed: {message}")
    return result.stdout


def _decode(raw: bytes) -> str:
    return raw.decode("utf-8", errors="surrogateescape")


def _read_blobs(shas: Iterable[str]) -> dict[str, bytes | None]:
    """Reads many files with one git cat-file process. Files larger than MAX_BYTES are not read (value None)."""
    wanted = list(dict.fromkeys(shas))
    if not wanted:
        return {}
    sizes: dict[str, int] = {}
    for sha, line in zip(
        wanted, _git("cat-file", "--batch-check", stdin="".join(f"{sha}\n" for sha in wanted).encode()).splitlines(), strict=True
    ):
        fields = line.split()
        if len(fields) < 3 or fields[1] == b"missing":
            raise GuardError(f"object {sha} is not in this repository; run git fetch first")
        sizes[sha] = int(fields[2])
    small = [sha for sha in wanted if sizes[sha] <= MAX_BYTES]
    blobs: dict[str, bytes | None] = dict.fromkeys(wanted)
    out = _git("cat-file", "--batch", stdin="".join(f"{sha}\n" for sha in small).encode()) if small else b""
    pos = 0
    for sha in small:
        end = out.index(b"\n", pos)
        size = sizes[sha]
        blobs[sha] = out[end + 1 : end + 1 + size]
        pos = end + 1 + size + 1
    return blobs


def _raw_entries(raw: bytes) -> Iterator[Entry]:
    """Parses `git diff --raw -z` or `git log --raw -z` output (with --no-renames, so one path per record)."""
    tokens = iter(raw.split(b"\0"))
    for token in tokens:
        token = token.lstrip(b"\n")
        if token.startswith(b"::"):
            raise GuardError("combined merge output from git log, which the guard cannot read")
        if not token.startswith(b":"):
            continue
        meta = token[1:].split()
        path = _decode(next(tokens))
        status = meta[4][:1]
        if status != b"D":
            yield Entry(path=path, mode=meta[1].decode(), sha=meta[3].decode())


def staged_entries() -> list[Entry]:
    return list(_raw_entries(_git("diff", "--cached", "--raw", "-z", "--no-renames", "--no-abbrev", "--diff-filter=ACMRT")))


def _stage_entries(raw: bytes) -> Iterator[tuple[Entry, str]]:
    """Parses `git ls-files --stage -z` output: each file with its stage, which is 0 unless there is a merge conflict."""
    for record in raw.split(b"\0"):
        if record:
            meta, _, path = record.partition(b"\t")
            mode, sha, stage = meta.split()
            yield Entry(path=_decode(path), mode=mode.decode(), sha=sha.decode()), stage.decode()


def index_entries() -> list[Entry]:
    return [entry for entry, _stage in _stage_entries(_git("ls-files", "--stage", "-z"))]


def commit_entries(rev_args: list[str]) -> list[Entry]:
    """Every file version added or changed by the commits, under every path, including merges against each parent."""
    raw = _git("log", "--raw", "-z", "--diff-merges=separate", "--root", "--no-renames", "--no-abbrev", "--format=", *rev_args, "--")
    return list(dict.fromkeys(_raw_entries(raw)))


def commit_messages(rev_args: list[str]) -> list[Message]:
    raw = _git("log", "-z", "--format=%H%x01%B", *rev_args, "--")
    messages = []
    for record in raw.split(b"\0"):
        sha, _, text = record.lstrip(b"\n").partition(b"\x01")
        if sha:
            messages.append(Message(label=f"message of commit {_decode(sha)[:12]}", text=text))
    return messages


def _object_type(sha: str) -> str:
    return _decode(_git("cat-file", "-t", sha)).strip()


@dataclass
class Found:
    """File versions and messages to check."""

    entries: list[Entry]
    messages: list[Message]

    def __iadd__(self, other: Found) -> Found:
        self.entries += other.entries
        self.messages += other.messages
        return self


def commits(rev_args: list[str]) -> Found:
    return Found(commit_entries(rev_args), commit_messages(rev_args))


def ref_contents(name: str, sha: str) -> Found:
    """What a ref adds besides commits: the messages of annotated tags, and files or folders it points to directly."""
    found = Found([], [])
    target = sha
    while _object_type(target) == "tag":
        found.messages.append(Message(label=f"message of tag {name}", text=_git("cat-file", "tag", target)))
        target = _decode(_git("rev-parse", f"{target}^{{}}")).strip()
    kind = _object_type(target)
    if kind == "blob":
        found.entries.append(Entry(path=name, mode="100644", sha=target))
    elif kind == "tree":
        for record in _git("ls-tree", "-r", "-z", "--full-tree", target).split(b"\0"):
            if record:
                meta, _, path = record.partition(b"\t")
                mode, _type, entry_sha = meta.split()
                found.entries.append(Entry(path=f"{name}:{_decode(path)}", mode=mode.decode(), sha=entry_sha.decode()))
    return found


def all_refs() -> Found:
    found = commits(["--all"])
    listing = _decode(_git("for-each-ref", "--format=%(objectname) %(refname)"))
    for line in listing.splitlines():
        sha, _, name = line.partition(" ")
        found += ref_contents(name, sha)
    return found


def _exists(sha: str, kind: str = "commit") -> bool:
    return subprocess.run(["git", "cat-file", "-e", f"{sha}^{{{kind}}}"], capture_output=True).returncode == 0


def push_contents(stdin: str, remote: str) -> Found:
    """Git's pre-push input, one line per ref: <local ref> <local sha> <remote ref> <remote sha>."""
    found = Found([], [])
    for line in stdin.splitlines():
        parts = line.split()
        if len(parts) != 4:
            continue
        local_ref, local_sha, _, remote_sha = parts
        if local_sha == ZERO_SHA:
            continue  # deleting a ref adds nothing
        found += ref_contents(local_ref, local_sha)
        if not _exists(local_sha):
            continue
        if remote_sha == ZERO_SHA or not _exists(remote_sha):
            # A new branch or tag, or a remote that has moved on since the last fetch:
            # the commits that this remote is not known to have.
            found += commits([local_sha, "--not", f"--remotes={remote}"])
        else:
            found += commits([local_sha, f"^{remote_sha}"])
    return found


# A commit ID in a list for --commits: 4 to 64 hexadecimal digits, as Git prints full and short IDs. Anything else is
# refused, so that a line such as --all is not passed to Git as an option.
COMMIT_ID = re.compile(r"^[0-9a-fA-F]{4,64}$")


def listed_commit_ids(text: str) -> list[str]:
    """The commit IDs in a list for --commits: the first word of each line. Blank lines and lines that start with #
    are left out, so the output of  git log --oneline  can be used as it is."""
    ids = []
    for number, line in enumerate(text.splitlines(), start=1):
        words = line.split()
        if not words or words[0].startswith("#"):
            continue
        if not COMMIT_ID.match(words[0]):
            raise GuardError(f"line {number} does not start with a commit ID. Put one commit ID at the start of each line.")
        ids.append(words[0])
    if not ids:
        raise GuardError("the list has no commit IDs. Put one commit ID at the start of each line.")
    return ids


def _commit_of(revision: str) -> str | None:
    """The full ID of a commit, or None when the checkout does not have it."""
    try:
        return _decode(_git("rev-parse", "--verify", "--quiet", f"{revision}^{{commit}}")).strip()
    except GuardError:
        return None


def _is_ancestor(commit: str, other: str) -> bool:
    """Whether a commit is in the history of another commit."""
    return subprocess.run(["git", "merge-base", "--is-ancestor", commit, other], capture_output=True).returncode == 0


def listed_commits(path: Path, base: str = DEFAULT_PUBLIC_REF) -> Found:
    """What the commits in a list file add to base: the commits that each listed commit has and base does not have.

    A listed commit that is already in base adds nothing, and its ID is printed with a notice. Stops with a GuardError
    when the file cannot be read, when a line does not start with a commit ID, when base or a listed commit is not in
    the checkout, or when all the listed commits are in base, because then nothing would be checked.
    """
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise GuardError(f"the list of commits {path} cannot be read ({error}).") from None
    ids = listed_commit_ids(text)
    base_commit = _commit_of(base)
    if base_commit is None:
        raise GuardError(f"{base} cannot be read. Run  git fetch origin  first, so that the commits are compared with main on GitHub.")
    resolved = {commit_id: _commit_of(commit_id) for commit_id in ids}
    if missing := [commit_id for commit_id, sha in resolved.items() if sha is None]:
        raise GuardError(
            f"these commits cannot be read in this checkout: {', '.join(missing)}. Run  git fetch origin  first, or check the IDs."
        )
    shas = [sha for sha in dict.fromkeys(resolved.values()) if sha is not None]
    in_base = [sha for sha in shas if _is_ancestor(sha, base_commit)]
    if len(in_base) == len(shas):
        raise GuardError(
            f"all the listed commits are already in {base}, so there is nothing to check. Check that the list has the IDs of the"
            " commits that are not on main."
        )
    for sha in in_base:
        print(f"Commit {sha} is already in {base}, so it adds nothing to check.", file=sys.stderr)
    return commits([*shas, f"^{base_commit}"])


def parse_range(text: str) -> list[str]:
    if "..." in text or ".." not in text:
        raise GuardError(f"--range needs BASE..HEAD, not {text!r}. To check every commit, use --history.")
    base, _, head = text.partition("..")
    if not base:
        raise GuardError("--range needs a base commit. To check every commit, use --history.")
    return [head or "HEAD", f"^{base}"]


def _get(event: dict[str, object], *keys: str) -> object:
    value: object = event
    for key in keys:
        value = value.get(key) if isinstance(value, dict) else None
    return value


def ci_revisions(event_name: str, event: dict[str, object], ref: str) -> list[str] | None:
    """The commits to check in the pipeline, or None to check every branch and tag (the weekly and manual runs).
    A push without a usable base (a new branch or tag, or a force-push) is checked over the history of the pushed
    commit. Other branches are checked in their own runs, so a file on an open pull request's branch does not stop
    this one."""
    if event_name in ("pull_request", "pull_request_target"):
        base = _get(event, "pull_request", "base", "sha")
    elif event_name == "merge_group":
        base = _get(event, "merge_group", "base_sha")
    elif event_name == "push" and not ref.startswith("refs/tags/") and not event.get("created"):
        base = _get(event, "before")
    else:
        base = None
    if isinstance(base, str) and base and base != ZERO_SHA and _exists(base):
        return ["HEAD", f"^{base}"]
    return ["HEAD"] if event_name == "push" else None


def is_fork_pull_request(event_name: str, event: dict[str, object]) -> bool:
    """Pull requests from forks get no Actions secrets, so the fingerprint key is not there."""
    head_repo = _get(event, "pull_request", "head", "repo", "full_name")
    base_repo = _get(event, "pull_request", "base", "repo", "full_name")
    return event_name.startswith("pull_request") and head_repo != base_repo


# --- running the guard


def _report(problems: list[tuple[str, list[str]]]) -> int:
    if not problems:
        return 0
    print("The content guard stopped this commit or push. These must not go into the public repository:\n", file=sys.stderr)
    for label, reasons in problems:
        print(f"  {label}", file=sys.stderr)
        for reason in reasons:
            print(f"      {reason}", file=sys.stderr)
    print(
        "\nMaterial from the owner's sources, pictures, sound, harvested text, learner data and secrets are kept in the"
        " private repository franca-content or on the PC. Before a commit, remove the files with  git restore --staged <file>. If they"
        " are already committed, remove them from the commits, or ask for help before going on."
        " See docs/repository-split.md.",
        file=sys.stderr,
    )
    return 1


def check_found(found: Found, prints: Fingerprints) -> list[tuple[str, list[str]]]:
    entries = list(dict.fromkeys(found.entries))
    blobs = _read_blobs(e.sha for e in entries if e.mode != GITLINK_MODE)
    problems = []
    for entry in entries:
        if entry.mode == GITLINK_MODE:
            reasons = ["submodules are not used in this repository, because their address would be public"]
        elif (data := blobs[entry.sha]) is None:
            reasons = [*check_path(entry.path), too_large()]
        else:
            reasons = check_file(entry.path, data, prints)
        if reasons:
            problems.append((entry.path, reasons))
    for message in dict.fromkeys(found.messages):
        if reasons := check_text(message.text, prints):
            problems.append((message.label, reasons))
    return problems


def _ci_event() -> tuple[str, dict[str, object]]:
    event_path = os.environ.get("GITHUB_EVENT_PATH", "")
    event = json.loads(Path(event_path).read_text(encoding="utf-8")) if event_path else {}
    return os.environ.get("GITHUB_EVENT_NAME", ""), event


def _contents_for(args: argparse.Namespace) -> Found:
    if args.staged:
        return Found(staged_entries(), [])
    if args.index:
        return Found(index_entries(), [])
    if args.history:
        return all_refs()
    if args.range:
        return commits(parse_range(args.range))
    if args.commits:
        return listed_commits(args.commits)
    if args.ci:
        event_name, event = _ci_event()
        revisions = ci_revisions(event_name, event, os.environ.get("GITHUB_REF", ""))
        if revisions is None:
            print("Checking every branch and tag.", file=sys.stderr)
            return all_refs()
        found = commits(revisions)
        ref = os.environ.get("GITHUB_REF", "")
        if ref.startswith("refs/tags/"):
            found += ref_contents(ref, _decode(_git("rev-parse", ref)).strip())  # an annotated tag's message
        return found
    return push_contents(sys.stdin.read(), args.push)


def _fingerprints_for(args: argparse.Namespace) -> Fingerprints:
    values_expected = args.fingerprints.resolve() == DEFAULT_FINGERPRINTS.resolve()
    try:
        return load_fingerprints(args.fingerprints, read_key(), values_expected)
    except MissingKeyError:
        if args.ci and is_fork_pull_request(*_ci_event()):
            print(
                "This pull request is from a fork, so it has no fingerprint key. The merge queue checks the fingerprints.", file=sys.stderr
            )
            return NO_FINGERPRINTS
        raise


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--staged", action="store_true", help="check the files staged for the next commit")
    mode.add_argument("--push", metavar="REMOTE", help="check the commits being pushed to REMOTE (pre-push hook)")
    mode.add_argument("--range", metavar="BASE..HEAD", help="check every file version and message in these commits")
    mode.add_argument(
        "--commits", metavar="FILE", type=Path, help="check the commits listed in FILE, one ID per line, each against origin/main"
    )
    mode.add_argument("--ci", action="store_true", help="check the commits of the current GitHub Actions event")
    mode.add_argument("--index", action="store_true", help="check every file in the index")
    mode.add_argument("--history", action="store_true", help="check every file version and message in every commit and ref")
    mode.add_argument("--fingerprint", metavar="CONTENT_FOLDER", help="make the fingerprints of a checkout of franca-content")
    parser.add_argument("--fingerprints", type=Path, default=DEFAULT_FINGERPRINTS, help="the fingerprint file to check with")
    public = parser.add_mutually_exclusive_group()
    public.add_argument(
        "--public", metavar="FRANCA_FOLDER", type=Path, help="with --fingerprint: leave out values that are in this checkout of franca"
    )
    public.add_argument("--skip-public", action="store_true", help="with --fingerprint: keep the values that are also in franca")
    parser.add_argument("--public-ref", help=f"with --public: the commit to read (default {DEFAULT_PUBLIC_REF})")
    parser.add_argument("--output", type=Path, help="with --fingerprint: write the fingerprint file here, once the values are made")
    args = parser.parse_args(argv)
    if not args.fingerprint and (args.public or args.skip_public or args.output or args.public_ref):
        parser.error("--public, --public-ref, --skip-public and --output can be used with --fingerprint only")
    if args.public_ref and args.public is None:
        parser.error("--public-ref can be used with --public only")

    try:
        if args.fingerprint:
            if args.public is None and not args.skip_public:
                raise GuardError(
                    "The fingerprint command needs --public with the path of a checkout of franca, so that values that are"
                    " also in the public repository are left out. To keep them, use --skip-public instead."
                )
            key = read_key()
            if not key:
                raise GuardError(f"The fingerprint key is missing. Put it in {KEY_FILE} or in FRANCA_FINGERPRINT_KEY.")
            refresh_fingerprints(Path(args.fingerprint), args.public, args.output, key, args.public_ref or DEFAULT_PUBLIC_REF)
            return 0
        prints = _fingerprints_for(args)
        return _report(check_found(_contents_for(args), prints))
    except GuardError as error:
        print(f"The content guard could not run: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
