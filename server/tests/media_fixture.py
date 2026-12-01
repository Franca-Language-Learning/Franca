"""Media files and pack versions that use them, for the tests of the media store and the media routes (story E04-004).

add_pack_version() writes the fewest catalogue rows that put media files into a pack version of the fixture language
fx: the asset rows, a transcript line for each file (so the file is in catalogue_version_media), and for photos an
activity whose payload lists them, as a watch-and-listen activity with audio and photos does.

fixture_video() makes a WebM video with VP8 frames, so that the browser tests have a video without a media file in the
repository (the content guard refuses media files). The video is SECONDS long with one key frame a second: red in the
first half and blue in the second, so a test can see where a seek landed. Each second is padded with an EBML Void
element, so the file is large enough that a browser asks for later parts with range requests. The two frames are 64 by
64 pixels of one colour, encoded with libvpx; their bytes are below.

Run as a script, it stores the video in the media store of the settings in the environment and puts it into the active
version of fx, adding a pack and a version when there are none. It prints the video's SHA-256. Other files can be given
as pairs of a path and a MIME type, and are stored with the video. Their SHA-256 values are printed after the video's,
one on each line:  python tests/media_fixture.py picture.svg image/svg+xml
The browser tests run it (client/e2e/media.spec.ts). They write the SVG and PDF files of story E01-026 themselves,
because the content guard refuses media files in the repository.
"""

import io
import json
import struct
import sys
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import Connection, text
from sqlalchemy.exc import IntegrityError

from franca.platform import MediaStore, load_settings, make_engine

LANGUAGE = "fx"
ADDED_AT = "2026-12-01T09:00:00.000Z"


@dataclass(frozen=True, slots=True)
class MediaFile:
    sha256: str
    mime: str
    byte_size: int
    duration_ms: int | None = None


def add_pack_version(
    connection: Connection, version: str, media: Iterable[MediaFile] = (), photos: Sequence[MediaFile] = (), *, activate: bool = True
) -> int:
    """Adds a version of the fx pack that uses the media files, and makes it the active version (the active version
    before it is retired). Gives the new pack_version_id."""
    pack_id = connection.execute(text("SELECT pack_id FROM catalogue_pack WHERE language = :language"), {"language": LANGUAGE}).scalar()
    if pack_id is None:
        pack_id = connection.execute(
            text(
                "INSERT INTO catalogue_pack (language, name_en, script, direction, created_at) "
                "VALUES (:language, 'Fixture language', 'Latn', 'ltr', :at) RETURNING pack_id"
            ),
            {"language": LANGUAGE, "at": ADDED_AT},
        ).scalar_one()
    version_id: int = connection.execute(
        text(
            "INSERT INTO catalogue_pack_version (pack_id, version, content_sha256, signature, distribution, built_at, imported_at) "
            "VALUES (:pack, :version, :content, x'00', 'private', :at, :at) RETURNING pack_version_id"
        ),
        {"pack": pack_id, "version": version, "content": "0" * 64, "at": ADDED_AT},
    ).scalar_one()
    add_media(connection, version_id, media, photos)
    if activate:
        activate_version(connection, version_id)
    return version_id


def add_media(connection: Connection, version_id: int, media: Iterable[MediaFile] = (), photos: Sequence[MediaFile] = ()) -> None:
    """Puts media files into a pack version: a transcript line for each file in media, and an
    activity with the files in photos in its payload."""
    for file in [*media, *photos]:
        connection.execute(
            text(
                "INSERT OR IGNORE INTO catalogue_media_asset (sha256, mime, byte_size, duration_ms, licence_code, rights_scope, added_at) "
                "VALUES (:sha256, :mime, :size, :duration, 'franca-original', 'private', :at)"
            ),
            {"sha256": file.sha256, "mime": file.mime, "size": file.byte_size, "duration": file.duration_ms, "at": ADDED_AT},
        )
    for file in media:
        connection.execute(
            text(
                "INSERT INTO catalogue_transcript_line_v (pack_version_id, media_sha256, line_no, start_ms, end_ms, text_tl) "
                "VALUES (:version, :sha256, 1, 0, 1000, 'fixture line')"
            ),
            {"version": version_id, "sha256": file.sha256},
        )
    if photos:
        connection.execute(
            text(
                "INSERT OR IGNORE INTO catalogue_item (pack_id, item_key, kind) SELECT pack_id, :key, 'activity' FROM catalogue_pack_version WHERE pack_version_id = :version"
            ),
            {"key": "fx:lesson:media-fixture#photos", "version": version_id},
        )
        connection.execute(
            text(
                "INSERT INTO catalogue_activity_v (pack_version_id, item_id, position, activity_type, purpose, payload) "
                "SELECT :version, item_id, 0, 'scene_video', 'practice', :payload FROM catalogue_item WHERE item_key = :key"
            ),
            {
                "version": version_id,
                "key": "fx:lesson:media-fixture#photos",
                "payload": json.dumps({"variant": "audio_with_photos", "photos": [file.sha256 for file in photos]}),
            },
        )


def activate_version(connection: Connection, version_id: int) -> None:
    """Makes the version the active version of its pack, as an update of the pack does: the active version is retired."""
    connection.execute(
        text(
            "UPDATE catalogue_pack_version SET status = 'retired', retired_at = :at "
            "WHERE status = 'active' AND pack_id = (SELECT pack_id FROM catalogue_pack_version WHERE pack_version_id = :version)"
        ),
        {"version": version_id, "at": ADDED_AT},
    )
    connection.execute(
        text("UPDATE catalogue_pack_version SET status = 'active', activated_at = :at, retired_at = NULL WHERE pack_version_id = :version"),
        {"version": version_id, "at": ADDED_AT},
    )


# --- the fixture video

SECONDS = 60
PADDING_BYTES = 400 * 1024
WIDTH = HEIGHT = 64
RED_FRAME = bytes.fromhex(
    "d003009d012a4000400000470885858885848802020275aa03f803fa02071a46460170c7484bc400fefd6ef3ffe3993730c4ff8e6dfff1613c0e28c8fff15100"
)
BLUE_FRAME = bytes.fromhex(
    "9003009d012a4000400000470885858885848802020275aa03f80206e8415c31d21300555800feff4d12fffc5857f1615fc5857ff1615ffcfcceedc5fce600"
)


def _size(length: int) -> bytes:
    """An EBML element size in eight bytes, so that an element's length does not depend on its size."""
    return bytes([0x01]) + length.to_bytes(7, "big")


def _element(element_id: int, body: bytes) -> bytes:
    return element_id.to_bytes((element_id.bit_length() + 7) // 8, "big") + _size(len(body)) + body


def _uint(element_id: int, value: int, width: int = 8) -> bytes:
    return _element(element_id, value.to_bytes(width, "big"))


def fixture_video(seconds: int = SECONDS, padding_bytes: int = PADDING_BYTES) -> bytes:
    """A WebM video with one VP8 key frame a second and Cues at the end, so that any second can be sought."""
    header = _element(
        0x1A45DFA3,
        _uint(0x4286, 1) + _uint(0x42F7, 1) + _uint(0x42F2, 4) + _uint(0x42F3, 8)
        + _element(0x4282, b"webm") + _uint(0x4287, 2) + _uint(0x4285, 2),
    )  # fmt: skip
    info = _element(
        0x1549A966,
        _uint(0x2AD7B1, 1_000_000) + _element(0x4D80, b"franca tests") + _element(0x5741, b"franca tests")
        + _element(0x4489, struct.pack(">d", seconds * 1000.0)),
    )  # fmt: skip
    video = _uint(0xB0, WIDTH, 2) + _uint(0xBA, HEIGHT, 2)
    tracks = _element(
        0x1654AE6B, _element(0xAE, _uint(0xD7, 1) + _uint(0x73C5, 1) + _uint(0x83, 1) + _element(0x86, b"V_VP8") + _element(0xE0, video))
    )
    clusters = []
    for second in range(seconds):
        frame = RED_FRAME if second < seconds // 2 else BLUE_FRAME
        block = _element(0xA3, bytes([0x81]) + struct.pack(">h", 0) + bytes([0x80]) + frame)
        clusters.append(_element(0x1F43B675, _uint(0xE7, second * 1000) + block + _element(0xEC, bytes(padding_bytes))))

    def seek_head(info_at: int, tracks_at: int, cues_at: int) -> bytes:
        entries = [(0x1549A966, info_at), (0x1654AE6B, tracks_at), (0x1C53BB6B, cues_at)]
        return _element(
            0x114D9B74, b"".join(_element(0x4DBB, _element(0x53AB, i.to_bytes(4, "big")) + _uint(0x53AC, at)) for i, at in entries)
        )

    head_length = len(seek_head(0, 0, 0))
    info_at = head_length
    tracks_at = info_at + len(info)
    cluster_at = [tracks_at + len(tracks)]
    for cluster in clusters:
        cluster_at.append(cluster_at[-1] + len(cluster))
    cues = _element(
        0x1C53BB6B,
        b"".join(
            _element(0xBB, _uint(0xB3, second * 1000) + _element(0xB7, _uint(0xF7, 1) + _uint(0xF1, cluster_at[second])))
            for second in range(seconds)
        ),
    )
    body = seek_head(info_at, tracks_at, cluster_at[-1]) + info + tracks + b"".join(clusters) + cues
    return header + _element(0x18538067, body)


def store_fixture_video(connection: Connection, store: MediaStore) -> str:
    """Stores the fixture video and puts it into the active version of fx. Gives its SHA-256."""
    return store_fixture_files(connection, store, [])[0]


def store_fixture_files(connection: Connection, store: MediaStore, files: Sequence[tuple[bytes, str]]) -> list[str]:
    """Stores the fixture video and the files, given as their bytes and MIME type, and puts them into the active version
    of fx. Gives their SHA-256 values, the video's first. Content rows can be added to a version only while it is being
    imported, so the files are put into the version that is made with the video."""
    media = [(fixture_video(), "video/webm", SECONDS * 1000), *((data, mime, None) for data, mime in files)]
    stored = []
    for data, mime, duration_ms in media:
        found = store.add(io.BytesIO(data))
        stored.append(MediaFile(found.sha256, mime, found.byte_size, duration_ms))
    active = connection.execute(
        text(
            "SELECT v.pack_version_id FROM catalogue_pack_version v JOIN catalogue_pack p USING (pack_id) "
            "WHERE p.language = :language AND v.status = 'active'"
        ),
        {"language": LANGUAGE},
    ).scalar()
    in_use = set(
        connection.execute(
            text("SELECT sha256 FROM catalogue_version_media WHERE pack_version_id = :version"), {"version": active}
        ).scalars()
    )
    missing = [file for file in stored if file.sha256 not in in_use]
    if active is None:
        add_pack_version(connection, "0.0.1", missing)
    elif missing:
        raise RuntimeError(
            "The active version of fx was made without these media files. Run this helper before the other browser tests "
            "make a version, or remove the test database."
        )
    return [file.sha256 for file in stored]


def main(argv: Sequence[str] = sys.argv) -> None:
    """Stores the fixture video and the files given as pairs of a path and a MIME type in argv. Browser tests in other
    projects run at the same moment, so an insert that loses a race is tried again."""
    files = [(Path(path).read_bytes(), mime) for path, mime in zip(argv[1::2], argv[2::2], strict=True)]
    settings = load_settings()
    engine = make_engine(settings.database_path)
    for attempt in range(3):
        try:
            with engine.begin() as connection:
                print("\n".join(store_fixture_files(connection, MediaStore(Path(settings.media_path)), files)))
            return
        except IntegrityError:
            if attempt == 2:
                raise


if __name__ == "__main__":
    sys.exit(main())
