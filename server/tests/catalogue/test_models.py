"""The catalogue models (franca.catalogue) match the tables that the migrations build: the same tables, columns, column
types, nullability, defaults, primary keys and foreign keys."""

import sqlite3

import pytest
from sqlalchemy import JSON, Boolean, Column, Float, ForeignKeyConstraint, Integer, LargeBinary, String, Table

from franca.catalogue import CatalogueBase
from franca.platform import db

# Foreign keys to tables of other modules, which have no catalogue model. A new one fails the test until it is added
# to a model or to this list.
FOREIGN_KEYS_OUTSIDE_THE_CATALOGUE = {("catalogue_goal_v", "goal_key", "study_goal")}

MODELS: dict[str, Table] = {name: table for name, table in CatalogueBase.metadata.tables.items()}


@pytest.fixture(scope="module")
def migrated(tmp_path_factory: pytest.TempPathFactory) -> sqlite3.Connection:
    path = tmp_path_factory.mktemp("models") / "franca.db"
    db.upgrade(path)
    return sqlite3.connect(path)


def storage_type(column: Column[object]) -> str:
    """The STRICT column type that a mapped Python type is stored as."""
    for mapped, stored in (
        (Boolean, "INTEGER"),
        (Integer, "INTEGER"),
        (Float, "REAL"),
        (JSON, "TEXT"),
        (String, "TEXT"),
        (LargeBinary, "BLOB"),
    ):
        if isinstance(column.type, mapped):
            return stored
    raise AssertionError(f"{column} has a type with no storage type: {column.type!r}")


def test_each_catalogue_table_has_a_model(migrated: sqlite3.Connection) -> None:
    tables = {
        name
        for (name,) in migrated.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name LIKE 'catalogue\\_%' ESCAPE '\\' "
            "AND sql NOT LIKE 'CREATE VIRTUAL%' AND name NOT LIKE 'catalogue_search_fts%'"
        )
    }
    assert set(MODELS) == tables


@pytest.mark.parametrize("name", sorted(MODELS))
def test_a_model_has_the_columns_of_its_table(migrated: sqlite3.Connection, name: str) -> None:
    table = MODELS[name]
    expected = [
        (column, kind, bool(notnull) or bool(pk), None if default is None else str(default), pk)
        for _cid, column, kind, notnull, default, pk in migrated.execute(f"PRAGMA table_info('{name}')")
    ]
    pk_columns = [column.name for column in table.primary_key.columns]
    actual = [
        (
            column.name,
            storage_type(column),
            not column.nullable,
            None if column.server_default is None else str(column.server_default.arg),  # type: ignore[attr-defined]
            pk_columns.index(column.name) + 1 if column.primary_key else 0,
        )
        for column in table.columns
    ]
    assert actual == expected


@pytest.mark.parametrize("name", sorted(MODELS))
def test_a_model_has_the_foreign_keys_of_its_table(migrated: sqlite3.Connection, name: str) -> None:
    groups: dict[int, list[tuple[object, ...]]] = {}
    for row in migrated.execute(f"PRAGMA foreign_key_list('{name}')"):
        groups.setdefault(row[0], []).append(row)
    expected = set()
    for rows in groups.values():
        parent = str(rows[0][2])
        if (name, rows[0][3], parent) in FOREIGN_KEYS_OUTSIDE_THE_CATALOGUE:
            continue
        remote = [row[4] for row in rows]
        if remote[0] is None:
            remote = [row[1] for row in migrated.execute(f"PRAGMA table_info('{parent}')") if row[5]]
        expected.add((tuple(row[3] for row in rows), parent, tuple(remote), rows[0][6]))
    actual = {
        (
            tuple(constraint.column_keys),
            constraint.referred_table.name,
            tuple(element.column.name for element in constraint.elements),
            constraint.ondelete or "NO ACTION",
        )
        for constraint in MODELS[name].constraints
        if isinstance(constraint, ForeignKeyConstraint)
    }
    assert actual == expected


@pytest.mark.parametrize("name", sorted(MODELS))
def test_a_column_mapped_as_bool_holds_0_or_1_only(migrated: sqlite3.Connection, name: str) -> None:
    (sql,) = migrated.execute("SELECT sql FROM sqlite_master WHERE name = ?", (name,)).fetchone()
    for column in MODELS[name].columns:
        if isinstance(column.type, Boolean):
            assert f"CHECK ({column.name} IS NULL OR {column.name} IN (0, 1))" in sql, column.name
