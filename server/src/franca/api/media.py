"""Routes for media files (story E04-004, M1 contract in decision record 0004).

Media files are kept on disk by their SHA-256 (franca.platform.MediaStore) and served through short-lived signed links
(franca.api.media_links). getMediaLink gives a fresh link, and getMediaFile serves the file through it, whole or in part,
so that audio and video can be sought. The file route needs the signed link and a signed-in session, which the browser
sends with the request of an <audio> or <video> element.

A file is served when the active version of a pack uses it (franca.catalogue.served_media). A link that is still valid
stops working when its file is not in the new version of the pack.

The answer to a valid link has Cache-Control: private with a max-age that ends when the link expires, so the browser
can reuse the file while the link works. Answers to a refused link keep the API's no-store (franca.api.no_store). Pack
media is not specific to a learner, so a copy in the browser's cache holds no learner data. The security headers, with
nosniff among them, are added by Caddy and are not written here (infra/caddy/Caddyfile).

Ranges follow RFC 9110 section 14. A single range is answered with 206 and Content-Range. A range that starts after
the end of the file, or a suffix range of an empty file, is answered with 416. A Range header that cannot be read, or
that asks for several ranges, is ignored and the whole file is served, because the contract has no multipart answer.
If-Range is compared with the ETag, which is the file's SHA-256 in quotes. HEAD ignores Range, because RFC 9110 defines
ranges for GET alone.
"""

import re
from collections.abc import Iterator
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, Response, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from franca import catalogue
from franca.api.course_types import NOT_FOUND, Sha256, Timestamp
from franca.api.dependencies import NOT_SIGNED_IN, Db, SignedIn
from franca.api.media_links import MediaLinks, media_links
from franca.platform import MediaStore, utc_now

CHUNK_BYTES = 64 * 1024
# One byte range in the forms of RFC 9110 14.1.1 (first-last, first- and -suffix). The unit name is not case-sensitive.
# The digits are ASCII digits, because int() would also read digits of other scripts.
SINGLE_RANGE = re.compile(r"(?i:bytes)=([0-9]*)-([0-9]*)", re.ASCII)


class MediaLink(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "sha256": "9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08",
                    "url": "/api/v1/media/9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08?expires=1764583200&signature=fixture",
                    "expiresAt": "2026-12-01T10:00:00.000Z",
                    "mime": "audio/ogg",
                    "byteSize": 28411,
                }
            ]
        }
    )

    sha256: str
    url: str = Field(description="The signed link. It stops working at expiresAt")
    expiresAt: Timestamp
    mime: str
    byteSize: int


# The media types that an asset row can have (the CHECK constraint of catalogue_media_asset.mime). The file is sent
# with the type of its asset row. application/octet-stream is not sent, but it stays in the contract, because taking
# a media type out of an answer is a breaking change for oasdiff (decision record 0011). It is taken out in the next
# API version.
MEDIA_TYPES = (
    "audio/ogg", "audio/mpeg", "audio/mp4", "audio/wav", "video/mp4", "video/webm", "image/webp", "image/png",
    "image/jpeg", "image/svg+xml", "application/epub+zip", "text/vtt", "application/pdf",
)  # fmt: skip
FILE_CONTENT = {media_type: {"schema": {"type": "string", "format": "binary"}} for media_type in (*MEDIA_TYPES, "application/octet-stream")}
TYPE_NOTE = (
    "The Content-Type is the media type of the file, one of those listed. application/octet-stream is listed for "
    "compatibility and is not sent"
)
FILE_HEADERS: dict[str, object] = {
    "Accept-Ranges": {"description": "bytes", "schema": {"type": "string"}},
    "ETag": {"description": "The file's SHA-256 in quotes", "schema": {"type": "string"}},
    "Cache-Control": {
        "description": "private, max-age=<seconds until the link expires>. The browser may keep the file until then",
        "schema": {"type": "string"},
    },
}

FILE_ANSWERS: dict[int | str, dict[str, object]] = {
    **NOT_SIGNED_IN,
    200: {"description": f"The whole file. {TYPE_NOTE}", "headers": FILE_HEADERS, "content": FILE_CONTENT},
    206: {
        "description": f"The part of the file that the Range header asked for. {TYPE_NOTE}",
        "headers": {
            "Content-Range": {"description": "The part given, such as bytes 0-65535/28411", "schema": {"type": "string"}},
            **FILE_HEADERS,
        },
        "content": FILE_CONTENT,
    },
    403: {"description": "The signature is wrong or the link has expired. Ask for a new link with getMediaLink"},
    404: {"description": "There is no media file with this SHA-256"},
    416: {
        "description": "The range is outside the file",
        "headers": {"Content-Range": {"description": "bytes */<size of the file>, such as bytes */28411", "schema": {"type": "string"}}},
    },
}


class RangeNotSatisfiable(Exception):
    """The range starts after the end of the file, or is a suffix range of zero bytes or of an empty file."""


def requested_range(header: str | None, size: int) -> range | None:
    """The bytes that a Range header asks for, as a range of positions in a file of size bytes. None means that the
    header is to be ignored and the whole file served."""
    found = SINGLE_RANGE.fullmatch(header or "")
    if found is None:
        return None
    first, last = found.groups()
    if not first and not last:
        return None
    if not first:
        suffix = int(last)
        if suffix == 0 or size == 0:
            raise RangeNotSatisfiable
        return range(max(size - suffix, 0), size)
    start = int(first)
    if last and int(last) < start:
        return None
    if start >= size:
        raise RangeNotSatisfiable
    return range(start, size if not last else min(int(last) + 1, size))


def file_chunks(path: Path, part: range) -> Iterator[bytes]:
    """The bytes of the file in part, read in chunks. Starlette runs the loop in a worker thread."""
    with path.open("rb") as file:
        file.seek(part.start)
        left = len(part)
        while left > 0 and (chunk := file.read(min(CHUNK_BYTES, left))):
            left -= len(chunk)
            yield chunk


def media_store(request: Request) -> MediaStore:
    """The media store that create_app puts in app.state."""
    store: MediaStore = request.app.state.media_store
    return store


def stored_file(db: Db, store: MediaStore, sha256: str) -> tuple[catalogue.MediaAsset, Path]:
    """The asset row and the path of a file that may be served. A file that no active pack version uses, or that is
    missing from the store, is answered with 404."""
    with Session(bind=db) as session:
        asset = catalogue.served_media(session, sha256)
        path = store.find(sha256) if asset is not None else None
        if asset is None or path is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "There is no media file with this SHA-256")
        session.expunge(asset)
        return asset, path


def checked_link(links: MediaLinks, sha256: str, expires: int, signature: str) -> int:
    """The seconds until the link expires, when the link is valid. Otherwise 403."""
    now = utc_now()
    if not links.verify(sha256, expires, signature, now):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "The signature is wrong or the link has expired")
    return max(1, expires - int(now.timestamp()))


def file_headers(asset: catalogue.MediaAsset, size: int, seconds_left: int) -> dict[str, str]:
    """The headers of the whole file, for GET and HEAD (see the module docstring)."""
    return {
        "Content-Type": asset.mime,
        "Content-Length": str(size),
        "Accept-Ranges": "bytes",
        "ETag": f'"{asset.sha256}"',
        "Cache-Control": f"private, max-age={seconds_left}",
    }


Links = Annotated[MediaLinks, Depends(media_links)]
Store = Annotated[MediaStore, Depends(media_store)]
Expires = Annotated[int, Query(ge=0, le=2**63 - 1, description="When the link expires, in seconds since 1970 (UTC)")]
Signature = Annotated[str, Query(min_length=1, max_length=200, description="The link's signature")]
RangeHeader = Annotated[str | None, Header(alias="Range", max_length=200, description="A byte range, such as bytes=0-65535")]


def media_router() -> APIRouter:
    router = APIRouter(tags=["catalogue"])

    @router.get(
        "/media/{sha256}/link",
        operation_id="getMediaLink",
        summary="A new signed link to a media file",
        response_model=MediaLink,
        responses={**NOT_SIGNED_IN, **NOT_FOUND},
    )
    def media_link(sha256: Sha256, learner: SignedIn, db: Db, links: Links, store: Store) -> MediaLink:
        """A signed link to a media file that the learner's courses use. Lesson content has links already; this route
        gives a new one when a link has expired. Story E04-004."""
        # The learner's courses are those with an active pack version, because any signed-in learner can open their
        # lessons.
        asset, path = stored_file(db, store, sha256)
        link = links.sign(sha256, utc_now())
        return MediaLink(sha256=sha256, url=link.url, expiresAt=link.expires_at, mime=asset.mime, byteSize=path.stat().st_size)

    @router.get(
        "/media/{sha256}",
        operation_id="getMediaFile",
        summary="A media file, whole or in part, through a signed link",
        response_class=Response,
        responses=FILE_ANSWERS,
    )
    def media_file(
        sha256: Sha256,
        learner: SignedIn,
        db: Db,
        links: Links,
        store: Store,
        expires: Expires,
        signature: Signature,
        range_: RangeHeader = None,
        if_range: Annotated[str | None, Header(alias="If-Range", max_length=200, include_in_schema=False)] = None,
    ) -> Response:
        """Serves the file with its media type, Accept-Ranges, ETag (the SHA-256) and a private cache time that ends
        when the link expires, and answers a Range request with 206. The browser sends the session cookie with it, so
        the link works for the signed-in learner. Stories E04-004 and E04-007."""
        # The cache time ends when the link expires (see the module docstring). The link is checked before the
        # database is read, so a file's use cannot be probed without a link that the server signed.
        seconds_left = checked_link(links, sha256, expires, signature)
        asset, path = stored_file(db, store, sha256)
        size = path.stat().st_size
        headers = file_headers(asset, size, seconds_left)
        try:
            part = requested_range(range_ if if_range in (None, headers["ETag"]) else None, size)
        except RangeNotSatisfiable:
            return Response(status_code=status.HTTP_416_RANGE_NOT_SATISFIABLE, headers={"Content-Range": f"bytes */{size}"})
        if part is None:
            return StreamingResponse(file_chunks(path, range(size)), headers=headers)
        headers |= {"Content-Length": str(len(part)), "Content-Range": f"bytes {part.start}-{part.stop - 1}/{size}"}
        return StreamingResponse(file_chunks(path, part), status_code=status.HTTP_206_PARTIAL_CONTENT, headers=headers)

    @router.head(
        "/media/{sha256}",
        operation_id="headMediaFile",
        summary="The headers of a media file, without its content",
        response_class=Response,
        responses={
            **NOT_SIGNED_IN,
            200: {"description": "The headers of the whole file, with no content", "headers": FILE_HEADERS},
            403: FILE_ANSWERS[403],
            404: FILE_ANSWERS[404],
        },
    )
    def media_file_head(
        sha256: Sha256,
        learner: SignedIn,
        db: Db,
        links: Links,
        store: Store,
        expires: Expires,
        signature: Signature,
        range_: RangeHeader = None,
    ) -> Response:
        """The headers that getMediaFile gives, with no content. Safari asks for these before it plays audio. Story
        E04-004."""
        # The headers are those of the whole file, whatever the Range header says (see the module docstring).
        seconds_left = checked_link(links, sha256, expires, signature)
        asset, path = stored_file(db, store, sha256)
        return Response(headers=file_headers(asset, path.stat().st_size, seconds_left))

    return router
