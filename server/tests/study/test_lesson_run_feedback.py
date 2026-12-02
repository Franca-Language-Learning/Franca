"""Story E07-002: the error classes of lesson-run answers, as feedback and as rows of checking_feedback.

User story: as a learner, I want errors named by type, so that I know what kind of mistake I made.

The tests here show that submitAttempt gives the errors that franca.checking names (tests/checking/test_error_classes.py
has the classes themselves) in the feedback of the result, as the contract describes (Feedback in
contracts/openapi.yaml), and writes them as rows of checking_feedback:

- a wrong answer has its error type, span and message, and a pack rule its rule and step:
  test_a_wrong_answer_has_feedback_with_its_error_type and test_a_pack_rule_gives_its_rule_and_step;
- a wrong answer whose error cannot be named has no feedback and no rows:
  test_a_wrong_answer_whose_error_has_no_class_has_no_feedback;
- an almost answer is spelling, with the word of the accepted answer as the suggestion, because the answer is shown:
  test_an_almost_answer_is_spelling_with_a_suggestion;
- the suggestion of a wrong answer is not given before the answer rung: test_a_wrong_answer_gives_no_suggestion;
- a correct answer has no feedback: test_a_correct_answer_has_no_feedback;
- an answer of the other variety has a note with no error type (from the review of E07-001):
  test_an_answer_of_the_other_variety_has_a_note_with_its_variety;
- an answer sent again gets the saved feedback, and no new rows: test_an_answer_sent_again_gets_the_saved_feedback;
- the article of the other gender is wrong and named gender, from the definite articles of the pack (story E03-009):
  test_the_article_of_the_other_gender_is_wrong_and_named_gender.

The gap of fill-gap in the fixture lesson has the accepted answers "fixture answer" and "fixture northern answer"
(fx-north). The fixture grammar point niet-geen has the checker rule geen-before-noun, which matches the word "wrong".
The server has no checker rules of its own until the pack importer keeps the pack file, so the tests give the app the
rules of the fixture's grammar files.
"""

import shutil
import uuid
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
import yaml
from catalogue_fixture_pack import FIXTURE, load_pack
from sqlalchemy import Engine, text
from sqlalchemy.orm import Session

from api_calls import client_for, sign_in
from conftest import FrancaTestClient
from franca.checking import CheckerRule, checker_rules

LESSON_KEY = "fx:lesson:a1-u05-l03"
RUN = "7a2b3c4d-5e6f-4a7b-8c9d-0e1f2a3b4c5d"
RULE_KEY = "fx:grammar:niet-geen-rule"


def fixture_rules(language: str, version: str) -> Mapping[str, tuple[CheckerRule, ...]]:
    found = {}
    for path in sorted((FIXTURE / "grammar").glob("*.yaml")):
        grammar = yaml.safe_load(path.read_text(encoding="utf-8"))
        found[grammar["key"]] = checker_rules(grammar)
    return found


@dataclass
class Learner:
    client: FrancaTestClient
    learner_id: int

    def answer(self, answer: str, *, help_rung: int = 0, attempt_uuid: str | None = None) -> Any:
        body = {
            "attemptUuid": attempt_uuid or str(uuid.uuid4()),
            "activityId": "fill-gap",
            "answers": [{"slot": 0, "text": answer}],
            "inputMode": "typed",
            "helpRung": help_rung,
            "steps": [],
            "startedAt": "2026-12-01T09:07:00.000Z",
            "answeredAt": "2026-12-01T09:07:12.000Z",
        }
        response = self.client.post(f"/api/v1/lesson-runs/{RUN}/attempts", json=body)
        assert response.status_code == 200, response.text
        return response.json()


@pytest.fixture
def make_learner(database_path: Path, engine: Engine) -> Callable[..., Learner]:
    def make(variety: str = "fx-north", *, pack_rules: bool = True, folder: Path = FIXTURE) -> Learner:
        with Session(engine) as session, session.begin():
            load_pack(session, folder)
        client = client_for(database_path)
        if pack_rules:
            client.app.state.checker_rules = fixture_rules  # type: ignore[attr-defined]
        signed_in = sign_in(client, database_path, "owner@example.org")
        with engine.begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO study_enrolment (learner_id, pack_id, variety_id, started_at) SELECT :learner, pack_id, variety_id,"
                    " '2026-12-01T08:00:00.000Z' FROM catalogue_variety WHERE code = :variety"
                ),
                {"learner": signed_in.learner_id, "variety": variety},
            )
        body = {"runUuid": RUN, "mode": "learn", "deviceKind": "desktop", "startedAt": "2026-12-01T09:00:00.000Z"}
        assert client.post(f"/api/v1/courses/fx/lessons/{LESSON_KEY}/runs", json=body).status_code == 201
        return Learner(client, signed_in.learner_id)

    return make


def feedback_rows(engine: Engine) -> list[dict[str, Any]]:
    with engine.connect() as connection:
        rows = connection.execute(
            text(
                "SELECT f.position, f.slot, f.layer, f.error_type, f.code, rule.item_key AS rule_key, step.item_key AS step_key, "
                "f.span_start, f.span_end, f.message_en, f.message_tl, f.suggestion FROM checking_feedback f "
                "LEFT JOIN catalogue_item rule ON rule.item_id = f.rule_item_id "
                "LEFT JOIN catalogue_item step ON step.item_id = f.step_item_id ORDER BY f.attempt_id, f.position"
            )
        )
        return [dict(row._mapping) for row in rows]


def test_a_wrong_answer_has_feedback_with_its_error_type(make_learner: Callable[..., Learner], engine: Engine) -> None:
    result = make_learner().answer("fixture")
    assert result["verdict"] == "wrong"
    assert result["feedback"] == [
        {
            "slot": 0,
            "layer": "pack_rule",
            "errorType": "missing_word",
            "message": {"en": "A word is missing here.", "tl": None},
            "span": [7, 7],
            "suggestion": None,
            "ruleKey": None,
            "stepKey": None,
        }
    ]
    assert feedback_rows(engine) == [
        {
            "position": 1,
            "slot": 0,
            "layer": "pack_rule",
            "error_type": "missing_word",
            "code": "franca.missing_word",
            "rule_key": None,
            "step_key": None,
            "span_start": 7,
            "span_end": 7,
            "message_en": "A word is missing here.",
            "message_tl": None,
            "suggestion": None,
        }
    ]


def test_a_wrong_answer_whose_error_has_no_class_has_no_feedback(make_learner: Callable[..., Learner], engine: Engine) -> None:
    # The fixture language has no parser, so a word typed in place of another cannot be named (franca.checking).
    result = make_learner().answer("fixture reply")
    assert (result["verdict"], result["feedback"]) == ("wrong", [])
    assert feedback_rows(engine) == []


def test_a_pack_rule_gives_its_rule_and_step(make_learner: Callable[..., Learner], engine: Engine) -> None:
    (feedback,) = make_learner().answer("fixture wrong answer")["feedback"]
    assert (feedback["errorType"], feedback["span"], feedback["message"]["en"]) == ("word_choice", [8, 13], "Fixture checker rule.")
    assert (feedback["ruleKey"], feedback["stepKey"]) == (RULE_KEY, f"{RULE_KEY}#ng-1")
    (row,) = feedback_rows(engine)
    assert (row["code"], row["rule_key"], row["step_key"]) == ("geen-before-noun", RULE_KEY, f"{RULE_KEY}#ng-1")


def test_without_pack_rules_the_built_in_classes_name_the_error(make_learner: Callable[..., Learner]) -> None:
    (feedback,) = make_learner(pack_rules=False).answer("fixture wrong answer")["feedback"]
    assert (feedback["errorType"], feedback["ruleKey"]) == ("extra_word", None)


def test_an_almost_answer_is_spelling_with_a_suggestion(make_learner: Callable[..., Learner]) -> None:
    result = make_learner().answer("Fixture answr")
    assert result["slots"][0]["verdict"] == "almost"
    assert [(f["errorType"], f["span"], f["suggestion"]) for f in result["feedback"]] == [("spelling", [8, 13], "answer")]


def test_a_wrong_answer_gives_no_suggestion(make_learner: Callable[..., Learner]) -> None:
    learner = make_learner()
    assert [f["suggestion"] for f in learner.answer("fixture")["feedback"]] == [None]
    assert [f["suggestion"] for f in learner.answer("fixture", help_rung=3)["feedback"]] == ["answer"]


def test_a_correct_answer_has_no_feedback(make_learner: Callable[..., Learner], engine: Engine) -> None:
    assert make_learner().answer("fixture answer")["feedback"] == []
    assert feedback_rows(engine) == []


def test_an_answer_of_the_other_variety_has_a_note_with_its_variety(make_learner: Callable[..., Learner], engine: Engine) -> None:
    result = make_learner("fx-south").answer("fixture northern answer")
    assert result["verdict"] == "correct"
    assert result["feedback"] == [
        {
            "slot": 0,
            "layer": "accepted_answer",
            "errorType": None,
            "message": {"en": "This is the usual form in Northern fixture.", "tl": None},
            "span": None,
            "suggestion": None,
            "ruleKey": None,
            "stepKey": None,
        }
    ]
    assert [(row["layer"], row["error_type"], row["code"]) for row in feedback_rows(engine)] == [("accepted_answer", None, "other_variety")]


def test_an_almost_answer_of_the_other_variety_has_the_note_and_its_error(make_learner: Callable[..., Learner]) -> None:
    result = make_learner("fx-south").answer("fixture northern answr")
    assert [(f["layer"], f["errorType"]) for f in result["feedback"]] == [("pack_rule", "spelling"), ("accepted_answer", None)]


def test_an_answer_sent_again_gets_the_saved_feedback(make_learner: Callable[..., Learner], engine: Engine) -> None:
    learner = make_learner()
    attempt = str(uuid.uuid4())
    first = learner.answer("fixture wrong answer", attempt_uuid=attempt)
    learner.client.app.state.checker_rules = lambda language, version: {}  # type: ignore[attr-defined]
    assert learner.answer("fixture wrong answer", attempt_uuid=attempt) == first
    assert len(feedback_rows(engine)) == 1


def test_the_article_of_the_other_gender_is_wrong_and_named_gender(make_learner: Callable[..., Learner], tmp_path: Path) -> None:
    # A copy of the fixture pack in which the gap of fill-gap has the article and the noun zakje, which is neuter. The
    # fx pack has fa for a noun of common gender and fo for a neuter noun (definite_articles in pack.yaml).
    folder = tmp_path / "pack"
    shutil.copytree(FIXTURE, folder)
    lesson_path = folder / "course" / "u05-l03.lesson.yaml"
    lesson = yaml.safe_load(lesson_path.read_text(encoding="utf-8"))
    cloze = next(entry for entry in lesson["activities"] if entry["id"] == "fill-gap")
    cloze["answers"][0]["accepted"] = [{"text": "fo zakje", "preferred": True}]
    cloze["answer_tests"] = [{"text": "fo zakje", "expect": "correct"}]
    lesson_path.write_text(yaml.safe_dump(lesson, allow_unicode=True, sort_keys=False), encoding="utf-8")

    result = make_learner(folder=folder).answer("fa zakje")
    assert result["verdict"] == "wrong"
    assert [(f["errorType"], f["span"], f["suggestion"]) for f in result["feedback"]] == [("gender", [0, 2], None)]
