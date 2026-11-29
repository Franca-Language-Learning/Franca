"""Tests for runtime_test/fetch_models.py, which downloads the pinned model files in models.txt.

The downloads are answered by a fake opener, so no network is used.
"""

from __future__ import annotations

import hashlib
import io
import tarfile
from datetime import UTC, datetime, timedelta
from email.utils import format_datetime
from pathlib import Path

import pytest

from runtime_test import fetch_models

SPEECH = Path(__file__).resolve().parents[1]
NOW = datetime(2026, 11, 29, 12, 0, tzinfo=UTC)


def tar_bz2(folder: str, files: dict[str, bytes]) -> bytes:
    """A .tar.bz2 archive with the given files in one folder."""
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:bz2") as archive:
        for name, data in files.items():
            info = tarfile.TarInfo(f"{folder}/{name}")
            info.size = len(data)
            archive.addfile(info, io.BytesIO(data))
    return buffer.getvalue()


class FakeOpener:
    """Answers each address with the given bytes and Last-Modified date, and counts the requests."""

    def __init__(self, files: dict[str, tuple[bytes, datetime]]) -> None:
        self.files = files
        self.requests: list[str] = []

    def __call__(self, url: str) -> fetch_models.Download:
        self.requests.append(url)
        data, changed = self.files[url]
        return fetch_models.Download(io.BytesIO(data), format_datetime(changed, usegmt=True))


def model_line(name: str, data: bytes, address: str = "https://example.org/{tag}/{name}.tar.bz2", licence: str = "MIT") -> str:
    return f"{name}  asr-models  {hashlib.sha256(data).hexdigest()}  {address}  {licence}"


def test_the_lines_are_read_with_the_address_filled_in(tmp_path: Path) -> None:
    listing = tmp_path / "models.txt"
    listing.write_text("# a comment\n\n" + model_line("voice-one", b"x", licence="MIT AND CC0-1.0") + "\n", encoding="utf-8")

    (model,) = fetch_models.read_models(listing)

    assert model.name == "voice-one"
    assert model.url == "https://example.org/asr-models/voice-one.tar.bz2"
    assert model.licence == "MIT AND CC0-1.0"
    assert model.is_archive


def test_a_line_that_does_not_fit_the_columns_is_refused(tmp_path: Path) -> None:
    listing = tmp_path / "models.txt"
    listing.write_text("voice-one asr-models not-a-hash https://example.org/x MIT\n", encoding="utf-8")

    with pytest.raises(fetch_models.ModelError, match="line 1"):
        fetch_models.read_models(listing)


def test_a_line_without_a_licence_is_refused(tmp_path: Path) -> None:
    listing = tmp_path / "models.txt"
    listing.write_text(model_line("voice-one", b"x", licence="").rstrip() + "\n", encoding="utf-8")

    with pytest.raises(fetch_models.ModelError, match="line 1"):
        fetch_models.read_models(listing)


def test_a_name_listed_twice_is_refused(tmp_path: Path) -> None:
    listing = tmp_path / "models.txt"
    listing.write_text(model_line("voice-one", b"x") + "\n" + model_line("voice-one", b"y") + "\n", encoding="utf-8")

    with pytest.raises(fetch_models.ModelError, match="twice"):
        fetch_models.read_models(listing)


def test_the_repository_list_has_the_models_of_the_story_with_a_licence_each() -> None:
    models = {model.name: model for model in fetch_models.read_models(SPEECH / "models.txt")}

    assert set(models) == {
        "sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8",
        "sherpa-onnx-whisper-turbo",
        "silero_vad_v5.onnx",
        "vits-piper-nl_BE-nathalie-medium",
        "vits-piper-nl_BE-rdh-medium",
    }
    for model in models.values():
        assert model.url.startswith("https://github.com/k2-fsa/sherpa-onnx/releases/download/")
        assert model.licence


def test_an_archive_is_checked_and_unpacked(tmp_path: Path) -> None:
    data = tar_bz2("voice-one", {"voice.onnx": b"weights", "tokens.txt": b"a 1\n"})
    model = fetch_models.parse_line(model_line("voice-one", data), 1)
    opener = FakeOpener({model.url: (data, NOW - timedelta(days=30))})

    fetch_models.fetch(model, tmp_path / "cache", tmp_path / "models", opener, NOW)

    assert (tmp_path / "models" / "voice-one" / "voice.onnx").read_bytes() == b"weights"


def test_a_bare_file_is_copied_under_its_name(tmp_path: Path) -> None:
    model = fetch_models.parse_line(model_line("vad.onnx", b"vad", address="https://example.org/{tag}/{name}"), 1)
    opener = FakeOpener({model.url: (b"vad", NOW - timedelta(days=30))})

    fetch_models.fetch(model, tmp_path / "cache", tmp_path / "models", opener, NOW)

    assert (tmp_path / "models" / "vad.onnx").read_bytes() == b"vad"


def test_a_download_with_another_hash_is_not_kept(tmp_path: Path) -> None:
    model = fetch_models.parse_line(model_line("vad.onnx", b"vad", address="https://example.org/{tag}/{name}"), 1)
    opener = FakeOpener({model.url: (b"something else", NOW - timedelta(days=30))})

    with pytest.raises(fetch_models.HashMismatchError):
        fetch_models.fetch(model, tmp_path / "cache", tmp_path / "models", opener, NOW)

    assert not (tmp_path / "models" / "vad.onnx").exists()
    assert not any((tmp_path / "cache").glob("*"))


def test_a_file_changed_less_than_seven_days_ago_is_refused(tmp_path: Path) -> None:
    model = fetch_models.parse_line(model_line("vad.onnx", b"vad", address="https://example.org/{tag}/{name}"), 1)
    opener = FakeOpener({model.url: (b"vad", NOW - timedelta(days=6, hours=23))})

    with pytest.raises(fetch_models.TooNewError, match="seven days"):
        fetch_models.fetch(model, tmp_path / "cache", tmp_path / "models", opener, NOW)

    assert not (tmp_path / "models" / "vad.onnx").exists()


def test_a_file_without_a_date_is_refused(tmp_path: Path) -> None:
    model = fetch_models.parse_line(model_line("vad.onnx", b"vad", address="https://example.org/{tag}/{name}"), 1)

    def opener(url: str) -> fetch_models.Download:
        return fetch_models.Download(io.BytesIO(b"vad"), None)

    with pytest.raises(fetch_models.TooNewError, match="no Last-Modified"):
        fetch_models.fetch(model, tmp_path / "cache", tmp_path / "models", opener, NOW)


def test_a_checked_download_in_the_cache_is_used_again(tmp_path: Path) -> None:
    model = fetch_models.parse_line(model_line("vad.onnx", b"vad", address="https://example.org/{tag}/{name}"), 1)
    opener = FakeOpener({model.url: (b"vad", NOW - timedelta(days=30))})

    fetch_models.fetch(model, tmp_path / "cache", tmp_path / "models", opener, NOW)
    fetch_models.fetch(model, tmp_path / "cache", tmp_path / "models-again", opener, NOW)

    assert len(opener.requests) == 1
    assert (tmp_path / "models-again" / "vad.onnx").read_bytes() == b"vad"


def test_an_archive_with_a_path_outside_its_folder_is_refused(tmp_path: Path) -> None:
    data = tar_bz2("voice-one", {"../../outside.txt": b"no"})
    model = fetch_models.parse_line(model_line("voice-one", data), 1)
    opener = FakeOpener({model.url: (data, NOW - timedelta(days=30))})

    with pytest.raises(fetch_models.ModelError):
        fetch_models.fetch(model, tmp_path / "cache", tmp_path / "models", opener, NOW)

    assert not (tmp_path / "outside.txt").exists()


def test_main_downloads_the_named_models_and_prints_the_folder(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    listing = tmp_path / "models.txt"
    listing.write_text(
        model_line("a.onnx", b"a", address="https://example.org/{tag}/{name}")
        + "\n"
        + model_line("b.onnx", b"b", address="https://example.org/{tag}/{name}")
        + "\n",
        encoding="utf-8",
    )
    opener = FakeOpener(
        {
            "https://example.org/asr-models/a.onnx": (b"a", NOW - timedelta(days=30)),
            "https://example.org/asr-models/b.onnx": (b"b", NOW - timedelta(days=30)),
        }
    )

    code = fetch_models.main(
        [str(tmp_path / "models"), "a.onnx", "--list", str(listing), "--cache", str(tmp_path / "cache")], opener=opener, now=NOW
    )

    assert code == 0
    assert opener.requests == ["https://example.org/asr-models/a.onnx"]
    assert capsys.readouterr().out.strip() == str(tmp_path / "models")


def test_main_names_an_unknown_model(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    listing = tmp_path / "models.txt"
    listing.write_text(model_line("a.onnx", b"a") + "\n", encoding="utf-8")

    code = fetch_models.main([str(tmp_path / "models"), "nothing", "--list", str(listing)], opener=FakeOpener({}), now=NOW)

    assert code == 1
    assert "nothing" in capsys.readouterr().err


def test_main_gives_exit_code_3_for_another_hash(tmp_path: Path) -> None:
    listing = tmp_path / "models.txt"
    listing.write_text(model_line("a.onnx", b"a", address="https://example.org/{tag}/{name}") + "\n", encoding="utf-8")
    opener = FakeOpener({"https://example.org/asr-models/a.onnx": (b"changed", NOW - timedelta(days=30))})

    code = fetch_models.main([str(tmp_path / "models"), "--list", str(listing), "--cache", str(tmp_path / "cache")], opener=opener, now=NOW)

    assert code == fetch_models.EXIT_HASH_MISMATCH


class FakeResponse(io.BytesIO):
    """A response with the address it ended at, after redirects, and a Last-Modified header."""

    def __init__(self, final_url: str) -> None:
        super().__init__(b"data")
        self.final_url = final_url
        self.headers = {"Last-Modified": "Sun, 01 Nov 2026 00:00:00 GMT"}

    def geturl(self) -> str:
        return self.final_url


def test_a_download_that_ends_on_https_is_opened() -> None:
    download = fetch_models.open_url("https://example.org/a", urlopen=lambda url, timeout: FakeResponse("https://cdn.example.org/a"))

    assert download.last_modified == "Sun, 01 Nov 2026 00:00:00 GMT"


def test_a_redirect_to_plain_http_is_refused() -> None:
    with pytest.raises(fetch_models.ModelError, match="http://cdn.example.org/a"):
        fetch_models.open_url("https://example.org/a", urlopen=lambda url, timeout: FakeResponse("http://cdn.example.org/a"))
