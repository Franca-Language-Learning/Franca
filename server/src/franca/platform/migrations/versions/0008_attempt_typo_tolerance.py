"""The typo and accent setting an answer was marked with (study_attempt.typo_tolerance).

Revision ID: 0008
Revises: 0007
Created: 2026-12-02

Story E06-013: submitAttempt saves the learner's typo and accent setting with the answer, and an answer sent again is
marked with the saved setting, so that it gets the same result after the learner changes the setting. The column may
be NULL, so it is added with ALTER TABLE, and answers saved before the upgrade keep their rows with no setting. The
SQL is copied from contracts/db/tables.sql.
"""

from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None

TOLERANCE_COLUMN = (
    "ALTER TABLE study_attempt ADD COLUMN typo_tolerance TEXT CHECK (typo_tolerance IN ('strict', 'accents_strict', 'lenient'))"
)


def upgrade() -> None:
    op.get_bind().exec_driver_sql(TOLERANCE_COLUMN)


def downgrade() -> None:
    # SQLite drops the column in place, so no table rebuild is needed. The answers, the rows that refer to them, and the
    # indexes and the trigger of study_attempt are kept. The setting the answers were marked with is lost.
    op.get_bind().exec_driver_sql("ALTER TABLE study_attempt DROP COLUMN typo_tolerance")
