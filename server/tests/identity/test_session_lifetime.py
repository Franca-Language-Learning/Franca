"""How long a sign-in session lasts: 30 days after its last use, and 90 days after the sign-in at most (ASVS 5.0 7.3.1
and 7.3.2, decision record 0005). Ended sessions are deleted after 30 days."""

import sqlite3
from datetime import timedelta
from pathlib import Path

from identity_helpers import NOW, SESSION_COOKIE_NAME, api_client, sign_in, signed_in
from sqlalchemy import Connection, text

from franca import identity
from franca.platform import iso


def test_a_session_used_every_day_ends_90_days_after_the_sign_in(connection: Connection) -> None:
    learner = sign_in(connection)
    token = identity.start_session(connection, learner, "pytest", NOW)

    for day in range(1, 90):
        assert identity.learner_for_session(connection, token, NOW + timedelta(days=day)) is not None, day

    assert identity.learner_for_session(connection, token, NOW + timedelta(days=90)) is None


def test_an_extended_session_never_expires_later_than_90_days_after_the_sign_in(connection: Connection) -> None:
    learner = sign_in(connection)
    token = identity.start_session(connection, learner, "pytest", NOW)

    identity.learner_for_session(connection, token, NOW + timedelta(days=29))
    identity.learner_for_session(connection, token, NOW + timedelta(days=58))
    check = identity.learner_for_session(connection, token, NOW + timedelta(days=80))

    assert check is not None and check.extended
    assert check.expires_at == NOW + timedelta(days=identity.SESSION_MAX_DAYS)
    stored = connection.execute(text("SELECT expires_at FROM identity_auth_session")).scalar_one()
    assert stored == iso(NOW + timedelta(days=90))


def test_a_session_older_than_90_days_is_refused_even_if_its_expiry_is_later(connection: Connection) -> None:
    # A session that was extended before the 90-day limit was introduced can have a later expiry.
    learner = sign_in(connection)
    token = identity.start_session(connection, learner, "pytest", NOW)
    later = NOW + timedelta(days=95)
    connection.execute(
        text("UPDATE identity_auth_session SET last_seen_at = :seen, expires_at = :expires"),
        {"seen": iso(later - timedelta(days=1)), "expires": iso(later + timedelta(days=29))},
    )

    assert identity.learner_for_session(connection, token, later) is None
    assert identity.list_sessions(connection, learner, current_token=token, now=later) == []


def test_the_browsers_cookie_ends_with_the_session(database_path: Path) -> None:
    client = api_client(database_path)
    signed_in(client, database_path)
    with sqlite3.connect(database_path) as db:
        db.execute(
            "UPDATE identity_auth_session SET created_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now', '-80 days'), "
            "last_seen_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now', '-2 hours'), "
            "expires_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now', '+5 days')"
        )

    cookie = client.get("/api/v1/me").headers["set-cookie"]

    assert cookie.startswith(f"{SESSION_COOKIE_NAME}=")
    max_age = int(cookie.split("Max-Age=")[1].split(";")[0])
    assert 10 * 24 * 3600 - 60 <= max_age <= 10 * 24 * 3600


def test_sessions_that_ended_more_than_30_days_ago_are_deleted_at_the_next_sign_in(connection: Connection) -> None:
    learner = sign_in(connection)
    old_revoked = identity.start_session(connection, learner, "pytest", NOW)
    identity.end_session(connection, old_revoked, NOW)
    recent_revoked = identity.start_session(connection, learner, "pytest", NOW + timedelta(days=40))
    identity.end_session(connection, recent_revoked, NOW + timedelta(days=40))
    identity.start_session(connection, learner, "pytest", NOW)  # expires after 30 days without use
    still_open = identity.start_session(connection, learner, "pytest", NOW + timedelta(days=40))

    identity.start_session(connection, learner, "pytest", NOW + timedelta(days=61))

    left = connection.execute(text("SELECT count(*) FROM identity_auth_session")).scalar_one()
    assert left == 3  # recent_revoked, still_open and the new one
    assert identity.learner_for_session(connection, still_open, NOW + timedelta(days=61)) is not None
