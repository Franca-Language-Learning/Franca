"""The application factory. Routes are grouped in one router per module and mounted under /api/v1."""

import secrets
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.exc import OperationalError
from starlette.middleware.sessions import SessionMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

from franca.api import auth, catalogue, learners, lessons, media, passkeys, preferences, recovery, reviews, sessions
from franca.api.anti_forgery import AntiForgeryMiddleware
from franca.api.body_limit import BodyLimitMiddleware
from franca.api.dependencies import API_PREFIX, cookie_name
from franca.api.health import health_router
from franca.api.media_links import MediaLinks
from franca.api.no_store import NoStoreMiddleware
from franca.api.recall_keys import RecallKeys

# This is the one import of a module's file rather than its package root. The provisional answer checker is kept out
# of franca.catalogue's root on purpose (franca.catalogue.answer_tests). It is the app's checker until story E07-001,
# when this import and the line in create_app that uses it are replaced.
from franca.catalogue.answer_tests import check_answer_provisionally
from franca.platform import MediaStore, Settings, leave_out_query_strings, load_settings, make_engine


def _subclasses(cls: type[BaseModel]) -> list[type[BaseModel]]:
    found = []
    for sub in cls.__subclasses__():
        found += [sub, *_subclasses(sub)]
    return found


def examples_by_model() -> dict[str, list[Any]]:
    """The examples of Franca's API models, by model name, as the models give them."""
    found: dict[str, list[Any]] = {}
    for model in _subclasses(BaseModel):
        extra = model.model_config.get("json_schema_extra")
        if not model.__module__.startswith("franca.") or not isinstance(extra, dict) or "examples" not in extra:
            continue
        if model.__name__ in found:
            raise RuntimeError(f"Two API models are called {model.__name__}; the API description needs one name for each")
        found[model.__name__] = list(extra["examples"])  # type: ignore[arg-type]
    return found


def keep_nulls_in_examples(app: FastAPI) -> None:
    """FastAPI leaves out null values when it writes the API description, and that took the null fields out of the
    examples. The client's mock API answers with the examples, so a field that the contract says is there and may be
    null would be missing in the mock's answers. The examples are put back as the models give them."""
    build = app.openapi

    def openapi() -> dict[str, Any]:
        if app.openapi_schema is None:
            examples = examples_by_model()
            for name, schema in build().get("components", {}).get("schemas", {}).items():
                if name in examples and "examples" in schema:
                    schema["examples"] = examples[name]
        assert app.openapi_schema is not None  # noqa: S101 - build() has filled it in
        return app.openapi_schema

    app.openapi = openapi  # type: ignore[method-assign]


LOOPBACK_HOSTS = {"localhost", "127.0.0.1", "::1"}
# The names that the other containers of the bundle use: the updater and the health monitoring call app:8000, and the
# health monitoring calls caddy:8080, which passes the name on.
BUNDLE_HOSTS = ("app", "caddy")


def allowed_hosts(settings: Settings) -> list[str]:
    """The host names the app answers on in production: its public address (the Tailscale name), this computer, and the
    names inside the bundle. A request with another name in its Host header gets 400. This stops a website from
    pointing a name of its own at 127.0.0.1 (DNS rebinding) and calling the API from the owner's browser."""
    public = (urlsplit(settings.public_url).hostname or "").lower()
    return sorted({public, "localhost", "127.0.0.1", *BUNDLE_HOSTS} - {""})


def check_production(settings: Settings) -> None:
    """Settings that sign-in needs to be safe. The service does not start without them."""
    if settings.session_secret is None:
        raise RuntimeError("FRANCA_SESSION_SECRET_FILE is missing or empty; sign-in needs it in production")
    if len(settings.session_secret) < 32:
        raise RuntimeError("The session secret has to be at least 32 characters long")
    url = urlsplit(settings.public_url)
    # Until Franca is reached through Tailscale (story E01-009), the bundle is tested on this computer over http.
    if url.scheme != "https" and (url.hostname or "").lower() not in LOOPBACK_HOSTS:
        raise RuntimeError("FRANCA_PUBLIC_URL has to start with https:// unless it names this computer")


# The messages of SQLite's errors for a lock that was not freed in time (SQLITE_BUSY and SQLITE_LOCKED).
BUSY_MESSAGES = ("database is locked", "database is busy", "database table is locked")


async def database_busy(request: Request, error: Exception) -> JSONResponse:
    """SQLite waits up to five seconds for a lock (busy_timeout). After that the request is answered with 503 and a time
    to try again. Other database errors, such as a full disk, are not solved by trying again, so they are raised
    again and answered with 500."""
    if not any(message in str(error).lower() for message in BUSY_MESSAGES):
        raise error
    return JSONResponse({"detail": "The database is busy. Please try again."}, status_code=503, headers={"Retry-After": "2"})


def create_app(settings: Settings | None = None, *, google_transport: Any = None) -> FastAPI:
    """google_transport is for tests: an HTTP transport that answers in place of Google."""
    settings = settings or load_settings()
    leave_out_query_strings()
    if settings.environment == "production":
        check_production(settings)
    # The version in the contract is the API version, not the release, so the contract file does not change
    # with every release.
    app = FastAPI(title="Franca API", version="1", docs_url=None, redoc_url=None, openapi_url=f"{API_PREFIX}/openapi.json")
    # Read by the request dependencies in franca.api.dependencies.
    app.state.settings = settings
    app.state.engine = make_engine(settings.database_path)
    # Signs the links to media files in lesson content (franca.api.media_links).
    app.state.media_links = MediaLinks.for_settings(settings)
    # Makes the opaque keys of recall cards in lesson content (franca.api.recall_keys).
    app.state.recall_keys = RecallKeys.for_settings(settings)
    # Checks the answers of a lesson run (franca.api.lesson_runs). Until story E07-001 this is the provisional checker
    # that the pack builder uses for its answer tests.
    app.state.answer_checker = check_answer_provisionally
    # The media files, by their SHA-256 (franca.platform.media_store), which the media routes serve.
    app.state.media_store = MediaStore(Path(settings.media_path))
    app.add_middleware(AntiForgeryMiddleware, secure=settings.cookies_secure)
    # Holds the state of a sign-in with Google, or the challenge for a passkey, for up to 10 minutes. Without a
    # configured secret, a random one is used, and a sign-in that is in progress when the service restarts has to
    # be started again.
    app.add_middleware(
        SessionMiddleware,
        secret_key=settings.session_secret or secrets.token_urlsafe(32),
        # Over https the name starts with __Host-, so another computer in the tailnet cannot plant its own sign-in
        # state in this browser (ASVS 5.0 10.1.2).
        session_cookie=cookie_name("franca_oauth", settings.cookies_secure),
        max_age=600,
        same_site="lax",
        https_only=settings.cookies_secure,
    )
    app.add_middleware(NoStoreMiddleware, prefix=API_PREFIX)
    # A body over the limit is refused before anything else reads it. Only the host check is outside it, and it reads
    # no body.
    app.add_middleware(BodyLimitMiddleware)
    if settings.environment == "production":
        app.add_middleware(TrustedHostMiddleware, allowed_hosts=allowed_hosts(settings))
    app.add_exception_handler(OperationalError, database_busy)
    app.include_router(health_router(settings, app.state.engine), prefix=API_PREFIX)
    app.include_router(auth.google_router(settings, google_transport), prefix=API_PREFIX)
    app.include_router(passkeys.passkey_router(settings), prefix=API_PREFIX)
    app.include_router(recovery.recovery_router(settings), prefix=API_PREFIX)
    app.include_router(sessions.session_router(), prefix=API_PREFIX)
    # The M1 routes (decision record 0004). They answer 501 until their stories are built.
    app.include_router(catalogue.catalogue_router(), prefix=API_PREFIX)
    app.include_router(media.media_router(), prefix=API_PREFIX)
    app.include_router(lessons.lesson_router(), prefix=API_PREFIX)
    app.include_router(reviews.review_router(), prefix=API_PREFIX)
    app.include_router(preferences.preferences_router(), prefix=API_PREFIX)
    # Added to the M1 contract for the owner's screen for learners (decision record 0008). They answer 501 until story
    # E02-008 is built.
    app.include_router(learners.learner_router(), prefix=API_PREFIX)
    keep_nulls_in_examples(app)
    return app
