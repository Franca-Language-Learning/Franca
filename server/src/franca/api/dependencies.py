"""Request dependencies that the route modules share: the database connection of a request, the session cookie, the
signed-in learner, and the description of the answer for someone who is not signed in.

The engine and the settings are put in app.state by create_app, and are read from there by these functions.
"""

from collections.abc import Iterator
from datetime import datetime, timedelta
from typing import Annotated, Any

from fastapi import Depends, HTTPException, Request, Response, status
from sqlalchemy import Connection, Engine

from franca import identity
from franca.platform import Settings, iso, utc_now

API_PREFIX = "/api/v1"
SESSION_COOKIE = "franca_session"
# Over https the cookie names start with __Host-, so the browser accepts them only from this host, over https, for
# the whole site. Other computers in the same tailnet share the site (tailXXXX.ts.net) and could otherwise set them.
SECURE_PREFIX = "__Host-"
RECENT_SIGN_IN = timedelta(minutes=15)
# The 401 answer in the API description of a route that needs a signed-in learner.
NOT_SIGNED_IN: dict[int | str, dict[str, Any]] = {401: {"description": "Not signed in"}}
# The 403 answer in the API description of a route that needs RecentlySignedIn. The client looks for the detail sign-in-again.
SIGN_IN_AGAIN: dict[int | str, dict[str, Any]] = {403: {"description": "The learner signed in more than 15 minutes ago (sign-in-again)"}}
# The 403 answer of a route that needs RecentlySignedInOwner. A learner who is not the owner gets 403 before an id in
# the path is looked up, so that ids cannot be probed.
OWNER_SIGN_IN_AGAIN: dict[int | str, dict[str, Any]] = {
    403: {
        "description": "The learner is not the owner (whatever the id in the path), or signed in more than 15 minutes ago (sign-in-again)"
    }
}


def cookie_name(name: str, secure: bool) -> str:
    """The cookie's name as the browser keeps it: with the __Host- prefix over https."""
    return SECURE_PREFIX + name if secure else name


def engine_of(request: Request) -> Engine:
    engine: Engine = request.app.state.engine
    return engine


class RefusedWithRecord(HTTPException):
    """A refusal after which the request's transaction is committed, not rolled back, so that what was written while
    the request was refused is kept: for example the ended sessions of a learner who has been disabled."""


def connection(request: Request) -> Iterator[Connection]:
    refusal: RefusedWithRecord | None = None
    with engine_of(request).begin() as conn:
        try:
            yield conn
        except RefusedWithRecord as raised:
            refusal = raised
    if refusal is not None:
        raise refusal


# scope="function": the transaction is committed before the response is sent, so a browser that follows a
# redirect at once finds the new session.
Db = Annotated[Connection, Depends(connection, scope="function")]


def session_cookie_name(settings: Settings) -> str:
    return cookie_name(SESSION_COOKIE, settings.cookies_secure)


def session_token(request: Request) -> str | None:
    """The session token in the request's cookie, if there is one."""
    return request.cookies.get(session_cookie_name(request.app.state.settings)) or None


def set_session_cookie(response: Response, settings: Settings, token: str, *, expires_at: datetime | None = None) -> None:
    """Gives the browser the session cookie. It lasts as long as the session: SESSION_DAYS for a new session, or until
    expires_at for a session that was extended."""
    max_age = identity.SESSION_DAYS * 24 * 3600
    if expires_at is not None:
        max_age = max(0, round((expires_at - utc_now()).total_seconds()))
    response.set_cookie(
        session_cookie_name(settings),
        token,
        max_age=max_age,
        httponly=True,
        secure=settings.cookies_secure,
        # Strict: the browser does not send the cookie with a request that another site starts.
        samesite="strict",
        path="/",
    )


def current_session(request: Request, response: Response, db: Db) -> identity.SessionCheck:
    token = session_token(request)
    check = identity.learner_for_session(db, token, utc_now()) if token else None
    if check is None or token is None:
        # A session of a disabled learner is ended in the lookup, and that is kept.
        raise RefusedWithRecord(status.HTTP_401_UNAUTHORIZED, "Not signed in")
    if check.extended:
        # The session was extended in the database, so the cookie in the browser is extended to match.
        set_session_cookie(response, request.app.state.settings, token, expires_at=check.expires_at)
    return check


def current_learner(check: Annotated[identity.SessionCheck, Depends(current_session)]) -> identity.Learner:
    return check.learner


def recently_signed_in(check: Annotated[identity.SessionCheck, Depends(current_session)]) -> identity.Learner:
    """The learner, if they signed in within the last RECENT_SIGN_IN. Steps that add or remove a way in, end sessions
    or let another person in need this, so that someone with a stolen session cookie cannot take them. Others get 403
    with the detail sign-in-again, so that the client can ask the learner to sign in again."""
    if check.signed_in_at < iso(utc_now() - RECENT_SIGN_IN):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "sign-in-again")
    return check.learner


def owner(learner: Annotated[identity.Learner, Depends(current_learner)]) -> identity.Learner:
    """The learner, if they are the owner of the installation. Other learners get 403."""
    if learner.role != "owner":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the owner can do this")
    return learner


def recently_signed_in_owner(
    learner: Annotated[identity.Learner, Depends(owner)], _recent: Annotated[identity.Learner, Depends(recently_signed_in)]
) -> identity.Learner:
    """The owner, if they signed in within the last RECENT_SIGN_IN. A learner who is not the owner is refused first, so
    that they are not asked to sign in again for a step they cannot take."""
    return learner


SignedIn = Annotated[identity.Learner, Depends(current_learner)]
OwnerOnly = Annotated[identity.Learner, Depends(owner)]
RecentlySignedIn = Annotated[identity.Learner, Depends(recently_signed_in)]
RecentlySignedInOwner = Annotated[identity.Learner, Depends(recently_signed_in_owner)]
