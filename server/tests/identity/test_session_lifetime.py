"""How long a sign-in session lasts: 30 days after its last use, and 90 days after the sign-in at most (ASVS 5.0 7.3.1
and 7.3.2, decision record 0006). Ended sessions are deleted after 30 days."""

import hashlib
import sqlite3
from datetime import timedelta
from pathlib import Path

import pytest
from identity_helpers import NOW, SESSION_COOKIE_NAME, api_client, sign_in, signed_in
from sqlalchemy import Connection, text
from sqlalchemy.exc import IntegrityError

from franca import identity
from franca.platform import db, iso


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


def test_the_database_refuses_a_session_that_ends_later_than_90_days_after_the_sign_in(connection: Connection) -> None:
    # The server checks the 90 days, and the database checks them as well (story E02-014). Before the limit was
    # added, a session could be extended past it. Migration 0010 ended those sessions at the limit.
    learner = sign_in(connection)
    identity.start_session(connection, learner, "pytest", NOW)
    limit = NOW + timedelta(days=identity.SESSION_MAX_DAYS)
    update = text("UPDATE identity_auth_session SET last_seen_at = :seen, expires_at = :expires")

    connection.execute(update, {"seen": iso(limit - timedelta(days=1)), "expires": iso(limit)})
    with pytest.raises(IntegrityError, match="CHECK constraint failed"):
        connection.execute(update, {"seen": iso(limit - timedelta(days=1)), "expires": iso(limit + timedelta(milliseconds=1))})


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


def test_the_retention_view_lists_the_ended_sessions_that_the_server_deletes(connection: Connection) -> None:
    # The view retention_expired in contracts/db/tables.sql and delete_ended_sessions are two copies of one rule
    # (decision record 0006), so they are compared on the same rows. Both keep the newest session (story E02-014).
    learner = sign_in(connection)
    now = NOW + timedelta(days=100)
    retention = timedelta(days=identity.ENDED_SESSION_RETENTION_DAYS)
    millisecond = timedelta(milliseconds=1)
    ends = {  # (revoked_at, expires_at) of each session
        "signed out long ago": (now - retention - timedelta(days=5), now + timedelta(days=20)),
        "signed out recently": (now - timedelta(days=5), now + timedelta(days=20)),
        "expired long ago": (None, now - retention - timedelta(days=5)),
        "expired recently": (None, now - timedelta(days=5)),
        "signed out after it expired": (now - timedelta(days=5), now - retention - timedelta(days=5)),
        "ended 30 days ago to the millisecond": (now - retention, now + timedelta(days=20)),
        "ended 1 ms more than 30 days ago": (None, now - retention - millisecond),
        "open": (None, now + timedelta(days=20)),
        "newest, ended long ago": (None, now - retention - timedelta(days=5)),
    }
    ids = {}
    for name, (revoked_at, expires_at) in ends.items():
        ids[name] = connection.execute(
            text(
                "INSERT INTO identity_auth_session (learner_id, token_hash, device_kind, created_at, last_seen_at, expires_at, "
                "revoked_at) VALUES (:learner, :hash, 'desktop', :created, :seen, :expires, :revoked) RETURNING auth_session_id"
            ),
            {
                "learner": learner.learner_id,
                "hash": hashlib.sha256(name.encode()).digest(),
                "created": iso(now - timedelta(days=70)),
                "seen": iso(expires_at - timedelta(days=identity.SESSION_DAYS)),
                "expires": iso(expires_at),
                "revoked": iso(revoked_at) if revoked_at else None,
            },
        ).scalar_one()
    listed = set(
        connection.execute(
            text("SELECT row_id FROM retention_expired WHERE table_name = 'identity_auth_session' AND expired_at < :now"),
            {"now": iso(now)},
        ).scalars()
    )

    identity.delete_ended_sessions(connection, now)

    left = set(connection.execute(text("SELECT auth_session_id FROM identity_auth_session")).scalars())
    deleted = set(ids.values()) - left
    assert {name for name, id_ in ids.items() if id_ in listed} == {name for name, id_ in ids.items() if id_ in deleted}
    assert deleted == {
        ids["signed out long ago"],
        ids["expired long ago"],
        ids["signed out after it expired"],
        ids["ended 1 ms more than 30 days ago"],
    }


def test_a_session_that_a_claimed_handover_names_is_kept_and_sign_in_still_works(database_path: Path) -> None:
    # study_handover.claimed_by_auth_session_id is ON DELETE SET NULL, and a CHECK needs it when claimed_at is filled
    # in, so deleting that session would fail and stop every sign-in. The purge job deletes the handover first.
    engine = db.make_engine(database_path)
    with engine.begin() as connection:
        learner = sign_in(connection)
        ended = identity.start_session(connection, learner, "pytest", NOW)
        identity.end_session(connection, ended, NOW)
        session_id = connection.execute(text("SELECT auth_session_id FROM identity_auth_session")).scalar_one()
    with sqlite3.connect(database_path) as raw:  # foreign keys are off here, so no study session or item is needed
        raw.execute(
            "INSERT INTO study_handover (session_id, activity_item_id, token_hash, created_at, expires_at, claimed_at, "
            "claimed_by_auth_session_id) VALUES (1, 1, ?, ?, ?, ?, ?)",
            (b"h" * 32, iso(NOW), iso(NOW + timedelta(minutes=5)), iso(NOW + timedelta(minutes=1)), session_id),
        )

    with engine.begin() as connection:
        identity.start_session(connection, learner, "pytest", NOW + timedelta(days=61))
        kept = connection.execute(text("SELECT count(*) FROM identity_auth_session WHERE auth_session_id = :id"), {"id": session_id})
        assert kept.scalar_one() == 1
    engine.dispose()


def test_the_id_of_a_deleted_session_is_not_given_to_a_new_session(connection: Connection) -> None:
    # The audit log names ended sessions by id ("sign_out" on one device), so a new session must not get that id.
    learner = sign_in(connection)
    identity.start_session(connection, learner, "pytest", NOW)
    other = identity.start_session(connection, learner, "pytest", NOW)
    ended_id = identity.session_id_for_token(connection, other, NOW)
    assert ended_id is not None
    identity.end_learner_session(connection, learner, ended_id, NOW)
    ids_before = set(connection.execute(text("SELECT auth_session_id FROM identity_auth_session")).scalars())

    new = identity.start_session(connection, learner, "pytest", NOW + timedelta(days=61))

    new_id = identity.session_id_for_token(connection, new, NOW + timedelta(days=61))
    assert new_id is not None and new_id not in ids_before
