"""The rule card of a grammar point, served from the active pack version (story E15-004, the server half).

The fixture pack fx is built with the pack builder and loaded with the loader in catalogue_fixture_pack.py, as in
test_course_routes.py. The explanation and the reason for each rule are HTML that the pack builder rendered from
Markdown and cleaned with nh3 (decision record 0009). These tests check that the route sends that stored HTML as it is,
and does not render or clean anything again when the card is asked for.
"""

import statistics
import time
from collections.abc import Iterator
from contextlib import contextmanager
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

import pytest
from catalogue_fixture_pack import FIXTURE, Loaded
from fastapi.testclient import TestClient
from sqlalchemy import Engine, event, select, text
from sqlalchemy.orm import Session
from test_course_routes import BUDGET, edited_pack, load_built, matches_schema

from api_calls import client_for, sign_in, signed_in_client
from franca.catalogue import Explanation, GrammarPoint, Item, PackVersion, Rule

CARD = "/api/v1/courses/fx/rule-cards/fx:grammar:niet-geen"
RULE = "fx:grammar:niet-geen-rule"


@pytest.fixture
def course(engine: Engine) -> Loaded:
    """The built fixture pack, loaded and active."""
    return load_built(engine, FIXTURE)


@pytest.fixture
def client(database_path: Path, course: Loaded) -> TestClient:
    return signed_in_client(database_path)


def card_at(key: str) -> str:
    return f"/api/v1/courses/fx/rule-cards/{key}"


def the_rule(card: dict[str, Any]) -> dict[str, Any]:
    [rule] = card["rules"]
    assert isinstance(rule, dict)
    return rule


# --- the contract and access


def test_the_answer_fits_the_rule_card_schema(client: TestClient) -> None:
    answer = client.get(CARD)
    assert answer.status_code == 200, answer.text
    assert matches_schema(answer.json(), "RuleCard") == []


def test_the_rule_card_needs_a_signed_in_learner(database_path: Path, course: Loaded) -> None:
    answer = client_for(database_path).get(CARD)
    assert answer.status_code == 401
    assert "Fixture" not in answer.text


def test_a_language_with_no_course_is_answered_404(client: TestClient) -> None:
    assert client.get("/api/v1/courses/xx/rule-cards/xx:grammar:niet-geen").status_code == 404


def test_a_pack_version_that_is_not_active_is_not_served(engine: Engine, database_path: Path) -> None:
    load_built(engine, FIXTURE, activate=False)
    assert signed_in_client(database_path).get(CARD).status_code == 404


# --- keys that are not a grammar point of the active version


@pytest.mark.parametrize(
    "key",
    [
        "fx:grammar:not-in-the-pack",  # no item has this key
        "fx:grammar:imperfect",  # an item that the lesson names, with no grammar point in the pack
        "fx:lexeme:zakje",  # a word
        "fx:chunk:nodig-hebben",  # a chunk
        RULE,  # a rule, which is shown on its grammar point's card
        "fx:unit:a1-u05",  # a course node
    ],
)
def test_a_key_that_is_not_a_grammar_point_of_the_course_is_answered_404(client: TestClient, key: str) -> None:
    answer = client.get(card_at(key))
    assert answer.status_code == 404
    assert key not in answer.text


def add_version_with_a_grammar_point(engine: Engine, status: str) -> None:
    """Adds a second version of the fx pack beside the active one. It has a grammar point that the active version does
    not have, and an explanation of fx:grammar:niet-geen that differs from the active one. A retired version is made by
    activating it and then going back to the fixture version, as in a rollback."""
    with Session(engine) as session, session.begin():
        active = session.scalars(select(PackVersion).where(PackVersion.status == "active")).one()
        niet_geen = session.scalars(select(Item).where(Item.item_key == "fx:grammar:niet-geen")).one()
        version = PackVersion(
            pack_id=active.pack_id,
            version="0.2.0",
            content_sha256="1" * 64,
            signature=b"fixture",
            distribution="shareable",
            built_at="2026-12-01T09:00:00.000Z",
            imported_at="2026-12-01T09:00:00.000Z",
        )
        elsewhere = Item(pack_id=active.pack_id, item_key="fx:grammar:only-elsewhere", kind="grammar_point")
        session.add_all([version, elsewhere])
        session.flush()
        pv = version.pack_version_id
        title = {"title_tl": "Fixture point in another version", "title_en": "Fixture point in another version", "level": "a1"}
        session.add_all(
            [
                GrammarPoint(pack_version_id=pv, item_id=elsewhere.item_id, **title),
                GrammarPoint(pack_version_id=pv, item_id=niet_geen.item_id, **title),
            ]
        )
        session.flush()
        other_text = {"body_en_md": "Fixture text in another version.", "body_en_html": "<p>Fixture text in another version.</p>\n"}
        session.add_all(
            [
                Explanation(pack_version_id=pv, grammar_item_id=item_id, depth="short", section="concept", **other_text)
                for item_id in (elsewhere.item_id, niet_geen.item_id)
            ]
        )
        session.flush()
        later = "2026-12-01T10:00:00.000Z"
        if status == "retired":
            for changed, values in [
                (active, {"status": "retired", "retired_at": later}),
                (version, {"status": "active", "activated_at": later}),
                (version, {"status": "retired", "retired_at": later}),
                (active, {"status": "active", "retired_at": None}),
            ]:
                for name, value in values.items():
                    setattr(changed, name, value)
                session.flush()


@pytest.mark.parametrize("status", ["importing", "retired"])
def test_a_grammar_point_that_is_only_in_another_version_is_answered_404(engine: Engine, client: TestClient, status: str) -> None:
    add_version_with_a_grammar_point(engine, status)
    assert client.get(card_at("fx:grammar:only-elsewhere")).status_code == 404
    card = client.get(CARD)
    assert card.status_code == 200
    assert "another version" not in card.text


# --- the explanation at its three depths


def test_the_card_names_its_grammar_point_and_level(client: TestClient) -> None:
    card = client.get(CARD).json()
    assert card["grammar"] == {
        "key": "fx:grammar:niet-geen",
        "kind": "grammar_point",
        "label": {"tl": "Fixture niet of geen", "en": "Fixture not or no"},
    }
    assert card["level"] == "a1"


def test_the_explanation_has_the_markdown_and_the_html_the_pack_builder_made(client: TestClient) -> None:
    assert client.get(CARD).json()["explanations"] == [
        {
            "depth": "short",
            "section": "concept",
            "bodyEnMd": "Fixture explanation in **Markdown**.",
            "bodyTlMd": None,
            "bodyEnHtml": "<p>Fixture explanation in <strong>Markdown</strong>.</p>\n",
            "bodyTlHtml": None,
        },
        {
            "depth": "full",
            "section": "common_errors",
            "bodyEnMd": "Fixture list of common errors.",
            "bodyTlMd": "Fixture list in the target language.",
            "bodyEnHtml": "<p>Fixture list of common errors.</p>\n",
            "bodyTlHtml": "<p>Fixture list in the target language.</p>\n",
        },
    ]


def explanations_at_three_depths(point: Any) -> Any:
    """The fixture grammar point with sections at the three depths, given out of order."""
    point["explanations"] = [
        {"depth": "technical", "section": "how_it_works", "body_en_md": "Fixture technical text."},
        {"depth": "full", "section": "concept", "body_en_md": "Fixture full concept."},
        {"depth": "short", "section": "concept", "body_en_md": "Fixture short concept."},
        {"depth": "full", "section": "elements", "body_en_md": "Fixture full elements."},
        {"depth": "technical", "section": "concept", "body_en_md": "Fixture technical concept."},
    ]
    return point


def test_the_three_depths_are_in_one_answer_in_depth_and_section_order(engine: Engine, database_path: Path, tmp_path: Path) -> None:
    load_built(engine, edited_pack(tmp_path, "grammar/niet-geen.yaml", explanations_at_three_depths))
    card = signed_in_client(database_path).get(CARD).json()
    assert [(e["depth"], e["section"]) for e in card["explanations"]] == [
        ("short", "concept"),
        ("full", "concept"),
        ("full", "elements"),
        ("technical", "concept"),
        ("technical", "how_it_works"),
    ]
    assert card["explanations"][-1]["bodyEnHtml"] == "<p>Fixture technical text.</p>\n"


def test_the_default_depth_is_full_for_a_learner_who_is_not_enrolled(client: TestClient) -> None:
    assert client.get(CARD).json()["defaultDepth"] == "full"


def enrol(engine: Engine, learner_id: int, depth: str) -> None:
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO study_enrolment (learner_id, pack_id, variety_id, depth, started_at)"
                " SELECT :learner, pack_id, variety_id, :depth, '2026-12-01T08:00:00.000Z' FROM catalogue_variety WHERE code = 'fx-north'"
            ),
            {"learner": learner_id, "depth": depth},
        )


def test_the_default_depth_is_the_one_the_learner_chose_for_the_course(engine: Engine, database_path: Path, course: Loaded) -> None:
    owner = client_for(database_path)
    owner_id = sign_in(owner, database_path).learner_id
    learner = client_for(database_path)
    sign_in(learner, database_path, "learner@example.org")
    enrol(engine, owner_id, "technical")
    assert owner.get(CARD).json()["defaultDepth"] == "technical"
    assert learner.get(CARD).json()["defaultDepth"] == "full"


# --- the rules


def test_a_rule_has_its_type_title_and_reason(client: TestClient) -> None:
    rule = the_rule(client.get(CARD).json())
    assert (rule["key"], rule["type"]) == (RULE, "decision")
    assert rule["title"] == {"tl": "Fixture beslisregel", "en": "Fixture decision rule"}
    assert (rule["whyEnMd"], rule["whyEnHtml"]) == ("Fixture reason.", "<p>Fixture reason.</p>\n")


def test_the_steps_are_in_order_with_their_outcomes_and_next_steps(client: TestClient) -> None:
    assert the_rule(client.get(CARD).json())["steps"] == [
        {
            "key": f"{RULE}#ng-1",
            "position": 1,
            "question": {"en": "Is there a noun with no article or with een?", "tl": "Fixture vraag?"},
            "outcomes": [
                {"no": 1, "answer": {"en": "Yes", "tl": None}, "actionEn": "Use geen.", "nextStepKey": None},
                {"no": 2, "answer": {"en": "No", "tl": None}, "actionEn": "Go to the next question.", "nextStepKey": f"{RULE}#ng-2"},
            ],
        },
        {
            "key": f"{RULE}#ng-2",
            "position": 2,
            "question": {"en": "Fixture second question?", "tl": None},
            "outcomes": [{"no": 1, "answer": {"en": "Always", "tl": None}, "actionEn": "Use niet.", "nextStepKey": None}],
        },
    ]


def test_an_example_has_its_step_key_and_its_focus(client: TestClient) -> None:
    # The focus is the start and the end of geen, in code points of tl (story E03-008).
    assert the_rule(client.get(CARD).json())["examples"] == [
        {
            "no": 1,
            "tl": "Fixture example with geen.",
            "en": "Fixture example with no.",
            "stepKey": f"{RULE}#ng-1",
            "worked": True,
            "focus": [21, 25],
        }
    ]


def more_examples(point: Any) -> Any:
    """The fixture rule with a second example that names no step, is not worked and has no focus."""
    point["rules"][0]["examples"].append({"tl": "Fixture second example.", "en": "Fixture second example in English."})
    return point


def test_an_example_without_a_step_or_a_focus_has_neither(engine: Engine, database_path: Path, tmp_path: Path) -> None:
    load_built(engine, edited_pack(tmp_path, "grammar/niet-geen.yaml", more_examples))
    examples = the_rule(signed_in_client(database_path).get(CARD).json())["examples"]
    assert [(e["no"], e["stepKey"], e["worked"], e["focus"]) for e in examples] == [
        (1, f"{RULE}#ng-1", True, [21, 25]),
        (2, None, False, None),
    ]


def test_an_exception_has_its_word_note_and_example(client: TestClient) -> None:
    assert the_rule(client.get(CARD).json())["exceptions"] == [
        {"no": 1, "lexemeKey": "fx:lexeme:zakje", "noteEn": "Fixture exception note.", "exampleTl": "Fixture exception example."}
    ]


def test_the_fields_that_a_rule_leaves_out_are_null_or_empty(client: TestClient) -> None:
    rule = the_rule(client.get(card_at("fx:grammar:kofschip")).json())
    assert (rule["key"], rule["type"], rule["whyEnMd"], rule["whyEnHtml"]) == ("fx:grammar:kofschip-rule", "formation", None, None)
    assert (rule["examples"], rule["exceptions"]) == ([], [])
    assert rule["steps"][0]["outcomes"] == [
        {"no": 1, "answer": {"en": "Yes", "tl": None}, "actionEn": "Add the fixture ending.", "nextStepKey": None}
    ]


def test_a_grammar_point_without_rules_has_an_empty_list(client: TestClient) -> None:
    card = client.get(card_at("fx:grammar:article-indefinite")).json()
    assert card["rules"] == []
    assert [e["bodyEnHtml"] for e in card["explanations"]] == ["<p>Fixture explanation.</p>\n"]


def second_rule(point: Any) -> Any:
    """The fixture grammar point with a second rule, given before the first in the file."""
    point["rules"].insert(
        0,
        {
            "key": "fx:grammar:niet-geen-spelling",
            "type": "spelling",
            "title": {"tl": "Fixture spelregel", "en": "Fixture spelling rule"},
            "steps": [
                {
                    "id": "sp-1",
                    "question": {"en": "Fixture spelling question?"},
                    "outcomes": [{"answer": {"en": "Yes"}, "action_en": "Fixture."}],
                }
            ],
        },
    )
    return point


def test_the_rules_of_a_grammar_point_are_in_key_order(engine: Engine, database_path: Path, tmp_path: Path) -> None:
    # The tables keep no order for the rules of a grammar point, so they are given in key order.
    load_built(engine, edited_pack(tmp_path, "grammar/niet-geen.yaml", second_rule))
    card = signed_in_client(database_path).get(CARD).json()
    assert [rule["key"] for rule in card["rules"]] == [RULE, "fx:grammar:niet-geen-spelling"]
    assert [step["key"] for step in card["rules"][1]["steps"]] == ["fx:grammar:niet-geen-spelling#sp-1"]


# --- the HTML is the stored HTML from the pack


class Elements(HTMLParser):
    """The elements and attributes in a piece of HTML."""

    def __init__(self) -> None:
        super().__init__()
        self.found: list[tuple[str, list[tuple[str, str | None]]]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.found.append((tag, attrs))


def elements(html: str) -> list[tuple[str, list[tuple[str, str | None]]]]:
    parser = Elements()
    parser.feed(html)
    return parser.found


def unsafe_markdown(point: Any) -> Any:
    """The fixture grammar point with HTML in its Markdown that the pack builder removes."""
    point["explanations"][0]["body_en_md"] = "Fixture <script>alert(1)</script> text with [a link](javascript:alert(1))."
    point["rules"][0]["why_en_md"] = "Fixture <img src=x onerror=alert(1)> reason."
    return point


def test_html_in_the_markdown_is_on_the_card_as_the_pack_builder_cleaned_it(engine: Engine, database_path: Path, tmp_path: Path) -> None:
    load_built(engine, edited_pack(tmp_path, "grammar/niet-geen.yaml", unsafe_markdown))
    card = signed_in_client(database_path).get(CARD).json()
    explanation = card["explanations"][0]
    reason = the_rule(card)["whyEnHtml"]
    # The script, the picture and the link are text in a paragraph, with no element or attribute of their own.
    assert elements(explanation["bodyEnHtml"]) == [("p", [])]
    assert elements(reason) == [("p", [])]
    assert explanation["bodyEnMd"].startswith("Fixture <script>")
    with Session(engine) as session:
        stored = session.scalars(select(Explanation).where(Explanation.depth == "short", Explanation.section == "concept")).all()
        rule = session.scalars(select(Rule).where(Rule.title_en == "Fixture decision rule")).one()
    assert explanation["bodyEnHtml"] in {row.body_en_html for row in stored}
    assert reason == rule.why_en_html


def test_the_html_fields_are_the_stored_html_sent_as_it_is(engine: Engine, database_path: Path) -> None:
    # The stored HTML differs from what its Markdown would render to, so a route that rendered the Markdown again, or
    # cleaned the HTML again, would send something else.
    stored_explanation = '<p>Stored <em>explanation</em> HTML.</p>\n<ol start="3">\n<li>kept</li>\n</ol>\n'
    stored_reason = '<p>Stored reason with <a href="https://example.org/" rel="noopener noreferrer">a link</a>.</p>\n'
    load_built(engine, FIXTURE, activate=False)
    with engine.begin() as connection:
        connection.execute(
            text(
                "UPDATE catalogue_explanation_v SET body_en_html = :html WHERE depth = 'short' AND section = 'concept' AND body_en_md LIKE '%Markdown%'"
            ),
            {"html": stored_explanation},
        )
        connection.execute(text("UPDATE catalogue_rule_v SET why_en_html = :html WHERE why_en_md IS NOT NULL"), {"html": stored_reason})
        connection.execute(text("UPDATE catalogue_pack_version SET status = 'active', activated_at = '2026-12-01T08:00:00.000Z'"))
    card = signed_in_client(database_path).get(CARD).json()
    assert card["explanations"][0]["bodyEnHtml"] == stored_explanation
    assert card["explanations"][0]["bodyEnMd"] == "Fixture explanation in **Markdown**."
    assert the_rule(card)["whyEnHtml"] == stored_reason


# --- the time budget


def test_the_rule_card_is_answered_within_the_time_budget(client: TestClient) -> None:
    # The median of several requests, after one to warm up, as in test_course_routes.py.
    assert client.get(CARD).status_code == 200
    times = []
    for _ in range(7):
        start = time.perf_counter()
        client.get(CARD)
        times.append(time.perf_counter() - start)
    assert statistics.median(times) < BUDGET, f"median {statistics.median(times) * 1000:.1f} ms"


@contextmanager
def statements() -> Iterator[list[str]]:
    """The SQL statements that any engine runs inside the block."""
    found: list[str] = []

    def note(_connection: Any, _cursor: Any, statement: str, *_args: Any) -> None:
        found.append(statement)

    event.listen(Engine, "before_cursor_execute", note)
    try:
        yield found
    finally:
        event.remove(Engine, "before_cursor_execute", note)


def statements_for(client: TestClient, path: str) -> int:
    assert client.get(path).status_code == 200
    with statements() as found:
        assert client.get(path).status_code == 200
    return len(found)


def test_the_number_of_queries_does_not_grow_with_the_rules_of_the_card(engine: Engine, database_path: Path, tmp_path: Path) -> None:
    # fx:grammar:kofschip has one rule with one step. With second_rule, fx:grammar:niet-geen has two rules and three
    # steps. Both cards are read with the same number of statements.
    load_built(engine, edited_pack(tmp_path, "grammar/niet-geen.yaml", second_rule))
    client = signed_in_client(database_path)
    assert statements_for(client, CARD) == statements_for(client, card_at("fx:grammar:kofschip"))
