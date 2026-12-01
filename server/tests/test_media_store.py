"""The media store (franca.platform.media_store, story E04-004): files on disk by their SHA-256, stored once."""

import hashlib
import io
from pathlib import Path

import pytest

from franca.platform import HashMismatch, MediaStore

DATA = b"fixture media bytes"
SHA256 = hashlib.sha256(DATA).hexdigest()


def test_a_file_is_stored_under_its_hash(tmp_path: Path) -> None:
    store = MediaStore(tmp_path / "media")
    stored = store.add(io.BytesIO(DATA))
    assert (stored.sha256, stored.byte_size, stored.new) == (SHA256, len(DATA), True)
    path = tmp_path / "media" / SHA256[:2] / SHA256[2:4] / SHA256
    assert path.read_bytes() == DATA
    assert store.find(SHA256) == path


def test_a_file_added_twice_is_stored_once(tmp_path: Path) -> None:
    store = MediaStore(tmp_path)
    store.add(io.BytesIO(DATA))
    path = store.path_of(SHA256)
    written = path.stat().st_mtime_ns
    again = store.add(io.BytesIO(DATA))
    assert (again.sha256, again.new) == (SHA256, False)
    assert path.stat().st_mtime_ns == written
    assert [p for p in tmp_path.rglob("*") if p.is_file()] == [path]


def test_a_known_file_is_not_read_again_when_its_hash_is_given(tmp_path: Path) -> None:
    # The pack importer knows the hash of each file from the pack's media records.
    store = MediaStore(tmp_path)
    store.add(io.BytesIO(DATA))
    source = io.BytesIO(DATA)
    assert store.add(source, expected_sha256=SHA256).new is False
    assert source.tell() == 0


def test_a_file_whose_contents_do_not_match_the_given_hash_is_refused(tmp_path: Path) -> None:
    store = MediaStore(tmp_path)
    other = hashlib.sha256(b"other").hexdigest()
    with pytest.raises(HashMismatch):
        store.add(io.BytesIO(DATA), expected_sha256=other)
    assert store.find(other) is None
    assert store.find(SHA256) is None
    assert [p for p in tmp_path.rglob("*") if p.is_file()] == []


def test_a_large_file_is_read_in_parts(tmp_path: Path) -> None:
    data = bytes(range(256)) * 5000
    stored = MediaStore(tmp_path).add(io.BytesIO(data))
    assert stored.sha256 == hashlib.sha256(data).hexdigest()
    assert stored.byte_size == len(data)


def test_a_store_in_the_current_folder_finds_its_files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # FRANCA_MEDIA_PATH may name a relative folder such as "." or "media".
    monkeypatch.chdir(tmp_path)
    store = MediaStore(Path("."))
    store.add(io.BytesIO(DATA))
    assert store.find(SHA256) == tmp_path / SHA256[:2] / SHA256[2:4] / SHA256


def test_a_file_that_is_not_stored_is_not_found(tmp_path: Path) -> None:
    store = MediaStore(tmp_path / "not-made-yet")
    assert store.find(SHA256) is None


def test_a_folder_in_the_place_of_a_file_is_not_found(tmp_path: Path) -> None:
    store = MediaStore(tmp_path)
    store.path_of(SHA256).mkdir(parents=True)
    assert store.find(SHA256) is None


@pytest.mark.parametrize("name", ["", "../" + SHA256[3:], SHA256.upper(), SHA256 + "0", "z" * 64, SHA256[:-1] + "\n"])
def test_a_name_that_is_not_a_sha256_is_refused(tmp_path: Path, name: str) -> None:
    store = MediaStore(tmp_path)
    with pytest.raises(ValueError, match="SHA-256"):
        store.path_of(name)
    with pytest.raises(ValueError, match="SHA-256"):
        store.add(io.BytesIO(DATA), expected_sha256=name)
