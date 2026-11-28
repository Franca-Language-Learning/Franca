"""The limit on the size of a request body (decision record 0004)."""

from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from franca.api.body_limit import MAX_BODY_BYTES, BodyLimitMiddleware


def echo_app() -> TestClient:
    app = FastAPI()
    app.add_middleware(BodyLimitMiddleware)

    @app.post("/echo")
    async def echo(request: Request) -> dict[str, int]:
        return {"bytes": len(await request.body())}

    return TestClient(app)


def test_a_body_within_the_limit_reaches_the_route() -> None:
    assert echo_app().post("/echo", content=b"x" * MAX_BODY_BYTES).json() == {"bytes": MAX_BODY_BYTES}


def test_a_body_over_the_limit_is_refused_with_413() -> None:
    answer = echo_app().post("/echo", content=b"x" * (MAX_BODY_BYTES + 1))
    assert answer.status_code == 413
    assert answer.json() == {"detail": "request-too-large"}


def test_a_body_sent_in_chunks_is_counted_as_it_arrives() -> None:
    def chunks():  # type: ignore[no-untyped-def]
        for _ in range(MAX_BODY_BYTES // 1000 + 1):
            yield b"x" * 1000

    assert echo_app().post("/echo", content=chunks()).status_code == 413


def test_the_app_has_the_limit() -> None:
    from franca.api import create_app

    assert any(m.cls is BodyLimitMiddleware for m in create_app().user_middleware)
