"""Signed links to media files, for the lesson content (story E04-002) and the media routes (story E04-004).

A link is the path of getMediaFile with the time it expires and a signature:

    /api/v1/media/<sha256>?expires=<seconds since 1970, UTC>&signature=<signature>

The signature is an HMAC-SHA256 of the file's SHA-256 and the expiry time, written in base64url without padding. Its
key is derived from the session secret, so links still work after the service restarts. Without a session secret, as
in development, a random key is made when the service starts, and links made before a restart stop working.

A link expires LINK_HOURS after the start of the hour in which it is made. The links made within one hour are then the
same, so the browser can keep a file in its cache, and a link lasts between three and four hours. When a link has
expired, the client asks getMediaLink for a new one.

The media routes are not built yet. Story E04-004 checks links with verify() and can change how links are signed, as
long as sign() and verify() are changed together.
"""

import base64
import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from fastapi import Request

from franca.api.dependencies import API_PREFIX
from franca.platform import Settings, iso

LINK_HOURS = 4
# The key of the links is derived from the session secret with this label, so that it is not the session key itself.
KEY_LABEL = b"franca media links"


@dataclass(frozen=True, slots=True)
class SignedLink:
    url: str
    expires_at: str


def signature(key: bytes, sha256: str, expires: int) -> str:
    digest = hmac.new(key, f"{sha256}:{expires}".encode("ascii"), hashlib.sha256).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


class MediaLinks:
    """Makes and checks signed links to media files."""

    def __init__(self, key: bytes) -> None:
        self._key = key

    @classmethod
    def for_settings(cls, settings: Settings) -> MediaLinks:
        if settings.session_secret is None:
            return cls(secrets.token_bytes(32))
        return cls(hmac.new(settings.session_secret.encode("utf-8"), KEY_LABEL, hashlib.sha256).digest())

    def sign(self, sha256: str, now: datetime) -> SignedLink:
        expires_at = now.astimezone(UTC).replace(minute=0, second=0, microsecond=0) + timedelta(hours=LINK_HOURS)
        expires = int(expires_at.timestamp())
        url = f"{API_PREFIX}/media/{sha256}?expires={expires}&signature={signature(self._key, sha256, expires)}"
        return SignedLink(url, iso(expires_at))

    def verify(self, sha256: str, expires: int, given: str, now: datetime) -> bool:
        """Whether the signature is the one sign() makes for the file and the time, and the time has not passed."""
        if expires <= now.timestamp():
            return False
        return hmac.compare_digest(signature(self._key, sha256, expires), given)


def media_links(request: Request) -> MediaLinks:
    """The link signer that create_app puts in app.state."""
    links: MediaLinks = request.app.state.media_links
    return links
