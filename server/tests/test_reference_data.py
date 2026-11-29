"""The reference data migration (0004, decision record 0004): the rows of contracts/db/seed.sql are loaded with inserts
that leave a row that is there already as it is, so that a later seed or pack version can add rows."""

import hashlib
import re
import sqlite3
from pathlib import Path

import pytest
import sqlalchemy.exc

from franca.platform import db

CONTRACTS = Path(__file__).resolve().parents[2] / "contracts" / "db"
SEED = (CONTRACTS / "seed.sql").read_text(encoding="utf-8")
SEED_TABLES = sorted(set(re.findall(r"^INSERT INTO (\w+)", SEED, flags=re.MULTILINE)))
MIGRATION_SQL = Path(db.__file__).parent / "migrations" / "versions" / "0004_reference_data.sql"


def rows(connection: sqlite3.Connection, table: str) -> list[tuple[object, ...]]:
    return sorted(connection.execute(f'SELECT * FROM "{table}"').fetchall(), key=repr)  # noqa: S608 (names from seed.sql)


def contract_database() -> sqlite3.Connection:
    connection = sqlite3.connect(":memory:")
    connection.executescript((CONTRACTS / "schema.sql").read_text(encoding="utf-8"))
    connection.executescript(SEED)
    return connection


def test_the_seed_names_the_reference_tables() -> None:
    assert "catalogue_licence" in SEED_TABLES
    assert "catalogue_ui_element" in SEED_TABLES
    assert "ai_budget" in SEED_TABLES


def test_migrations_load_the_reference_data_of_the_contract(tmp_path: Path) -> None:
    path = tmp_path / "franca.db"
    db.upgrade(path)
    migrated = sqlite3.connect(path)
    expected = contract_database()
    for table in SEED_TABLES:
        assert rows(migrated, table) == rows(expected, table), table


def test_the_schema_migration_0003_loads_no_rows(tmp_path: Path) -> None:
    path = tmp_path / "franca.db"
    db.upgrade(path, "0003")
    migrated = sqlite3.connect(path)
    assert all(rows(migrated, table) == [] for table in SEED_TABLES)


def test_a_reference_row_that_is_there_already_is_left_as_it_is(tmp_path: Path) -> None:
    path = tmp_path / "franca.db"
    db.upgrade(path, "0003")
    with sqlite3.connect(path) as connection:
        connection.execute("INSERT INTO catalogue_licence (licence_code, name, url, shareable) VALUES ('CC0-1.0', 'Changed name', NULL, 0)")
    db.upgrade(path)
    migrated = sqlite3.connect(path)
    assert migrated.execute("SELECT name, shareable FROM catalogue_licence WHERE licence_code = 'CC0-1.0'").fetchone() == (
        "Changed name",
        0,
    )
    assert migrated.execute("SELECT count(*) FROM catalogue_licence").fetchone()[0] == len(rows(contract_database(), "catalogue_licence"))


def test_the_reference_inserts_can_be_run_again_without_a_change(tmp_path: Path) -> None:
    # A later seed version repeats the rows it keeps and adds new ones, so the inserts have to pass over a row that is there.
    path = tmp_path / "franca.db"
    db.upgrade(path)
    connection = sqlite3.connect(path)
    before = {table: rows(connection, table) for table in SEED_TABLES}
    connection.executescript(MIGRATION_SQL.read_text(encoding="utf-8"))
    assert {table: rows(connection, table) for table in SEED_TABLES} == before


def test_undoing_the_migration_removes_its_rows_and_keeps_rows_added_later(tmp_path: Path) -> None:
    path = tmp_path / "franca.db"
    db.upgrade(path)
    with sqlite3.connect(path) as connection:
        connection.execute(
            "INSERT INTO catalogue_licence (licence_code, name, url, shareable) VALUES ('fx-licence', 'Added by a pack', NULL, 1)"
        )
    db.downgrade(path, "0003")
    migrated = sqlite3.connect(path)
    assert rows(migrated, "catalogue_licence") == [("fx-licence", "Added by a pack", None, 1)]
    assert all(rows(migrated, table) == [] for table in SEED_TABLES if table != "catalogue_licence")


def test_undoing_the_migration_is_refused_while_data_refers_to_its_rows(tmp_path: Path) -> None:
    # The foreign keys keep learner and pack data from losing the reference rows they refer to. They are on only when
    # the migration connection has PRAGMA foreign_keys = ON (franca.platform.db.make_engine).
    path = tmp_path / "franca.db"
    db.upgrade(path)
    with sqlite3.connect(path) as connection:
        connection.execute(
            "INSERT INTO catalogue_pack (pack_id, language, name_en, script, direction, created_at) "
            "VALUES (1, 'fx', 'Fixture language', 'Latn', 'ltr', '2026-11-29T08:00:00.000Z')"
        )
        connection.execute("INSERT INTO catalogue_item (pack_id, item_key, kind) VALUES (1, 'fx:lexeme:zakje', 'lexeme')")
    with pytest.raises(sqlalchemy.exc.IntegrityError, match="FOREIGN KEY"):
        db.downgrade(path, "0003")
    migrated = sqlite3.connect(path)
    assert migrated.execute("SELECT version_num FROM alembic_version").fetchone() == ("0004",)
    expected = contract_database()
    for table in SEED_TABLES:
        assert rows(migrated, table) == rows(expected, table), table


def test_a_failed_constraint_in_the_reference_data_is_not_skipped(tmp_path: Path) -> None:
    # ON CONFLICT DO NOTHING passes over a row with the same key. INSERT OR IGNORE would also pass over a row that
    # breaks a CHECK, which would hide a mistake in the data, so it is not used.
    sql = MIGRATION_SQL.read_text(encoding="utf-8")
    assert "OR IGNORE" not in sql.upper()
    statements = [s for s in re.split(r";\s*\n", sql) if "INSERT INTO" in s]
    assert statements and all(s.rstrip().endswith("ON CONFLICT DO NOTHING") for s in statements)


def test_the_reference_data_sql_is_not_edited() -> None:
    # New reference rows go in a new migration, so that each database gets them once.
    assert hashlib.sha256(MIGRATION_SQL.read_bytes()).hexdigest() == "c0f4dcdcce278ff58ace74453ea130ccbf6c0fc4824414d531974de9188176ba"
