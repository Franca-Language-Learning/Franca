"""Keys for one purpose each, derived from the session secret.

A key is the HMAC-SHA256 of a label, keyed with the secret. Each purpose has its own label, so a value signed for one
purpose does not verify for another, and none of the keys is the secret itself. This is a labelled key derivation in
the style of HKDF-Expand with a single block.
"""

import hashlib
import hmac


def derive_key(secret: str, label: str) -> bytes:
    """The 32-byte key for the purpose that the label names."""
    return hmac.new(secret.encode("utf-8"), label.encode("utf-8"), hashlib.sha256).digest()
