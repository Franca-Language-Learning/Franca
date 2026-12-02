"""Opaque keys for the items of recall cards (story E04-006, decision record 0010).

On a recall card the learner types a word. The word's item key, such as fx:lexeme:zakje, has the word in it, so in
the lesson the item is named by an opaque key in its place:

    <language>:recall:<26 letters and digits>

The same keys are used for a word or chunk that the learner types in a gap, such as the answer of a cloze (story
E04-008), so that a lesson with both cards names the word by one key.

The letters and digits are the first 128 bits of an HMAC-SHA256 of the learner's id, the lesson key and the item key,
written in lower-case base32 without padding. 128 bits is enough, because a guess is right once in 2**128 tries, and two
items of a lesson are very unlikely to get the same key. The key of the HMAC is derived from the session secret with
franca.platform.derive_key under its own label, so it is not the key of the media links. Without the secret, the opaque
key cannot be worked out from the item key, and the same word has another key for another learner or in another lesson.

The opaque key stays the same when the learner opens the lesson again, after a restart or a new pack version that
keeps the item key, so a lesson saved on the device for offline use (story E05-004) keeps its keys. When the session
secret is changed, the keys change, and the device has to fetch the lesson again. Without a session secret, as in
development, a random key is made when the service starts, as for the media links.

The answer routes do not need the opaque key, because the request of submitAttempt names the activity and the
request of answerReview names the card. item_for() maps an opaque key back to its item for a route that is given one.
"""

import base64
import hashlib
import hmac
import secrets
from collections.abc import Iterable

from fastapi import Request

from franca.platform import Settings, derive_key

# The label of the key (franca.platform.keys), so that it is not the session secret or the key of another purpose.
KEY_LABEL = "franca recall keys"
# 128 bits of the HMAC, which is 26 characters in base32.
KEY_BYTES = 16


class RecallKeys:
    """Makes the opaque keys of recall cards, and finds the item of one."""

    def __init__(self, key: bytes) -> None:
        self._key = key

    @classmethod
    def for_settings(cls, settings: Settings) -> RecallKeys:
        if settings.session_secret is None:
            return cls(secrets.token_bytes(32))
        return cls(derive_key(settings.session_secret, KEY_LABEL))

    def key_for(self, learner_id: int, lesson_key: str, item_key: str) -> str:
        """The opaque key of the item in the learner's lesson. The fields are separated by a line break, which none of
        them can have, so that two different sets of fields do not give the same text."""
        message = f"{learner_id}\n{lesson_key}\n{item_key}".encode()
        digest = hmac.new(self._key, message, hashlib.sha256).digest()[:KEY_BYTES]
        language = item_key.partition(":")[0]
        return f"{language}:recall:{base64.b32encode(digest).decode('ascii').rstrip('=').lower()}"

    def item_for(self, learner_id: int, lesson_key: str, opaque_key: str, item_keys: Iterable[str]) -> str | None:
        """The item, out of item_keys, whose opaque key in the learner's lesson is opaque_key, or None. The caller
        passes the items of the lesson in the active pack version and answers None with 404. The learner's id is part
        of the key, so a key made for another learner gives None. The keys are compared in constant time."""
        given = opaque_key.encode("utf-8")
        for item_key in item_keys:
            if hmac.compare_digest(self.key_for(learner_id, lesson_key, item_key).encode("ascii"), given):
                return item_key
        return None


def recall_keys(request: Request) -> RecallKeys:
    """The recall keys that create_app puts in app.state."""
    keys: RecallKeys = request.app.state.recall_keys
    return keys
