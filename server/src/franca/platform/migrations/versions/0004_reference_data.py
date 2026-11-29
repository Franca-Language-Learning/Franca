"""The reference data that the app needs (decision record 0004, story E04-001): licences, activity types, interface
element keys, error types, learner goals, tour parts, item kinds, AI model prices and the first AI spending limits.

Revision ID: 0004
Revises: 0003
Created: 2026-11-29

The rows are in 0004_reference_data.sql, copied from contracts/db/seed.sql. Each insert ends with ON CONFLICT DO
NOTHING, so a row with the same key that is there already is left as it is, and a later seed or pack version can
add rows without this migration being changed. A row that breaks a CHECK is still refused (INSERT OR IGNORE would
skip it without an error).
"""

import sqlite3
from pathlib import Path

from alembic import op
from sqlalchemy import Connection

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

SQL = Path(__file__).with_name("0004_reference_data.sql")

# The key of each table in the SQL file, in the order the rows are removed when the migration is undone.
KEYS = {
    "ai_budget": ("category", "valid_from"),
    "ai_price": ("provider", "model", "min_prompt_tokens", "valid_from"),
    "catalogue_item_kind": ("kind",),
    "study_tour_part": ("tour_part_key",),
    "study_goal": ("goal_key",),
    "catalogue_error_type": ("error_type",),
    "catalogue_ui_element": ("element_key",),
    "catalogue_activity_type": ("activity_type",),
    "catalogue_licence": ("licence_code",),
}


def upgrade() -> None:
    connection = op.get_bind()
    for statement in _statements(SQL.read_text(encoding="utf-8")):
        # Sent to the driver as it is, so a colon in a string literal is not read as a bind parameter.
        connection.exec_driver_sql(statement)


def downgrade() -> None:
    """Removes the rows that the SQL file has, by key. Rows that were added later, by a pack or by hand, are kept.
    A row that learner or pack data still refers to cannot be removed, so the downgrade fails with a foreign key error.
    A row with the same key that was there before the upgrade is removed as well, because the migration does not record
    which rows it added. Before 0004 no migration loaded these tables, so such a row was added by hand."""
    connection = op.get_bind()
    keys = _keys_in_file(connection)
    # The table and column names in the SQL below are the constants in KEYS, and the values are bound.
    for table, key in KEYS.items():
        condition = " AND ".join(f"{column} = ?" for column in key)
        for values in keys[table]:
            # nosemgrep: sql-built-from-strings, formatted-sql-query, sqlalchemy-execute-raw-query - table and column names from KEYS, values bound
            connection.exec_driver_sql(f"DELETE FROM {table} WHERE {condition}", values)  # noqa: S608


def _keys_in_file(connection: Connection) -> dict[str, list[tuple[object, ...]]]:
    """Reads the keys of the file's rows, by running the file in an empty in-memory database that has the tables as
    they are in the database being changed."""
    placeholders = ", ".join("?" * len(KEYS))
    # nosemgrep: sql-built-from-strings, formatted-sql-query, sqlalchemy-execute-raw-query - the text added is a list of ? placeholders
    definitions = connection.exec_driver_sql(
        f"SELECT sql FROM sqlite_master WHERE type = 'table' AND name IN ({placeholders})",  # noqa: S608
        tuple(KEYS),
    ).scalars()
    scratch = sqlite3.connect(":memory:")
    try:
        for sql in definitions:
            scratch.execute(sql)
        scratch.executescript(SQL.read_text(encoding="utf-8"))
        return {
            # nosemgrep: sql-built-from-strings, formatted-sql-query, sqlalchemy-execute-raw-query - table and column names from KEYS
            table: scratch.execute(f"SELECT {', '.join(key)} FROM {table}").fetchall()  # noqa: S608
            for table, key in KEYS.items()
        }
    finally:
        scratch.close()


def _statements(sql: str) -> list[str]:
    """Splits the file into statements, leaving out the comments between them."""
    statements, buffer = [], ""
    for line in sql.splitlines(keepends=True):
        buffer += line
        if sqlite3.complete_statement(buffer):
            body = "\n".join(text for text in buffer.splitlines() if not text.lstrip().startswith("--")).strip()
            if body:
                statements.append(body)
            buffer = ""
    if buffer.strip():
        raise ValueError(f"The SQL ends with an incomplete statement: {buffer.strip()[:80]}")
    return statements
