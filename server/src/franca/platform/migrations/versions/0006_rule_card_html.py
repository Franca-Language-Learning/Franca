"""Columns for the sanitised HTML of the rule cards (decision record 0009): body_en_html and body_tl_html in
catalogue_explanation_v and why_en_html in catalogue_rule_v. The pack builder writes the HTML beside each Markdown
field when the pack is built, and getRuleCard is to send it (story E15-004).

Revision ID: 0006
Revises: 0005
Created: 2026-12-01

The SQL is copied from the tables in contracts/db/tables.sql. SQLite can add a column that may be NULL with ALTER
TABLE, but not one that is NOT NULL without a default, so catalogue_explanation_v is dropped and made again with its
three import guards. Nothing refers to that table, so it can be dropped.

The HTML cannot be made in SQL for rows that are there already. There are none, because the importer (story E03-004)
is not built yet, and the upgrade stops with an error if there are any. A pack version imported before the upgrade
has to be deleted first and imported again after it.
"""

from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None

EXPLANATION_COLUMNS = """    pack_version_id   INTEGER NOT NULL,
    grammar_item_id   INTEGER NOT NULL,
    depth             TEXT    NOT NULL CHECK (depth IN ('short', 'full', 'technical')),
    section           TEXT    NOT NULL CHECK (section IN ('concept', 'elements', 'how_it_works', 'variations',
                                                        'exceptions', 'common_errors', 'contrast_and_varieties')),
    body_en_md        TEXT    NOT NULL,
    body_tl_md        TEXT,"""
EXPLANATION_KEYS = """    PRIMARY KEY (pack_version_id, grammar_item_id, depth, section),
    FOREIGN KEY (pack_version_id, grammar_item_id) REFERENCES catalogue_grammar_point_v (pack_version_id, item_id) ON DELETE CASCADE
) STRICT"""
EXPLANATION_WITH_HTML = f"""CREATE TABLE catalogue_explanation_v (
{EXPLANATION_COLUMNS}
    body_en_html      TEXT    NOT NULL,
    body_tl_html      TEXT    CHECK ((body_tl_html IS NULL) = (body_tl_md IS NULL)),
{EXPLANATION_KEYS}"""
EXPLANATION_WITHOUT_HTML = f"""CREATE TABLE catalogue_explanation_v_previous (
{EXPLANATION_COLUMNS}
{EXPLANATION_KEYS}"""
# The import guards from contracts/db/schema.sql, which are dropped with the table.
EXPLANATION_GUARDS = (
    """CREATE TRIGGER catalogue_explanation_v_insert_guard BEFORE INSERT ON catalogue_explanation_v
WHEN (SELECT status FROM catalogue_pack_version WHERE pack_version_id = NEW.pack_version_id) IS NOT 'importing'
BEGIN SELECT RAISE(ABORT, 'catalogue_explanation_v: content can be added only while its pack version is importing'); END""",
    """CREATE TRIGGER catalogue_explanation_v_update_guard BEFORE UPDATE ON catalogue_explanation_v
WHEN (SELECT status FROM catalogue_pack_version WHERE pack_version_id = OLD.pack_version_id) IS NOT 'importing'
BEGIN SELECT RAISE(ABORT, 'catalogue_explanation_v: content can be changed only while its pack version is importing'); END""",
    """CREATE TRIGGER catalogue_explanation_v_delete_guard BEFORE DELETE ON catalogue_explanation_v
WHEN (SELECT status FROM catalogue_pack_version WHERE pack_version_id = OLD.pack_version_id) = 'active'
BEGIN SELECT RAISE(ABORT, 'catalogue_explanation_v: content of the active pack version cannot be deleted'); END""",
)
ROW_COUNTS = {
    "catalogue_explanation_v": "SELECT count(*) FROM catalogue_explanation_v",
    "catalogue_rule_v": "SELECT count(*) FROM catalogue_rule_v",
}
RULE_HTML = "ALTER TABLE catalogue_rule_v ADD COLUMN why_en_html TEXT CHECK ((why_en_html IS NULL) = (why_en_md IS NULL))"


def upgrade() -> None:
    connection = op.get_bind()
    for table, count in ROW_COUNTS.items():
        if connection.exec_driver_sql(count).scalar():
            raise RuntimeError(
                f"{table} has rows, and their HTML cannot be made in SQL. Delete their pack versions before the upgrade "
                "and import them again after it."
            )
    connection.exec_driver_sql("DROP TABLE catalogue_explanation_v")
    connection.exec_driver_sql(EXPLANATION_WITH_HTML)
    for guard in EXPLANATION_GUARDS:
        connection.exec_driver_sql(guard)
    connection.exec_driver_sql(RULE_HTML)


def downgrade() -> None:
    # The Markdown is kept and the HTML is dropped. The rows are copied to a table without the HTML columns, which
    # then takes the place of the table with them.
    connection = op.get_bind()
    connection.exec_driver_sql("ALTER TABLE catalogue_rule_v DROP COLUMN why_en_html")
    connection.exec_driver_sql(EXPLANATION_WITHOUT_HTML)
    connection.exec_driver_sql(
        "INSERT INTO catalogue_explanation_v_previous (pack_version_id, grammar_item_id, depth, section, body_en_md, body_tl_md) "
        "SELECT pack_version_id, grammar_item_id, depth, section, body_en_md, body_tl_md FROM catalogue_explanation_v"
    )
    connection.exec_driver_sql("DROP TABLE catalogue_explanation_v")
    connection.exec_driver_sql("ALTER TABLE catalogue_explanation_v_previous RENAME TO catalogue_explanation_v")
    for guard in EXPLANATION_GUARDS:
        connection.exec_driver_sql(guard)
