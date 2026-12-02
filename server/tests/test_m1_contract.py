"""The M1 routes in the API contract (decision record 0004).

The routes for the first lesson end to end were written and frozen before the engine, interface and speech lanes
started, so that the interface can be built against contracts/openapi.yaml and its mock API. These tests fail when a
route, its method, its operation ID or the name of its request or response schema changes, and when a list of values
in the API differs from the database or the pack schemas. A change after the freeze is a story of its own, and that
story changes this file.

The routes that are not built yet are in test_stub_routes.py.
"""

import json
import re
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from jsonschema import Draft202012Validator
from referencing import Registry, Resource
from sqlalchemy import text
from sqlalchemy.orm import Session

from api_calls import BODIES, PATHS, call, client_for, operations, sign_in, signed_in_client
from catalogue.catalogue_fixture_pack import FIXTURE, load_pack
from franca import identity
from franca.api import create_app
from franca.platform import db
from test_stub_routes import STUBS

ROOT = Path(__file__).resolve().parents[2]
DATABASE = (ROOT / "contracts" / "db" / "schema.sql").read_text(encoding="utf-8")
SEED = (ROOT / "contracts" / "db" / "seed.sql").read_text(encoding="utf-8")
LESSON_SCHEMA = json.loads((ROOT / "contracts" / "pack" / "lesson.schema.json").read_text(encoding="utf-8"))
SPEC = create_app().openapi()

# operationId: (method, path, story, request body schema or None, success status, response schema or None)
M1_OPERATIONS: dict[str, tuple[str, str, str, str | None, str, str | None]] = {
    "listCourses": ("get", "/api/v1/courses", "E04-002", None, "200", "CourseList"),
    "enrolInCourse": ("post", "/api/v1/courses/{language}/enrolment", "E04-002", "EnrolmentIn", "201", "Enrolment"),
    "getPreferences": ("get", "/api/v1/me/preferences", "E13-003", None, "200", "Preferences"),
    "updatePreferences": ("patch", "/api/v1/me/preferences", "E13-003", "PreferencesIn", "200", "Preferences"),
    "getCourseTree": ("get", "/api/v1/courses/{language}/tree", "E04-002", None, "200", "CourseTree"),
    "getUpNext": ("get", "/api/v1/courses/{language}/up-next", "E06-002", None, "200", "UpNext"),
    "getUnitOverview": ("get", "/api/v1/courses/{language}/units/{unitKey}", "E14-002", None, "200", "UnitOverview"),
    "getLesson": ("get", "/api/v1/courses/{language}/lessons/{lessonKey}", "E04-002", None, "200", "Lesson"),
    "getRuleCard": ("get", "/api/v1/courses/{language}/rule-cards/{grammarKey}", "E15-004", None, "200", "RuleCard"),
    "getWordCard": ("get", "/api/v1/courses/{language}/words/{itemKey}", "E15-003", None, "200", "WordCard"),
    "getInterfaceText": ("get", "/api/v1/courses/{language}/interface-text", "E13-011", None, "200", "InterfaceText"),
    "addLookup": ("post", "/api/v1/courses/{language}/lookups", "E15-003", "LookupIn", "204", None),
    "getMediaLink": ("get", "/api/v1/media/{sha256}/link", "E04-004", None, "200", "MediaLink"),
    "getMediaFile": ("get", "/api/v1/media/{sha256}", "E04-004", None, "200", None),
    "headMediaFile": ("head", "/api/v1/media/{sha256}", "E04-004", None, "200", None),
    "listPackVersions": ("get", "/api/v1/packs/versions", "E03-004", None, "200", "PackVersionList"),
    "startLessonRun": ("post", "/api/v1/courses/{language}/lessons/{lessonKey}/runs", "E06-001", "LessonRunStart", "201", "LessonRun"),
    "getLessonRun": ("get", "/api/v1/lesson-runs/{runUuid}", "E06-001", None, "200", "LessonRun"),
    "completeActivity": ("put", "/api/v1/lesson-runs/{runUuid}/activities/{activityId}/done", "E06-001", "ActivityDone", "204", None),
    "submitAttempt": ("post", "/api/v1/lesson-runs/{runUuid}/attempts", "E07-001", "AttemptIn", "200", "AttemptResult"),
    "getHelp": ("get", "/api/v1/lesson-runs/{runUuid}/activities/{activityId}/help/{rung}", "E07-008", None, "200", "Help"),
    "finishLessonRun": ("post", "/api/v1/lesson-runs/{runUuid}/finish", "E14-003", "LessonRunFinish", "200", "LessonSummary"),
    "getLessonSummary": ("get", "/api/v1/lesson-runs/{runUuid}/summary", "E14-003", None, "200", "LessonSummary"),
    "getReviewQueue": ("get", "/api/v1/courses/{language}/reviews", "E14-006", None, "200", "ReviewQueue"),
    "getReviewHelp": ("get", "/api/v1/review-sessions/{sessionUuid}/cards/{cardId}/help/{rung}", "E07-008", None, "200", "Help"),
    "answerReview": ("post", "/api/v1/review-sessions/{sessionUuid}/answers", "E05-003", "ReviewAnswerIn", "200", "ReviewResult"),
    "finishReviewSession": (
        "post",
        "/api/v1/review-sessions/{sessionUuid}/finish",
        "E14-006",
        "ReviewSessionFinish",
        "200",
        "ReviewSummary",
    ),
}

# The routes that take a UUID made on the device, and the field that holds it. A request sent again is matched on the
# learner and the UUID, and another learner's UUID is answered with 409 and no content.
REPLAYS = {"startLessonRun": "runUuid", "submitAttempt": "attemptUuid", "answerReview": "attemptUuid", "addLookup": "lookupUuid"}


def schema_name(content: dict[str, Any]) -> str | None:
    ref: str | None = content.get("application/json", {}).get("schema", {}).get("$ref")
    return ref.rsplit("/", 1)[-1] if ref else None


@pytest.mark.parametrize("operation_id", sorted(M1_OPERATIONS))
def test_each_m1_operation_is_served_with_its_method_path_and_schemas(operation_id: str) -> None:
    method, path, _story, request, status, response = M1_OPERATIONS[operation_id]
    operation = SPEC["paths"].get(path, {}).get(method)
    assert operation is not None, f"{method.upper()} {path} is not served"
    assert operation["operationId"] == operation_id
    assert schema_name(operation.get("requestBody", {}).get("content", {})) == request
    assert status in operation["responses"], f"{operation_id} has no {status} answer"
    assert schema_name(operation["responses"][status].get("content", {})) == response


@pytest.mark.parametrize("operation_id", sorted(M1_OPERATIONS))
def test_each_m1_operation_names_its_story_and_says_who_can_use_it(operation_id: str) -> None:
    method, path, story, *_ = M1_OPERATIONS[operation_id]
    operation = SPEC["paths"][path][method]
    assert story in operation["description"]
    assert "401" in operation["responses"]


def test_the_media_file_answers_with_the_whole_file_or_a_range() -> None:
    operation = SPEC["paths"]["/api/v1/media/{sha256}"]["get"]
    assert {"200", "206", "403", "416"} <= set(operation["responses"])
    assert {"Content-Range", "Accept-Ranges"} <= set(operation["responses"]["206"]["headers"])
    assert "Range" in {p["name"] for p in operation["parameters"] if p["in"] == "header"}
    assert "head" in SPEC["paths"]["/api/v1/media/{sha256}"]


def asset_media_types() -> set[str]:
    """The media types that a media asset can have, from the CHECK constraint of catalogue_media_asset.mime."""
    table = re.search(r"CREATE TABLE catalogue_media_asset \((.*?)\n\) STRICT", DATABASE, re.DOTALL)
    assert table, "catalogue_media_asset is not in schema.sql"
    found = re.search(r"\bmime\s+TEXT\s+NOT NULL CHECK \(mime IN \((.*?)\)\)", table.group(1), re.DOTALL)
    assert found, "catalogue_media_asset.mime has no CHECK ... IN (...) list"
    return set(re.findall(r"'([^']*)'", found.group(1)))


def test_the_media_file_is_described_with_the_media_type_and_cache_time_that_the_route_sends() -> None:
    # The route sends the media type of the file's asset row, and a private cache time that ends when the link
    # expires (story E04-007). application/octet-stream is not sent. It is kept in the description because taking it
    # out is a breaking change for oasdiff (decision record 0011).
    operation = SPEC["paths"]["/api/v1/media/{sha256}"]["get"]
    for status in ("200", "206"):
        answer = operation["responses"][status]
        assert set(answer["content"]) == asset_media_types() | {"application/octet-stream"}
        assert {"ETag", "Cache-Control"} <= set(answer["headers"])
        assert "private" in answer["headers"]["Cache-Control"]["description"]
    assert "long cache time" not in operation["description"]
    head = SPEC["paths"]["/api/v1/media/{sha256}"]["head"]["responses"]["200"]
    assert {"ETag", "Cache-Control", "Accept-Ranges"} <= set(head["headers"])
    # A 416 answer has Content-Range: bytes */<size>, so the client can ask again for a range inside the file.
    assert "Content-Range" in operation["responses"]["416"]["headers"]


def test_the_examples_match_their_schemas() -> None:
    # The mock API answers with these examples, so an example that does not fit its schema would mislead the client.
    registry: Registry[Any] = Registry().with_resource(
        "urn:franca-api", Resource.from_contents(SPEC | {"$schema": "https://json-schema.org/draft/2020-12/schema"})
    )
    wrong = []
    for name, schema in SPEC["components"]["schemas"].items():
        for example in schema.get("examples", []):
            validator = Draft202012Validator({"$ref": f"urn:franca-api#/components/schemas/{name}"}, registry=registry)
            wrong += [f"{name}: {error.message} at {list(error.absolute_path)}" for error in validator.iter_errors(example)]
    assert wrong == []


def test_the_routes_that_existed_before_m1_are_unchanged() -> None:
    before_m1 = {
        "/api/v1/auth/google/callback",
        "/api/v1/auth/google/start",
        "/api/v1/auth/passkey",
        "/api/v1/auth/passkey/options",
        "/api/v1/auth/recovery-code",
        "/api/v1/auth/sign-out",
        "/api/v1/health",
        "/api/v1/invitations",
        "/api/v1/me",
        "/api/v1/passkeys",
        "/api/v1/passkeys/options",
        "/api/v1/passkeys/{passkeyId}",
        "/api/v1/recovery-codes",
        "/api/v1/sessions",
        "/api/v1/sessions/sign-out-others",
        "/api/v1/sessions/{sessionId}",
    }
    m1 = {path for _method, path, *_ in M1_OPERATIONS.values()}
    # Added after the freeze for the owner's screen for learners (story E02-008, decision record 0008), and covered by
    # test_learner_routes_contract.py.
    after_freeze = {
        "/api/v1/learners",
        "/api/v1/learners/{learnerUuid}/disable",
        "/api/v1/learners/{learnerUuid}/enable",
        "/api/v1/invitations/{invitationId}",
    }
    assert set(SPEC["paths"]) == before_m1 | m1 | after_freeze


# --- input that the database would refuse is refused by the API


def request_schemas() -> dict[str, dict[str, Any]]:
    names = {schema_name(op.get("requestBody", {}).get("content", {})) for _m, _p, op in operations(SPEC).values()}
    return {name: SPEC["components"]["schemas"][name] for name in names if name and name in BODIES}


def unbounded(node: Any, place: str) -> list[str]:
    """Strings with no maxLength, pattern or enum, and integers with no maximum, in a request schema."""
    found = []
    if isinstance(node, dict):
        if node.get("type") == "string" and not {"maxLength", "pattern", "enum", "const"} & set(node):
            found.append(place)
        if node.get("type") == "integer" and "maximum" not in node:
            found.append(place)
        for key, value in node.items():
            found += unbounded(value, f"{place}/{key}")
    elif isinstance(node, list):
        for index, value in enumerate(node):
            found += unbounded(value, f"{place}/{index}")
    return found


def test_each_string_and_integer_in_an_m1_request_has_a_limit() -> None:
    schemas = SPEC["components"]["schemas"]
    found = [place for name, schema in request_schemas().items() for place in unbounded(schema, name)]
    # Request schemas refer to smaller schemas, such as SlotAnswer, so those are walked too.
    for name in ("SlotAnswer", "StepAnswer"):
        found += unbounded(schemas[name], name)
    assert found == []


@pytest.mark.parametrize("time", ["2026-12-01T10:00:00+01:00", "2026-12-01T09:06:00Z", "x" * 25])
def test_a_time_in_another_form_is_refused(database_path: Path, time: str) -> None:
    client = signed_in_client(database_path)
    assert call(client, SPEC, "completeActivity", {"doneAt": time}).status_code == 422


# --- the routes as served


@pytest.mark.parametrize("operation_id", sorted(M1_OPERATIONS))
def test_each_m1_route_needs_a_signed_in_learner(database_path: Path, operation_id: str) -> None:
    assert call(client_for(database_path), SPEC, operation_id).status_code == 401


@pytest.mark.parametrize("operation_id", sorted(op for op, (method, *_) in M1_OPERATIONS.items() if method not in {"get", "head"}))
def test_each_m1_change_needs_the_anti_forgery_token(database_path: Path, operation_id: str) -> None:
    client = signed_in_client(database_path)
    method, path, _story, request, *_ = M1_OPERATIONS[operation_id]
    answer = TestClient.request(client, method.upper(), path.format(**PATHS), json=BODIES[request] if request else None)
    assert answer.status_code == 403


@pytest.mark.parametrize("operation_id", sorted(STUBS & set(M1_OPERATIONS)))
def test_a_route_that_is_not_built_names_its_story(database_path: Path, operation_id: str) -> None:
    answer = call(signed_in_client(database_path), SPEC, operation_id)
    assert answer.status_code == 501
    if operation_id != "headMediaFile":  # a HEAD answer has no content
        assert M1_OPERATIONS[operation_id][2] in answer.json()["detail"]


def test_the_pack_versions_are_for_the_owner(database_path: Path) -> None:
    owner = signed_in_client(database_path)
    learner = client_for(database_path)
    sign_in(learner, database_path, "learner@example.org")
    assert call(learner, SPEC, "listPackVersions").status_code == 403
    assert call(owner, SPEC, "listPackVersions").status_code != 403


@pytest.mark.parametrize("operation_id", sorted(REPLAYS))
def test_a_replay_route_says_that_another_learners_uuid_is_refused(operation_id: str) -> None:
    method, path, *_ = M1_OPERATIONS[operation_id]
    answer = SPEC["paths"][path][method]["responses"]["409"]
    assert "another learner" in answer["description"]
    assert answer.get("content", {}) == {}


# The requests that a replay route needs before its own request succeeds: an answer is saved in a lesson run.
BEFORE = {"submitAttempt": ["startLessonRun"]}


def load_fixture_course(database_path: Path, *learners: identity.Learner) -> None:
    """Loads the fixture pack and enrols the learners in it, so that the lesson routes have a course to work on.
    Enrolment is story E04-002, so the learners are enrolled with a row in study_enrolment."""
    engine = db.make_engine(database_path)
    with Session(engine) as session, session.begin():
        load_pack(session, FIXTURE)
        for learner in learners:
            session.execute(
                text(
                    "INSERT INTO study_enrolment (learner_id, pack_id, variety_id, started_at) SELECT :learner, pack_id, variety_id,"
                    " '2026-12-01T08:00:00.000Z' FROM catalogue_variety WHERE code = 'fx-north'"
                ),
                {"learner": learner.learner_id},
            )
    engine.dispose()


@pytest.mark.parametrize("operation_id", sorted(REPLAYS))
def test_a_uuid_that_belongs_to_another_learner_is_answered_409_with_no_content(database_path: Path, operation_id: str) -> None:
    if operation_id in STUBS:
        pytest.skip("the route is not built yet; this test runs once its story takes it out of STUBS")
    owner = client_for(database_path)
    other = client_for(database_path)
    load_fixture_course(database_path, sign_in(owner, database_path), sign_in(other, database_path, "learner@example.org"))
    for before in BEFORE.get(operation_id, []):
        assert call(owner, SPEC, before).status_code < 300
    assert call(owner, SPEC, operation_id).status_code < 300
    answer = call(other, SPEC, operation_id)
    assert answer.status_code == 409
    assert answer.content == b""


@pytest.mark.parametrize(
    ("operation_id", "path_values"),
    [
        ("getLesson", {"lessonKey": "Fixture Lesson"}),
        ("getLesson", {"language": "FX"}),
        ("getUnitOverview", {"unitKey": "fx:lexeme:zakje"}),
        ("getRuleCard", {"grammarKey": "fx:grammar:Niet Geen"}),
        ("getWordCard", {"itemKey": "fx:lexeme:Word"}),
        ("getMediaLink", {"sha256": "abc"}),
        ("getHelp", {"rung": "4"}),
        ("getHelp", {"activityId": "Fill_Gap"}),
        ("getLessonRun", {"runUuid": "not-a-uuid"}),
        ("getReviewHelp", {"cardId": "0"}),
    ],
)
def test_a_path_value_in_the_wrong_form_is_refused(database_path: Path, operation_id: str, path_values: dict[str, str]) -> None:
    client = signed_in_client(database_path)
    method, path, *_ = M1_OPERATIONS[operation_id]
    assert client.request(method.upper(), path.format(**(PATHS | path_values))).status_code == 422


# --- lists of values that the API shares with the database and the pack


def enum_in(node: Any) -> set[str] | None:
    """The allowed values of a property: an enum, or the enum inside anyOf, items or propertyNames."""
    if not isinstance(node, dict):
        return None
    if "enum" in node:
        return set(node["enum"])
    for key in ("anyOf", "oneOf"):
        for option in node.get(key, []):
            if (found := enum_in(option)) is not None:
                return found
    for key in ("items", "propertyNames"):
        if (found := enum_in(node.get(key))) is not None:
            return found
    return None


def api_values(schema: str, field: str) -> set[str]:
    found = enum_in(SPEC["components"]["schemas"][schema]["properties"][field])
    assert found is not None, f"{schema}.{field} has no list of values"
    return found


def check_values(table: str, column: str) -> set[str]:
    """The values in the first CHECK (... column IN (...)) for a column of a table in schema.sql."""
    body = re.search(rf"CREATE TABLE {table} \((.*?)\n\) STRICT", DATABASE, re.DOTALL)
    assert body, table
    found = re.search(rf"\b{column} IN \(([^)]*)\)", body.group(1))
    assert found, f"{table}.{column} has no IN list"
    return set(re.findall(r"'([^']*)'", found.group(1)))


def seed_values(table: str) -> set[str]:
    blocks = re.findall(rf"INSERT INTO {table} \([^)]*\) VALUES\n(.*?);\n", SEED, re.DOTALL)
    assert blocks, table
    return {key for rows in blocks for key in re.findall(r"^\s*\('([^']*)'", rows, re.MULTILINE)}


@pytest.mark.parametrize(
    ("schema", "field", "table", "column"),
    [
        ("Preferences", "enMarks", "identity_preferences", "en_marks"),
        ("Preferences", "typoTolerance", "identity_preferences", "typo_tolerance"),
        ("LessonRun", "mode", "study_session", "lesson_mode"),
        ("LessonSummary", "difficulty", "study_session", "difficulty_rating"),
        ("Feedback", "layer", "checking_feedback", "layer"),
        ("ScheduledCard", "direction", "memory_card", "direction"),
        ("ReviewCard", "state", "memory_card", "state"),
        ("AttemptIn", "inputMode", "study_attempt", "input_mode"),
        ("LookupIn", "source", "study_lookup", "source"),
        ("Enrolment", "ruleDepth", "study_enrolment", "depth"),
        ("Enrolment", "status", "study_enrolment", "status"),
        ("Explanation", "depth", "catalogue_explanation_v", "depth"),
        ("Explanation", "section", "catalogue_explanation_v", "section"),
        ("Sense", "register", "catalogue_sense_v", "register"),
        ("PackVersionOut", "status", "catalogue_pack_version", "status"),
        ("PackVersionOut", "distribution", "catalogue_pack_version", "distribution"),
        ("Rule", "type", "catalogue_rule_v", "rule_type"),
        ("TreeNode", "type", "catalogue_course_node_v", "node_type"),
        ("UnitLesson", "role", "catalogue_course_node_v", "lesson_role"),
        ("Step", "step", "catalogue_activity_v", "step"),
        ("CourseOut", "direction", "catalogue_pack", "direction"),
    ],
)
def test_api_values_match_the_database(schema: str, field: str, table: str, column: str) -> None:
    assert api_values(schema, field) == check_values(table, column)


@pytest.mark.parametrize(
    ("schema", "field", "table"),
    [
        ("Activity", "type", "catalogue_activity_type"),
        ("Feedback", "errorType", "catalogue_error_type"),
        ("ItemRef", "kind", "catalogue_item_kind"),
        ("InterfaceText", "elementNames", "catalogue_ui_element"),
    ],
)
def test_api_values_match_the_reference_data(schema: str, field: str, table: str) -> None:
    assert api_values(schema, field) == seed_values(table)


def test_the_grade_sources_of_an_answer_are_grade_sources_of_the_review_log() -> None:
    assert api_values("ScheduledCard", "gradeSource") <= check_values("memory_review_log", "grade_source")
    assert api_values("ReviewResult", "gradeSource") == api_values("ScheduledCard", "gradeSource")


@pytest.mark.parametrize(
    ("pointer", "schema", "field"),
    [
        ("/$defs/activity/properties/variant", "MediaContent", "variant"),
        ("/$defs/activity/properties/direction", "RetrievalContent", "direction"),
        ("/$defs/activity/properties/step", "Step", "step"),
        ("/$defs/activity/properties/type", "Activity", "type"),
        ("/properties/role", "UnitLesson", "role"),
    ],
)
def test_api_values_match_the_lesson_schema(pointer: str, schema: str, field: str) -> None:
    node: Any = LESSON_SCHEMA
    for part in pointer.strip("/").split("/"):
        node = node[part]
    assert set(node["enum"]) == api_values(schema, field)


# --- one schedule update for each item in the learner's day


@pytest.mark.parametrize("schema", ["ScheduledCard", "ReviewResult"])
def test_an_answer_says_whether_it_moved_the_schedule(schema: str) -> None:
    component = SPEC["components"]["schemas"][schema]
    assert "scheduleUpdated" in component["required"]
    assert component["properties"]["scheduleUpdated"]["type"] == "boolean"


def test_the_examples_show_a_same_day_answer_that_leaves_the_card_as_it_is() -> None:
    examples = SPEC["components"]["schemas"]["AttemptResult"]["examples"]
    assert {card["scheduleUpdated"] for example in examples for card in example["scheduled"]} == {True, False}


def test_the_schedule_rule_is_written_on_the_answers() -> None:
    schemas = SPEC["components"]["schemas"]
    lesson_rule = schemas["ScheduledCard"]["properties"]["scheduleUpdated"]["description"]
    assert "is due" in lesson_rule and "not due" in lesson_rule and "schedule_updates_today" in lesson_rule
    assert "is due" in schemas["ReviewResult"]["properties"]["scheduleUpdated"]["description"]


def built(*operation_ids: str) -> None:
    missing = [op for op in operation_ids if op in STUBS]
    if missing:
        pytest.skip(f"not built yet: {', '.join(missing)}; this test runs once their stories take them out of STUBS")


def test_a_due_card_answered_earlier_in_the_day_is_moved_by_its_review_answer(database_path: Path) -> None:
    built("startLessonRun", "submitAttempt", "getReviewQueue", "answerReview")
    client = signed_in_client(database_path)
    call(client, SPEC, "startLessonRun")
    wrong = BODIES["AttemptIn"] | {"answers": [{"slot": 0, "text": "fixture wrong answer"}], "helpRung": 0, "steps": []}
    lesson = call(client, SPEC, "submitAttempt", wrong).json()
    assert lesson["scheduled"] and all(card["scheduleUpdated"] for card in lesson["scheduled"])
    queue = call(client, SPEC, "getReviewQueue").json()
    due = next(card for card in queue["cards"] if card["itemKey"] == lesson["scheduled"][0]["itemKey"])
    answer = BODIES["ReviewAnswerIn"] | {"cardId": due["cardId"], "exerciseKey": due["exerciseKey"]}
    assert call(client, SPEC, "answerReview", answer).json()["scheduleUpdated"] is True


def test_practice_on_a_card_that_is_not_due_moves_it_once_in_the_day(database_path: Path) -> None:
    built("startLessonRun", "submitAttempt", "finishLessonRun")
    client = signed_in_client(database_path)
    call(client, SPEC, "startLessonRun")
    first = call(client, SPEC, "submitAttempt").json()
    call(client, SPEC, "finishLessonRun")
    redo_run = "e5f6a7b8-c9d0-4e1f-8a2b-3c4d5e6f7a80"
    start = BODIES["LessonRunStart"] | {"runUuid": redo_run, "mode": "redo"}
    client.post(f"/api/v1/courses/fx/lessons/{PATHS['lessonKey']}/runs", json=start)
    redo = BODIES["AttemptIn"] | {"attemptUuid": "d4e5f6a7-b8c9-4d0e-8f1a-2b3c4d5e6f70"}
    second = client.post(f"/api/v1/lesson-runs/{redo_run}/attempts", json=redo).json()
    assert first["scheduled"] and not any(card["scheduleUpdated"] for card in second["scheduled"])
    assert [card["nextDueAt"] for card in second["scheduled"]] == [card["nextDueAt"] for card in first["scheduled"]]
