"""Checks from pytest-alembic: one head revision, the history upgrades from empty, and each migration after the baseline
can be undone. The baseline cannot be undone (a backup is restored instead), so the downgrades stop at 0001."""

import sqlite3
from pathlib import Path

import pytest
from pytest_alembic import Config
from pytest_alembic.tests import test_single_head_revision, test_up_down_consistency, test_upgrade  # noqa: F401
from sqlalchemy import Engine

from franca.platform import db
from test_database import schema_of

BASELINE = "0001"


@pytest.fixture
def alembic_config() -> Config:
    return Config(alembic_config=db.alembic_config(), minimum_downgrade_revision=BASELINE)


@pytest.fixture
def alembic_engine(tmp_path: Path) -> Engine:
    return db.make_engine(tmp_path / "pytest-alembic.db")


def revisions_after_baseline() -> list[str]:
    from alembic.script import ScriptDirectory

    script = ScriptDirectory.from_config(db.alembic_config())
    return [r.revision for r in reversed(list(script.walk_revisions())) if r.revision != BASELINE]


def state_of(path: Path) -> dict[str, object]:
    """The schema and the rows of each table, so that a downgrade that leaves rows behind is found as well.

    The columns of a table are compared by name and not by position. SQLite adds a column at the end of a table, so
    a column that a downgrade puts back (english_layer in 0003) comes after the others, and that changes nothing a
    query can see. The rows are compared the same way."""
    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    tables = [
        name
        for (name,) in connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' "
            "AND name NOT IN ('alembic_version') AND sql NOT LIKE 'CREATE VIRTUAL%' AND name NOT LIKE '%_fts_%'"
        )
    ]
    rows = {}
    for name in tables:
        found = connection.execute(f'SELECT * FROM "{name}"')  # noqa: S608 (names from sqlite_master)
        rows[name] = sorted(repr(sorted(dict(row).items())) for row in found)
    connection.row_factory = None
    schema = schema_of(connection)
    for key, value in schema.items():
        if key.startswith("table ") and isinstance(value, dict):
            value["columns"] = sorted(column[1:] for column in value["columns"])
    return {"schema": schema, "rows": rows}


def test_the_latest_migration_can_be_undone_and_done_again(tmp_path: Path) -> None:
    path = tmp_path / "franca.db"
    db.upgrade(path)
    db.downgrade(path, BASELINE)
    db.upgrade(path)


@pytest.mark.parametrize("revision", revisions_after_baseline())
def test_a_downgrade_puts_the_database_back_as_it_was_before_the_upgrade(tmp_path: Path, revision: str) -> None:
    from alembic.script import ScriptDirectory

    previous = ScriptDirectory.from_config(db.alembic_config()).get_revision(revision).down_revision
    assert isinstance(previous, str)
    path = tmp_path / "franca.db"
    db.upgrade(path, previous)
    before = state_of(path)
    db.upgrade(path, revision)
    db.downgrade(path, previous)
    assert state_of(path) == before
