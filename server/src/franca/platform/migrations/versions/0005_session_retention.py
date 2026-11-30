"""The view retention_expired lists a sign-in session as due 30 days after it was signed out or expired, which is
when the server deletes it (decision record 0006, story E02-012). Before, the view listed it on the day it ended.

Revision ID: 0005
Revises: 0004
Created: 2026-11-30

SQLite cannot change a view, so the view is dropped and made again. The SQL is the view in contracts/db/tables.sql.
"""

from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

_OTHER_ROWS_BEFORE = """CREATE VIEW retention_expired AS
SELECT 'speech_recording' AS table_name, recording_id AS row_id, delete_after AS expired_at FROM speech_recording
UNION ALL SELECT 'ai_conversation', conversation_id, delete_after FROM ai_conversation
UNION ALL SELECT 'study_handover', handover_id, expires_at FROM study_handover
"""
_OTHER_ROWS_AFTER = """
UNION ALL SELECT 'identity_audit_event', audit_event_id, strftime('%Y-%m-%dT%H:%M:%fZ', at, '+365 days') FROM identity_audit_event
UNION ALL SELECT 'ai_request', ai_request_id, strftime('%Y-%m-%dT%H:%M:%fZ', at, '+365 days') FROM ai_request
UNION ALL SELECT 'identity_invitation', invitation_id, expires_at FROM identity_invitation WHERE accepted_at IS NULL
UNION ALL SELECT 'identity_invitation', invitation_id, strftime('%Y-%m-%dT%H:%M:%fZ', accepted_at, '+30 days') FROM identity_invitation WHERE accepted_at IS NOT NULL"""

SESSIONS_KEPT_30_DAYS = (
    "UNION ALL SELECT 'identity_auth_session', auth_session_id, "
    "strftime('%Y-%m-%dT%H:%M:%fZ', min(coalesce(revoked_at, expires_at), expires_at), '+30 days') FROM identity_auth_session"
)
SESSIONS_DUE_WHEN_ENDED = (
    "UNION ALL SELECT 'identity_auth_session', auth_session_id, coalesce(revoked_at, expires_at) FROM identity_auth_session"
)


def _make_view(session_rows: str) -> None:
    connection = op.get_bind()
    connection.exec_driver_sql("DROP VIEW retention_expired")
    connection.exec_driver_sql(_OTHER_ROWS_BEFORE + session_rows + _OTHER_ROWS_AFTER)


def upgrade() -> None:
    _make_view(SESSIONS_KEPT_30_DAYS)


def downgrade() -> None:
    _make_view(SESSIONS_DUE_WHEN_ENDED)
