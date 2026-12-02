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


def add_grammar_point(connection: sqlite3.Connection) -> None:
    """A fixture pack version that is importing, with one grammar point (item 1)."""
    connection.execute(
        "INSERT INTO catalogue_pack (pack_id, language, name_en, script, direction, created_at) "
        "VALUES (1, 'fx', 'Fixture', 'Latn', 'ltr', '2026-12-01T08:00:00.000Z')"
    )
    connection.execute(
        "INSERT INTO catalogue_pack_version (pack_version_id, pack_id, version, content_sha256, signature, distribution, "
        "built_at, imported_at) VALUES (1, 1, '0.1.0', ?, x'00', 'shareable', '2026-12-01T08:00:00.000Z', "
        "'2026-12-01T08:00:00.000Z')",
        ("0" * 64,),
    )
    connection.execute(
        "INSERT INTO catalogue_item (item_id, pack_id, item_key, kind) VALUES (1, 1, 'fx:grammar:niet-geen', 'grammar_point')"
    )
    connection.execute(
        "INSERT INTO catalogue_grammar_point_v (pack_version_id, item_id, title_tl, title_en) VALUES (1, 1, 'Fixture', 'Fixture')"
    )


def add_explanation(path: Path, html: str | None = None) -> None:
    """The fixture grammar point with one explanation. html is given for a database that has the HTML columns, from
    revision 0006 on."""
    connection = sqlite3.connect(path)
    with connection:
        add_grammar_point(connection)
        if html is None:
            connection.execute(
                "INSERT INTO catalogue_explanation_v (pack_version_id, grammar_item_id, depth, section, body_en_md) "
                "VALUES (1, 1, 'short', 'concept', 'Fixture **text**')"
            )
        else:
            connection.execute(
                "INSERT INTO catalogue_explanation_v (pack_version_id, grammar_item_id, depth, section, body_en_md, body_en_html) "
                "VALUES (1, 1, 'short', 'concept', 'Fixture **text**', ?)",
                (html,),
            )
    connection.close()


def add_rule(path: Path, html: str | None = None, *, with_grammar_point: bool = True) -> None:
    """A rule of the fixture grammar point (item 2), with a reason in Markdown. html is given as for add_explanation."""
    connection = sqlite3.connect(path)
    with connection:
        if with_grammar_point:
            add_grammar_point(connection)
        connection.execute(
            "INSERT INTO catalogue_item (item_id, pack_id, item_key, kind) VALUES (2, 1, 'fx:grammar:niet-geen-rule', 'rule')"
        )
        columns, values = ("", "") if html is None else (", why_en_html", ", ?")
        connection.execute(
            f"INSERT INTO catalogue_rule_v (pack_version_id, item_id, grammar_item_id, rule_type, title_tl, title_en, why_en_md{columns}) "  # noqa: S608 (fixed text)
            f"VALUES (1, 2, 1, 'decision', 'Fixture', 'Fixture', 'Fixture **reason**'{values})",
            () if html is None else (html,),
        )
    connection.close()


def test_the_rule_card_html_migration_stops_when_there_are_explanations_without_html(tmp_path: Path) -> None:
    path = tmp_path / "franca.db"
    db.upgrade(path, "0005")
    add_explanation(path)
    with pytest.raises(RuntimeError, match="catalogue_explanation_v has rows.*Delete their pack versions before the upgrade"):
        db.upgrade(path, "0006")
    connection = sqlite3.connect(path)
    assert connection.execute("SELECT version_num FROM alembic_version").fetchone() == ("0005",)
    assert connection.execute("SELECT count(*) FROM catalogue_explanation_v").fetchone() == (1,)


def test_the_rule_card_html_migration_stops_when_there_are_rules_without_html(tmp_path: Path) -> None:
    path = tmp_path / "franca.db"
    db.upgrade(path, "0005")
    add_rule(path)
    with pytest.raises(RuntimeError, match="catalogue_rule_v has rows.*Delete their pack versions before the upgrade"):
        db.upgrade(path, "0006")
    connection = sqlite3.connect(path)
    assert connection.execute("SELECT version_num FROM alembic_version").fetchone() == ("0005",)
    assert connection.execute("SELECT count(*) FROM catalogue_rule_v").fetchone() == (1,)


def test_undoing_the_rule_card_html_migration_keeps_the_markdown(tmp_path: Path) -> None:
    path = tmp_path / "franca.db"
    db.upgrade(path, "0006")
    add_explanation(path, "<p>Fixture <strong>text</strong></p>\n")
    add_rule(path, "<p>Fixture <strong>reason</strong></p>\n", with_grammar_point=False)
    db.downgrade(path, "0005")
    connection = sqlite3.connect(path)
    assert connection.execute("SELECT body_en_md, body_tl_md FROM catalogue_explanation_v").fetchall() == [("Fixture **text**", None)]
    assert connection.execute("SELECT why_en_md FROM catalogue_rule_v").fetchall() == [("Fixture **reason**",)]
    triggers = connection.execute("SELECT name FROM sqlite_master WHERE type = 'trigger' AND tbl_name = 'catalogue_explanation_v'")
    assert len(triggers.fetchall()) == 3


def test_the_focus_and_photo_migration_keeps_rule_examples_and_lists_photos_in_use(tmp_path: Path) -> None:
    # Revision 0007 (stories E03-008 and E04-007) adds the focus of a rule example and the photos of activities to
    # catalogue_media_in_use. A rule example of an earlier import keeps its row, with no focus.
    path = tmp_path / "franca.db"
    db.upgrade(path, "0006")
    add_rule(path, "<p>Fixture <strong>reason</strong></p>\n")
    photo = "c" * 64
    connection = sqlite3.connect(path)
    with connection:
        connection.execute(
            "INSERT INTO catalogue_rule_example_v (pack_version_id, rule_item_id, example_no, text_tl, text_en) "
            "VALUES (1, 2, 1, 'Fixture example.', 'Fixture example.')"
        )
        connection.execute("INSERT INTO catalogue_item (item_id, pack_id, item_key, kind) VALUES (3, 1, 'fx:lesson:a#photos', 'activity')")
        connection.execute(
            "INSERT INTO catalogue_activity_v (pack_version_id, item_id, position, activity_type, purpose, payload) "
            "VALUES (1, 3, 0, 'scene_video', 'practice', ?)",
            (f'{{"variant": "audio_with_photos", "photos": ["{photo}"]}}',),
        )
    assert connection.execute("SELECT sha256 FROM catalogue_media_in_use").fetchall() == []
    connection.close()
    db.upgrade(path, "0007")
    connection = sqlite3.connect(path)
    assert connection.execute("SELECT text_tl, focus_start, focus_end FROM catalogue_rule_example_v").fetchall() == [
        ("Fixture example.", None, None)
    ]
    assert connection.execute("SELECT sha256 FROM catalogue_media_in_use").fetchall() == [(photo,)]
    # The triggers on media rights read the photos from 0007 on. The fixture version is shareable.
    with connection:
        connection.execute(
            "INSERT INTO catalogue_media_asset (sha256, mime, byte_size, licence_code, rights_scope, added_at) "
            "VALUES (?, 'image/webp', 3, 'owned-copy', 'private', '2026-12-01T08:00:00.000Z')",
            (photo,),
        )
    with pytest.raises(sqlite3.IntegrityError, match="private media"), connection:
        connection.execute("UPDATE catalogue_pack_version SET status = 'active', activated_at = '2026-12-01T08:00:00.000Z'")
    connection.close()


def test_undoing_the_focus_migration_keeps_the_rule_examples(tmp_path: Path) -> None:
    path = tmp_path / "franca.db"
    db.upgrade(path, "0007")
    add_rule(path, "<p>Fixture <strong>reason</strong></p>\n")
    connection = sqlite3.connect(path)
    with connection:
        connection.execute(
            "INSERT INTO catalogue_rule_example_v (pack_version_id, rule_item_id, example_no, text_tl, text_en, focus_start, focus_end) "
            "VALUES (1, 2, 1, 'Fixture example.', 'Fixture example.', 8, 15)"
        )
    connection.close()
    db.downgrade(path, "0006")
    connection = sqlite3.connect(path)
    assert connection.execute("SELECT example_no, text_tl FROM catalogue_rule_example_v").fetchall() == [(1, "Fixture example.")]
    connection.close()


ATTEMPT_INDEXES = ["study_attempt_activity", "study_attempt_activity_type", "study_attempt_item", "study_attempt_session"]


def add_study_session(connection: sqlite3.Connection) -> None:
    """The fixture grammar point (item 1) and learner 1 of the fixture pack, with study session 1."""
    add_grammar_point(connection)
    connection.execute("INSERT INTO catalogue_variety (variety_id, pack_id, code, name_en, productive) VALUES (1, 1, 'fx', 'Fixture', 1)")
    connection.execute(
        "INSERT INTO identity_learner (learner_id, uuid, display_name, created_at) VALUES (1, ?, 'Fixture', '2026-12-01T08:00:00.000Z')",
        ("00000000-0000-4000-8000-000000000001",),
    )
    connection.execute(
        "INSERT INTO study_enrolment (enrolment_id, learner_id, pack_id, variety_id, started_at) "
        "VALUES (1, 1, 1, 1, '2026-12-01T08:00:00.000Z')"
    )
    connection.execute(
        "INSERT INTO study_session (session_id, uuid, enrolment_id, kind, pack_version, device_kind, started_at) "
        "VALUES (1, ?, 1, 'review', '0.1.0', 'desktop', '2026-12-01T08:00:00.000Z')",
        ("00000000-0000-4000-8000-000000000002",),
    )


def add_attempt(path: Path, tolerance: str | None = None) -> None:
    """A learner of the fixture pack with one answer to the fixture grammar point (item 1) in a run, and one step of
    step by step for that answer. tolerance is given for a database that has study_attempt.typo_tolerance, from
    revision 0008 on."""
    connection = sqlite3.connect(path)
    with connection:
        add_study_session(connection)
        columns, values = ("", "") if tolerance is None else (", typo_tolerance", ", ?")
        connection.execute(
            "INSERT INTO study_attempt (attempt_id, uuid, session_id, activity_type, item_id, direction, input_mode, response, "  # noqa: S608 (fixed text)
            f"is_correct, started_at, answered_at{columns}) VALUES (1, ?, 1, 'retrieval_card', 1, 'recall', 'typed', 'fixture', 0, "
            f"'2026-12-01T08:00:00.000Z', '2026-12-01T08:00:05.000Z'{values})",
            ("00000000-0000-4000-8000-000000000003",) if tolerance is None else ("00000000-0000-4000-8000-000000000003", tolerance),
        )
        connection.execute("INSERT INTO study_help_step (attempt_id, position, step_item_id, is_correct) VALUES (1, 1, 1, 0)")
    connection.close()


def test_the_attempt_tolerance_migration_keeps_older_answers_with_no_tolerance(tmp_path: Path) -> None:
    # Revision 0008 (story E06-013) adds study_attempt.typo_tolerance. An answer saved before it keeps its row, with
    # no tolerance, and the column has the values of identity_preferences.typo_tolerance.
    path = tmp_path / "franca.db"
    db.upgrade(path, "0007")
    add_attempt(path)
    db.upgrade(path, "0008")
    connection = sqlite3.connect(path)
    assert connection.execute("SELECT response, is_correct, typo_tolerance FROM study_attempt").fetchall() == [("fixture", 0, None)]
    assert connection.execute("SELECT attempt_id, position FROM study_help_step").fetchall() == [(1, 1)]
    with connection:
        for tolerance in ("strict", "accents_strict", "lenient"):
            connection.execute("UPDATE study_attempt SET typo_tolerance = ?", (tolerance,))
    with pytest.raises(sqlite3.IntegrityError, match="CHECK constraint failed"), connection:
        connection.execute("UPDATE study_attempt SET typo_tolerance = 'loose'")
    connection.close()


def test_undoing_the_attempt_tolerance_migration_keeps_the_answers(tmp_path: Path) -> None:
    # The column is dropped in place, so the answer, the rows that refer to it, the indexes and the trigger of
    # study_attempt are kept.
    path = tmp_path / "franca.db"
    db.upgrade(path, "0008")
    add_attempt(path, "strict")
    db.downgrade(path, "0007")
    connection = sqlite3.connect(path)
    assert connection.execute("SELECT attempt_id, response, is_correct FROM study_attempt").fetchall() == [(1, "fixture", 0)]
    assert connection.execute("SELECT attempt_id, position FROM study_help_step").fetchall() == [(1, 1)]
    found = connection.execute(
        "SELECT type, name FROM sqlite_master WHERE tbl_name = 'study_attempt' AND sql IS NOT NULL ORDER BY type, name"
    )
    assert found.fetchall() == [
        *(("index", name) for name in ATTEMPT_INDEXES),
        ("table", "study_attempt"),
        ("trigger", "study_attempt_same_pack"),
    ]
    connection.close()


def test_the_definite_article_migration_adds_an_empty_table_with_its_guards(tmp_path: Path) -> None:
    # Revision 0009 (story E03-009) adds catalogue_definite_article_v. A pack version imported before it has no
    # articles, and the rows of a version can be added only while it is importing.
    path = tmp_path / "franca.db"
    db.upgrade(path, "0008")
    connection = sqlite3.connect(path)
    with connection:
        add_grammar_point(connection)
    connection.close()
    db.upgrade(path, "0009")
    connection = sqlite3.connect(path)
    assert connection.execute("SELECT count(*) FROM catalogue_definite_article_v").fetchone() == (0,)
    with connection:
        connection.execute("INSERT INTO catalogue_definite_article_v VALUES (1, 'Gender', 'Com', 'fa')")
        connection.execute("UPDATE catalogue_pack_version SET status = 'active', activated_at = '2026-12-01T09:00:00.000Z'")
    with pytest.raises(sqlite3.IntegrityError, match="only while its pack version is importing"), connection:
        connection.execute("INSERT INTO catalogue_definite_article_v VALUES (1, 'Gender', 'Neut', 'fo')")
    connection.close()


def test_undoing_the_definite_article_migration_drops_the_table_and_its_guards(tmp_path: Path) -> None:
    path = tmp_path / "franca.db"
    db.upgrade(path, "0009")
    db.downgrade(path, "0008")
    connection = sqlite3.connect(path)
    found = connection.execute("SELECT name FROM sqlite_master WHERE name LIKE 'catalogue_definite_article_v%'")
    assert found.fetchall() == []
    connection.close()


SIGNED_IN = "2026-09-01T08:00:00.123Z"
# 90 days after SIGNED_IN, the latest end of a session under decision record 0006.
LIMIT = "2026-11-30T08:00:00.123Z"
# The passkey that session 1 was signed in with.
PASSKEY = b"k" * 16
# (last_seen_at, expires_at, revoked_at) of sessions 1 to 4, which were all signed in at SIGNED_IN. Session 1 ends on the
# limit to the millisecond. Sessions 2 and 3 were extended past the limit, which the server did before the 90 days were
# added: session 2 by 1 ms, session 3 by more than a month. Session 3 was last used after the limit, so its end at the
# limit is earlier than last_seen_at. Session 4 is the newest and was signed out.
SESSIONS = {
    1: ("2026-11-10T08:00:00.000Z", LIMIT, None),
    2: ("2026-11-20T08:00:00.000Z", "2026-11-30T08:00:00.124Z", None),
    3: ("2026-12-05T08:00:00.000Z", "2027-01-04T08:00:00.000Z", None),
    4: (SIGNED_IN, "2026-10-01T08:00:00.123Z", "2026-09-02T08:00:00.000Z"),
}
# The sessions as revision 0010 leaves them.
WITHIN_LIMIT = {**SESSIONS, 2: (SESSIONS[2][0], LIMIT, None), 3: (SESSIONS[3][0], LIMIT, None)}
AUTH_SESSION_INDEXES = ["identity_auth_session_expires", "identity_auth_session_learner", "identity_auth_session_passkey"]
SessionRow = tuple[int, int, bytes, str, str, str, str, str, str | None, bytes | None]


def session_rows(sessions: dict[int, tuple[str, str, str | None]]) -> list[SessionRow]:
    """All the columns of identity_auth_session for the given sessions, in the order of the table."""
    return [
        (
            session_id,
            1,
            bytes([session_id]) * 32,
            "desktop",
            f"Browser {session_id}",
            SIGNED_IN,
            seen,
            expires,
            revoked,
            PASSKEY if session_id == 1 else None,
        )
        for session_id, (seen, expires, revoked) in sessions.items()
    ]


def add_sessions_and_claimed_handover(path: Path, sessions: dict[int, tuple[str, str, str | None]]) -> None:
    """Learner 1 with a passkey and the given sign-in sessions, and a handover in study session 1 that session 2
    claimed."""
    connection = sqlite3.connect(path)
    connection.execute("PRAGMA foreign_keys = ON")
    with connection:
        add_study_session(connection)
        connection.execute(
            "INSERT INTO identity_passkey (credential_id, learner_id, public_key, created_at) VALUES (?, 1, ?, ?)",
            (PASSKEY, b"public key", SIGNED_IN),
        )
        connection.executemany(
            "INSERT INTO identity_auth_session (auth_session_id, learner_id, token_hash, device_kind, user_agent, created_at, "
            "last_seen_at, expires_at, revoked_at, passkey_credential_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            session_rows(sessions),
        )
        connection.execute(
            "INSERT INTO study_handover (handover_id, session_id, activity_item_id, token_hash, created_at, expires_at, claimed_at, "
            "claimed_by_auth_session_id) VALUES (1, 1, 1, ?, '2026-11-20T08:00:00.000Z', '2026-11-20T08:10:00.000Z', "
            "'2026-11-20T08:01:00.000Z', 2)",
            (b"h" * 32,),
        )
    connection.close()


def sessions_in(connection: sqlite3.Connection) -> list[SessionRow]:
    return connection.execute("SELECT * FROM identity_auth_session ORDER BY auth_session_id").fetchall()


def test_the_session_limit_migration_ends_older_sessions_at_the_90_day_limit(tmp_path: Path) -> None:
    # Revision 0010 (story E02-014) adds a CHECK that a session ends 90 days after the sign-in at the latest, by
    # building identity_auth_session again. A session that ends later is ended at the limit, which is when the server
    # stops accepting it. No session is deleted, and the handover keeps its session.
    path = tmp_path / "franca.db"
    db.upgrade(path, "0009")
    add_sessions_and_claimed_handover(path, SESSIONS)
    db.upgrade(path, "0010")
    connection = sqlite3.connect(path)
    connection.execute("PRAGMA foreign_keys = ON")
    assert sessions_in(connection) == session_rows(WITHIN_LIMIT)
    assert connection.execute("SELECT claimed_by_auth_session_id FROM study_handover").fetchall() == [(2,)]
    assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
    indexes = connection.execute("SELECT name FROM sqlite_master WHERE type = 'index' AND tbl_name = 'identity_auth_session' ORDER BY name")
    assert [name for (name,) in indexes if not name.startswith("sqlite_")] == AUTH_SESSION_INDEXES
    # The view leaves out session 2, which the handover names, and session 4, the newest.
    listed = connection.execute("SELECT row_id FROM retention_expired WHERE table_name = 'identity_auth_session' ORDER BY row_id")
    assert listed.fetchall() == [(1,), (3,)]
    with pytest.raises(sqlite3.IntegrityError, match="CHECK constraint failed"), connection:
        connection.execute("UPDATE identity_auth_session SET expires_at = '2026-11-30T08:00:00.124Z' WHERE auth_session_id = 2")
    # The handover still refers to its session, so the session cannot be deleted while the handover is claimed.
    with pytest.raises(sqlite3.IntegrityError, match="CHECK constraint failed"), connection:
        connection.execute("DELETE FROM identity_auth_session WHERE auth_session_id = 2")
    with connection:
        new_id = connection.execute(
            "INSERT INTO identity_auth_session (learner_id, token_hash, device_kind, created_at, last_seen_at, expires_at) "
            "VALUES (1, ?, 'phone', ?, ?, ?) RETURNING auth_session_id",
            (b"n" * 32, LIMIT, LIMIT, "2026-12-30T08:00:00.123Z"),
        ).fetchone()
    assert new_id == (5,)
    connection.close()


def test_undoing_the_session_limit_migration_keeps_the_sessions_and_the_handover(tmp_path: Path) -> None:
    # The table is built again without the CHECK. An end date that the upgrade moved to the limit stays there,
    # because the date before it is not stored.
    path = tmp_path / "franca.db"
    db.upgrade(path, "0010")
    add_sessions_and_claimed_handover(path, WITHIN_LIMIT)
    db.downgrade(path, "0009")
    connection = sqlite3.connect(path)
    connection.execute("PRAGMA foreign_keys = ON")
    assert sessions_in(connection) == session_rows(WITHIN_LIMIT)
    assert connection.execute("SELECT claimed_by_auth_session_id FROM study_handover").fetchall() == [(2,)]
    assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
    indexes = connection.execute("SELECT name FROM sqlite_master WHERE type = 'index' AND tbl_name = 'identity_auth_session' ORDER BY name")
    assert [name for (name,) in indexes if not name.startswith("sqlite_")] == AUTH_SESSION_INDEXES
    with connection:
        connection.execute("UPDATE identity_auth_session SET expires_at = '2026-11-30T08:00:00.124Z' WHERE auth_session_id = 2")
    listed = connection.execute("SELECT row_id FROM retention_expired WHERE table_name = 'identity_auth_session' ORDER BY row_id")
    assert listed.fetchall() == [(1,), (2,), (3,), (4,)]
    connection.close()


def test_the_session_limit_migration_is_undone_when_a_handover_names_a_missing_session(tmp_path: Path) -> None:
    # SQLite forgets its count of deferred foreign key errors when defer_foreign_keys is turned off, so revision 0010
    # checks the claimed handovers itself before that. Here the session of the claimed handover was deleted while
    # foreign keys were off, and the upgrade is undone.
    path = tmp_path / "franca.db"
    db.upgrade(path, "0009")
    add_sessions_and_claimed_handover(path, SESSIONS)
    connection = sqlite3.connect(path)  # foreign keys are off here
    with connection:
        connection.execute("DELETE FROM identity_auth_session WHERE auth_session_id = 2")
    connection.close()

    with pytest.raises(RuntimeError, match="1 claimed handover names a sign-in session that is not in the database"):
        db.upgrade(path, "0010")

    connection = sqlite3.connect(path)
    assert connection.execute("SELECT version_num FROM alembic_version").fetchall() == [("0009",)]
    assert sessions_in(connection) == session_rows({n: SESSIONS[n] for n in (1, 3, 4)})
    assert connection.execute("SELECT claimed_by_auth_session_id FROM study_handover").fetchall() == [(2,)]
    connection.close()
