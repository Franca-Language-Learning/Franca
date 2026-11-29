"""Tests for the check of the security headers (security_headers.py, story E02-004).

securityheaders.com cannot reach Franca on a private tailnet, so the headers are checked against the list that the site
grades. The first tests check the headers in the Caddyfile. The Container bundle job runs the same check on the headers
that the running Caddy sends (test-bundle.sh). The other tests give the check headers written by hand.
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
    # Error answers, such as a 502 from the proxy, are written by handle_errors, without the headers of the routes.
    assert re.search(r"^\thandle_errors \{\n\t\timport security_headers\n", franca.group(1), re.MULTILINE)
    sites = re.findall(r"^(?:https://\S+|:8080) \{\n.*?^\}", caddyfile, re.MULTILINE | re.DOTALL)
    assert len(sites) == 2
    for site in sites:
        assert re.search(r"^\timport franca$", site, re.MULTILINE), site.splitlines()[0]


def test_the_security_headers_are_written_in_one_place() -> None:
    # Outside the snippet, a header of the list would be a second source, and the two could disagree.
    caddyfile = CADDYFILE.read_text()
    rest = caddyfile.replace(security_headers.snippet(caddyfile), "")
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


@pytest.mark.parametrize("policies", ["*", "franca 'allow-duplicates'", "default", "franca default"])
def test_trusted_types_that_allow_any_policy_or_duplicates_are_a_problem(policies: str) -> None:
    headers = with_csp("trusted-types 'none'", f"trusted-types {policies}")

    assert security_headers.problems(headers) == [f"Content-Security-Policy: trusted-types allows {policies}."]


def test_a_missing_trusted_types_directive_is_a_problem() -> None:
    assert security_headers.problems(with_csp("; trusted-types 'none'", "")) == [
        "Content-Security-Policy: trusted-types is missing, so any policy can be made."
    ]


def test_a_named_trusted_types_policy_is_allowed() -> None:
    assert security_headers.problems(with_csp("trusted-types 'none'", "trusted-types franca")) == []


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
