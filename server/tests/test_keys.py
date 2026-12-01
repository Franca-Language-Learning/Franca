"""Keys derived from the session secret for one purpose each (franca.platform.keys)."""

import hashlib
import hmac

from franca.platform import derive_key

SECRET = "s" * 32  # a made-up value for the test


def test_a_key_is_the_hmac_of_its_label_with_the_secret() -> None:
    assert derive_key(SECRET, "franca media links") == hmac.new(SECRET.encode(), b"franca media links", hashlib.sha256).digest()


def test_two_labels_give_two_keys_and_neither_is_the_secret() -> None:
    media, other = derive_key(SECRET, "franca media links"), derive_key(SECRET, "franca sign-in state")
    assert media != other
    assert SECRET.encode() not in (media, other)
    assert len(media) == 32


def test_another_secret_gives_another_key() -> None:
    assert derive_key(SECRET, "franca media links") != derive_key("t" * 32, "franca media links")
