"""Rendering of the Markdown in a pack to sanitised HTML, when the pack is built (story E03-002).

The Markdown of rule cards (the explanation sections and the reason for a rule) is rendered once, by the pack builder,
so that the client needs no Markdown parser. There are two steps:

1. markdown-it-py renders the text as CommonMark, with raw HTML switched off, so that HTML in the Markdown is shown as
   text. markdown-it-py also refuses links to javascript:, vbscript:, file: and most data: addresses.
2. nh3 cleans the HTML with a short list of allowed elements and attributes. Scripts and styles are removed with their
   content, event handlers and other attributes are removed, and a link keeps its address only when it is an https
   address. Links get rel="noopener noreferrer".

The second step does not rely on the first, so the HTML is safe even if the Markdown settings change. Pictures are not
allowed, because a pack names its media files by their SHA-256, not by an address. Headings start at the third level,
because a rule card is shown under the headings of the page.
"""

from __future__ import annotations

from functools import cache

import nh3
from markdown_it import MarkdownIt

ALLOWED_TAGS = frozenset({"p", "br", "em", "strong", "code", "pre", "blockquote", "ul", "ol", "li", "a", "hr", "h3", "h4", "h5", "h6"})
# "*" stands for the attributes allowed on any element. It is empty, so that nh3's default (lang and title) is not used.
ALLOWED_ATTRIBUTES = {"*": frozenset[str](), "a": frozenset({"href"}), "ol": frozenset({"start"})}
ALLOWED_URL_SCHEMES = frozenset({"https"})


@cache
def markdown_renderer() -> MarkdownIt:
    return MarkdownIt("commonmark", {"html": False})


@cache
def cleaner() -> nh3.Cleaner:
    return nh3.Cleaner(
        tags=ALLOWED_TAGS,
        attributes=ALLOWED_ATTRIBUTES,
        url_schemes=ALLOWED_URL_SCHEMES,
        url_relative="deny",
        link_rel="noopener noreferrer",
        strip_comments=True,
    )


def sanitise_html(html: str) -> str:
    """HTML with the elements, attributes and addresses that the module docstring does not allow removed."""
    return cleaner().clean(html)


def render_markdown(markdown: str) -> str:
    """Markdown from a pack as sanitised HTML."""
    return sanitise_html(markdown_renderer().render(markdown))
