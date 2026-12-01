"""Media files on disk, stored by the SHA-256 of their contents (story E04-004).

A file is kept at <root>/<first two hex digits>/<next two hex digits>/<sha256>, the layout in the comment on
catalogue_media_asset in contracts/db/tables.sql. The name is the hash of the contents, so a file that is added twice is stored once, and
a stored file is not changed after it is written.

A new file is written to a temporary file in <root>/incoming first, and its hash is worked out while it is read. It is
then renamed to its place, so a reader does not find a file that is half written. When the same file is added twice at
the same moment, the second rename replaces the file with the same bytes. Files are created with mode 0600, which is
enough because the app and the backup run as the same user (infra/images).

The store does not know which files are in use. The media routes (franca.api.media) serve a file when the active
version of a pack uses it.
"""

import hashlib
import os
import re
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

SHA256_FORM = re.compile(r"[0-9a-f]{64}")
CHUNK_BYTES = 1024 * 1024
INCOMING = "incoming"


class HashMismatch(ValueError):
    """The contents of a file do not have the SHA-256 that the caller gave for it."""


@dataclass(frozen=True, slots=True)
class StoredMedia:
    sha256: str
    byte_size: int
    new: bool  # False when the store had the file already


def checked_sha256(sha256: str) -> str:
    """The hash, if it is 64 lower-case hex digits. A name in another form could point outside the store."""
    if not SHA256_FORM.fullmatch(sha256):
        raise ValueError("A media file is named by its SHA-256: 64 lower-case hex digits")
    return sha256


class MediaStore:
    """The folder of media files, named by their SHA-256."""

    def __init__(self, root: Path) -> None:
        # Made absolute, so that a relative root such as "." passes the check in path_of.
        self.root = Path(os.path.abspath(root))

    def path_of(self, sha256: str) -> Path:
        """Where the file with this hash is kept, whether it is there or not."""
        name = checked_sha256(sha256)
        # The form check above is enough to keep the path inside the store. The same condition is checked again below
        # in the form that CodeQL's path analysis recognises, which is a normalised path that starts with the store's
        # folder. os.path.join(root, "") ends with one separator, also when the root is "/".
        root = os.path.normpath(self.root)
        path = os.path.normpath(os.path.join(root, name[:2], name[2:4], name))
        if not path.startswith(os.path.join(root, "")):
            raise ValueError("A media file is named by its SHA-256: 64 lower-case hex digits")
        return Path(path)

    def find(self, sha256: str) -> Path | None:
        """The path of the stored file with this hash, or None when the store does not have it."""
        path = self.path_of(sha256)
        return path if path.is_file() else None

    def add(self, source: BinaryIO, expected_sha256: str | None = None) -> StoredMedia:
        """Stores the contents of source, read to its end, and gives their hash and size.

        With expected_sha256, contents with another hash are refused with HashMismatch, and nothing is stored. When the
        store has a file with the expected hash already, source is not read, because that file was checked when it was
        added.
        """
        if expected_sha256 is not None:
            known = self.find(checked_sha256(expected_sha256))
            if known is not None:
                return StoredMedia(expected_sha256, known.stat().st_size, new=False)
        incoming = self.root / INCOMING
        incoming.mkdir(parents=True, exist_ok=True)
        handle, temporary = tempfile.mkstemp(dir=incoming)
        try:
            sha256, byte_size = _copy_and_hash(source, handle)
            if expected_sha256 is not None and sha256 != expected_sha256:
                raise HashMismatch(f"The file's SHA-256 is {sha256}, not {expected_sha256}")
            target = self.path_of(sha256)
            if target.is_file():
                return StoredMedia(sha256, byte_size, new=False)
            target.parent.mkdir(parents=True, exist_ok=True)
            os.replace(temporary, target)
            return StoredMedia(sha256, byte_size, new=True)
        finally:
            Path(temporary).unlink(missing_ok=True)


def _copy_and_hash(source: BinaryIO, handle: int) -> tuple[str, int]:
    """Copies source to the open file handle, which is closed afterwards, and gives the SHA-256 and the size of what was
    copied. The file is flushed to disk before it is renamed, so a crash does not leave an empty file under a hash."""
    digest = hashlib.sha256()
    byte_size = 0
    with os.fdopen(handle, "wb") as target:
        while chunk := source.read(CHUNK_BYTES):
            digest.update(chunk)
            target.write(chunk)
            byte_size += len(chunk)
        target.flush()
        os.fsync(target.fileno())
    return digest.hexdigest(), byte_size
