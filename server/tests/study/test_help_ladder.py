"""Story E07-003: the feedback ladder of a lesson run, on the server, in the three-rung form of the owner's decision of
11 November (whole-app review, story E07-008).

User story: as a learner, I want a prompt, then a hint, then the answer with a rule, so that I try to fix it myself first.

The ladder has three rungs. Rung 1 is the tip that names a step of the rule, and rung 2 is Stap voor stap with the
steps of the rule for this exercise. Rung 3 is the answer. Each rung of an activity with a grammar point has the key of
its rule card. getHelp gives the content of a rung and saves nothing. The device sends the highest rung the learner opened with the next answer, and
submitAttempt saves it as study_attempt.help_rung and gives the next rung in the ladder of the result.

Acceptance criteria and the tests that show them:

- Three steps: test_the_ladder_goes_up_one_rung_after_a_wrong_answer, test_the_hint_names_the_first_step_on_the_path,
  test_after_a_wrong_answer_the_hint_names_the_step_that_went_wrong, test_step_by_step_has_the_steps_on_the_path,
  test_the_answer_rung_has_the_answer_and_the_rule_card, test_a_rung_that_the_gap_does_not_have_is_skipped and
  test_the_learner_can_go_straight_to_the_answer_rung.
- Links to the rule card: grammarKey (for getRuleCard) in test_the_hint_names_the_first_step_on_the_path,
  test_step_by_step_has_the_steps_on_the_path and test_the_answer_rung_has_the_answer_and_the_rule_card, and
  test_the_rule_card_can_be_opened_from_each_rung.
- Ladder state saved per attempt: test_a_right_answer_is_graded_by_its_rung,
  test_a_resumed_run_comes_back_at_the_saved_rung and test_nothing_is_saved_when_help_is_asked_for.

Other tests show that another learner cannot ask for help in the learner's run
(test_another_learner_cannot_ask_for_help_in_the_run) and that there is nothing of the answer in rungs 1 and 2
(test_the_answer_is_in_no_rung_before_the_answer_rung). Help that an activity does not have is answered with 404
(test_help_that_the_activity_does_not_have_is_answered_with_404).

The fixture lesson has three activities with a ladder. fill-gap is a cloze with the rule fx:grammar:niet-geen-rule and
the rungs 1, 2 and 3. choose-sentence is a choice with the rungs 1 and 3. recall-word is a recall card with the rungs 1
and 3. The server has no checker rules of its own until the pack importer keeps the pack file, so in these tests the app
is given the checker rules of the fixture's grammar files.
"""

import uuid
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
import yaml
from catalogue_fixture_pack import FIXTURE, load_pack
from hidden_answers import hidden_answers, leaks
from sqlalchemy import Engine, text
from sqlalchemy.orm import Session

from api_calls import LEARNER_EMAIL, client_for, sign_in
from conftest import FrancaTestClient
from franca.checking import CheckerRule, checker_rules

LESSON_KEY = "fx:lesson:a1-u05-l03"
START = f"/api/v1/courses/fx/lessons/{LESSON_KEY}/runs"
RUN = "3c4d5e6f-7a8b-4c9d-8e0f-1a2b3c4d5e6f"
# The run UUID that another device of the learner sends to start the lesson. The unfinished run is resumed in its place.
OTHER_DEVICE_RUN = "4d5e6f7a-8b9c-4d0e-9f1a-2b3c4d5e6f7a"
NIET_GEEN = "fx:grammar:niet-geen"
RULE_KEY = "fx:grammar:niet-geen-rule"
FIRST_STEP = f"{RULE_KEY}#ng-1"
SECOND_STEP = f"{RULE_KEY}#ng-2"
WRONG = "fixture wrong answer"
LESSON_FILE = FIXTURE / "course/u05-l03.lesson.yaml"


def giveaways() -> dict[str, set[str]]:
    """What would give the answers of the fixture lesson away, read from the pack files: for a card that hides a word,
    its accepted answers and its word's item key, lemma, forms, picture description and recording (hidden_answers), and
    for a choice the text of its right options."""
    found = hidden_answers()
    for card in yaml.safe_load(LESSON_FILE.read_text(encoding="utf-8"))["activities"]:
        right = {option["tl"] for option in card.get("options", []) if option.get("correct")}
        if right:
            found[card["id"]] = right
    return found


def fixture_rules(language: str, version: str) -> Mapping[str, tuple[CheckerRule, ...]]:
    """The checker rules of the fixture's grammar files, by grammar point key."""
    found = {}
    for path in sorted((FIXTURE / "grammar").glob("*.yaml")):
        grammar = yaml.safe_load(path.read_text(encoding="utf-8"))
        found[grammar["key"]] = checker_rules(grammar)
    return found


def rules_on_the_second_step(language: str, version: str) -> Mapping[str, tuple[CheckerRule, ...]]:
    """The fixture's checker rules, with the rule that "wrong" meets moved to the second step of the decision rule, so
    that the step that went wrong is not the first step on the gap's path."""
    found = {}
    for path in sorted((FIXTURE / "grammar").glob("*.yaml")):
        grammar = yaml.safe_load(path.read_text(encoding="utf-8"))
        for rule in grammar.get("checker_rules", []):
            rule["step"] = "ng-2"
        found[grammar["key"]] = checker_rules(grammar)
    return found


@dataclass
class Learner:
    """A signed-in learner with a client, enrolled in the fixture course, with a run of the fixture lesson."""

    client: FrancaTestClient
    learner_id: int

    def start(self, run: str = RUN) -> Any:
        body = {"runUuid": run, "mode": "learn", "deviceKind": "desktop", "startedAt": "2026-12-01T09:00:00.000Z"}
        return self.client.post(START, json=body)

    def help(self, rung: int, activity_id: str = "fill-gap", slot: int | None = None, run: str = RUN) -> Any:
        query = "" if slot is None else f"?slot={slot}"
        return self.client.get(f"/api/v1/lesson-runs/{run}/activities/{activity_id}/help/{rung}{query}")

    def answer(self, text_given: str = "fixture answer", *, help_rung: int = 0, activity_id: str = "fill-gap", **fields: Any) -> Any:
        body: dict[str, Any] = {
            "attemptUuid": str(uuid.uuid4()),
            "activityId": activity_id,
            "answers": [{"slot": 0, "text": text_given}],
            "inputMode": "typed",
            "helpRung": help_rung,
            "steps": [],
            "startedAt": "2026-12-01T09:07:00.000Z",
            "answeredAt": "2026-12-01T09:07:12.000Z",
        }
        response = self.client.post(f"/api/v1/lesson-runs/{RUN}/attempts", json=body | fields)
        assert response.status_code == 200, response.text
        return response.json()

    def activity(self, activity_id: str = "fill-gap") -> dict[str, Any]:
        run = self.client.get(f"/api/v1/lesson-runs/{RUN}").json()
        return next(state for state in run["activities"] if state["activityId"] == activity_id)


def enrol(engine: Engine, learner_id: int, variety: str) -> None:
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO study_enrolment (learner_id, pack_id, variety_id, started_at) SELECT :learner, pack_id, variety_id,"
                " '2026-12-01T08:00:00.000Z' FROM catalogue_variety WHERE code = :variety"
            ),
            {"learner": learner_id, "variety": variety},
        )


def count(engine: Engine, sql: str) -> int:
    with engine.connect() as connection:
        return int(connection.execute(text(sql)).scalar_one())


@pytest.fixture
def course(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        load_pack(session, FIXTURE)


@pytest.fixture
def make_learner(database_path: Path, engine: Engine, course: None) -> Callable[..., Learner]:
    def make(
        email: str = "owner@example.org",
        variety: str = "fx-north",
        rules: Callable[[str, str], Mapping[str, tuple[CheckerRule, ...]]] = fixture_rules,
    ) -> Learner:
        client = client_for(database_path)
        client.app.state.checker_rules = rules  # type: ignore[attr-defined]
        signed_in = sign_in(client, database_path, email)
        enrol(engine, signed_in.learner_id, variety)
        learner = Learner(client, signed_in.learner_id)
        assert learner.start().status_code == 201
        return learner

    return make


@pytest.fixture
def learner(make_learner: Callable[..., Learner]) -> Learner:
    return make_learner()


# --- the content of each rung


def test_the_hint_names_the_first_step_on_the_path(learner: Learner) -> None:
    answer = learner.help(1)

    assert answer.status_code == 200, answer.text
    assert answer.json() == {
        "slot": 0,
        "rung": 1,
        "content": {"kind": "hint", "text": {"en": "Fixture hint.", "tl": None}, "stepKey": FIRST_STEP, "grammarKey": NIET_GEEN},
    }


def test_after_a_wrong_answer_the_hint_names_the_step_that_went_wrong(make_learner: Callable[..., Learner]) -> None:
    learner = make_learner(rules=rules_on_the_second_step)
    result = learner.answer(WRONG)
    assert [finding["stepKey"] for finding in result["feedback"]] == [SECOND_STEP]

    hint = learner.help(1).json()

    assert hint["content"] == {
        "kind": "hint",
        "text": {"en": "Fixture second question?", "tl": None},
        "stepKey": SECOND_STEP,
        "grammarKey": NIET_GEEN,
    }


def test_after_a_right_answer_the_hint_is_the_pack_hint(make_learner: Callable[..., Learner]) -> None:
    learner = make_learner(rules=rules_on_the_second_step)
    learner.answer(WRONG)
    learner.answer("fixture answer")

    assert learner.help(1).json()["content"]["stepKey"] == FIRST_STEP


def test_step_by_step_has_the_steps_on_the_path(learner: Learner) -> None:
    answer = learner.help(2)

    assert answer.status_code == 200, answer.text
    assert answer.json() == {
        "slot": 0,
        "rung": 2,
        "content": {
            "kind": "steps",
            "rule": {"key": RULE_KEY, "kind": "rule", "label": {"tl": "Fixture beslisregel", "en": "Fixture decision rule"}},
            "steps": [
                {
                    "key": FIRST_STEP,
                    "question": {"en": "Is there a noun with no article or with een?", "tl": "Fixture vraag?"},
                    "outcomes": [{"no": 1, "answer": {"en": "Yes", "tl": None}}, {"no": 2, "answer": {"en": "No", "tl": None}}],
                    "expectedOutcomeNo": 1,
                }
            ],
            "grammarKey": NIET_GEEN,
        },
    }


@pytest.mark.parametrize(("variety", "also"), [("fx-north", ["fixture northern answer"]), ("fx-south", [])])
def test_the_answer_rung_has_the_answer_and_the_rule_card(make_learner: Callable[..., Learner], variety: str, also: list[str]) -> None:
    learner = make_learner(variety=variety)

    answer = learner.help(3)

    assert answer.status_code == 200, answer.text
    assert answer.json() == {
        "slot": 0,
        "rung": 3,
        "content": {
            "kind": "answer",
            "answer": "fixture answer",
            "alsoAccepted": also,
            "note": {"en": "Fixture note on the answer.", "tl": None},
            "grammarKey": NIET_GEEN,
            "ruleKey": RULE_KEY,
        },
    }


@pytest.mark.parametrize("rung", [1, 2, 3])
def test_the_rule_card_can_be_opened_from_each_rung(learner: Learner, rung: int) -> None:
    grammar_key = learner.help(rung).json()["content"]["grammarKey"]

    assert grammar_key == NIET_GEEN
    assert learner.client.get(f"/api/v1/courses/fx/rule-cards/{grammar_key}").status_code == 200


def test_a_choice_has_its_hint_and_its_right_option_as_the_answer(learner: Learner) -> None:
    hint = learner.help(1, "choose-sentence").json()
    answer = learner.help(3, "choose-sentence").json()

    assert hint["content"] == {
        "kind": "hint",
        "text": {"en": "Fixture hint for the choice.", "tl": None},
        "stepKey": None,
        "grammarKey": None,
    }
    assert answer["content"] == {
        "kind": "answer",
        "answer": "Fixture option one.",
        "alsoAccepted": [],
        "note": {"en": "Fixture note on the choice.", "tl": None},
        "grammarKey": None,
        "ruleKey": None,
    }


def test_the_word_of_a_recall_card_is_given_at_the_answer_rung(learner: Learner) -> None:
    hint = learner.help(1, "recall-word").json()
    answer = learner.help(3, "recall-word").json()

    assert hint["content"] == {
        "kind": "hint",
        "text": {"en": "Fixture hint for the word.", "tl": None},
        "stepKey": None,
        "grammarKey": None,
    }
    assert (answer["content"]["answer"], answer["content"]["grammarKey"], answer["content"]["ruleKey"]) == ("fixture word", None, None)


# --- the order of the rungs


def test_the_ladder_goes_up_one_rung_after_a_wrong_answer(learner: Learner) -> None:
    kinds = {1: "hint", 2: "steps", 3: "answer"}
    rung = 0
    for expected_next in (1, 2, 3):
        result = learner.answer(WRONG, help_rung=rung)
        assert result["ladder"] == {"rung": rung, "next": expected_next}
        assert learner.activity()["done"] is False
        assert learner.help(expected_next).json()["content"]["kind"] == kinds[expected_next]
        rung = expected_next

    last = learner.answer(WRONG, help_rung=3)

    assert last["ladder"] == {"rung": 3, "next": None}
    assert last["slots"][0]["expected"] == "fixture answer"
    assert learner.activity()["done"] is True


def test_a_rung_that_the_gap_does_not_have_is_skipped(learner: Learner) -> None:
    first = learner.answer(WRONG, activity_id="recall-word")
    after_hint = learner.answer(WRONG, help_rung=1, activity_id="recall-word")

    assert first["ladder"] == {"rung": 0, "next": 1}
    assert after_hint["ladder"] == {"rung": 1, "next": 3}


def test_the_learner_can_go_straight_to_the_answer_rung(learner: Learner) -> None:
    assert learner.help(3).status_code == 200

    result = learner.answer("fixture answer", help_rung=3)

    assert result["ladder"] == {"rung": 3, "next": None}
    assert {(card["grade"], card["gradeSource"]) for card in result["scheduled"]} == {(1, "auto")}
    assert learner.activity()["done"] is True


# --- the rung saved with the answer


@pytest.mark.parametrize(
    ("rung", "grade", "source"),
    [(0, 4, "auto"), (1, 2, "auto"), (2, 2, "step_by_step"), (3, 1, "auto")],
)
def test_a_right_answer_is_graded_by_its_rung(learner: Learner, engine: Engine, rung: int, grade: int, source: str) -> None:
    result = learner.answer("fixture answer", help_rung=rung)

    assert result["verdict"] == "correct"
    assert result["ladder"] == {"rung": rung, "next": None}
    assert result["scheduled"]
    assert {(card["grade"], card["gradeSource"]) for card in result["scheduled"]} == {(grade, source)}
    assert {card["gradeChangeable"] for card in result["scheduled"]} == {source != "step_by_step"}
    assert count(engine, "SELECT help_rung FROM study_attempt") == rung
    assert learner.activity()["helpRung"] == rung


def test_a_resumed_run_comes_back_at_the_saved_rung(learner: Learner) -> None:
    learner.answer(WRONG, help_rung=2)

    resumed = learner.start(OTHER_DEVICE_RUN)

    assert resumed.status_code == 200
    assert resumed.json()["runUuid"] == RUN
    state = next(state for state in resumed.json()["activities"] if state["activityId"] == "fill-gap")
    assert (state["helpRung"], state["verdict"], state["done"]) == (2, "wrong", False)
    assert resumed.json()["currentActivityId"] == "listen-fixture"
    assert learner.activity() == state


def test_nothing_is_saved_when_help_is_asked_for(learner: Learner, engine: Engine) -> None:
    for rung in (1, 2, 3):
        assert learner.help(rung).status_code == 200

    assert count(engine, "SELECT count(*) FROM study_attempt") == 0
    assert count(engine, "SELECT count(*) FROM study_activity_completion") == 0


# --- who can ask, and what is kept back


def test_another_learner_cannot_ask_for_help_in_the_run(
    learner: Learner, make_learner: Callable[..., Learner], database_path: Path
) -> None:
    learner.answer(WRONG)
    other = client_for(database_path)
    sign_in(other, database_path, LEARNER_EMAIL)
    not_theirs = Learner(other, 0)
    no_run = Learner(learner.client, learner.learner_id)

    for rung in (1, 2, 3):
        refused = not_theirs.help(rung)
        missing = no_run.help(rung, run="9d8c7b6a-5f4e-4d3c-8b2a-1f0e9d8c7b6a")
        assert refused.status_code == 404
        assert refused.json() == missing.json()


@pytest.mark.parametrize("answered", [False, True])
@pytest.mark.parametrize(("activity_id", "rungs"), [("fill-gap", (1, 2)), ("choose-sentence", (1,)), ("recall-word", (1,))])
def test_the_answer_is_in_no_rung_before_the_answer_rung(
    learner: Learner, activity_id: str, rungs: tuple[int, ...], answered: bool
) -> None:
    hidden = giveaways()
    assert {"fill-gap", "choose-sentence", "recall-word"} <= hidden.keys()
    if answered:
        fields = {"answers": [], "choices": [1], "inputMode": "tapped"} if activity_id == "choose-sentence" else {}
        learner.answer(WRONG, activity_id=activity_id, **fields)

    for rung in rungs:
        answer = learner.help(rung, activity_id)
        assert answer.status_code == 200, answer.text
        assert leaks(answer.json(), hidden) == []


@pytest.mark.parametrize(
    ("activity_id", "rung", "slot"),
    [
        ("fill-gap", 1, 1),
        ("choose-sentence", 1, 1),
        ("recall-word", 2, 0),
        ("choose-sentence", 2, 0),
        ("rule-card", 1, 0),
        ("listen-fixture", 3, 0),
        ("market-role-play", 3, 0),
        ("no-such-activity", 1, 0),
    ],
)
def test_help_that_the_activity_does_not_have_is_answered_with_404(learner: Learner, activity_id: str, rung: int, slot: int) -> None:
    assert learner.help(rung, activity_id, slot).status_code == 404
