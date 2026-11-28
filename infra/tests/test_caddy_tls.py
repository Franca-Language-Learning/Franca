"""Tests for the check of Caddy's certificate settings (caddy_tls.py). The check itself is run on the output of
`caddy adapt` in the Container bundle job (test-bundle.sh). These tests give it configurations written by hand, in the
form that `caddy adapt` writes."""

import io
import json
from typing import Any

import caddy_tls
import pytest

NAME = "franca.tail1234.ts.net"
PERMISSION = {"module": "http", "endpoint": "http://127.0.0.1:9/no-public-certificates"}


def adapted(
    policy: dict[str, Any] | None = None,
    on_demand: dict[str, Any] | None = None,
    automatic_https: dict[str, Any] | None = None,
    certificates: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """A configuration as `caddy adapt` writes it for the bundle's Caddyfile. Without arguments, it is the wanted one."""
    automation: dict[str, Any] = {
        "policies": [policy if policy is not None else {"subjects": [NAME], "get_certificate": [{"via": "tailscale"}]}],
        "on_demand": on_demand if on_demand is not None else {"permission": PERMISSION},
    }
    tls: dict[str, Any] = {"automation": automation}
    if certificates is not None:
        tls["certificates"] = certificates
    return {
        "apps": {
            "http": {
                "servers": {
                    "srv0": {"listen": [":8080"], "automatic_https": {"disable_redirects": True}},
                    "srv1": {
                        "listen": [":8443"],
                        "automatic_https": automatic_https
                        if automatic_https is not None
                        else {"disable_redirects": True, "disable_certificates": True},
                        "tls_connection_policies": [{}],
                    },
                }
            },
            "tls": tls,
        }
    }


def test_the_wanted_configuration_has_no_problem() -> None:
    assert caddy_tls.problems(adapted(), NAME) == []


def test_a_configuration_with_no_tls_settings_is_refused() -> None:
    # Caddy 2.11.9 with no tls block asks Let's Encrypt for the name when tailscaled has no certificate for it.
    config = adapted()
    del config["apps"]["tls"]

    assert caddy_tls.problems(config, NAME) == [
        f"No automation policy gets the certificate for {NAME} from Tailscale (get_certificate tailscale).",
        "On-demand certificates are not refused: there is no permission endpoint (on_demand_tls ask).",
    ]


@pytest.mark.parametrize("module", ["acme", "zerossl"])
def test_a_public_issuer_is_refused(module: str) -> None:
    policy = {"subjects": [NAME], "get_certificate": [{"via": "tailscale"}], "issuers": [{"module": module}]}

    assert caddy_tls.problems(adapted(policy=policy), NAME) == [f"The automation policy for {NAME} names the public issuer {module}."]


def test_a_public_issuer_in_another_policy_is_refused() -> None:
    config = adapted()
    config["apps"]["tls"]["automation"]["policies"].append({"issuers": [{"module": "acme"}]})

    assert caddy_tls.problems(config, NAME) == ["The automation policy for all other names names the public issuer acme."]


def test_a_policy_without_the_tailscale_manager_is_refused() -> None:
    assert caddy_tls.problems(adapted(policy={"subjects": [NAME]}), NAME) == [
        f"No automation policy gets the certificate for {NAME} from Tailscale (get_certificate tailscale)."
    ]


def test_a_tailscale_policy_for_another_name_does_not_count() -> None:
    policy = {"subjects": ["other.tail1234.ts.net"], "get_certificate": [{"via": "tailscale"}]}

    assert caddy_tls.problems(adapted(policy=policy), NAME) == [
        f"No automation policy gets the certificate for {NAME} from Tailscale (get_certificate tailscale)."
    ]


def test_on_demand_issuance_without_a_permission_is_refused() -> None:
    # With no issuer, Caddy uses Let's Encrypt for on-demand certificates, and a policy with get_certificate is on demand.
    assert caddy_tls.problems(adapted(on_demand={}), NAME) == [
        "On-demand certificates are not refused: there is no permission endpoint (on_demand_tls ask)."
    ]


@pytest.mark.parametrize(
    "endpoint",
    ["http://127.0.0.1:8080/", "http://localhost:8443/allow", "http://allow.example.com/", "http://127.0.0.1/"],
)
def test_a_permission_endpoint_that_can_answer_is_refused(endpoint: str) -> None:
    found = caddy_tls.problems(adapted(on_demand={"permission": {"module": "http", "endpoint": endpoint}}), NAME)

    assert found == [
        f"On-demand certificates are not refused: the permission endpoint {endpoint} is not a closed port on the loopback address."
    ]


def test_automatic_certificates_for_the_https_server_are_refused() -> None:
    assert caddy_tls.problems(adapted(automatic_https={"disable_redirects": True}), NAME) == [
        "Caddy manages certificates for the server on :8443 itself (auto_https disable_certs is missing)."
    ]


def test_names_automated_at_start_are_refused() -> None:
    assert caddy_tls.problems(adapted(certificates={"automate": [NAME]}), NAME) == [
        f"Certificates are automated at start for {NAME} (tls certificates automate)."
    ]


def test_main_reads_the_configuration_and_prints_the_result(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(adapted())))
    assert caddy_tls.main(["caddy_tls.py", NAME]) == 0
    assert capsys.readouterr().out == f"The certificate for {NAME} comes from Tailscale, and no public issuer is used.\n"

    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(adapted(on_demand={}))))
    assert caddy_tls.main(["caddy_tls.py", NAME]) == 1
    assert "there is no permission endpoint" in capsys.readouterr().out


def test_a_configuration_with_no_server_on_the_https_port_is_refused() -> None:
    config = adapted()
    config["apps"]["http"]["servers"]["srv1"]["listen"] = [":9443"]

    assert caddy_tls.problems(config, NAME) == ["No server listens on :8443."]


def test_automatic_https_switched_off_is_accepted() -> None:
    # auto_https off also stops Caddy's own certificates, and the permission endpoint still refuses on-demand ones.
    assert caddy_tls.problems(adapted(automatic_https={"disable": True}), NAME) == []


def test_port_ranges_and_unix_sockets_in_the_listen_addresses_are_left_out() -> None:
    config = adapted()
    config["apps"]["http"]["servers"]["srv2"] = {"listen": [":9000-9010", "unix//run/caddy.sock"]}

    assert caddy_tls.problems(config, NAME) == []
