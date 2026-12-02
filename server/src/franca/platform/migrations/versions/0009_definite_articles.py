"""The definite articles of a pack (catalogue_definite_article_v).

Revision ID: 0009
Revises: 0008
Created: 2026-12-02

Story E03-009: a pack can name the definite article of a noun by its gender, and of a plural noun (definite_articles in
pack.yaml). The rows are read by Course.other_forms in franca.catalogue, which gives the answer checker the other
article of each noun of an activity. The table is new, so pack versions imported before the upgrade have no rows in it,
and their nouns get no article forms until the pack is imported again. The table and its three import guards are
copied from contracts/db/schema.sql.
"""

from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None

CREATE_TABLE = """CREATE TABLE catalogue_definite_article_v (
    pack_version_id   INTEGER NOT NULL REFERENCES catalogue_pack_version ON DELETE CASCADE,
    feature           TEXT    NOT NULL CHECK (feature IN ('Gender', 'Number')),
    value             TEXT    NOT NULL CHECK (value GLOB '[A-Z0-9]*' AND value NOT GLOB '*[^A-Za-z0-9]*'),
    article           TEXT    NOT NULL CHECK (length(article) BETWEEN 1 AND 20),
    PRIMARY KEY (pack_version_id, feature, value),
    CHECK (feature = 'Gender' OR value = 'Plur')
) STRICT, WITHOUT ROWID"""
GUARDS = (
    """CREATE TRIGGER catalogue_definite_article_v_insert_guard BEFORE INSERT ON catalogue_definite_article_v
WHEN (SELECT status FROM catalogue_pack_version WHERE pack_version_id = NEW.pack_version_id) IS NOT 'importing'
BEGIN SELECT RAISE(ABORT, 'catalogue_definite_article_v: content can be added only while its pack version is importing'); END""",
    """CREATE TRIGGER catalogue_definite_article_v_update_guard BEFORE UPDATE ON catalogue_definite_article_v
WHEN (SELECT status FROM catalogue_pack_version WHERE pack_version_id = OLD.pack_version_id) IS NOT 'importing'
BEGIN SELECT RAISE(ABORT, 'catalogue_definite_article_v: content can be changed only while its pack version is importing'); END""",
    """CREATE TRIGGER catalogue_definite_article_v_delete_guard BEFORE DELETE ON catalogue_definite_article_v
WHEN (SELECT status FROM catalogue_pack_version WHERE pack_version_id = OLD.pack_version_id) = 'active'
BEGIN SELECT RAISE(ABORT, 'catalogue_definite_article_v: content of the active pack version cannot be deleted'); END""",
)


def upgrade() -> None:
    connection = op.get_bind()
    connection.exec_driver_sql(CREATE_TABLE)
    for guard in GUARDS:
        connection.exec_driver_sql(guard)


def downgrade() -> None:
    # The triggers are dropped with the table. The articles of each pack version are lost.
    op.get_bind().exec_driver_sql("DROP TABLE catalogue_definite_article_v")
