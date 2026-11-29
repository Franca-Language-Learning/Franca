"""The tables for M1 (decision record 0004): the mode and difficulty rating of a lesson run, the activities finished
in a run, the gap that a remark on an answer is about, and the learner's EN mark setting and header switches, which
replace english_layer.

Revision ID: 0003
Revises: 0002
Created: 2026-11-28
"""

from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

# The column definitions are the ones in contracts/db/tables.sql, with the macros expanded.
LESSON_MODE = (
    "ALTER TABLE study_session ADD COLUMN lesson_mode TEXT CHECK ((kind = 'lesson' AND lesson_mode IS NOT NULL "
    "AND lesson_mode IN ('learn', 'redo', 'preview')) OR (kind <> 'lesson' AND lesson_mode IS NULL))"
)
DIFFICULTY_RATING = (
    "ALTER TABLE study_session ADD COLUMN difficulty_rating TEXT CHECK (difficulty_rating IS NULL "
    "OR (kind = 'lesson' AND difficulty_rating IN ('too_easy', 'about_right', 'too_hard')))"
)
ACTIVITY_COMPLETION = """CREATE TABLE study_activity_completion (
    session_id        INTEGER NOT NULL REFERENCES study_session ON DELETE CASCADE,
    activity_item_id  INTEGER NOT NULL REFERENCES catalogue_item,
    done_at           TEXT    NOT NULL CHECK (done_at IS NULL OR (done_at GLOB '[0-9][0-9][0-9][0-9]-[01][0-9]-[0-3][0-9]T[0-2][0-9]:[0-5][0-9]:[0-5][0-9].[0-9][0-9][0-9]Z' AND strftime('%Y-%m-%dT%H:%M:%fZ', done_at) = done_at)),
    PRIMARY KEY (session_id, activity_item_id)
) STRICT, WITHOUT ROWID"""
PREFERENCES = (
    "ALTER TABLE identity_preferences ADD COLUMN en_marks TEXT NOT NULL DEFAULT 'everywhere' "
    "CHECK (en_marks IN ('everywhere', 'content_only', 'nowhere'))",
    "ALTER TABLE identity_preferences ADD COLUMN english_switch INTEGER NOT NULL DEFAULT 0 "
    "CHECK (english_switch IS NULL OR english_switch IN (0, 1))",
    "ALTER TABLE identity_preferences ADD COLUMN grammar_switch INTEGER NOT NULL DEFAULT 0 "
    "CHECK (grammar_switch IS NULL OR grammar_switch IN (0, 1))",
)
FEEDBACK_SLOT = "ALTER TABLE checking_feedback ADD COLUMN slot INTEGER NOT NULL DEFAULT 0 CHECK (slot >= 0)"


def upgrade() -> None:
    connection = op.get_bind()
    # A lesson run needs a mode, so a lesson session from before this migration would fail the check. There are none:
    # lesson runs are made from M1 on.
    connection.exec_driver_sql(LESSON_MODE)
    connection.exec_driver_sql(DIFFICULTY_RATING)
    connection.exec_driver_sql(FEEDBACK_SLOT)
    connection.exec_driver_sql(ACTIVITY_COMPLETION)
    connection.exec_driver_sql("CREATE INDEX study_activity_completion_activity ON study_activity_completion (activity_item_id)")
    # english_layer was the header EN switch with no code using it, and it was on by default. english_switch takes its
    # place, off by default, so that the course language is shown first. No learner has changed it yet, so no value
    # is copied.
    connection.exec_driver_sql("ALTER TABLE identity_preferences DROP COLUMN english_layer")
    for statement in PREFERENCES:
        connection.exec_driver_sql(statement)


def downgrade() -> None:
    connection = op.get_bind()
    for column in ("grammar_switch", "english_switch", "en_marks"):
        # nosemgrep: sql-built-from-strings, formatted-sql-query, sqlalchemy-execute-raw-query - the column names are the constants on the line above
        connection.exec_driver_sql(f"ALTER TABLE identity_preferences DROP COLUMN {column}")
    connection.exec_driver_sql(
        "ALTER TABLE identity_preferences ADD COLUMN english_layer INTEGER NOT NULL DEFAULT 1 CHECK (english_layer IS NULL OR english_layer IN (0, 1))"
    )
    connection.exec_driver_sql("DROP TABLE study_activity_completion")
    connection.exec_driver_sql("ALTER TABLE checking_feedback DROP COLUMN slot")
    connection.exec_driver_sql("ALTER TABLE study_session DROP COLUMN difficulty_rating")
    connection.exec_driver_sql("ALTER TABLE study_session DROP COLUMN lesson_mode")
