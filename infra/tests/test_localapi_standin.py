"""Tests for the stand-in for tailscaled's local API (localapi_standin.py), which test-bundle.sh uses to check that Caddy
serves tailscaled's certificate."""

import json
from pathlib import Path

import localapi_standin

NAME = "franca.tail1234.ts.net"


def folder_with_certificate(tmp_path: Path, domains: str | None) -> Path:
    # Stand-ins for the PEM blocks, which end and start with dashes, as real ones do.
    (tmp_path / "key.pem").write_text("-----key-----\n", encoding="utf-8")
    (tmp_path / "cert.pem").write_text("-----cert-----\n", encoding="utf-8")
    if domains is not None:
        (tmp_path / "domains").write_text(domains, encoding="utf-8")
    return tmp_path


def test_the_status_lists_the_names_in_the_domains_file(tmp_path: Path) -> None:
    status, body = localapi_standin.answer(folder_with_certificate(tmp_path, f"{NAME}\n"), "/localapi/v0/status")

    assert status == 200
    assert json.loads(body) == {"BackendState": "Running", "CertDomains": [NAME]}


def test_without_a_domains_file_the_status_lists_no_names(tmp_path: Path) -> None:
    status, body = localapi_standin.answer(folder_with_certificate(tmp_path, None), "/localapi/v0/status")

    assert status == 200
    assert json.loads(body)["CertDomains"] == []


def test_the_certificate_is_the_key_followed_by_the_certificate(tmp_path: Path) -> None:
    folder = folder_with_certificate(tmp_path, NAME)

    status, body = localapi_standin.answer(folder, f"/localapi/v0/cert/{NAME}?type=pair")

    assert status == 200
    assert body == (folder / "key.pem").read_bytes() + (folder / "cert.pem").read_bytes()
    # tscert splits the pair at the end of the key.
    assert b"--\n--" in body


def test_there_is_no_certificate_for_a_name_that_is_not_listed(tmp_path: Path) -> None:
    status, body = localapi_standin.answer(folder_with_certificate(tmp_path, ""), f"/localapi/v0/cert/{NAME}?type=pair")

    assert status == 500
    assert NAME.encode() in body


def test_other_paths_are_not_found(tmp_path: Path) -> None:
    assert localapi_standin.answer(folder_with_certificate(tmp_path, NAME), "/localapi/v0/whois")[0] == 404
