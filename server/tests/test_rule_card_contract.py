"""The rule card in the API contract sends HTML that the pack builder sanitised (decision record 0009).

The explanation sections and the reason for a rule are rendered from Markdown to HTML by the pack builder (story
E03-002) and cleaned with nh3, so the client has no Markdown parser. The HTML fields were added beside the Markdown
fields, which are kept and deprecated until the API next changes version, so the change is not breaking. These tests
fail when an HTML field is missing or optional, when a Markdown field is not deprecated, when the description of an
HTML field stops naming what nh3 allows, and when an example has HTML that the pack builder would remove.
"""

from html.parser import HTMLParser
from typing import Any
from urllib.parse import urlsplit

import pytest

from franca.api import create_app
from franca.api.catalogue import RULE_CARD_HTML_ATTRIBUTES, RULE_CARD_HTML_TAGS, RULE_CARD_URL_SCHEMES

SPEC = create_app().openapi()
SCHEMAS: dict[str, Any] = SPEC["components"]["schemas"]

# (schema, field, required): the fields with rule-card HTML.
HTML_FIELDS = [("Explanation", "bodyEnHtml", True), ("Explanation", "bodyTlHtml", False), ("Rule", "whyEnHtml", False)]
# (schema, field): the Markdown fields from the M1 freeze (decision record 0004), kept and deprecated.
MARKDOWN_FIELDS = [("Explanation", "bodyEnMd"), ("Explanation", "bodyTlMd"), ("Rule", "whyEnMd")]


def property_names(node: Any) -> list[str]:
    """The names of the properties anywhere in a part of the API description."""
    if isinstance(node, list):
        return [name for value in node for name in property_names(value)]
    if not isinstance(node, dict):
        return []
    names = list(node.get("properties", {}))
    return names + [name for value in node.values() for name in property_names(value)]


class Elements(HTMLParser):
    """The elements, attributes and link addresses in a piece of HTML."""

    def __init__(self) -> None:
        super().__init__()
        self.tags: set[str] = set()
        self.attributes: set[tuple[str, str]] = set()
        self.urls: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.tags.add(tag)
        for name, value in attrs:
            self.attributes.add((tag, name))
            if name == "href" and value is not None:
                self.urls.append(value)


def example_html() -> list[str]:
    """The HTML in the examples of the rule card."""
    found = []
    for card in SCHEMAS["RuleCard"]["examples"]:
        for explanation in card["explanations"]:
            found += [explanation["bodyEnHtml"], explanation["bodyTlHtml"]]
        found += [rule["whyEnHtml"] for rule in card["rules"]]
    return [html for html in found if html is not None]


def test_the_only_markdown_fields_are_the_deprecated_rule_card_fields() -> None:
    markdown = sorted(name for name in property_names(SCHEMAS) if name.endswith("Md"))
    assert markdown == sorted(field for _, field in MARKDOWN_FIELDS)


@pytest.mark.parametrize(("schema", "field"), MARKDOWN_FIELDS)
def test_the_markdown_fields_are_kept_and_deprecated(schema: str, field: str) -> None:
    # Taking a required field out of an answer is a breaking change, so the fields stay until the next API version.
    assert field in SCHEMAS[schema]["required"]
    assert SCHEMAS[schema]["properties"][field]["deprecated"] is True
    description = SCHEMAS[schema]["properties"][field]["description"]
    assert "Markdown source" in description
    assert "compatibility" in description
    assert "next changes version" in description
    assert field.removesuffix("Md") + "Html" in description


@pytest.mark.parametrize(("schema", "field", "required"), HTML_FIELDS)
def test_the_rule_card_text_is_html(schema: str, field: str, required: bool) -> None:
    assert field in SCHEMAS[schema]["properties"]
    assert field in SCHEMAS[schema]["required"]
    nullable = {"type": "null"} in SCHEMAS[schema]["properties"][field].get("anyOf", [])
    assert nullable is not required


@pytest.mark.parametrize(("schema", "field", "required"), HTML_FIELDS)
def test_the_description_names_what_the_sanitiser_allows(schema: str, field: str, required: bool) -> None:
    description = SCHEMAS[schema]["properties"][field]["description"]
    assert "nh3" in description
    assert "pack builder" in description
    for tag in RULE_CARD_HTML_TAGS:
        assert f"<{tag}>" in description
    for tag, names in RULE_CARD_HTML_ATTRIBUTES.items():
        for name in names:
            assert f"{name} on <{tag}>" in description
    for scheme in RULE_CARD_URL_SCHEMES:
        assert f"{scheme}:" in description


def test_the_route_says_that_the_html_is_sanitised_when_the_pack_is_built() -> None:
    description = SPEC["paths"]["/api/v1/courses/{language}/rule-cards/{grammarKey}"]["get"]["description"]
    assert "sanitised HTML" in description
    assert "nh3" in description


def test_the_examples_use_only_what_the_sanitiser_allows() -> None:
    html = example_html()
    assert html
    for piece in html:
        elements = Elements()
        elements.feed(piece)
        assert elements.tags <= set(RULE_CARD_HTML_TAGS), piece
        allowed = {(tag, name) for tag, names in RULE_CARD_HTML_ATTRIBUTES.items() for name in names}
        assert elements.attributes <= allowed, piece
        assert {urlsplit(url).scheme for url in elements.urls} <= set(RULE_CARD_URL_SCHEMES), piece


def test_the_lists_match_the_pack_builder() -> None:
    # The pack builder comes with story E03-002. Until it is merged, this test is skipped.
    rule_cards = pytest.importorskip("franca.catalogue.rule_cards")
    assert set(RULE_CARD_HTML_TAGS) == rule_cards.ALLOWED_TAGS
    assert {tag: frozenset(names) for tag, names in RULE_CARD_HTML_ATTRIBUTES.items()} == {
        tag: names for tag, names in rule_cards.ALLOWED_ATTRIBUTES.items() if names
    }
    assert set(RULE_CARD_URL_SCHEMES) == rule_cards.ALLOWED_URL_SCHEMES


def test_the_examples_come_through_the_sanitiser_unchanged() -> None:
    rule_cards = pytest.importorskip("franca.catalogue.rule_cards")
    for piece in example_html():
        assert rule_cards.sanitise_html(piece) == piece
