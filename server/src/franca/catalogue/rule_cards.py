"""Rendering of the Markdown in a pack to sanitised HTML, when the pack is built (story E03-002).

The Markdown of rule cards (the explanation sections and the reason for a rule) is rendered once, by the pack builder,
so that the client needs no Markdown parser. There are two steps:

1. markdown-it-py renders the text as CommonMark, with raw HTML switched off, so that HTML in the Markdown is shown as
   text. markdown-it-py also refuses links to javascript:, vbscript:, file: and most data: addresses.
2. nh3 cleans the HTML with a short list of allowed elements and attributes. Scripts and styles are removed with their
   content, event handlers and other attributes are removed, and a link keeps its address only when it is an https
   address. Links get rel="noopener noreferrer".

The second step does not rely on the first, so the HTML is safe even if the Markdown settings change. The HTML has no
style attributes and no event handlers, so it can be shown under the content security policy of the app, which is in
infra/caddy/Caddyfile.

A picture in the Markdown is rendered as its alt text, because a pack names its media files by their SHA-256, not by an
address. Headings are moved down two levels (# becomes h3, and #### and lower become h6), because a rule card is shown
under the headings of the page.
"""

from __future__ import annotations

from collections.abc import Sequence
from functools import cache

import nh3
from markdown_it import MarkdownIt
from markdown_it.common.utils import escapeHtml
from markdown_it.renderer import RendererProtocol
from markdown_it.rules_core import StateCore
from markdown_it.token import Token
from markdown_it.utils import EnvType, OptionsDict

ALLOWED_TAGS = frozenset({"p", "br", "em", "strong", "code", "pre", "blockquote", "ul", "ol", "li", "a", "hr", "h3", "h4", "h5", "h6"})
# "*" stands for the attributes allowed on any element. It is empty, so that nh3's default (lang and title) is not used.
ALLOWED_ATTRIBUTES = {"*": frozenset[str](), "a": frozenset({"href"}), "ol": frozenset({"start"})}
ALLOWED_URL_SCHEMES = frozenset({"https"})
HEADING_LEVELS_BELOW_THE_PAGE = 2
LOWEST_HEADING_LEVEL = 6


def move_headings_down(state: StateCore) -> None:
    """A markdown-it core rule that moves each heading down two levels, to h6 at the lowest."""
    for token in state.tokens:
        if token.type in ("heading_open", "heading_close"):
            level = min(int(token.tag[1:]) + HEADING_LEVELS_BELOW_THE_PAGE, LOWEST_HEADING_LEVEL)
            token.tag = f"h{level}"


def picture_as_alt_text(self: RendererProtocol, tokens: Sequence[Token], idx: int, options: OptionsDict, env: EnvType) -> str:
    """A markdown-it render rule that writes a picture as its alt text, escaped."""
    children = tokens[idx].children or []
    return escapeHtml("".join(child.content for child in children if child.type in ("text", "code_inline")))


@cache
def markdown_renderer() -> MarkdownIt:
    renderer = MarkdownIt("commonmark", {"html": False})
    renderer.core.ruler.push("move_headings_down", move_headings_down)
    renderer.add_render_rule("image", picture_as_alt_text)
    return renderer


def only_a_number_as_list_start(element: str, attribute: str, value: str) -> str | None:
    """An nh3 attribute filter. The start of an ordered list is kept when it is a number, and removed otherwise."""
    if element == "ol" and attribute == "start":
        return value if value.isascii() and value.isdigit() else None
    return value


@cache
def cleaner() -> nh3.Cleaner:
    return nh3.Cleaner(
        tags=ALLOWED_TAGS,
        attributes=ALLOWED_ATTRIBUTES,
        attribute_filter=only_a_number_as_list_start,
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
