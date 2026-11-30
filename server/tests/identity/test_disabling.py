"""Disabling and enabling a learner, and withdrawn or expired invitations (ASVS 5.0 7.4.2). The owner's screen for this
is story E02-008; these tests cover the server's part."""

import sqlite3
from datetime import timedelta
from pathlib import Path

import pytest
from identity_helpers import NOW, api_client, new_session, sign_in
from sqlalchemy import Connection, text

from franca import identity

FRIEND = "friend@example.org"


def friend(connection: Connection) -> tuple[identity.Learner, identity.Learner]:
    owner = sign_in(connection)
    identity.invite(connection, owner, FRIEND, NOW)
    return owner, sign_in(connection, "g-friend", FRIEND)


def open_sessions(connection: Connection, learner: identity.Learner) -> int:
    return int(
        connection.execute(
            text("SELECT count(*) FROM identity_auth_session WHERE learner_id = :id AND revoked_at IS NULL"), {"id": learner.learner_id}
        ).scalar_one()
    )


def test_disabling_a_learner_ends_all_their_sessions(connection: Connection) -> None:
    owner, learner = friend(connection)
    tokens = [identity.start_session(connection, learner, "pytest", NOW) for _ in range(3)]
    owners_session = identity.start_session(connection, owner, "pytest", NOW)

    ended = identity.disable_learner(connection, owner, learner.uuid, NOW)

    assert ended == 3
    assert open_sessions(connection, learner) == 0
    assert all(identity.learner_for_session(connection, token, NOW) is None for token in tokens)
    assert identity.learner_for_session(connection, owners_session, NOW) is not None


def test_enabling_a_learner_again_does_not_bring_their_old_sessions_back(connection: Connection) -> None:
    owner, learner = friend(connection)
    token = identity.start_session(connection, learner, "pytest", NOW)
    identity.disable_learner(connection, owner, learner.uuid, NOW)

    identity.enable_learner(connection, owner, learner.uuid, NOW + timedelta(minutes=5))

    assert identity.learner_for_session(connection, token, NOW + timedelta(minutes=5)) is None
    assert sign_in(connection, "g-friend", FRIEND, now=NOW + timedelta(minutes=6)) == learner


def test_disabling_and_enabling_are_written_to_the_audit_log(connection: Connection) -> None:
    owner, learner = friend(connection)
    identity.start_session(connection, learner, "pytest", NOW)
    identity.disable_learner(connection, owner, learner.uuid, NOW)
    identity.enable_learner(connection, owner, learner.uuid, NOW)

    rows = connection.execute(
        text("SELECT learner_id, event, detail FROM identity_audit_event WHERE event LIKE 'learner_%' ORDER BY audit_event_id")
    ).all()

    assert [(r.learner_id, r.event) for r in rows] == [(learner.learner_id, "learner_disabled"), (learner.learner_id, "learner_enabled")]
    assert '"sessions_ended": "1"' in rows[0].detail


def test_only_the_owner_can_disable_a_learner_and_the_owner_cannot_be_disabled(connection: Connection) -> None:
    owner, learner = friend(connection)
    with pytest.raises(identity.NotAllowed):
        identity.disable_learner(connection, learner, owner.uuid, NOW)
    with pytest.raises(identity.NotAllowed):
        identity.disable_learner(connection, owner, owner.uuid, NOW)
    with pytest.raises(identity.NotAllowed):
        identity.enable_learner(connection, learner, learner.uuid, NOW)
    with pytest.raises(LookupError):
        identity.disable_learner(connection, owner, "00000000-0000-4000-8000-000000000000", NOW)


def test_a_session_of_a_learner_disabled_in_the_database_is_ended_when_it_is_next_used(database_path: Path) -> None:
    # Before story E02-008 the owner can only disable a learner by changing the database, with help.
    client = api_client(database_path)
    _, token = new_session(database_path, subject="g-friend", email=FRIEND)
    client.cookies.set("__Host-franca_session", token)
    with sqlite3.connect(database_path) as db:
        db.execute("UPDATE identity_learner SET status = 'disabled' WHERE role = 'learner'")
    assert client.get("/api/v1/me").status_code == 401

    with sqlite3.connect(database_path) as db:
        db.execute("UPDATE identity_learner SET status = 'active' WHERE role = 'learner'")

    assert client.get("/api/v1/me").status_code == 401


def test_a_withdrawn_invitation_cannot_be_used(connection: Connection) -> None:
    owner = sign_in(connection)
    identity.invite(connection, owner, FRIEND, NOW)

    identity.withdraw_invitation(connection, owner, FRIEND, NOW + timedelta(hours=1))

    with pytest.raises(identity.SignInRefused) as refused:
        sign_in(connection, "g-friend", FRIEND, now=NOW + timedelta(hours=2))
    assert refused.value.reason == "not_invited"
    assert [i.status for i in identity.list_invitations(connection, owner, NOW + timedelta(hours=2))] == ["withdrawn"]
    event = connection.execute(text("SELECT event FROM identity_audit_event WHERE event = 'invitation_revoked'")).scalar_one()
    assert event == "invitation_revoked"


def test_only_the_owner_can_withdraw_an_open_invitation(connection: Connection) -> None:
    owner, learner = friend(connection)
    identity.invite(connection, owner, "other@example.org", NOW)
    with pytest.raises(identity.NotAllowed):
        identity.withdraw_invitation(connection, learner, "other@example.org", NOW)
    with pytest.raises(LookupError):
        identity.withdraw_invitation(connection, owner, FRIEND, NOW)  # accepted already


def test_an_expired_invitation_cannot_be_used(connection: Connection) -> None:
    owner = sign_in(connection)
    identity.invite(connection, owner, FRIEND, NOW)

    with pytest.raises(identity.SignInRefused) as refused:
        sign_in(connection, "g-friend", FRIEND, now=NOW + timedelta(days=identity.INVITATION_DAYS, seconds=1))

    assert refused.value.reason == "not_invited"
    assert [i.status for i in identity.list_invitations(connection, owner, NOW + timedelta(days=15))] == ["expired"]
