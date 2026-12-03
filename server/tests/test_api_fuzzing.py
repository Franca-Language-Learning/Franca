"""Story E18-007: API fuzzing from the OpenAPI file.

User story: as the developer, I want generated requests sent to every endpoint, so that crashes, schema breaks and
missing permission checks are found before release.

Schemathesis reads contracts/openapi.yaml and makes requests for each operation from its parameter and body schemas.
The requests are sent to the app in this process (ASGI), with a test database like that of the server tests: a
migrated database with the fixture pack loaded, the owner enrolled in the fx course, a lesson run the owner started,
and the media file of the word zakje in the media store. Each request is sent by the signed-in owner, with a new
session and the anti-forgery token, in the same way as FrancaTestClient sends them in the other tests. The answer has
to pass these checks:

- not a server error (no 5xx);
- a status code that the contract lists for the operation;
- for a status code with a schema in the contract, a body that matches it, with the content type and the headers
  the contract gives.

There are four runs:

- Each built operation but the two Google routes, with generated values.
- The Google routes on an app where Google sign-in is not configured, as on a server where the owner has not added
  it. Both routes answer 503, which the contract lists. The check for server errors is left out of this run, and the
  test checks that the answer is 503.
- The Google routes on an app where Google sign-in is configured. Google's discovery document is a stand-in, because
  the tests do not reach the internet. A callback without the state of a started sign-in is refused before Google is
  asked for a token, so nothing else is asked of the stand-in.
- The operations with a path parameter that names something, with the values of the fixture database in place of
  the generated ones (with_known_keys). A generated key or UUID is almost never in the database and is answered with
  404, so without this run the answers of the course, lesson run and media routes would not be checked.

Routes with the x-franca-stub marker answer 501 until they are built (test_stub_routes.py), so they are left out. No
route is left out for the WebAuthn ceremony. A generated answer fails the checks of the passkey routes, and is
refused with a 400 or 401 that the contract lists.

The requests match the contract (positive mode). A request outside it is refused with 422 by FastAPI's own checks
before a handler is reached. The checks that expect a request that matches the contract to succeed are not used,
because a generated value is mostly unknown to the app and is answered with a 404 that the contract lists.

There is one known gap in the contract, found by this test and not yet fixed: startLessonRun, completeActivity and
submitAttempt refuse some requests with 422 and a string in detail (such as "activity-takes-no-answer"), while the
contract gives FastAPI's validation error, with a list in detail, as the 422 answer. Such an answer from these
operations is let through the schema check (schema_check_with_the_known_gap). When the contract is changed,
test_the_known_gap_in_the_contract_is_still_there fails, and the gap is taken out of this file.

The runs are derandomised, so the same requests are sent in each run of the same contract and code, and a failure in
the pipeline can be repeated on a computer. New values are not tried from one run to the next, so a value that
these requests miss is not tried until the contract or this file changes. EXAMPLES is the number of
generated requests for each operation, on top of the examples in the contract and the boundary values that
Schemathesis tries first.

Which test shows each acceptance criterion:

- Schemathesis runs against the OpenAPI file in CI: the four test_*_within_the_contract tests, part of `uv run pytest`
  in the Python checks (scripts/check python), which the pipeline runs for every pull request.
- No server error and no response outside the schema: the checks of those tests.
- One learner's access to another learner's data: identity/test_two_learners_api.py, and the tests it lists.
"""

import io
import zlib
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

import httpx2
import pytest
import schemathesis
import yaml
from catalogue_fixture_pack import FIXTURE, load_pack
from fastapi import FastAPI
from hypothesis import HealthCheck, settings
from schemathesis import GenerationMode
from sqlalchemy import text
from sqlalchemy.orm import Session

from api_calls import BODIES, ORIGIN, PATHS, RUN, sign_in
from conftest import FrancaTestClient
from franca.api import anti_forgery, create_app
from franca.api.dependencies import SESSION_COOKIE, cookie_name
from franca.api.media_links import MediaLinks
from franca.platform import MediaStore, Settings, db, load_settings, utc_now

CONTRACT = Path(__file__).resolve().parents[2] / "contracts" / "openapi.yaml"
STUB_MARKER = "x-franca-stub"
EXAMPLES = 50
GOOGLE_OPERATIONS = ["startGoogleSignIn", "finishGoogleSignIn"]

# The fixture pack's media file for the word zakje is listed with this SHA-256, which is the SHA-256 of these bytes.
MEDIA_BYTES = b"test"
# Values from the fixture database for the path parameters that name something. A name with a list gets one of its
# values, picked from the generated value, so that more than one of them is tried.
KNOWN_PATHS: dict[str, list[str]] = {
    "language": [PATHS["language"]],
    "unitKey": [PATHS["unitKey"]],
    "lessonKey": [PATHS["lessonKey"]],
    "grammarKey": [PATHS["grammarKey"]],
    "runUuid": [RUN],
    "activityId": ["listen-fixture", "rule-card", "fill-gap", "choose-sentence", "recall-word", "market-role-play", "wrap-up-story"],
    "sha256": [PATHS["sha256"]],
}
MEDIA_QUERY = ("expires", "signature")

SCHEMA = schemathesis.openapi.from_path(CONTRACT).exclude(func=lambda context: context.operation.definition.raw.get(STUB_MARKER) is True)
# Requests that match the contract. A request outside it is answered with 422 by FastAPI's own checks.
SCHEMA.config.generation.update(modes=[GenerationMode.POSITIVE])
GENERATED_SCHEMA = SCHEMA.exclude(operation_id=GOOGLE_OPERATIONS)
GOOGLE_SCHEMA = SCHEMA.include(operation_id=GOOGLE_OPERATIONS)
KNOWN_SCHEMA = SCHEMA.include(
    func=lambda context: any(
        p.get("in") == "path" and p.get("name") in KNOWN_PATHS for p in context.operation.definition.raw.get("parameters", [])
    )
)

# The operations that refuse some requests with 422 and a string in detail, which the contract does not list.
KNOWN_GAP_OPERATIONS = {"startLessonRun", "completeActivity", "submitAttempt"}


def is_the_known_gap(case: Any, response: Any) -> bool:
    """Whether the answer is a 422 with a string in detail from one of KNOWN_GAP_OPERATIONS."""
    if case.operation.definition.raw["operationId"] not in KNOWN_GAP_OPERATIONS or response.status_code != 422:
        return False
    body = response.json()
    return isinstance(body, dict) and set(body) == {"detail"} and isinstance(body["detail"], str)


def schema_check_with_the_known_gap(ctx: Any, response: Any, case: Any) -> bool | None:
    """Schemathesis' response_schema_conformance, with the known gap let through."""
    if is_the_known_gap(case, response):
        return None
    return schemathesis.checks.response_schema_conformance(ctx, response, case)


CHECKS = [
    schemathesis.checks.not_a_server_error,
    schemathesis.checks.status_code_conformance,
    schemathesis.checks.content_type_conformance,
    schemathesis.checks.response_headers_conformance,
    schema_check_with_the_known_gap,
]
CHECKS_WITHOUT_SERVER_ERRORS = CHECKS[1:]

FUZZING = settings(
    max_examples=EXAMPLES,
    deadline=None,
    derandomize=True,
    database=None,
    suppress_health_check=[HealthCheck.too_slow, HealthCheck.filter_too_much, HealthCheck.data_too_large],
)


def google_discovery(request: httpx2.Request) -> httpx2.Response:
    """Google's discovery document, so that the sign-in can be started. Other requests to Google get 404."""
    if str(request.url).endswith("/.well-known/openid-configuration"):
        return httpx2.Response(
            200,
            json={
                "issuer": "https://accounts.google.com",
                "authorization_endpoint": "https://accounts.google.com/o/oauth2/v2/auth",
                "token_endpoint": "https://oauth2.googleapis.com/token",
                "jwks_uri": "https://www.googleapis.com/oauth2/v3/certs",
            },
        )
    return httpx2.Response(404)


def app_settings(database_path: Path, *, google: bool) -> Settings:
    env = {"FRANCA_DATABASE_PATH": str(database_path), "FRANCA_PUBLIC_URL": ORIGIN, "FRANCA_SESSION_SECRET": "x" * 32}
    if google:
        env |= {"FRANCA_GOOGLE_CLIENT_ID": "fuzzing.apps.googleusercontent.com", "FRANCA_GOOGLE_CLIENT_SECRET": "fuzzing-secret"}
    return load_settings(env)


def pick(values: list[str], generated: object) -> str:
    """One of the values, picked by the generated value, so that the same case gets the same value in each run."""
    return values[zlib.crc32(str(generated).encode("utf-8")) % len(values)]


@dataclass
class SignedInOwner:
    """The app under test and its database. credentials() signs the owner in again and gives the cookies and the
    header for a request."""

    app: FastAPI
    database_path: Path
    links: MediaLinks

    def __post_init__(self) -> None:
        self.client = FrancaTestClient(self.app, base_url=ORIGIN)

    def credentials(self) -> tuple[dict[str, str], dict[str, str]]:
        # A new session for each request, because a generated request can end the session (signOut, signOutDevice).
        sign_in(self.client, self.database_path)
        # The health check gives the client the anti-forgery cookie, if it has none yet.
        self.client.get("/api/v1/health")
        csrf = cookie_name(anti_forgery.COOKIE, secure=True)
        session = cookie_name(SESSION_COOKIE, secure=True)
        cookies = {csrf: self.client.cookies[csrf], session: self.client.cookies[session]}
        return cookies, {"X-CSRF-Token": cookies[csrf]}

    def with_known_keys(self, case: Any) -> Any:
        """The case with values from the fixture database in place of the generated ones: the path parameters in
        KNOWN_PATHS, the activity in an answer's body, and a valid signed link for a media file."""
        for name, generated in (case.path_parameters or {}).items():
            if name in KNOWN_PATHS:
                case.path_parameters[name] = pick(KNOWN_PATHS[name], generated)
        if isinstance(case.body, dict) and "activityId" in case.body:
            case.body["activityId"] = pick(KNOWN_PATHS["activityId"], case.body["activityId"])
        if case.query and all(name in case.query for name in MEDIA_QUERY):
            link = parse_qs(urlsplit(self.links.sign(case.path_parameters["sha256"], utc_now()).url).query)
            case.query |= {name: link[name][0] for name in MEDIA_QUERY}
        return case


@pytest.fixture(scope="module")
def database_path(tmp_path_factory: pytest.TempPathFactory) -> Path:
    path = tmp_path_factory.mktemp("fuzzing") / "franca.db"
    db.upgrade(path)
    engine = db.make_engine(path)
    with Session(engine) as session, session.begin():
        load_pack(session, FIXTURE)
    learner = sign_in(FrancaTestClient(FastAPI()), path)
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO study_enrolment (learner_id, pack_id, variety_id, started_at) SELECT :learner, pack_id, variety_id,"
                " '2026-12-01T08:00:00.000Z' FROM catalogue_variety WHERE code = 'fx-north'"
            ),
            {"learner": learner.learner_id},
        )
    engine.dispose()
    stored = MediaStore(Path(app_settings(path, google=False).media_path)).add(io.BytesIO(MEDIA_BYTES))
    assert stored.sha256 == PATHS["sha256"]
    return path


def signed_in_owner(database_path: Path, *, google: bool) -> SignedInOwner:
    settings = app_settings(database_path, google=google)
    app = create_app(settings, google_transport=httpx2.MockTransport(google_discovery)) if google else create_app(settings)
    return SignedInOwner(app, database_path, MediaLinks.for_settings(settings))


@pytest.fixture(scope="module")
def owner(database_path: Path) -> Iterator[SignedInOwner]:
    owner = signed_in_owner(database_path, google=False)
    owner.credentials()
    started = owner.client.post(f"/api/v1/courses/fx/lessons/{PATHS['lessonKey']}/runs", json=BODIES["LessonRunStart"])
    assert started.status_code == 201, started.text
    yield owner
    owner.app.state.engine.dispose()


@pytest.fixture(scope="module")
def owner_with_google(database_path: Path) -> Iterator[SignedInOwner]:
    owner = signed_in_owner(database_path, google=True)
    yield owner
    owner.app.state.engine.dispose()


def test_the_fuzzing_leaves_out_the_stubs_and_nothing_else() -> None:
    contract = yaml.safe_load(CONTRACT.read_text(encoding="utf-8"))
    operations = [op for item in contract["paths"].values() for op in item.values()]
    built = {op["operationId"] for op in operations if op.get(STUB_MARKER) is not True}
    fuzzed = {result.ok().definition.raw["operationId"] for result in SCHEMA.get_all_operations()}  # type: ignore[union-attr]
    assert fuzzed == built
    assert {"getMe", "submitAttempt", "signOutDevice", "removePasskey", "disableLearner"} <= fuzzed


def operation_ids(schema: Any) -> set[str]:
    return {result.ok().definition.raw["operationId"] for result in schema.get_all_operations()}


def test_the_runs_with_generated_values_with_google_and_with_known_keys_have_the_operations_they_need() -> None:
    assert operation_ids(GENERATED_SCHEMA) | operation_ids(GOOGLE_SCHEMA) == operation_ids(SCHEMA)
    assert operation_ids(GOOGLE_SCHEMA) == set(GOOGLE_OPERATIONS)
    known = operation_ids(KNOWN_SCHEMA)
    assert {"getLesson", "startLessonRun", "getCourseTree", "getUnitOverview", "getRuleCard", "getUpNext"} <= known
    assert {"getLessonRun", "completeActivity", "getHelp", "submitAttempt", "getMediaFile", "headMediaFile", "getMediaLink"} <= known
    assert {"getMe", "signOutDevice", "disableLearner"}.isdisjoint(known)


@pytest.mark.parametrize(("method", "path"), [("GET", "/api/v1/me"), ("POST", "/api/v1/passkeys/options")])
def test_the_requests_are_sent_by_the_owner_signed_in_with_the_anti_forgery_token(owner: SignedInOwner, method: str, path: str) -> None:
    # If the session or the token were lost, the requests would be refused with 401 or 403, and the fuzzing would
    # pass without reaching the handlers. Asking for passkey options needs a recent sign-in and the token.
    cookies, headers = owner.credentials()
    case = SCHEMA[path][method].Case()
    response = case.call(base_url=ORIGIN, app=owner.app, cookies=cookies, headers=headers)
    assert response.status_code == 200, response.text


@pytest.mark.parametrize(
    ("method", "path", "parameters", "query"),
    [
        ("GET", "/api/v1/courses/{language}/tree", ["language"], None),
        ("GET", "/api/v1/courses/{language}/units/{unitKey}", ["language", "unitKey"], None),
        ("GET", "/api/v1/courses/{language}/lessons/{lessonKey}", ["language", "lessonKey"], None),
        ("GET", "/api/v1/courses/{language}/rule-cards/{grammarKey}", ["language", "grammarKey"], None),
        ("GET", "/api/v1/courses/{language}/up-next", ["language"], None),
        ("GET", "/api/v1/lesson-runs/{runUuid}", ["runUuid"], None),
        ("GET", "/api/v1/media/{sha256}/link", ["sha256"], None),
        ("GET", "/api/v1/media/{sha256}", ["sha256"], {"expires": 0, "signature": "generated"}),
    ],
)
def test_the_known_keys_reach_the_handlers(
    owner: SignedInOwner, method: str, path: str, parameters: list[str], query: dict[str, Any] | None
) -> None:
    # If the fixture database lost the values in KNOWN_PATHS, these routes would answer 404 or 403 again, and no more
    # would be checked with known keys than with generated values.
    cookies, headers = owner.credentials()
    case = owner.with_known_keys(SCHEMA[path][method].Case(path_parameters=dict.fromkeys(parameters, "generated"), query=query))
    response = case.call(base_url=ORIGIN, app=owner.app, cookies=cookies, headers=headers)
    assert response.status_code == 200, response.text


def test_the_known_gap_in_the_contract_is_still_there(owner: SignedInOwner) -> None:
    # An answer to the rule card is refused with 422 and a string in detail, which the contract does not list. When
    # this test fails, the contract has been changed, and KNOWN_GAP_OPERATIONS and is_the_known_gap are taken out.
    contract = yaml.safe_load(CONTRACT.read_text(encoding="utf-8"))
    refusal = contract["paths"]["/api/v1/lesson-runs/{runUuid}/attempts"]["post"]["responses"]["422"]
    assert refusal["content"]["application/json"]["schema"] == {"$ref": "#/components/schemas/HTTPValidationError"}
    cookies, headers = owner.credentials()
    case = SCHEMA["/api/v1/lesson-runs/{runUuid}/attempts"]["POST"].Case(
        path_parameters={"runUuid": RUN}, body=BODIES["AttemptIn"] | {"activityId": "rule-card"}, media_type="application/json"
    )
    response = case.call(base_url=ORIGIN, app=owner.app, cookies=cookies, headers=headers)
    assert (response.status_code, response.json()) == (422, {"detail": "activity-takes-no-answer"})
    assert is_the_known_gap(case, response)


@GENERATED_SCHEMA.parametrize()
@FUZZING
def test_each_operation_answers_within_the_contract(case: Any, owner: SignedInOwner) -> None:
    cookies, headers = owner.credentials()
    case.call_and_validate(base_url=ORIGIN, app=owner.app, cookies=cookies, headers=headers, checks=CHECKS)


@GOOGLE_SCHEMA.parametrize()
@FUZZING
def test_the_google_routes_answer_503_within_the_contract_when_google_is_not_configured(case: Any, owner: SignedInOwner) -> None:
    cookies, headers = owner.credentials()
    response = case.call_and_validate(base_url=ORIGIN, app=owner.app, cookies=cookies, headers=headers, checks=CHECKS_WITHOUT_SERVER_ERRORS)
    assert response.status_code == 503, response.text


@GOOGLE_SCHEMA.parametrize()
@FUZZING
def test_the_google_routes_answer_within_the_contract_when_google_is_configured(case: Any, owner_with_google: SignedInOwner) -> None:
    cookies, headers = owner_with_google.credentials()
    case.call_and_validate(base_url=ORIGIN, app=owner_with_google.app, cookies=cookies, headers=headers, checks=CHECKS)


@KNOWN_SCHEMA.parametrize()
@FUZZING
def test_each_operation_answers_with_known_keys_within_the_contract(case: Any, owner: SignedInOwner) -> None:
    cookies, headers = owner.credentials()
    owner.with_known_keys(case).call_and_validate(base_url=ORIGIN, app=owner.app, cookies=cookies, headers=headers, checks=CHECKS)
