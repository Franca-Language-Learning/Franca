"""The media routes (franca.api.media, story E04-004): a new signed link, and the file through a signed link, whole or in
part, with the headers that audio and video players need to seek."""

import hashlib
import io
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from sqlalchemy import Engine

from api_calls import client_for, signed_in_client
from conftest import FrancaTestClient
from franca.api.media import RangeNotSatisfiable, requested_range
from franca.api.media_links import LINK_HOURS, MediaLinks
from franca.platform import MediaStore
from media_fixture import MediaFile, add_pack_version

DATA = bytes(range(256)) * 40
SIZE = len(DATA)
SHA256 = hashlib.sha256(DATA).hexdigest()
VIDEO = MediaFile(SHA256, "video/webm", SIZE, 60000)
UNUSED = hashlib.sha256(b"unused").hexdigest()


@pytest.fixture
def store(database_path: Path) -> MediaStore:
    """The media store of the test app: the folder media beside the database."""
    return MediaStore(database_path.parent / "media")


@pytest.fixture
def client(database_path: Path, engine: Engine, store: MediaStore) -> FrancaTestClient:
    """A signed-in learner, with the video stored and used by the active version of fx."""
    store.add(io.BytesIO(DATA))
    with engine.begin() as connection:
        add_pack_version(connection, "1.0.0", [VIDEO])
    return signed_in_client(database_path)


def link(client: FrancaTestClient, sha256: str = SHA256, now: datetime | None = None) -> str:
    signer: MediaLinks = client.app.state.media_links  # type: ignore[attr-defined]
    return signer.sign(sha256, now or datetime.now(UTC)).url


def max_age(cache_control: str) -> int:
    found = re.fullmatch(r"private, max-age=(\d+)", cache_control)
    assert found, cache_control
    return int(found.group(1))


# --- getMediaLink


def test_a_new_link_is_given_for_a_file_in_use(client: FrancaTestClient) -> None:
    answer = client.get(f"/api/v1/media/{SHA256}/link")
    assert answer.status_code == 200, answer.text
    body = answer.json()
    assert (body["sha256"], body["mime"], body["byteSize"]) == (SHA256, "video/webm", SIZE)
    expires_at = datetime.fromisoformat(body["expiresAt"])
    assert timedelta(0) < expires_at - datetime.now(UTC) <= timedelta(hours=LINK_HOURS)
    assert client.get(body["url"]).content == DATA


def test_no_link_is_given_for_a_file_that_is_not_in_use(client: FrancaTestClient, store: MediaStore) -> None:
    store.add(io.BytesIO(b"unused"))
    assert client.get(f"/api/v1/media/{UNUSED}/link").status_code == 404


def test_no_link_is_given_for_a_file_that_is_missing_from_the_store(database_path: Path, engine: Engine) -> None:
    with engine.begin() as connection:
        add_pack_version(connection, "1.0.0", [VIDEO])
    assert signed_in_client(database_path).get(f"/api/v1/media/{SHA256}/link").status_code == 404


def test_a_link_needs_a_signed_in_learner(database_path: Path, client: FrancaTestClient) -> None:
    assert client_for(database_path).get(f"/api/v1/media/{SHA256}/link").status_code == 401


# --- getMediaFile: the whole file


def test_the_whole_file_is_served_with_its_type_hash_and_a_private_cache_time(client: FrancaTestClient) -> None:
    answer = client.get(link(client))
    assert answer.status_code == 200
    assert answer.content == DATA
    assert answer.headers["content-type"] == "video/webm"
    assert answer.headers["content-length"] == str(SIZE)
    assert answer.headers["accept-ranges"] == "bytes"
    assert answer.headers["etag"] == f'"{SHA256}"'


def test_the_browser_may_keep_the_file_until_the_link_expires(client: FrancaTestClient) -> None:
    now = datetime.now(UTC)
    url = link(client, now=now)
    expires = int(url.split("expires=")[1].split("&")[0])
    seconds = max_age(client.get(url).headers["cache-control"])
    assert 0 < seconds <= expires - int(now.timestamp())


# --- getMediaFile: ranges


@pytest.mark.parametrize(
    ("asked", "start", "end"),
    [
        ("bytes=0-99", 0, 99),
        ("bytes=100-", 100, SIZE - 1),
        ("bytes=-100", SIZE - 100, SIZE - 1),
        ("bytes=10000-99999", 10000, SIZE - 1),
        ("bytes=-99999", 0, SIZE - 1),
        ("bytes=5-5", 5, 5),
        ("BYTES=7-8", 7, 8),
    ],
)
def test_a_range_is_answered_with_206_and_that_part(client: FrancaTestClient, asked: str, start: int, end: int) -> None:
    answer = client.get(link(client), headers={"Range": asked})
    assert answer.status_code == 206
    assert answer.content == DATA[start : end + 1]
    assert answer.headers["content-range"] == f"bytes {start}-{end}/{SIZE}"
    assert answer.headers["content-length"] == str(end - start + 1)
    assert answer.headers["accept-ranges"] == "bytes"
    assert answer.headers["content-type"] == "video/webm"
    assert max_age(answer.headers["cache-control"]) > 0


@settings(max_examples=60, suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(st.integers(0, SIZE - 1), st.integers(0, 2 * SIZE))
def test_any_range_in_the_file_gives_those_bytes(client: FrancaTestClient, start: int, length: int) -> None:
    end = start + length
    answer = client.get(link(client), headers={"Range": f"bytes={start}-{end}"})
    assert answer.status_code == 206
    assert answer.content == DATA[start : end + 1]


@pytest.mark.parametrize("asked", [f"bytes={SIZE}-", f"bytes={SIZE + 5}-{SIZE + 9}", "bytes=-0"])
def test_a_range_outside_the_file_is_answered_416(client: FrancaTestClient, asked: str) -> None:
    answer = client.get(link(client), headers={"Range": asked})
    assert answer.status_code == 416
    assert answer.headers["content-range"] == f"bytes */{SIZE}"
    assert answer.headers["cache-control"] == "no-store"


@pytest.mark.parametrize("asked", ["bytes=5-1", "items=0-1", "bytes=0-1,5-6", "bytes=abc", "bytes=1-2-3", "bytes=-", "bytes="])
def test_a_range_that_cannot_be_read_is_ignored(client: FrancaTestClient, asked: str) -> None:
    # RFC 9110 14.2: a server may ignore a Range header. Several ranges are ignored as well, because the contract has no
    # multipart answer.
    answer = client.get(link(client), headers={"Range": asked})
    assert answer.status_code == 200
    assert answer.content == DATA


def test_a_suffix_range_of_an_empty_file_cannot_be_satisfied() -> None:
    # RFC 9110 14.1.2: a suffix range of a file with no bytes is not satisfiable. The asset table refuses a size of 0,
    # but the file on disk is not checked against it.
    with pytest.raises(RangeNotSatisfiable):
        requested_range("bytes=-5", 0)


def test_digits_of_other_scripts_are_not_read_as_a_range() -> None:
    # The client cannot send them, because HTTP headers are bytes, so the reading of the header is tested on its own.
    assert requested_range("bytes=\u0663-\u0664", SIZE) is None


def test_a_range_is_given_when_if_range_names_the_file(client: FrancaTestClient) -> None:
    same = client.get(link(client), headers={"Range": "bytes=0-9", "If-Range": f'"{SHA256}"'})
    assert same.status_code == 206
    other = client.get(link(client), headers={"Range": "bytes=0-9", "If-Range": '"another"'})
    assert other.status_code == 200
    assert other.content == DATA


# --- getMediaFile: refusals


def test_a_changed_signature_is_refused(client: FrancaTestClient) -> None:
    answer = client.get(link(client).replace("signature=", "signature=x"))
    assert answer.status_code == 403
    assert answer.headers["cache-control"] == "no-store"


def test_an_expired_link_is_refused(client: FrancaTestClient) -> None:
    assert client.get(link(client, now=datetime.now(UTC) - timedelta(hours=LINK_HOURS + 1))).status_code == 403


def test_the_link_of_another_file_is_refused(client: FrancaTestClient) -> None:
    other = link(client, UNUSED).split("?")[1]
    assert client.get(f"/api/v1/media/{SHA256}?{other}").status_code == 403


def test_a_file_needs_a_signed_in_learner_as_well_as_the_link(database_path: Path, client: FrancaTestClient) -> None:
    assert client_for(database_path).get(link(client)).status_code == 401


def test_a_file_that_an_update_left_out_is_not_served_through_a_link_that_is_still_valid(
    client: FrancaTestClient, engine: Engine, store: MediaStore
) -> None:
    url = link(client)
    store.add(io.BytesIO(b"unused"))
    with engine.begin() as connection:
        add_pack_version(connection, "1.1.0", [MediaFile(UNUSED, "audio/ogg", 6)])
    answer = client.get(url)
    assert answer.status_code == 404
    assert answer.headers["cache-control"] == "no-store"


def test_a_file_in_use_that_is_missing_from_the_store_is_answered_404(database_path: Path, engine: Engine) -> None:
    with engine.begin() as connection:
        add_pack_version(connection, "1.0.0", [VIDEO])
    client = signed_in_client(database_path)
    assert client.get(link(client)).status_code == 404


# --- headMediaFile


def test_head_gives_the_headers_of_the_whole_file_without_content(client: FrancaTestClient) -> None:
    answer = client.head(link(client))
    assert answer.status_code == 200
    assert answer.content == b""
    assert answer.headers["content-length"] == str(SIZE)
    assert answer.headers["accept-ranges"] == "bytes"
    assert answer.headers["content-type"] == "video/webm"
    assert answer.headers["etag"] == f'"{SHA256}"'
    assert max_age(answer.headers["cache-control"]) > 0


def test_head_ignores_a_range(client: FrancaTestClient) -> None:
    # RFC 9110 14.2 defines ranges for GET alone, and the contract gives HEAD a 200 answer.
    answer = client.head(link(client), headers={"Range": "bytes=0-9"})
    assert answer.status_code == 200
    assert answer.headers["content-length"] == str(SIZE)
    assert "content-range" not in answer.headers


def test_head_refuses_a_changed_signature(client: FrancaTestClient) -> None:
    assert client.head(link(client).replace("signature=", "signature=x")).status_code == 403
