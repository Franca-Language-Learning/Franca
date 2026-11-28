"""Routes for media files (story E04-004, M1 contract in decision record 0004).

Media files are kept on disk by their SHA-256 and served through short-lived signed links. The contract has the shape
the client needs: a route that gives a fresh link, and the file route with range requests, so that audio and video can
be sought. How links are signed is part of the story.
"""

from typing import Annotated

from fastapi import APIRouter, Header, Query, Response
from pydantic import BaseModel, ConfigDict, Field

from franca.api.course_types import NOT_FOUND, STUB, Sha256, Timestamp, not_built
from franca.api.dependencies import NOT_SIGNED_IN, SignedIn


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


FILE_ANSWERS: dict[int | str, dict[str, object]] = {
    **NOT_SIGNED_IN,
    200: {
        "description": "The whole file",
        "headers": {"Accept-Ranges": {"description": "bytes", "schema": {"type": "string"}}},
        "content": {"application/octet-stream": {"schema": {"type": "string", "format": "binary"}}},
    },
    206: {
        "description": "The part of the file that the Range header asked for",
        "headers": {
            "Content-Range": {"description": "The part given, such as bytes 0-65535/28411", "schema": {"type": "string"}},
            "Accept-Ranges": {"description": "bytes", "schema": {"type": "string"}},
        },
        "content": {"application/octet-stream": {"schema": {"type": "string", "format": "binary"}}},
    },
    403: {"description": "The signature is wrong or the link has expired. Ask for a new link with getMediaLink"},
    404: {"description": "There is no media file with this SHA-256"},
    416: {"description": "The range is outside the file"},
}


def media_router() -> APIRouter:
    router = APIRouter(tags=["catalogue"])

    @router.get(
        "/media/{sha256}/link",
        operation_id="getMediaLink",
        openapi_extra=STUB,
        summary="A new signed link to a media file",
        response_model=MediaLink,
        responses={**NOT_SIGNED_IN, **NOT_FOUND},
    )
    def media_link(sha256: Sha256, learner: SignedIn) -> MediaLink:
        """A signed link to a media file that the learner's courses use. Lesson content has links already; this route
        gives a new one when a link has expired. Story E04-004."""
        not_built("E04-004")

    @router.get(
        "/media/{sha256}",
        operation_id="getMediaFile",
        openapi_extra=STUB,
        summary="A media file, whole or in part, through a signed link",
        response_class=Response,
        responses=FILE_ANSWERS,
    )
    def media_file(
        sha256: Sha256,
        learner: SignedIn,
        expires: Annotated[int, Query(ge=0, le=2**63 - 1, description="When the link expires, in seconds since 1970 (UTC)")],
        signature: Annotated[str, Query(min_length=1, max_length=200, description="The link's signature")],
        range_: Annotated[str | None, Header(alias="Range", max_length=200, description="A byte range, such as bytes=0-65535")] = None,
    ) -> Response:
        """Serves the file with Accept-Ranges, ETag (the SHA-256) and a long cache time, and answers a Range request
        with 206. The browser sends the session cookie with it, so the link works for the signed-in learner. Story
        E04-004."""
        not_built("E04-004")

    @router.head(
        "/media/{sha256}",
        operation_id="headMediaFile",
        openapi_extra=STUB,
        summary="The headers of a media file, without its content",
        response_class=Response,
        responses={
            **NOT_SIGNED_IN,
            200: {"description": "The headers of the whole file or of the range, with no content"},
            403: FILE_ANSWERS[403],
            404: FILE_ANSWERS[404],
        },
    )
    def media_file_head(
        sha256: Sha256,
        learner: SignedIn,
        expires: Annotated[int, Query(ge=0, le=2**63 - 1, description="When the link expires, in seconds since 1970 (UTC)")],
        signature: Annotated[str, Query(min_length=1, max_length=200, description="The link's signature")],
        range_: Annotated[str | None, Header(alias="Range", max_length=200, description="A byte range, such as bytes=0-65535")] = None,
    ) -> Response:
        """The headers that getMediaFile gives, with no content. Safari asks for these before it plays audio. Story
        E04-004."""
        not_built("E04-004")

    return router
