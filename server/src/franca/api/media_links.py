"""Signed links to media files, for the lesson content (story E04-002) and the media routes (story E04-004).

A link is the path of getMediaFile with the time it expires and a signature:

    /api/v1/media/<sha256>?expires=<seconds since 1970, UTC>&signature=<signature>

The signature is an HMAC-SHA256 of the file's SHA-256 and the expiry time, written in base64url without padding. Its
key is derived from the session secret with franca.platform.derive_key, so links still work after the service
restarts. Without a session secret, as
in development, a random key is made when the service starts, and links made before a restart stop working.

A link expires LINK_HOURS after the start of the hour in which it is made. The links made within one hour are then the
same, so the browser can keep a file in its cache, and a link lasts between three and four hours. When a link has
expired, the client asks getMediaLink for a new one.

A link that claims to last longer than LINK_HOURS from now is refused, because sign() does not make one.

The media routes are not built yet. They are story E04-004, which will use verify(). How links are signed can be
changed in that story, if sign() and verify() are changed together. The link is not bound to a learner: getMediaFile
needs a signed-in session as well, and pack media is the same for every learner. A file that belongs to one learner,
such as a recording, needs a check in the route that the learner may have it.
"""

import base64
import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from fastapi import Request

from franca.api.dependencies import API_PREFIX
from franca.platform import Settings, derive_key, iso

LINK_HOURS = 4
# The label of the links' key (franca.platform.keys), so that it is not the session secret or the key of another purpose.
KEY_LABEL = "franca media links"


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
        return cls(derive_key(settings.session_secret, KEY_LABEL))

    def sign(self, sha256: str, now: datetime) -> SignedLink:
        expires_at = now.astimezone(UTC).replace(minute=0, second=0, microsecond=0) + timedelta(hours=LINK_HOURS)
        expires = int(expires_at.timestamp())
        url = f"{API_PREFIX}/media/{sha256}?expires={expires}&signature={signature(self._key, sha256, expires)}"
        return SignedLink(url, iso(expires_at))

    def verify(self, sha256: str, expires: int, given: str, now: datetime) -> bool:
        """Whether the signature is the one sign() makes for the file and the time, and the time is between now and
        LINK_HOURS from now. The signature is compared as bytes, because it comes from the query string and can have
        characters outside ASCII, which hmac.compare_digest does not take in a str."""
        if not now.timestamp() < expires <= now.timestamp() + LINK_HOURS * 3600:
            return False
        return hmac.compare_digest(signature(self._key, sha256, expires).encode("ascii"), given.encode("utf-8"))


def media_links(request: Request) -> MediaLinks:
    """The link signer that create_app puts in app.state."""
    links: MediaLinks = request.app.state.media_links
    return links
