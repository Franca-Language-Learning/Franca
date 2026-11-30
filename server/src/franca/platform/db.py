"""Database access: SQLite through SQLAlchemy, with the schema built and upgraded by Alembic migrations.

The schema contract is contracts/db/schema.sql. The migrations in migrations/versions are applied in order to reach
it, and tests/test_database.py checks that together they build exactly the contract schema.
"""

from pathlib import Path
from typing import Any

from alembic import command
from alembic.config import Config
from sqlalchemy import Connection, Engine, create_engine, event

# How long a statement waits for a lock held by another connection before it fails with "database is locked", in
# milliseconds. SQLite does not accept a bound parameter in a PRAGMA, so the number is written in the statement.
BUSY_TIMEOUT = "PRAGMA busy_timeout = 5000"
# The same for the health check's read, which has to answer within the health check's own time limit.
HEALTH_BUSY_TIMEOUT = "PRAGMA busy_timeout = 1000"


def _sqlite_settings(dbapi_connection: Any, _record: Any) -> None:
    # The Python sqlite3 driver starts a transaction only before INSERT, UPDATE or DELETE, so DDL in a migration would
    # not be undone after an error. Its own transaction handling is switched off here, and SQLAlchemy sends BEGIN
    # itself (_begin below), so a failed migration leaves the database as it was.
    dbapi_connection.isolation_level = None
    # Foreign keys are off by default in SQLite and cannot be changed inside a transaction, so they are switched on
    # for each connection. With WAL, readers and the writer can work at the same time. Litestream also needs WAL.
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys = ON")
    cursor.execute("PRAGMA journal_mode = WAL")
    cursor.execute(BUSY_TIMEOUT)
    cursor.execute("PRAGMA synchronous = NORMAL")
    cursor.close()


def _begin(connection: Connection) -> None:
    # IMMEDIATE takes the write lock at the start, so two requests that read and then write wait for each other
    # (up to the busy timeout) instead of one failing with "database is locked". With a few learners the wait is short.
    connection.exec_driver_sql("BEGIN IMMEDIATE")


def make_engine(path: Path | str) -> Engine:
    engine = create_engine(f"sqlite:///{path}")
    event.listen(engine, "connect", _sqlite_settings)
    event.listen(engine, "begin", _begin)
    return engine


def database_answers(engine: Engine) -> bool:
    """Whether the database can be read: one read of the row that names the schema version. The read is made without
    a transaction, so with WAL it does not wait for a request that is writing, and it takes no lock that a writer
    would wait for. A missing table, a file that is not a database, a disk error or a lock held past the short busy
    timeout give False."""
    try:
        connection = engine.raw_connection()
    except Exception:  # noqa: BLE001 - any failure to open the database means that it cannot be used
        return False
    try:
        cursor = connection.cursor()
        cursor.execute(HEALTH_BUSY_TIMEOUT)
        try:
            cursor.execute("SELECT version_num FROM alembic_version")
            return cursor.fetchone() is not None
        finally:
            cursor.execute(BUSY_TIMEOUT)
            cursor.close()
    except Exception:  # noqa: BLE001 - any failure to read the database means that it cannot be used
        return False
    finally:
        connection.close()


def alembic_config(engine: Engine | None = None) -> Config:
    config = Config()
    config.set_main_option("script_location", "franca.platform:migrations")
    if engine is not None:
        config.attributes["engine"] = engine
    return config


def upgrade(path: Path | str, revision: str = "head") -> None:
    engine = make_engine(path)
    try:
        command.upgrade(alembic_config(engine), revision)
    finally:
        engine.dispose()


def downgrade(path: Path | str, revision: str) -> None:
    engine = make_engine(path)
    try:
        command.downgrade(alembic_config(engine), revision)
    finally:
        engine.dispose()
