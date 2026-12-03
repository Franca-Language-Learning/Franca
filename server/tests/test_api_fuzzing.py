"""Story E18-007: API fuzzing from the OpenAPI file.

User story: as the developer, I want generated requests sent to every endpoint, so that crashes, schema breaks and
missing permission checks are found before release.

Schemathesis reads contracts/openapi.yaml and makes requests for each operation from its parameter and body schemas.
The requests are sent to the app in this process (ASGI), with the test database of the server tests: a migrated
database with the fixture pack loaded and the owner enrolled in the fx course. Each request is sent by the signed-in
owner, with a new session and the anti-forgery token, in the same way as FrancaTestClient sends them in the other
tests. The answer has to pass these checks:

- not a server error (no 5xx);
- a status code that the contract lists for the operation;
- for a status code with a schema in the contract, a body that matches it, with the content type and the headers
  the contract gives.

Routes with the x-franca-stub marker answer 501 until they are built (test_stub_routes.py), so they are left
out. The routes for Google sign-in are reached with a stand-in for Google's discovery document, so that they are
tested as they are when Google is configured. No route is left out for the WebAuthn ceremony. A generated answer
fails the checks of the passkey routes, and is refused with a 400 or 401 that the contract lists.

The run is derandomised, so the same requests are sent in each run of the same contract and code, and a failure in
the pipeline can be repeated on a computer. EXAMPLES is the number of generated requests for each operation, on top
of the examples in the contract and the boundary values that Schemathesis tries first.

Which test shows each acceptance criterion:

- Schemathesis runs against the OpenAPI file in CI: test_each_operation_answers_within_the_contract, part of
  `uv run pytest` in the Python checks (scripts/check python), which the pipeline runs for every pull request.
- No server error and no response outside the schema: the checks of test_each_operation_answers_within_the_contract.
- One learner's access to another learner's data: identity/test_two_learners_api.py, and the tests it lists.
"""

from collections.abc import Iterator
from pathlib import Path
from typing import Any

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

from api_calls import ORIGIN, sign_in
from conftest import FrancaTestClient
from franca.api import anti_forgery, create_app
from franca.api.dependencies import SESSION_COOKIE, cookie_name
from franca.platform import db, load_settings

CONTRACT = Path(__file__).resolve().parents[2] / "contracts" / "openapi.yaml"
STUB_MARKER = "x-franca-stub"
EXAMPLES = 50

SCHEMA = schemathesis.openapi.from_path(CONTRACT).exclude(func=lambda context: context.operation.definition.raw.get(STUB_MARKER) is True)
# Requests that match the contract. A request outside it is answered with 422 by FastAPI's own checks.
SCHEMA.config.generation.update(modes=[GenerationMode.POSITIVE])

CHECKS = [
    schemathesis.checks.not_a_server_error,
    schemathesis.checks.status_code_conformance,
    schemathesis.checks.content_type_conformance,
    schemathesis.checks.response_headers_conformance,
    schemathesis.checks.response_schema_conformance,
]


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


class SignedInOwner:
    """The app under test and its database. credentials() signs the owner in again and gives the cookies and the
    header for a request."""

    def __init__(self, app: FastAPI, database_path: Path) -> None:
        self.app = app
        self.database_path = database_path
        self.client = FrancaTestClient(app, base_url=ORIGIN)

    def credentials(self) -> tuple[dict[str, str], dict[str, str]]:
        # A new session for each request, because a generated request can end the session (signOut, signOutDevice).
        sign_in(self.client, self.database_path)
        # The health check gives the client the anti-forgery cookie, if it has none yet.
        self.client.get("/api/v1/health")
        csrf = cookie_name(anti_forgery.COOKIE, secure=True)
        session = cookie_name(SESSION_COOKIE, secure=True)
        cookies = {csrf: self.client.cookies[csrf], session: self.client.cookies[session]}
        return cookies, {"X-CSRF-Token": cookies[csrf]}


@pytest.fixture(scope="module")
def owner(tmp_path_factory: pytest.TempPathFactory) -> Iterator[SignedInOwner]:
    database_path = tmp_path_factory.mktemp("fuzzing") / "franca.db"
    db.upgrade(database_path)
    engine = db.make_engine(database_path)
    with Session(engine) as session, session.begin():
        load_pack(session, FIXTURE)
    settings = load_settings(
        {
            "FRANCA_DATABASE_PATH": str(database_path),
            "FRANCA_PUBLIC_URL": ORIGIN,
            "FRANCA_SESSION_SECRET": "x" * 32,
            "FRANCA_GOOGLE_CLIENT_ID": "fuzzing.apps.googleusercontent.com",
            "FRANCA_GOOGLE_CLIENT_SECRET": "fuzzing-secret",
        }
    )
    app = create_app(settings, google_transport=httpx2.MockTransport(google_discovery))
    owner = SignedInOwner(app, database_path)
    learner = sign_in(owner.client, database_path)
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO study_enrolment (learner_id, pack_id, variety_id, started_at) SELECT :learner, pack_id, variety_id,"
                " '2026-12-01T08:00:00.000Z' FROM catalogue_variety WHERE code = 'fx-north'"
            ),
            {"learner": learner.learner_id},
        )
    engine.dispose()
    yield owner
    app.state.engine.dispose()


def test_the_fuzzing_leaves_out_the_stubs_and_nothing_else() -> None:
    contract = yaml.safe_load(CONTRACT.read_text(encoding="utf-8"))
    operations = [op for item in contract["paths"].values() for op in item.values()]
    built = {op["operationId"] for op in operations if op.get(STUB_MARKER) is not True}
    fuzzed = {result.ok().definition.raw["operationId"] for result in SCHEMA.get_all_operations()}  # type: ignore[union-attr]
    assert fuzzed == built
    assert {"getMe", "submitAttempt", "signOutDevice", "removePasskey", "disableLearner"} <= fuzzed


@pytest.mark.parametrize(("method", "path"), [("GET", "/api/v1/me"), ("POST", "/api/v1/passkeys/options")])
def test_the_requests_are_sent_by_the_owner_signed_in_with_the_anti_forgery_token(owner: SignedInOwner, method: str, path: str) -> None:
    # If the session or the token were lost, every request would be refused with 401 or 403, and the fuzzing would
    # pass without reaching the handlers. Asking for passkey options needs a recent sign-in and the token.
    cookies, headers = owner.credentials()
    case = SCHEMA[path][method].Case()
    response = case.call(base_url=ORIGIN, app=owner.app, cookies=cookies, headers=headers)
    assert response.status_code == 200, response.text


@SCHEMA.parametrize()
@settings(
    max_examples=EXAMPLES,
    deadline=None,
    derandomize=True,
    database=None,
    suppress_health_check=[HealthCheck.too_slow, HealthCheck.filter_too_much, HealthCheck.data_too_large],
)
def test_each_operation_answers_within_the_contract(case: Any, owner: SignedInOwner) -> None:
    cookies, headers = owner.credentials()
    case.call_and_validate(base_url=ORIGIN, app=owner.app, cookies=cookies, headers=headers, checks=CHECKS)
