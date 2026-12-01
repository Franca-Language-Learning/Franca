"""Routes that are in the contract but not built yet (decision record 0004).

Such a route answers 501, which is a server error, so it has x-franca-stub: true in the API description, and the API
fuzzing step (story E18-007) leaves it out. These tests cover every route in the API: a route with the marker answers
501, a route without it does not, and the marker is not in the client's generated types. A story that builds a route
takes the marker off it and takes the route out of STUBS.
"""

from pathlib import Path
from typing import Any

import pytest

from api_calls import call, operations, signed_in_client
from franca.api import create_app

STUB_MARKER = "x-franca-stub"
SPEC = create_app().openapi()

STUBS = {
    "listCourses",
    "enrolInCourse",
    "getPreferences",
    "updatePreferences",
    "getCourseTree",
    "getUpNext",
    "getUnitOverview",
    "getLesson",
    "getRuleCard",
    "getWordCard",
    "getInterfaceText",
    "addLookup",
    "getMediaLink",
    "getMediaFile",
    "headMediaFile",
    "listPackVersions",
    "startLessonRun",
    "getLessonRun",
    "completeActivity",
    "submitAttempt",
    "getHelp",
    "finishLessonRun",
    "getLessonSummary",
    "getReviewQueue",
    "getReviewHelp",
    "answerReview",
    "finishReviewSession",
    # Added for the owner's screen for learners (story E02-008, decision record 0008).
    "listLearners",
    "disableLearner",
    "enableLearner",
    "withdrawInvitation",
}

MARKED = sorted(op_id for op_id, (_method, _path, op) in operations(SPEC).items() if op.get(STUB_MARKER) is True)
NOT_MARKED = sorted(op_id for op_id, (_method, _path, op) in operations(SPEC).items() if op.get(STUB_MARKER) is not True)


def test_the_marked_routes_are_the_routes_not_built_yet() -> None:
    assert set(MARKED) == STUBS


def test_the_marker_is_left_out_of_the_client_types() -> None:
    generated = (Path(__file__).resolve().parents[2] / "client" / "src" / "api" / "schema.d.ts").read_text(encoding="utf-8")
    assert STUB_MARKER not in generated


@pytest.mark.parametrize("operation_id", MARKED)
def test_a_marked_route_answers_501(database_path: Path, operation_id: str) -> None:
    # A marker left on a route that is built is found here, so the fuzzing step does not leave out a built route.
    answer = call(signed_in_client(database_path), SPEC, operation_id)
    assert answer.status_code == 501, answer.text


@pytest.mark.parametrize("operation_id", NOT_MARKED)
def test_a_route_without_the_marker_does_not_answer_501(database_path: Path, operation_id: str) -> None:
    # A route that answers 501 without the marker would fail the fuzzing step.
    answer: Any = call(signed_in_client(database_path), SPEC, operation_id)
    assert answer.status_code != 501
