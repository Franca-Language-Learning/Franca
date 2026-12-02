"""Tests for the check of the security headers (security_headers.py, stories E02-004 and E01-026).

securityheaders.com cannot reach Franca on a private tailnet, so the headers are checked against the list that the site
grades. The first tests check the headers in the Caddyfile. The Container bundle job runs the same check on the headers
that the running Caddy sends (test-bundle.sh). The other tests give the check headers written by hand. The tests of the
media headers, which have a sandbox policy for the files of packs (story E01-026), are at the end.
"""

import io
import re
from pathlib import Path

import pytest
import security_headers

ROOT = Path(__file__).resolve().parents[2]
CADDYFILE = ROOT / "infra" / "caddy" / "Caddyfile"

CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'none'; "
    "form-action 'self'; frame-ancestors 'none'; require-trusted-types-for 'script'; trusted-types 'none'"
)
GOOD = {
    "content-security-policy": CSP,
    "strict-transport-security": "max-age=31536000",
    "x-frame-options": "DENY",
    "x-content-type-options": "nosniff",
    "referrer-policy": "no-referrer",
    "permissions-policy": "camera=(), geolocation=(), microphone=(self)",
    "cross-origin-opener-policy": "same-origin",
    "cross-origin-resource-policy": "same-origin",
}


def with_header(name: str, value: str | None) -> dict[str, str]:
    """The good headers with one header changed, or left out when the value is None."""
    headers = dict(GOOD)
    if value is None:
        del headers[name]
    else:
        headers[name] = value
    return headers


def with_csp(old: str, new: str) -> dict[str, str]:
    """The good headers with one part of the Content-Security-Policy replaced."""
    assert old in CSP
    return with_header("content-security-policy", CSP.replace(old, new))


def test_the_caddyfile_headers_pass_the_a_grade_list() -> None:
    headers = security_headers.caddyfile_headers(CADDYFILE.read_text())

    assert security_headers.problems(headers) == []


def test_the_caddyfile_removes_the_server_header() -> None:
    caddyfile = CADDYFILE.read_text()

    assert re.search(r"^\t\t-Server$", security_headers.snippet(caddyfile), re.MULTILINE)


def test_the_headers_replace_those_of_the_app() -> None:
    # Without defer, Caddy writes the headers before the proxy, and a header of the same name from the app is added as a
    # second one. A browser ignores X-Frame-Options: DENY, SAMEORIGIN, for example.
    caddyfile = CADDYFILE.read_text()

    assert re.search(r"^\theader \{\n(?:\t\t#.*\n)*\t\tdefer$", security_headers.snippet(caddyfile), re.MULTILINE)


def test_both_sites_send_the_security_headers() -> None:
    caddyfile = CADDYFILE.read_text()
    franca = re.search(r"^\(franca\) \{\n(.*?)^\}", caddyfile, re.MULTILINE | re.DOTALL)
    assert franca, "the Caddyfile has no (franca) snippet"
    assert re.search(r"^\timport security_headers$", franca.group(1), re.MULTILINE)
    # Error answers, such as a 502 from the proxy, are written by handle_errors, without the headers of the routes. The
    # media headers are imported there too, so that an error on the media route has the media policy.
    assert re.search(r"^\thandle_errors \{\n\t\timport security_headers\n\t\timport media_headers\n", franca.group(1), re.MULTILINE)
    sites = re.findall(r"^(?:https://\S+|:8080) \{\n.*?^\}", caddyfile, re.MULTILINE | re.DOTALL)
    assert len(sites) == 2
    for site in sites:
        assert re.search(r"^\timport franca$", site, re.MULTILINE), site.splitlines()[0]


def test_the_security_headers_are_written_in_one_place() -> None:
    # Outside the snippet, a header of the list would be a second source, and the two could disagree. The media policy
    # in the (media_headers) snippet is the one exception, and its tests are below.
    caddyfile = CADDYFILE.read_text()
    rest = caddyfile.replace(security_headers.snippet(caddyfile), "").replace(security_headers.snippet(caddyfile, "media_headers"), "")
    server_code = "\n".join(path.read_text() for path in (ROOT / "server" / "src").rglob("*.py"))
    for name in GOOD:
        pattern = re.compile(rf"^[^#\n]*\b{re.escape(name)}\b", re.IGNORECASE | re.MULTILINE)
        assert not pattern.search(rest), f"{name} is also in the Caddyfile outside (security_headers)"
        assert not pattern.search(server_code), f"{name} is also sent by the server"


def test_the_good_headers_have_no_problem() -> None:
    assert security_headers.problems(GOOD) == []


@pytest.mark.parametrize("name", sorted(GOOD))
def test_a_missing_header_is_a_problem(name: str) -> None:
    assert security_headers.problems(with_header(name, None)) == [f"The {name} header is missing."]


@pytest.mark.parametrize(
    ("old", "new", "problem"),
    [
        # 'none' is stricter than 'self', and font-src falls back to it, which is no problem for fonts.
        ("default-src 'self'", "default-src 'none'", "default-src is not 'self' but 'none'."),
        ("frame-ancestors 'none'", "frame-ancestors 'self'", "frame-ancestors is not 'none' but 'self'."),
        ("base-uri 'none'; ", "", "base-uri is not 'none' but missing."),
        ("form-action 'self'", "form-action 'self' https:", "form-action is not 'self' but 'self' https:."),
        ("object-src 'none'", "object-src 'self'", "object-src is not 'none' but 'self'."),
        ("connect-src 'self'", "connect-src 'self' wss:", "connect-src is not 'self' but 'self' wss:."),
        ("require-trusted-types-for 'script'; ", "", "require-trusted-types-for is not 'script' but missing."),
    ],
)
def test_a_csp_directive_with_another_value_is_a_problem(old: str, new: str, problem: str) -> None:
    assert security_headers.problems(with_csp(old, new)) == [f"Content-Security-Policy: {problem}"]


@pytest.mark.parametrize("directive", ["script-src", "style-src"])
@pytest.mark.parametrize("source", ["'unsafe-inline'", "'unsafe-eval'", "https://cdn.example.org", "data:"])
def test_scripts_and_styles_from_anywhere_but_franca_are_a_problem(directive: str, source: str) -> None:
    headers = with_csp(f"{directive} 'self'", f"{directive} 'self' {source}")
    # Workers are loaded under script-src when there is no worker-src or child-src.
    directives = [directive, "worker-src"] if directive == "script-src" else [directive]

    assert security_headers.problems(headers) == [
        f"Content-Security-Policy: {name} allows {source}, not only 'self'." for name in directives
    ]


def test_the_hash_of_a_style_element_is_allowed_in_style_src_only() -> None:
    style_hash = "'sha256-38RhXrc7EdReTKsOm23ZPOCUgniTUUcjky8QOOrQx6o='"

    assert security_headers.problems(with_csp("style-src 'self'", f"style-src 'self' {style_hash}")) == []
    assert security_headers.problems(with_csp("script-src 'self'", f"script-src 'self' {style_hash}")) == [
        f"Content-Security-Policy: script-src allows {style_hash}, not only 'self'.",
        f"Content-Security-Policy: worker-src allows {style_hash}, not only 'self'.",
    ]


def test_fonts_from_another_host_are_a_problem() -> None:
    headers = with_csp("connect-src", "font-src 'self' https://fonts.example.org; connect-src")

    assert security_headers.problems(headers) == ["Content-Security-Policy: font-src allows https://fonts.example.org, not only 'self'."]


def test_a_directive_that_is_left_out_falls_back_to_default_src() -> None:
    headers = with_header(
        "content-security-policy", CSP.replace("script-src 'self'; style-src 'self'; ", "").replace("'self'", "'self' https:", 1)
    )

    assert security_headers.problems(headers) == [
        "Content-Security-Policy: default-src is not 'self' but 'self' https:.",
        "Content-Security-Policy: script-src allows https:, not only 'self'.",
        "Content-Security-Policy: style-src allows https:, not only 'self'.",
        "Content-Security-Policy: font-src allows https:, not only 'self'.",
        "Content-Security-Policy: img-src allows https:, not only 'self'.",
        "Content-Security-Policy: media-src allows https:, not only 'self'.",
        "Content-Security-Policy: worker-src allows https:, not only 'self'.",
        "Content-Security-Policy: manifest-src allows https:, not only 'self'.",
        "Content-Security-Policy: frame-src allows https:, not only 'self'.",
    ]


@pytest.mark.parametrize("directive", ["img-src", "media-src", "worker-src", "manifest-src", "frame-src"])
@pytest.mark.parametrize("source", ["*", "https:", "data:", "blob:"])
def test_other_resources_from_anywhere_but_franca_are_a_problem(directive: str, source: str) -> None:
    headers = with_csp("connect-src", f"{directive} 'self' {source}; connect-src")

    assert security_headers.problems(headers) == [f"Content-Security-Policy: {directive} allows {source}, not only 'self'."]


def test_workers_fall_back_to_script_src_and_frames_to_child_src() -> None:
    # The browser takes worker-src from child-src, then script-src, then default-src, and frame-src from child-src.
    headers = with_csp("connect-src", "child-src 'self' https:; connect-src")

    assert security_headers.problems(headers) == [
        "Content-Security-Policy: worker-src allows https:, not only 'self'.",
        "Content-Security-Policy: frame-src allows https:, not only 'self'.",
    ]


@pytest.mark.parametrize(
    "policies", ["*", "franca-rule-card 'allow-duplicates'", "default", "franca-rule-card default", "franca-rule-card another"]
)
def test_trusted_types_that_allow_any_policy_duplicates_or_another_name_are_a_problem(policies: str) -> None:
    headers = with_csp("trusted-types 'none'", f"trusted-types {policies}")

    assert security_headers.problems(headers) == [f"Content-Security-Policy: trusted-types allows {policies}."]


def test_a_missing_trusted_types_directive_is_a_problem() -> None:
    assert security_headers.problems(with_csp("; trusted-types 'none'", "")) == [
        "Content-Security-Policy: trusted-types is missing, so any policy can be made."
    ]


def test_the_trusted_types_policy_of_the_rule_card_is_allowed() -> None:
    assert security_headers.problems(with_csp("trusted-types 'none'", "trusted-types franca-rule-card")) == []


@pytest.mark.parametrize("value", ["max-age=86400", "includeSubDomains", "max-age=abc"])
def test_hsts_for_less_than_a_year_is_a_problem(value: str) -> None:
    assert security_headers.problems(with_header("strict-transport-security", value)) == [
        f"Strict-Transport-Security asks for less than a year: {value}."
    ]


def test_hsts_for_two_years_is_allowed() -> None:
    assert security_headers.problems(with_header("strict-transport-security", "max-age=63072000; includeSubDomains")) == []


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("x-frame-options", "ALLOWALL"),
        ("x-content-type-options", "sniff"),
        ("referrer-policy", "unsafe-url"),
        ("cross-origin-opener-policy", "unsafe-none"),
        ("cross-origin-resource-policy", "cross-origin"),
    ],
)
def test_a_weak_value_is_a_problem(name: str, value: str) -> None:
    assert security_headers.problems(with_header(name, value)) == [f"The {name} header has the weak value {value}."]


@pytest.mark.parametrize(
    ("value", "problem"),
    [
        ("camera=(), geolocation=()", "microphone is not (self) but missing."),
        ("camera=(self), geolocation=(), microphone=(self)", "camera is not () but (self)."),
        ("camera=(), geolocation=*, microphone=(self)", "geolocation is not () but *."),
        ("camera=(), geolocation=(), microphone=*", "microphone is not (self) but *."),
    ],
)
def test_permissions_other_than_the_microphone_for_franca_are_a_problem(value: str, problem: str) -> None:
    assert security_headers.problems(with_header("permissions-policy", value)) == [f"Permissions-Policy: {problem}"]


@pytest.mark.parametrize(("name", "value"), [("server", "uvicorn"), ("x-powered-by", "Starlette")])
def test_headers_that_name_the_software_are_a_problem(name: str, value: str) -> None:
    assert security_headers.problems({**GOOD, name: value}) == [f"The {name} header names the software: {value}."]


def test_caddyfile_headers_reads_the_snippet_only() -> None:
    caddyfile = "\n".join(
        [
            "(security_headers) {",
            "\t# A comment",
            "\theader {",
            "\t\tX-Content-Type-Options nosniff",
            "\t\tContent-Security-Policy \"default-src 'self'; script-src 'self'\"",
            "\t\t-Server",
            "\t}",
            "}",
            "",
            "(other) {",
            "\theader X-Other yes",
            "}",
        ]
    )

    assert security_headers.caddyfile_headers(caddyfile) == {
        "x-content-type-options": "nosniff",
        "content-security-policy": "default-src 'self'; script-src 'self'",
    }


def test_caddyfile_headers_needs_the_snippet() -> None:
    with pytest.raises(ValueError, match=r"no \(security_headers\) snippet"):
        security_headers.caddyfile_headers(":8080 {\n\theader X-Content-Type-Options nosniff\n}\n")


def test_response_headers_reads_the_header_lines_of_a_response() -> None:
    response = "HTTP/1.1 200 OK\r\nX-Content-Type-Options: nosniff\r\nVary: Accept-Encoding\r\n\r\n"

    assert security_headers.response_headers(response) == {"x-content-type-options": "nosniff", "vary": "Accept-Encoding"}


def test_response_headers_joins_a_header_that_comes_twice() -> None:
    # A weak value before a strong one would be hidden if the last one were kept.
    response = "HTTP/1.1 200 OK\r\nX-Frame-Options: SAMEORIGIN\r\nX-Frame-Options: DENY\r\n\r\n"

    headers = security_headers.response_headers(response)

    assert headers == {"x-frame-options": "SAMEORIGIN, DENY"}
    assert "The x-frame-options header has the weak value SAMEORIGIN, DENY." in security_headers.problems(headers)


def test_main_reads_a_response_and_returns_0_when_there_is_no_problem(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    response = "HTTP/1.1 200 OK\r\n" + "".join(f"{name}: {value}\r\n" for name, value in GOOD.items()) + "\r\n"
    monkeypatch.setattr("sys.stdin", io.StringIO(response))

    assert security_headers.main(["security_headers.py"]) == 0
    assert capsys.readouterr().out == "The security headers pass the A-grade list.\n"


def test_main_returns_1_and_prints_the_problems(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setattr("sys.stdin", io.StringIO("HTTP/1.1 200 OK\r\nX-Frame-Options: DENY\r\n\r\n"))

    assert security_headers.main(["security_headers.py"]) == 1
    printed = capsys.readouterr().out.splitlines()
    assert "The content-security-policy header is missing." in printed
    assert "The x-frame-options header is missing." not in printed


# --- The media headers (story E01-026)

MEDIA_CSP = "sandbox; default-src 'none'; img-src 'self' data:; style-src 'unsafe-inline'; frame-ancestors 'none'"
MEDIA_GOOD = {**GOOD, "content-security-policy": MEDIA_CSP}
MEDIA_SNIPPET = [
    "(media_headers) {",
    "\t# A comment",
    "\theader /api/v1/media/* {",
    "\t\tdefer",
    "\t\tContent-Security-Policy \"sandbox; default-src 'none'\"",
    "\t}",
    "\theader /api/v1/media/* {",
    "\t\tdefer",
    "\t\tmatch header Content-Type application/pdf",
    "\t\tContent-Disposition attachment",
    "\t}",
    "}",
]


def with_media_csp(old: str, new: str) -> dict[str, str]:
    """The good media headers with one part of the media policy replaced."""
    assert old in MEDIA_CSP
    return {**MEDIA_GOOD, "content-security-policy": MEDIA_CSP.replace(old, new)}


def media_snippet_with(old: str, new: str) -> str:
    """The media snippet of the tests below with the first line that is old replaced."""
    lines = list(MEDIA_SNIPPET)
    lines[lines.index(old)] = new
    return "\n".join(lines)


def test_the_caddyfile_media_policy_passes_the_media_check() -> None:
    caddyfile = CADDYFILE.read_text()
    media = security_headers.media_headers(caddyfile)
    headers = security_headers.caddyfile_headers(caddyfile) | {name.lower(): value for name, value in media.headers.items()}

    assert security_headers.problems(headers, media=True) == []


def test_the_media_headers_are_for_the_media_route() -> None:
    media = security_headers.media_headers(CADDYFILE.read_text())

    assert media.path == "/api/v1/media/*"


def test_pdf_files_are_sent_as_downloads() -> None:
    # The PDF viewer of Chromium does not open a PDF in a sandbox (docs/decisions/0012-media-sandbox.md). There is no
    # filename in the header, so no text from a pack is written into it.
    media = security_headers.media_headers(CADDYFILE.read_text())

    assert media.when_content_type == {"application/pdf": {"Content-Disposition": "attachment"}}


def test_the_media_headers_are_imported_in_the_sites_and_not_in_a_handle_block() -> None:
    # Caddy sorts a header directive with a path before one without, and of two deferred header directives, the headers
    # of the first one are written last. The media policy then replaces the general one. In a handle block, the media
    # headers would be written first and the general policy would replace them.
    caddyfile = CADDYFILE.read_text()
    franca = re.search(r"^\(franca\) \{\n(.*?)^\}", caddyfile, re.MULTILINE | re.DOTALL)
    assert franca, "the Caddyfile has no (franca) snippet"

    assert re.findall(r"^(\s*)import media_headers$", franca.group(1), re.MULTILINE) == ["\t", "\t\t"]
    assert re.search(r"^\timport security_headers\n\timport media_headers$", franca.group(1), re.MULTILINE)


def test_the_good_media_headers_have_no_problem() -> None:
    assert security_headers.problems(MEDIA_GOOD, media=True) == []


def test_the_general_policy_is_a_problem_for_media() -> None:
    assert security_headers.problems(GOOD, media=True) == [
        "Content-Security-Policy: sandbox is missing, so a media file that is opened on its own runs on Franca's origin.",
        "Content-Security-Policy: default-src is not 'none' but 'self'.",
        "Content-Security-Policy: script-src is not 'none' but 'self'.",
        "Content-Security-Policy: style-src allows 'self'.",
        "Content-Security-Policy: connect-src is not 'none' but 'self'.",
        "Content-Security-Policy: form-action is not 'none' but 'self'.",
        "Content-Security-Policy: require-trusted-types-for is not 'none' but 'script'.",
    ]


@pytest.mark.parametrize("flag", ["allow-scripts", "allow-same-origin", "allow-top-navigation", "allow-popups", "allow-forms"])
def test_a_sandbox_that_allows_anything_is_a_problem(flag: str) -> None:
    assert security_headers.problems(with_media_csp("sandbox;", f"sandbox {flag};"), media=True) == [
        f"Content-Security-Policy: sandbox allows {flag}."
    ]


@pytest.mark.parametrize(
    ("old", "new", "problem"),
    [
        ("default-src 'none'", "default-src 'self'", "default-src is not 'none' but 'self'."),
        ("; frame-ancestors 'none'", "", "frame-ancestors is not 'none' but missing."),
        ("img-src 'self' data:", "img-src 'self' data: blob:", "img-src allows blob:."),
        # A request from the sandbox has no session cookie (SameSite=Strict), so a media file cannot be loaded with it.
        ("img-src 'self' data:", "img-src 'self' data:; media-src 'self'", "media-src is not 'none' but 'self'."),
        (
            "style-src 'unsafe-inline'",
            "style-src 'unsafe-inline' https://styles.example.org",
            "style-src allows https://styles.example.org.",
        ),
        ("img-src 'self' data:", "img-src 'self' data:; script-src 'self'", "script-src is not 'none' but 'self'."),
        ("img-src 'self' data:", "img-src 'self' data:; connect-src 'self'", "connect-src is not 'none' but 'self'."),
    ],
)
def test_a_media_policy_that_allows_more_is_a_problem(old: str, new: str, problem: str) -> None:
    assert security_headers.problems(with_media_csp(old, new), media=True) == [f"Content-Security-Policy: {problem}"]


def test_the_other_security_headers_are_checked_for_media_too() -> None:
    headers = {name: value for name, value in MEDIA_GOOD.items() if name != "x-content-type-options"}

    assert security_headers.problems(headers, media=True) == ["The x-content-type-options header is missing."]


def test_media_headers_reads_the_media_snippet() -> None:
    assert security_headers.media_headers("\n".join(MEDIA_SNIPPET)) == security_headers.MediaHeaders(
        path="/api/v1/media/*",
        headers={"Content-Security-Policy": "sandbox; default-src 'none'"},
        when_content_type={"application/pdf": {"Content-Disposition": "attachment"}},
    )


def test_media_headers_needs_the_snippet() -> None:
    with pytest.raises(ValueError, match=r"no \(media_headers\) snippet"):
        security_headers.media_headers(":8080 {\n}\n")


# The preview server of the browser tests reads the same snippet (client/build/security-headers.ts) and knows the same
# lines. With a line that neither reader knows, Caddy and the preview server could send different headers, so such a
# line is refused here, and in the client's tests too.
@pytest.mark.parametrize(
    ("old", "new", "error"),
    [
        ("\t\tContent-Disposition attachment", "\t\tmatch status 404", r"line that is not known: match status 404"),
        ("\t\tdefer", "\t\t# defer is left out", r"without defer as its first line"),
        ("\theader /api/v1/media/* {", "\theader /api/v1/other/* {", r"different paths"),
        ("\theader /api/v1/media/* {", "\theader @media {", r"line that is not known.*header @media"),
        ("\t# A comment", "\t@media path /api/v1/media/*", r"line that is not known.*@media path"),
    ],
)
def test_media_headers_refuses_a_line_that_it_does_not_know(old: str, new: str, error: str) -> None:
    with pytest.raises(ValueError, match=error):
        security_headers.media_headers(media_snippet_with(old, new))


def test_main_checks_media_headers_with_the_media_option(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    response = "HTTP/1.1 401 Unauthorized\r\n" + "".join(f"{name}: {value}\r\n" for name, value in MEDIA_GOOD.items()) + "\r\n"
    monkeypatch.setattr("sys.stdin", io.StringIO(response))

    assert security_headers.main(["security_headers.py", "--media"]) == 0
    assert capsys.readouterr().out == "The media headers pass the A-grade list and have the sandbox policy.\n"


def test_main_without_the_media_option_refuses_the_media_policy(monkeypatch: pytest.MonkeyPatch) -> None:
    response = "HTTP/1.1 200 OK\r\n" + "".join(f"{name}: {value}\r\n" for name, value in MEDIA_GOOD.items()) + "\r\n"
    monkeypatch.setattr("sys.stdin", io.StringIO(response))

    assert security_headers.main(["security_headers.py"]) == 1
