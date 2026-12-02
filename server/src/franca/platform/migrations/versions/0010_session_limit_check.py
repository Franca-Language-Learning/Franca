"""A CHECK that a sign-in session ends 90 days after the sign-in at the latest, and a retention view that leaves out
the sessions the server keeps (story E02-014, decision record 0006).

Revision ID: 0010
Revises: 0009
Created: 2026-12-02

The server moves identity_auth_session.expires_at forward when a session is used, up to 90 days after created_at.
The limit in the new CHECK is worked out with SQLite's date functions and compared as text in the format of
franca.platform.iso. It is the same limit as the server's to the millisecond. SQLite can add a CHECK only by building
the table again, so the rows are copied out, the table is dropped and made again from
contracts/db/tables.sql, and the rows are copied back with their ids. The three indexes are made again.

Before decision record 0006, the server extended a session 30 days at each use with no overall limit, so a database
from then can have sessions that end later than the limit. Those sessions are ended at the limit when they are copied
back. Since decision record 0006, the server has refused a session from 90 days after its sign-in, so a learner does
not notice the change. No session is deleted.

The newest session and any session that a claimed handover names are left out of the view retention_expired, because
the server keeps both (franca.identity.delete_ended_sessions). The view reads identity_auth_session, so it is dropped
before the table and made again after it.

Foreign keys stay on while a migration runs, because SQLite cannot turn them off inside a transaction. When a table
is dropped with foreign keys on, its rows are deleted first, and study_handover.claimed_by_auth_session_id is
ON DELETE SET NULL. The CHECK on study_handover needs that column on a claimed handover, so the drop would fail. The
foreign keys are deferred to the end of the transaction, and each claimed handover is pointed at the negative of its
session id while the table is dropped and made again. Then no handover names a row that is deleted. When the rows are
in the new table, the ids are made positive again. SQLite forgets its count of deferred foreign key errors when
defer_foreign_keys is turned off, so before that the claimed handovers are checked against the new table. If one of
them names a session that is not there, an error is raised and the upgrade or downgrade is undone.
"""

from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None

TIMESTAMP_CHECK = (
    "CHECK ({c} IS NULL OR ({c} GLOB '[0-9][0-9][0-9][0-9]-[01][0-9]-[0-3][0-9]T[0-2][0-9]:[0-5][0-9]:[0-5][0-9].[0-9][0-9][0-9]Z' "
    "AND strftime('%Y-%m-%dT%H:%M:%fZ', {c}) = {c}))"
)
SESSION_COLUMNS = f"""    auth_session_id   INTEGER PRIMARY KEY,
    learner_id        INTEGER NOT NULL REFERENCES identity_learner ON DELETE CASCADE,
    token_hash        BLOB    NOT NULL UNIQUE CHECK (length(token_hash) = 32),
    device_kind       TEXT    NOT NULL CHECK (device_kind IN ('desktop', 'tablet', 'phone')),
    user_agent        TEXT    CHECK (user_agent IS NULL OR length(user_agent) <= 200),
    created_at        TEXT    NOT NULL {TIMESTAMP_CHECK.format(c="created_at")},
    last_seen_at      TEXT    NOT NULL {TIMESTAMP_CHECK.format(c="last_seen_at")},
    expires_at        TEXT    NOT NULL {TIMESTAMP_CHECK.format(c="expires_at")},
    revoked_at        TEXT    {TIMESTAMP_CHECK.format(c="revoked_at")},
    passkey_credential_id BLOB REFERENCES identity_passkey ON DELETE SET NULL,
    CHECK (expires_at > created_at),
    CHECK (last_seen_at >= created_at),
    CHECK (julianday(expires_at) - julianday(last_seen_at) <= 30.0001)"""
SESSION_TABLE_WITH_LIMIT = f"""CREATE TABLE identity_auth_session (
{SESSION_COLUMNS},
    CHECK (expires_at <= strftime('%Y-%m-%dT%H:%M:%fZ', created_at, '+90 days'))
) STRICT"""
SESSION_TABLE_WITHOUT_LIMIT = f"""CREATE TABLE identity_auth_session (
{SESSION_COLUMNS}
) STRICT"""
SESSION_INDEXES = (
    "CREATE INDEX identity_auth_session_learner ON identity_auth_session (learner_id)",
    "CREATE INDEX identity_auth_session_expires ON identity_auth_session (expires_at)",
    "CREATE INDEX identity_auth_session_passkey ON identity_auth_session (passkey_credential_id)",
)
# A session that ends later than 90 days after its sign-in is ended at that limit.
COPY_BACK_WITHIN_LIMIT = """INSERT INTO identity_auth_session (auth_session_id, learner_id, token_hash, device_kind, user_agent,
    created_at, last_seen_at, expires_at, revoked_at, passkey_credential_id)
SELECT auth_session_id, learner_id, token_hash, device_kind, user_agent, created_at, last_seen_at,
    min(expires_at, strftime('%Y-%m-%dT%H:%M:%fZ', created_at, '+90 days')), revoked_at, passkey_credential_id
FROM temp.auth_session_copy"""
COPY_BACK_AS_IS = """INSERT INTO identity_auth_session (auth_session_id, learner_id, token_hash, device_kind, user_agent,
    created_at, last_seen_at, expires_at, revoked_at, passkey_credential_id)
SELECT auth_session_id, learner_id, token_hash, device_kind, user_agent, created_at, last_seen_at,
    expires_at, revoked_at, passkey_credential_id
FROM temp.auth_session_copy"""
HANDOVERS_WITHOUT_THEIR_SESSION = """SELECT count(*) FROM study_handover AS h WHERE h.claimed_by_auth_session_id IS NOT NULL
AND NOT EXISTS (SELECT 1 FROM identity_auth_session AS s WHERE s.auth_session_id = h.claimed_by_auth_session_id)"""

# The two views differ in the identity_auth_session line. They are written out in full, so that the SQL is not
# built from pieces. The view of revision 0005 is the second one.
RETENTION_LEAVES_OUT_KEPT_SESSIONS = """CREATE VIEW retention_expired AS
SELECT 'speech_recording' AS table_name, recording_id AS row_id, delete_after AS expired_at FROM speech_recording
UNION ALL SELECT 'ai_conversation', conversation_id, delete_after FROM ai_conversation
UNION ALL SELECT 'study_handover', handover_id, expires_at FROM study_handover
UNION ALL SELECT 'identity_auth_session', auth_session_id, strftime('%Y-%m-%dT%H:%M:%fZ', min(coalesce(revoked_at, expires_at), expires_at), '+30 days') FROM identity_auth_session AS s
    WHERE auth_session_id < (SELECT max(auth_session_id) FROM identity_auth_session)
    AND NOT EXISTS (SELECT 1 FROM study_handover AS h WHERE h.claimed_by_auth_session_id = s.auth_session_id)
UNION ALL SELECT 'identity_audit_event', audit_event_id, strftime('%Y-%m-%dT%H:%M:%fZ', at, '+365 days') FROM identity_audit_event
UNION ALL SELECT 'ai_request', ai_request_id, strftime('%Y-%m-%dT%H:%M:%fZ', at, '+365 days') FROM ai_request
UNION ALL SELECT 'identity_invitation', invitation_id, expires_at FROM identity_invitation WHERE accepted_at IS NULL
UNION ALL SELECT 'identity_invitation', invitation_id, strftime('%Y-%m-%dT%H:%M:%fZ', accepted_at, '+30 days') FROM identity_invitation WHERE accepted_at IS NOT NULL"""
RETENTION_LISTS_EVERY_SESSION = """CREATE VIEW retention_expired AS
SELECT 'speech_recording' AS table_name, recording_id AS row_id, delete_after AS expired_at FROM speech_recording
UNION ALL SELECT 'ai_conversation', conversation_id, delete_after FROM ai_conversation
UNION ALL SELECT 'study_handover', handover_id, expires_at FROM study_handover
UNION ALL SELECT 'identity_auth_session', auth_session_id, strftime('%Y-%m-%dT%H:%M:%fZ', min(coalesce(revoked_at, expires_at), expires_at), '+30 days') FROM identity_auth_session
UNION ALL SELECT 'identity_audit_event', audit_event_id, strftime('%Y-%m-%dT%H:%M:%fZ', at, '+365 days') FROM identity_audit_event
UNION ALL SELECT 'ai_request', ai_request_id, strftime('%Y-%m-%dT%H:%M:%fZ', at, '+365 days') FROM ai_request
UNION ALL SELECT 'identity_invitation', invitation_id, expires_at FROM identity_invitation WHERE accepted_at IS NULL
UNION ALL SELECT 'identity_invitation', invitation_id, strftime('%Y-%m-%dT%H:%M:%fZ', accepted_at, '+30 days') FROM identity_invitation WHERE accepted_at IS NOT NULL"""


def _rebuild_session_table(create_table: str, copy_back: str, retention_view: str) -> None:
    """Makes identity_auth_session again with create_table, copies its rows back with copy_back and makes the view
    retention_expired again with retention_view. The handovers keep their sessions, as the module docstring explains.
    Raises RuntimeError when a claimed handover names a session that is not in the new table."""
    connection = op.get_bind()
    connection.exec_driver_sql("PRAGMA defer_foreign_keys = ON")
    connection.exec_driver_sql("CREATE TEMP TABLE auth_session_copy AS SELECT * FROM identity_auth_session")
    connection.exec_driver_sql(
        "UPDATE study_handover SET claimed_by_auth_session_id = -claimed_by_auth_session_id WHERE claimed_by_auth_session_id > 0"
    )
    connection.exec_driver_sql("DROP VIEW retention_expired")
    connection.exec_driver_sql("DROP TABLE identity_auth_session")
    connection.exec_driver_sql(create_table)
    connection.exec_driver_sql(copy_back)
    for index in SESSION_INDEXES:
        connection.exec_driver_sql(index)
    connection.exec_driver_sql(retention_view)
    connection.exec_driver_sql(
        "UPDATE study_handover SET claimed_by_auth_session_id = -claimed_by_auth_session_id WHERE claimed_by_auth_session_id < 0"
    )
    connection.exec_driver_sql("DROP TABLE temp.auth_session_copy")
    missing = connection.exec_driver_sql(HANDOVERS_WITHOUT_THEIR_SESSION).scalar_one()
    if missing:
        handovers = "claimed handover names" if missing == 1 else "claimed handovers name"
        message = f"{missing} {handovers} a sign-in session that is not in the database. The database was not changed."
        raise RuntimeError(message)
    connection.exec_driver_sql("PRAGMA defer_foreign_keys = OFF")


def upgrade() -> None:
    _rebuild_session_table(SESSION_TABLE_WITH_LIMIT, COPY_BACK_WITHIN_LIMIT, RETENTION_LEAVES_OUT_KEPT_SESSIONS)


def downgrade() -> None:
    # An end date that the upgrade moved to the limit stays there, because the date before it is not stored.
    _rebuild_session_table(SESSION_TABLE_WITHOUT_LIMIT, COPY_BACK_AS_IS, RETENTION_LISTS_EVERY_SESSION)
