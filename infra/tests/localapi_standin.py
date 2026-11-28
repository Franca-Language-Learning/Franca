"""A stand-in for tailscaled's local API on a Unix socket, for the check of Caddy's certificates in test-bundle.sh.
Run from the repository root:
    python3 -I infra/tests/localapi_standin.py <folder>

The socket is <folder>/tailscaled.sock. Caddy is pointed at it with TS_SOCKET. The status lists the names in
<folder>/domains (one per line) as the names that tailscaled has certificates for, and the certificate for such a name
is <folder>/key.pem followed by <folder>/cert.pem. The domains file is read again for each request, so a test can
change it while the stand-in runs. Headscale issues no certificates, so the rehearsals cannot show that Caddy serves
tailscaled's certificate. With this stand-in, test-bundle.sh can.
"""

import json
import os
import socketserver
import sys
from http.server import BaseHTTPRequestHandler
from pathlib import Path

STATUS_PATH = "/localapi/v0/status"
CERT_PATH = "/localapi/v0/cert/"


def answer(folder: Path, path: str) -> tuple[int, bytes]:
    """The status code and body of the answer to a GET request for the path."""
    domains_file = folder / "domains"
    domains = domains_file.read_text(encoding="utf-8").split() if domains_file.exists() else []
    if path.startswith(STATUS_PATH):
        return 200, json.dumps({"BackendState": "Running", "CertDomains": domains}).encode()
    if path.startswith(CERT_PATH):
        name = path.removeprefix(CERT_PATH).split("?", 1)[0]
        if name in domains:
            return 200, (folder / "key.pem").read_bytes() + (folder / "cert.pem").read_bytes()
        return 500, f"no certificate for {name}".encode()
    return 404, b"not found"


def serve(folder: Path) -> None:
    """Answers requests on <folder>/tailscaled.sock until the process is stopped. The socket can be opened by all users,
    because Caddy runs as its own user in its container."""

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802 - the name is given by BaseHTTPRequestHandler
            status, body = answer(folder, self.path)
            self.send_response(status)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args: object) -> None:  # noqa: A002 - the name is given by the base class
            print(f"localapi: {self.requestline}", file=sys.stderr, flush=True)

    class Server(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
        daemon_threads = True

    socket_path = folder / "tailscaled.sock"
    socket_path.unlink(missing_ok=True)
    with Server(str(socket_path), Handler) as server:
        os.chmod(socket_path, 0o777)  # noqa: S103 - Caddy's user in the container has to be able to connect
        server.serve_forever()


if __name__ == "__main__":
    serve(Path(sys.argv[1]))
