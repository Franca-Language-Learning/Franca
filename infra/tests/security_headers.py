"""A check of the security headers that Franca sends (story E02-004), against the list that securityheaders.com grades
and the policy of the story, and of the sandbox policy for media files (story E01-026).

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

The media files of packs are served under /api/v1/media/ with another Content-Security-Policy, from the (media_headers)
snippet. It has sandbox with no allow- flags, so that a script in an SVG file cannot run on Franca's origin
(docs/decisions/0012-media-sandbox.md). The answers of the media route are checked with --media:
    curl -sS -D - -o /dev/null http://127.0.0.1:8080/api/v1/media/<sha256>?... | python3 -I infra/tests/security_headers.py --media

It uses the standard library only, so that it runs with the runner's Python.
"""

import re
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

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

# The Trusted Types policies that the client makes, besides 'none'. franca-rule-card is for the HTML of rule cards from
# the API (story E15-004, decision record 0009). A library that needs a policy later has its name added here on purpose.
TRUSTED_TYPES_POLICIES = {"'none'", "franca-rule-card"}

# Permissions-Policy: the microphone for Franca's own pages (the speaking tasks of M2), and no camera or location.
PERMISSIONS = {"camera": "()", "geolocation": "()", "microphone": "(self)"}

# The media policy (story E01-026). It has sandbox with no allow- flags, and default-src and frame-ancestors are 'none'.
# An SVG file may have pictures in data: addresses, and its styles may be inline. Pictures may come from Franca's
# origin, because Firefox loads /favicon.ico for a media file that is opened on its own and checks it against img-src.
# Any other directive has to be 'none'. A request from the sandbox has no session cookie (SameSite=Strict), so 'self' in
# media-src would give a media document nothing, and it is not allowed.
MEDIA_REQUIRED_DIRECTIVES = {"default-src": "'none'", "frame-ancestors": "'none'"}
MEDIA_SOURCES = {
    "img-src": {"'self'", "'none'", "data:"},
    "style-src": {"'none'", "'unsafe-inline'"},
}

ONE_YEAR = 31_536_000
SOFTWARE_HEADERS = ("server", "x-powered-by")


def problems(headers: Mapping[str, str], *, media: bool = False) -> list[str]:
    """What is wrong with the headers, as sentences. The names in `headers` are in lower case. An empty list means that
    the headers pass the A-grade list and the story's policy. With media=True, the Content-Security-Policy is checked
    against the media policy instead."""
    found = [f"The {name} header is missing." for name in (*A_GRADE_HEADERS, *CROSS_ORIGIN_HEADERS) if name not in headers]
    if "content-security-policy" in headers:
        check = _media_csp_problems if media else _csp_problems
        found += [f"Content-Security-Policy: {problem}" for problem in check(headers["content-security-policy"])]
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


def _directives(policy: str) -> dict[str, list[str]]:
    """The directives of a policy with their values, in the order of the policy. The names are in lower case."""
    directives: dict[str, list[str]] = {}
    for part in policy.split(";"):
        if part.strip():
            name, *sources = part.split()
            # A browser uses the first of two directives with the same name.
            directives.setdefault(name.lower(), sources)
    return directives


def _csp_problems(policy: str) -> list[str]:
    directives = _directives(policy)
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
    # The policies in TRUSTED_TYPES_POLICIES are allowed. A missing directive, any policy name (*), the default policy,
    # duplicate names and other names are not. The browser applies a default policy to every string in a place that can
    # run code.
    policies = directives.get("trusted-types")
    if policies is None:
        found.append("trusted-types is missing, so any policy can be made.")
    elif not set(policies) <= TRUSTED_TYPES_POLICIES:
        found.append(f"trusted-types allows {' '.join(policies)}.")
    return found


def _media_csp_problems(policy: str) -> list[str]:
    directives = _directives(policy)
    if "sandbox" in directives:
        found = [f"sandbox allows {flag}." for flag in directives["sandbox"]]
    else:
        found = ["sandbox is missing, so a media file that is opened on its own runs on Franca's origin."]
    for name, wanted in MEDIA_REQUIRED_DIRECTIVES.items():
        value = " ".join(directives[name]) if name in directives else "missing"
        if value != wanted:
            found.append(f"{name} is not {wanted} but {value}.")
    for name, sources in directives.items():
        if name in MEDIA_SOURCES:
            found += [f"{name} allows {source}." for source in sources if source not in MEDIA_SOURCES[name]]
        elif name not in ("sandbox", *MEDIA_REQUIRED_DIRECTIVES) and sources != ["'none'"]:
            found.append(f"{name} is not 'none' but {' '.join(sources)}.")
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


def snippet(caddyfile: str, name: str = "security_headers") -> str:
    """The text of a snippet in the Caddyfile, from its first line to its closing brace."""
    match = re.search(rf"^\({re.escape(name)}\) \{{\n.*?^\}}$", caddyfile, re.MULTILINE | re.DOTALL)
    if match is None:
        raise ValueError(f"The Caddyfile has no ({name}) snippet.")
    return match.group(0)


def caddyfile_headers(caddyfile: str) -> dict[str, str]:
    """The headers that the (security_headers) snippet adds, with the names in lower case. A line such as `-Server`
    removes a header, and is left out."""
    lines = re.findall(r'^\s*([A-Za-z][A-Za-z0-9-]*)\s+(?:"((?:[^"\\]|\\.)*)"|(\S+))\s*$', snippet(caddyfile), re.MULTILINE)
    return {name.lower(): quoted or bare for name, quoted, bare in lines if name != "header"}


@dataclass(frozen=True)
class MediaHeaders:
    """The headers of the (media_headers) snippet: the path of the media route, the headers of its answers, and the
    headers that are added when the answer has a Content-Type, by that Content-Type."""

    path: str
    headers: dict[str, str]
    when_content_type: dict[str, dict[str, str]] = field(default_factory=dict)


# The lines of the (media_headers) snippet. The preview server of the browser tests knows the same lines
# (client/build/security-headers.ts), and any other line is refused by both, so that the two cannot send different
# headers.
MEDIA_BLOCK_START = re.compile(r"^\theader (/\S*\*) \{$")
CONTENT_TYPE_MATCH = re.compile(r"^\t\tmatch header Content-Type (\S+)$")
HEADER_LINE = re.compile(r'^\t\t([A-Za-z][A-Za-z0-9-]*) (?:"((?:[^"\\]|\\.)*)"|(\S+))$')


def media_headers(caddyfile: str) -> MediaHeaders:
    """The headers that the (media_headers) snippet adds to the answers of the media route. The snippet has header
    blocks for one path, each with defer as its first line. A block with `match header Content-Type <type>` is for
    answers with that Content-Type. A line of another form is refused with a ValueError."""
    paths: set[str] = set()
    always: dict[str, str] = {}
    by_type: dict[str, dict[str, str]] = {}
    block: list[str] | None = None
    for line in snippet(caddyfile, "media_headers").splitlines()[1:-1]:
        if not line.strip() or line.strip().startswith("#"):
            continue
        start = MEDIA_BLOCK_START.match(line)
        if block is None and start is not None:
            paths.add(start.group(1))
            block = []
        elif block is not None and line == "\t}":
            content_type, headers = _media_block(block)
            (always if content_type is None else by_type.setdefault(content_type, {})).update(headers)
            block = None
        elif block is not None:
            block.append(line)
        else:
            raise ValueError(f"The (media_headers) snippet has a line that is not known: {line.strip()}")
    if len(paths) != 1:
        raise ValueError(f"The header blocks of the (media_headers) snippet have different paths, or none: {sorted(paths)}")
    return MediaHeaders(paths.pop(), always, by_type)


def _media_block(lines: Sequence[str]) -> tuple[str | None, dict[str, str]]:
    """The Content-Type of a header block of the (media_headers) snippet, or None, and its headers."""
    if not lines or lines[0] != "\t\tdefer":
        raise ValueError("A header block of the (media_headers) snippet is without defer as its first line.")
    content_type = CONTENT_TYPE_MATCH.match(lines[1]) if len(lines) > 1 else None
    headers = {}
    for line in lines[2 if content_type else 1 :]:
        header = HEADER_LINE.match(line)
        if header is None:
            raise ValueError(f"The (media_headers) snippet has a line that is not known: {line.strip()}")
        headers[header.group(1)] = header.group(2) or header.group(3)
    return (content_type.group(1) if content_type else None), headers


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
    when there is no problem, 1 otherwise. With --media, the headers are checked against the media policy."""
    media = "--media" in argv[1:]
    found = problems(response_headers(sys.stdin.read()), media=media)
    if found:
        print("\n".join(found))
        return 1
    print(
        "The media headers pass the A-grade list and have the sandbox policy." if media else "The security headers pass the A-grade list."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
