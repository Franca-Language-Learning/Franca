"""A check that Caddy gets the certificate for the Tailscale name from tailscaled and does not ask a public certificate
authority (Let's Encrypt or ZeroSSL) for one. When tailscaled has no certificate, the handshake is to fail with an error
in Caddy's log, with no request to the internet. Run from the repository root on the output of `caddy adapt` in the
caddy image:
    caddy adapt --config /etc/caddy/Caddyfile | python3 -I infra/tests/caddy_tls.py franca.tail1234.ts.net

The Container bundle job runs it in infra/tests/test-bundle.sh, and test_caddy_tls.py has its unit tests. It uses the
standard library only, so that it runs with the runner's Python.

Caddy 2.11.9 behaves as follows, and the check follows from it. An automation policy with get_certificate gets its
certificates on demand, at the TLS handshake. When the Tailscale manager has no certificate for the name, Caddy goes on
to the policy's issuers, and a policy that names no issuer is given Let's Encrypt. A public issuer that is named is
refused by the check. One that is not named is stopped by the permission endpoint for on-demand certificates
(on_demand_tls ask): Caddy asks the endpoint before it goes to an issuer, and with no answer from the endpoint there is
no certificate, and Caddy logs the error. Caddy's own certificates have to be off for the server on :8443, with
`auto_https disable_certs` or `auto_https off`.
"""

import json
import sys
from collections.abc import Sequence
from typing import Any
from urllib.parse import urlsplit

PUBLIC_ISSUERS = ("acme", "zerossl")
HTTPS_LISTEN = ":8443"
LOOPBACK_HOSTS = ("127.0.0.1", "localhost", "::1")


def problems(config: dict[str, Any], name: str) -> list[str]:
    """What is wrong with the adapted configuration, as sentences. An empty list means that the certificate for the name
    comes from Tailscale and no public issuer can be used."""
    tls = config.get("apps", {}).get("tls", {})
    automation = tls.get("automation", {})
    policies = automation.get("policies", [])
    servers = config.get("apps", {}).get("http", {}).get("servers", {})
    found: list[str] = []

    for policy in policies:
        subjects = ", ".join(policy.get("subjects", [])) or "all other names"
        found += [
            f"The automation policy for {subjects} names the public issuer {issuer.get('module')}."
            for issuer in policy.get("issuers", [])
            if issuer.get("module") in PUBLIC_ISSUERS
        ]

    from_tailscale = any(
        name in policy.get("subjects", []) and any(manager.get("via") == "tailscale" for manager in policy.get("get_certificate", []))
        for policy in policies
    )
    if not from_tailscale:
        found.append(f"No automation policy gets the certificate for {name} from Tailscale (get_certificate tailscale).")

    endpoint = automation.get("on_demand", {}).get("permission", {}).get("endpoint")
    if endpoint is None:
        found.append("On-demand certificates are not refused: there is no permission endpoint (on_demand_tls ask).")
    elif not _is_closed_loopback_port(endpoint, _listen_ports(servers)):
        found.append(
            f"On-demand certificates are not refused: the permission endpoint {endpoint} is not a closed port on the loopback address."
        )

    https_servers = [server for server in servers.values() if HTTPS_LISTEN in server.get("listen", [])]
    if not https_servers:
        found.append(f"No server listens on {HTTPS_LISTEN}.")
    for server in https_servers:
        automatic_https = server.get("automatic_https", {})
        if not (automatic_https.get("disable_certificates") or automatic_https.get("disable")):
            found.append(f"Caddy manages certificates for the server on {HTTPS_LISTEN} itself (auto_https disable_certs is missing).")

    automated = tls.get("certificates", {}).get("automate", [])
    if automated:
        found.append(f"Certificates are automated at start for {', '.join(automated)} (tls certificates automate).")
    return found


def _listen_ports(servers: dict[str, Any]) -> set[int]:
    """The TCP ports that Caddy's servers listen on, from addresses such as ":8080". Port ranges and addresses without a
    port, such as a Unix socket, are left out."""
    ports = (address.rsplit(":", 1)[-1] for server in servers.values() for address in server.get("listen", []))
    return {int(port) for port in ports if port.isdigit()}


def _is_closed_loopback_port(endpoint: str, listen_ports: set[int]) -> bool:
    """Whether the endpoint is on the loopback address, on a port that Caddy does not listen on and that is given in the
    address. Nothing else runs in the caddy container, so nothing answers there."""
    parts = urlsplit(endpoint)
    return parts.hostname in LOOPBACK_HOSTS and parts.port is not None and parts.port not in listen_ports


def main(argv: Sequence[str]) -> int:
    """Reads the adapted configuration from standard input and checks it for the name in argv[1]. Prints the result and
    returns the exit code: 0 when there is no problem, 1 otherwise."""
    name = argv[1]
    found = problems(json.load(sys.stdin), name)
    if found:
        print("\n".join(found))
        return 1
    print(f"The certificate for {name} comes from Tailscale, and no public issuer is used.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
