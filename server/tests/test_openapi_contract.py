"""The API contract in contracts/openapi.yaml matches the API that the server serves (story E01-002).

The client is generated from the contract, so a change to a route that is not written to the contract is a
failing test. After changing a route, run:  scripts/update-contract
"""

from collections.abc import Iterator
from pathlib import Path

import yaml
from fastapi.dependencies.models import Dependant
from fastapi.routing import APIRoute
from starlette.routing import BaseRoute

from franca.api import create_app
from franca.api.dependencies import recently_signed_in

CONTRACT = Path(__file__).resolve().parents[2] / "contracts" / "openapi.yaml"


def test_contract_file_matches_the_served_api() -> None:
    written = yaml.safe_load(CONTRACT.read_text(encoding="utf-8"))
    served = create_app().openapi()
    assert written == served, "contracts/openapi.yaml is out of date: run  scripts/update-contract"


def test_every_route_is_under_api_v1() -> None:
    paths = create_app().openapi()["paths"]
    assert paths
    assert all(p.startswith("/api/v1/") for p in paths)


def test_every_operation_has_an_id_and_a_summary() -> None:
    # The generated client names its functions after the operation IDs.
    for path, operations in create_app().openapi()["paths"].items():
        for method, operation in operations.items():
            assert operation.get("operationId"), f"{method.upper()} {path} has no operationId"
            assert operation.get("summary"), f"{method.upper()} {path} has no summary"


def test_every_json_response_has_an_example() -> None:
    # The client's tests answer requests with these examples (client/src/mocks/handlers.ts).
    spec = create_app().openapi()
    schemas = spec.get("components", {}).get("schemas", {})
    missing = []
    for path, operations in spec["paths"].items():
        for method, operation in operations.items():
            for status, response in operation.get("responses", {}).items():
                schema = response.get("content", {}).get("application/json", {}).get("schema")
                if not status.startswith("2") or schema is None:
                    continue
                if "$ref" in schema:
                    schema = schemas[schema["$ref"].rsplit("/", 1)[-1]]
                if not schema.get("examples"):
                    missing.append(f"{method.upper()} {path} {status}")
    assert missing == []


def _api_routes(routes: list[BaseRoute]) -> Iterator[APIRoute]:
    # FastAPI 0.165 keeps an included router's routes inside the router (original_router); older versions copy them.
    for route in routes:
        if isinstance(route, APIRoute):
            yield route
        elif (included := getattr(route, "original_router", None)) is not None:
            yield from _api_routes(included.routes)


def _calls(dependant: Dependant) -> Iterator[object]:
    for dependency in dependant.dependencies:
        yield dependency.call
        yield from _calls(dependency)


def test_operations_that_need_a_recent_sign_in_describe_the_sign_in_again_answer() -> None:
    # The client reads the 403 answer to know when to ask the learner to sign in again (decision record 0006).
    app = create_app()
    operations = {o["operationId"]: o for methods in app.openapi()["paths"].values() for o in methods.values()}
    needing = [r.operation_id for r in _api_routes(app.routes) if recently_signed_in in _calls(r.dependant)]
    assert "signOutDevice" in needing, "no route was found that needs a recent sign-in"
    missing = [o for o in needing if "sign-in-again" not in operations[o]["responses"].get("403", {}).get("description", "")]
    assert missing == []
