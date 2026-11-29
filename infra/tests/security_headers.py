"""A check of the security headers that Franca sends (story E02-004), against the list that securityheaders.com grades
and the policy of the story.

securityheaders.com cannot reach Franca, because Franca is on a private tailnet, so the site's A-grade list is checked
here instead. For grade A, Content-Security-Policy, Strict-Transport-Security, X-Frame-Options, X-Content-Type-Options,
Referrer-Policy and Permissions-Policy have to be there, with no 'unsafe-inline' or 'unsafe-eval' in the
Content-Security-Policy and no header that names the server software. From the story, there are Trusted Types and the
CSP directives in REQUIRED_DIRECTIVES. Scripts, styles and fonts have to come from Franca's own origin. The
Permissions-Policy is in PERMISSIONS, and the two Cross-Origin headers are checked too.

The headers are written in one place, the (security_headers) snippet of infra/caddy/Caddyfile. The snippet is checked by
test_security_headers.py. In the Container bundle job, the headers that the running Caddy sends are checked
(infra/tests/test-bundle.sh). From the repository root:
    curl -sS -D - -o /dev/null http://127.0.0.1:8080/ | python3 -I infra/tests/security_headers.py

It uses the standard library only, so that it runs with the runner's Python.
"""

import re
import sys
from collections.abc import Mapping, Sequence

A_GRADE_HEADERS = (
    "content-security-policy",
    "strict-transport-security",
    "x-frame-options",
    "x-content-type-options",
    "referrer-policy",
    "permissions-policy",
)
CROSS_ORIGIN_HEADERS = ("cross-origin-opener-policy", "cross-origin-resource-policy")

# The values that a header may have. The other headers are checked in their own functions below.
ALLOWED_VALUES = {
    "x-frame-options": {"deny", "sameorigin"},
    "x-content-type-options": {"nosniff"},
    "referrer-policy": {"no-referrer", "same-origin", "strict-origin", "strict-origin-when-cross-origin"},
    "cross-origin-opener-policy": {"same-origin"},
    "cross-origin-resource-policy": {"same-origin"},
}

# CSP directives with the one value that they must have. connect-src 'self' is the API, which is on Franca's origin.
REQUIRED_DIRECTIVES = {
    "default-src": "'self'",
    "frame-ancestors": "'none'",
    "base-uri": "'none'",
    "form-action": "'self'",
    "object-src": "'none'",
    "connect-src": "'self'",
    "require-trusted-types-for": "'script'",
}
# Scripts, styles, fonts and the other resources come from Franca's origin and nowhere else: no inline code, no eval, no
# data: or blob: addresses and no third party. style-src may also name the hash of a <style> element's exact text, which
# allows that text and nothing else. When a later story needs another source, such as blob: in media-src for recorded
# audio, the check is changed here on purpose.
SELF_ONLY_DIRECTIVES = ("script-src", "style-src", "font-src", "img-src", "media-src", "worker-src", "manifest-src", "frame-src")
# The directives that a browser uses, in this order, when a directive is left out. The others fall back to default-src.
FALLBACKS = {"worker-src": ("child-src", "script-src", "default-src"), "frame-src": ("child-src", "default-src")}
SELF_ONLY_SOURCES = {"'self'", "'none'"}
STYLE_HASH = re.compile(r"'sha(256|384|512)-[A-Za-z0-9+/]+={0,2}'")

# Permissions-Policy: the microphone for Franca's own pages (the speaking tasks of M2), and no camera or location.
PERMISSIONS = {"camera": "()", "geolocation": "()", "microphone": "(self)"}

ONE_YEAR = 31_536_000
SOFTWARE_HEADERS = ("server", "x-powered-by")


def problems(headers: Mapping[str, str]) -> list[str]:
    """What is wrong with the headers, as sentences. The names in `headers` are in lower case. An empty list means that
    the headers pass the A-grade list and the story's policy."""
    found = [f"The {name} header is missing." for name in (*A_GRADE_HEADERS, *CROSS_ORIGIN_HEADERS) if name not in headers]
    if "content-security-policy" in headers:
        found += [f"Content-Security-Policy: {problem}" for problem in _csp_problems(headers["content-security-policy"])]
    if "strict-transport-security" in headers:
        found += _hsts_problems(headers["strict-transport-security"])
    found += [
        f"The {name} header has the weak value {headers[name]}."
        for name, allowed in ALLOWED_VALUES.items()
        if name in headers and headers[name].strip().lower() not in allowed
    ]
    if "permissions-policy" in headers:
        found += [f"Permissions-Policy: {problem}" for problem in _permissions_problems(headers["permissions-policy"])]
    found += [f"The {name} header names the software: {headers[name]}." for name in SOFTWARE_HEADERS if name in headers]
    return found


def _csp_problems(policy: str) -> list[str]:
    directives: dict[str, list[str]] = {}
    for part in policy.split(";"):
        if part.strip():
            name, *sources = part.split()
            # A browser uses the first of two directives with the same name.
            directives.setdefault(name.lower(), sources)
    found = []
    for name, wanted in REQUIRED_DIRECTIVES.items():
        value = " ".join(directives[name]) if name in directives else "missing"
        if value != wanted:
            found.append(f"{name} is not {wanted} but {value}.")
    for name in SELF_ONLY_DIRECTIVES:
        sources = next(
            (directives[source] for source in (name, *FALLBACKS.get(name, ("default-src",))) if source in directives),
            [],
        )
        found += [
            f"{name} allows {source}, not only 'self'."
            for source in sources
            if source not in SELF_ONLY_SOURCES and not (name == "style-src" and STYLE_HASH.fullmatch(source))
        ]
    # A named policy is allowed where the client needs one. A missing directive, any policy name (*), the default policy
    # and duplicate names are not. The browser applies a default policy to every string in a place that can run code.
    policies = directives.get("trusted-types")
    if policies is None:
        found.append("trusted-types is missing, so any policy can be made.")
    elif {"*", "'allow-duplicates'", "default"} & set(policies):
        found.append(f"trusted-types allows {' '.join(policies)}.")
    return found


def _hsts_problems(value: str) -> list[str]:
    match = re.search(r"(?:^|;)\s*max-age=(\d+)\s*(?:;|$)", value, re.IGNORECASE)
    if match is None or int(match.group(1)) < ONE_YEAR:
        return [f"Strict-Transport-Security asks for less than a year: {value}."]
    return []


def _permissions_problems(value: str) -> list[str]:
    allowlists = {}
    for part in value.split(","):
        feature, _, allowlist = part.partition("=")
        allowlists[feature.strip().lower()] = allowlist.strip()
    return [
        f"{feature} is not {wanted} but {allowlists.get(feature, 'missing')}."
        for feature, wanted in PERMISSIONS.items()
        if allowlists.get(feature) != wanted
    ]


def snippet(caddyfile: str) -> str:
    """The text of the (security_headers) snippet in the Caddyfile, from its first line to its closing brace."""
    match = re.search(r"^\(security_headers\) \{\n.*?^\}$", caddyfile, re.MULTILINE | re.DOTALL)
    if match is None:
        raise ValueError("The Caddyfile has no (security_headers) snippet.")
    return match.group(0)


def caddyfile_headers(caddyfile: str) -> dict[str, str]:
    """The headers that the (security_headers) snippet adds, with the names in lower case. A line such as `-Server`
    removes a header, and is left out."""
    lines = re.findall(r'^\s*([A-Za-z][A-Za-z0-9-]*)\s+(?:"((?:[^"\\]|\\.)*)"|(\S+))\s*$', snippet(caddyfile), re.MULTILINE)
    return {name.lower(): quoted or bare for name, quoted, bare in lines if name != "header"}


def response_headers(response: str) -> dict[str, str]:
    """The headers of an HTTP response as `curl -D -` writes them, with the names in lower case. The values of a header
    that comes twice are joined with a comma, as HTTP joins them, so that a weak value next to a strong one is found."""
    headers: dict[str, str] = {}
    for line in response.splitlines()[1:]:
        name, separator, value = line.partition(":")
        if separator:
            key, value = name.strip().lower(), value.strip()
            headers[key] = f"{headers[key]}, {value}" if key in headers else value
    return headers


def main(argv: Sequence[str]) -> int:
    """Reads the response headers from standard input and checks them. Prints the result and returns the exit code: 0
    when there is no problem, 1 otherwise. argv is not used; it is there for the same form as the other checks."""
    del argv
    found = problems(response_headers(sys.stdin.read()))
    if found:
        print("\n".join(found))
        return 1
    print("The security headers pass the A-grade list.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
