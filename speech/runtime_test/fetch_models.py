"""Downloads the model files listed in speech/models.txt and checks each one against its SHA-256 (story E09-011).

    python3 -I speech/runtime_test/fetch_models.py MODELS_FOLDER [NAME ...]

With no names, all the models in the list are downloaded. A .tar.bz2 file is unpacked into MODELS_FOLDER, and any
other file is copied there under its own name. The path of MODELS_FOLDER is printed when all the files are ready.

A release file can be replaced after it is published, so each file is pinned by its SHA-256, and a download with
another hash is not kept. The seven-day rule (docs/package-updates.md) is applied with the Last-Modified date that
the server gives for the file: a file changed less than seven days ago, or without a date, is refused. The checked
download is kept in ~/.cache/franca/speech-models (or $XDG_CACHE_HOME/franca/speech-models), and is not downloaded
again while its hash is right.

A download that fails with a connection error, a timeout, HTTP 429 or HTTP 5xx is tried up to three times, with waits
of 5 and 15 seconds. Only the Python standard library is used, and the syntax is kept to Python 3.10, because the
script is run with the python3 of the GitHub runner.

Exit codes: 0 when the models are ready, 3 when a download has another hash, 4 when a file is too new or has no
date, and 1 for other problems, such as no network.
"""

from __future__ import annotations

import argparse
import hashlib
import http.client
import os
import re
import shutil
import sys
import tarfile
import tempfile
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import IO, Any

MODELS_LIST = Path(__file__).resolve().parents[1] / "models.txt"
MINIMUM_AGE = timedelta(days=7)
TIMEOUT_SECONDS = 120
CHUNK_BYTES = 1024 * 1024
RETRY_WAITS_SECONDS = (5, 15)
EXIT_HASH_MISMATCH = 3
EXIT_TOO_NEW = 4
LINE = re.compile(r"^(?P<name>\w[\w.-]*)\s+(?P<tag>[\w.-]+)\s+(?P<sha256>[0-9a-f]{64})\s+(?P<address>https://\S+)\s+(?P<licence>\S.*?)\s*$")
ARCHIVE_SUFFIX = ".tar.bz2"


class ModelError(Exception):
    """A problem with the list of models, a download or an archive."""


class HashMismatchError(ModelError):
    """The download has another SHA-256 than the one in the list."""


class TooNewError(ModelError):
    """The file was changed less than seven days ago, or the server gave no date for it."""


@dataclass(frozen=True)
class ModelFile:
    """One line of models.txt."""

    name: str
    tag: str
    sha256: str
    address: str
    licence: str

    @property
    def url(self) -> str:
        return self.address.replace("{tag}", self.tag).replace("{name}", self.name)

    @property
    def is_archive(self) -> bool:
        return self.url.endswith(ARCHIVE_SUFFIX)


@dataclass
class Download:
    """An open download, with the Last-Modified header of the response (None when the server gave none)."""

    body: IO[bytes]
    last_modified: str | None


Opener = Callable[[str], Download]


def parse_line(line: str, number: int) -> ModelFile:
    """A line of models.txt as a ModelFile. Raises ModelError when the line does not fit the columns."""
    match = LINE.match(line.strip())
    if not match:
        raise ModelError(f"models.txt, line {number}: expected name, release, SHA-256, address and licence")
    return ModelFile(**match.groupdict())


def read_models(path: Path) -> list[ModelFile]:
    """The models in the list, in the order of the file. Comment lines and blank lines are left out."""
    models: list[ModelFile] = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        model = parse_line(line, number)
        if any(other.name == model.name for other in models):
            raise ModelError(f"models.txt, line {number}: {model.name} is listed twice")
        models.append(model)
    return models


def open_url(url: str, urlopen: Callable[..., Any] = urllib.request.urlopen) -> Download:
    """Opens a download over HTTPS, with the system's certificates. A redirect to an address that is not https:// is
    refused. The SHA-256 check would keep a changed file out, but a plain HTTP download should not pass silently."""
    response = urlopen(url, timeout=TIMEOUT_SECONDS)
    final_url = str(response.geturl())
    if not final_url.startswith("https://"):
        response.close()
        raise ModelError(f"the download from {url} was redirected to {final_url}, which is not https://")
    return Download(response, response.headers.get("Last-Modified"))


def _is_temporary(error: BaseException) -> bool:
    if isinstance(error, urllib.error.HTTPError):
        return error.code == 429 or error.code >= 500
    return isinstance(error, (urllib.error.URLError, TimeoutError, ConnectionError, http.client.HTTPException))


def check_age(model: ModelFile, last_modified: str | None, now: datetime) -> None:
    """Raises TooNewError when the file is younger than seven days or has no date."""
    if not last_modified:
        raise TooNewError(f"{model.name}: the server gave no Last-Modified date, so the seven-day rule cannot be checked")
    changed = parsedate_to_datetime(last_modified)
    if now - changed < MINIMUM_AGE:
        raise TooNewError(f"{model.name}: the file was changed on {changed:%Y-%m-%d %H:%M} UTC, less than seven days ago")


def _download_to(model: ModelFile, target: Path, opener: Opener, now: datetime) -> None:
    """Writes the download to target when its date and hash are right. Nothing is left behind otherwise."""
    target.parent.mkdir(parents=True, exist_ok=True)
    for attempt in range(len(RETRY_WAITS_SECONDS) + 1):
        try:
            download = opener(model.url)
            break
        except Exception as error:
            if attempt == len(RETRY_WAITS_SECONDS) or not _is_temporary(error):
                raise ModelError(f"{model.name}: the download from {model.url} failed: {error}") from error
            print(f"{model.url}: {error}, try {attempt + 2} follows", file=sys.stderr)
            time.sleep(RETRY_WAITS_SECONDS[attempt])
    with download.body:
        check_age(model, download.last_modified, now)
        digest = hashlib.sha256()
        handle, partial = tempfile.mkstemp(dir=target.parent, prefix=f".{model.name}.")
        try:
            with os.fdopen(handle, "wb") as out:
                while chunk := download.body.read(CHUNK_BYTES):
                    digest.update(chunk)
                    out.write(chunk)
            if digest.hexdigest() != model.sha256:
                raise HashMismatchError(f"{model.name}: the download has SHA-256 {digest.hexdigest()}, and models.txt has {model.sha256}")
            os.replace(partial, target)
        finally:
            if os.path.exists(partial):
                os.remove(partial)


def _has_hash(path: Path, sha256: str) -> bool:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        while chunk := file.read(CHUNK_BYTES):
            digest.update(chunk)
    return digest.hexdigest() == sha256


def _unpack(model: ModelFile, archive: Path, models: Path) -> None:
    """Unpacks the archive into models. The archive has to hold one folder with the model's name."""
    with tarfile.open(archive, mode="r:bz2") as tar:
        for member in tar.getmembers():
            parts = Path(member.name).parts
            if not parts or parts[0] != model.name or ".." in parts or member.name.startswith("/"):
                raise ModelError(f"{model.name}: the archive has {member.name!r}, which is not in the folder {model.name}/")
        tar.extractall(models, filter="data")


def fetch(model: ModelFile, cache: Path, models: Path, opener: Opener = open_url, now: datetime | None = None) -> Path:
    """Downloads one model into the cache if needed, checks it, and unpacks or copies it into models."""
    now = now or datetime.now(timezone.utc)  # noqa: UP017 (Python 3.10 has no datetime.UTC)
    cached = cache / f"{model.sha256}-{Path(model.url).name}"
    if not (cached.is_file() and _has_hash(cached, model.sha256)):
        _download_to(model, cached, opener, now)
    models.mkdir(parents=True, exist_ok=True)
    if model.is_archive:
        _unpack(model, cached, models)
        return models / model.name
    target = models / model.name
    shutil.copyfile(cached, target)
    return target


def default_cache() -> Path:
    base = os.environ.get("XDG_CACHE_HOME") or str(Path.home() / ".cache")
    return Path(base) / "franca" / "speech-models"


def main(argv: Sequence[str] | None = None, opener: Opener = open_url, now: datetime | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("models", type=Path, help="the folder that the models are unpacked into")
    parser.add_argument("names", nargs="*", help="the models to download (all of them when none is named)")
    parser.add_argument("--list", type=Path, default=MODELS_LIST, help="the list of models (default: speech/models.txt)")
    parser.add_argument("--cache", type=Path, default=None, help="the folder for the checked downloads")
    arguments = parser.parse_args(argv)
    try:
        listed = {model.name: model for model in read_models(arguments.list)}
        unknown = [name for name in arguments.names if name not in listed]
        if unknown:
            raise ModelError("not in models.txt: " + ", ".join(unknown))
        for name in arguments.names or list(listed):
            fetch(listed[name], arguments.cache or default_cache(), arguments.models, opener, now)
    except HashMismatchError as error:
        print(error, file=sys.stderr)
        return EXIT_HASH_MISMATCH
    except TooNewError as error:
        print(error, file=sys.stderr)
        return EXIT_TOO_NEW
    except (ModelError, OSError) as error:
        print(error, file=sys.stderr)
        return 1
    print(arguments.models)
    return 0


if __name__ == "__main__":
    sys.exit(main())
