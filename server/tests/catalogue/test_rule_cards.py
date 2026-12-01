"""Rule-card Markdown is rendered to sanitised HTML when a pack is built (story E03-002, criterion 3).

The HTML is made with markdown-it-py, with raw HTML switched off, and is then cleaned with nh3. The tests give unsafe
input to both steps: to render_markdown as Markdown, and to sanitise_html as HTML, so that the cleaning is tested on its
own and not only behind markdown-it-py.
"""

from __future__ import annotations

import re

import pytest

from franca.catalogue import render_markdown, sanitise_html

SCRIPTS = [
    "<script>alert(1)</script>",
    "<SCRIPT SRC=https://example.org/x.js></SCRIPT>",
    "<svg><script>alert(1)</script></svg>",
    "<style>body{display:none}</style>",
    "<iframe src=https://example.org></iframe>",
]
EVENT_HANDLERS = [
    '<img src="https://example.org/a.png" onerror="alert(1)">',
    '<p onclick="alert(1)">text</p>',
    '<a href="https://example.org" onmouseover="alert(1)">text</a>',
    '<strong onfocus="alert(1)" tabindex="0">text</strong>',
]
UNSAFE_URLS = [
    '<a href="javascript:alert(1)">text</a>',
    '<a href="JaVaScRiPt:alert(1)">text</a>',
    '<a href="vbscript:msgbox(1)">text</a>',
    '<a href="data:text/html;base64,PHNjcmlwdD5hbGVydCgxKTwvc2NyaXB0Pg==">text</a>',
    '<a href="http://example.org">text</a>',
    '<a href="/relative/path">text</a>',
    '<a href="//example.org/no-scheme">text</a>',
]


@pytest.mark.parametrize("html", SCRIPTS)
def test_script_and_style_are_removed_with_their_content(html: str) -> None:
    cleaned = sanitise_html(html)
    assert "<script" not in cleaned.lower()
    assert "<style" not in cleaned.lower()
    assert "<iframe" not in cleaned.lower()
    assert "alert" not in cleaned
    assert "display:none" not in cleaned


@pytest.mark.parametrize("html", EVENT_HANDLERS)
def test_event_handlers_are_removed(html: str) -> None:
    cleaned = sanitise_html(html)
    assert " on" not in cleaned.lower()
    assert "alert" not in cleaned


@pytest.mark.parametrize("html", UNSAFE_URLS)
def test_links_other_than_https_lose_their_address(html: str) -> None:
    assert sanitise_html(html) == '<a rel="noopener noreferrer">text</a>'


def test_an_https_link_is_kept_with_rel_noopener() -> None:
    assert (
        sanitise_html('<a href="https://example.org/a" title="t">text</a>')
        == '<a href="https://example.org/a" rel="noopener noreferrer">text</a>'
    )


def test_pictures_are_removed_because_pack_media_are_named_by_hash() -> None:
    assert sanitise_html('<p><img src="https://example.org/a.png" alt="x">text</p>') == "<p>text</p>"


@pytest.mark.parametrize(
    "markdown",
    [
        "<script>alert(1)</script>",
        "Text <img src=x onerror=alert(1)> more",
        "[text](javascript:alert(1))",
        "[text](<javascript:alert(1)>)",
        "<javascript:alert(1)>",
        "![picture](javascript:alert(1))",
        '[text](https://example.org "title" onclick="alert(1)")',
    ],
)
def test_unsafe_markdown_gives_no_script_handler_or_unsafe_address(markdown: str) -> None:
    # HTML in the Markdown is shown as text, with its < and > escaped, so only the tags of the output are looked at.
    tags = re.findall(r"<[^>]*>", render_markdown(markdown))
    assert not [tag for tag in tags if re.match(r"</?(script|img)\b", tag, re.IGNORECASE)]
    assert not [tag for tag in tags if re.search(r"\son[a-z]+\s*=", tag, re.IGNORECASE)]
    assert not [tag for tag in tags if re.search(r"href=\"(?!https://)", tag)]


def test_raw_html_in_markdown_is_shown_as_text() -> None:
    assert render_markdown("<b>bold</b>") == "<p>&lt;b&gt;bold&lt;/b&gt;</p>\n"


def test_the_markdown_of_a_rule_card_becomes_html() -> None:
    markdown = "Use **geen** before a noun.\n\n- one\n- two\n\nSee [the rule](https://example.org/rule) and `code`."
    assert render_markdown(markdown) == (
        "<p>Use <strong>geen</strong> before a noun.</p>\n"
        "<ul>\n<li>one</li>\n<li>two</li>\n</ul>\n"
        '<p>See <a href="https://example.org/rule" rel="noopener noreferrer">the rule</a> and <code>code</code>.</p>\n'
    )


def test_headings_of_the_first_and_second_level_lose_their_tag() -> None:
    # A rule card sits under the headings of the page, so its own headings start at the third level.
    assert render_markdown("# Heading") == "Heading\n"
    assert render_markdown("### Heading") == "<h3>Heading</h3>\n"
