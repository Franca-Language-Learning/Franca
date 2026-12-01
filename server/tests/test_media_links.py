"""Signed links to media files (franca.api.media_links): the links in lesson content (story E04-002), which the media
routes of story E04-004 check."""

from datetime import UTC, datetime, timedelta

from franca.api.media_links import KEY_LABEL, LINK_HOURS, MediaLinks
from franca.api.media_links import signature as media_signature
from franca.platform import derive_key, load_settings

SHA256 = "9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08"
OTHER = "2c26b46b68ffc68ff99b453c1d30413413422d706483bfa0f98a5e886266e7ae"
NOW = datetime(2026, 12, 1, 9, 41, 12, 345000, tzinfo=UTC)


def links(secret: str | None = "s" * 32) -> MediaLinks:
    return MediaLinks.for_settings(load_settings({"FRANCA_SESSION_SECRET": secret} if secret else {}))


def parts(url: str) -> tuple[str, int, str]:
    path, _, query = url.partition("?")
    values = dict(part.split("=", 1) for part in query.split("&"))
    return path, int(values["expires"]), values["signature"]


def test_a_link_is_the_file_route_with_its_expiry_and_signature() -> None:
    link = links().sign(SHA256, NOW)
    path, expires, signature = parts(link.url)
    assert path == f"/api/v1/media/{SHA256}"
    assert link.expires_at == "2026-12-01T13:00:00.000Z"
    assert expires == int(datetime(2026, 12, 1, 13, tzinfo=UTC).timestamp())
    assert links().verify(SHA256, expires, signature, NOW)


def test_the_links_made_within_an_hour_are_the_same() -> None:
    assert links().sign(SHA256, NOW.replace(minute=0, second=0)) == links().sign(SHA256, NOW.replace(minute=59))
    assert links().sign(SHA256, NOW.replace(minute=59)) != links().sign(SHA256, NOW.replace(minute=59) + timedelta(minutes=1))


def test_a_link_stops_working_when_it_expires() -> None:
    _path, expires, signature = parts(links().sign(SHA256, NOW).url)
    expiry = datetime.fromtimestamp(expires, UTC)
    assert expiry - NOW <= timedelta(hours=LINK_HOURS)
    assert links().verify(SHA256, expires, signature, expiry - timedelta(seconds=1))
    assert not links().verify(SHA256, expires, signature, expiry)


def test_a_changed_link_is_refused() -> None:
    _path, expires, signature = parts(links().sign(SHA256, NOW).url)
    assert not links().verify(OTHER, expires, signature, NOW)
    assert not links().verify(SHA256, expires + 3600, signature, NOW)
    assert not links().verify(SHA256, expires, signature[:-1] + ("A" if signature[-1] != "A" else "B"), NOW)
    assert not links("t" * 32).verify(SHA256, expires, signature, NOW)


def test_a_signature_that_is_not_ascii_is_refused() -> None:
    # The signature comes from the query string and can hold any character.
    _path, expires, _signature = parts(links().sign(SHA256, NOW).url)
    assert not links().verify(SHA256, expires, "é" * 43, NOW)


def test_a_link_with_a_longer_life_than_sign_gives_is_refused() -> None:
    expires = int((NOW + timedelta(hours=LINK_HOURS, seconds=1)).timestamp())
    signature = media_signature(derive_key("s" * 32, KEY_LABEL), SHA256, expires)
    assert not links().verify(SHA256, expires, signature, NOW)
    expires = int((NOW + timedelta(hours=LINK_HOURS)).timestamp())
    assert links().verify(SHA256, expires, media_signature(derive_key("s" * 32, KEY_LABEL), SHA256, expires), NOW)


def test_the_key_is_derived_from_the_session_secret_with_the_media_label() -> None:
    _path, expires, signature = parts(links().sign(SHA256, NOW).url)
    assert signature == media_signature(derive_key("s" * 32, KEY_LABEL), SHA256, expires)


def test_without_a_session_secret_each_start_has_its_own_key() -> None:
    _path, expires, signature = parts(links(None).sign(SHA256, NOW).url)
    assert not links(None).verify(SHA256, expires, signature, NOW)
