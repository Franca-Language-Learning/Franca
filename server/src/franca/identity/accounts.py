"""Accounts, Google sign-in, invitations and sign-in sessions (story E02-001).

Franca stores no passwords. A person signs in with a Google account whose e-mail address Google has verified.
The first time, an account is made for them if:
- their address is the owner address given at installation and there is no owner yet, or
- the owner has invited their address, and the invitation has not expired or been withdrawn.

After that, the Google account is recognised by its subject id, which stays the same if the address changes.

A sign-in session ends 30 days after it was last used, and 90 days after the sign-in at the latest, however often it
is used. The reasons for both limits are in decision record 0006. A session that has ended is deleted 30 days later.
"""

import base64
import hashlib
import json
import secrets
import unicodedata
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Literal

from sqlalchemy import Connection, text

from franca.platform import iso

# The session ends after this many days without use (the idle timeout).
SESSION_DAYS = 30
# The session ends this many days after the sign-in, however often it is used (the absolute lifetime).
SESSION_MAX_DAYS = 90
# Sessions that were signed out or expired are deleted this many days later.
ENDED_SESSION_RETENTION_DAYS = 30
INVITATION_DAYS = 14
# A session's last use is written at most once an hour, so most requests only read.
SESSION_REFRESH = timedelta(hours=1)


@dataclass(frozen=True, slots=True)
class Learner:
    learner_id: int
    uuid: str
    display_name: str
    role: str


# The status of an invitation is worked out from its row in identity_invitation, which has no status column.
InvitationStatus = Literal["open", "accepted", "withdrawn", "expired"]


@dataclass(frozen=True, slots=True)
class Invitation:
    invitation_id: int
    email: str
    created_at: str
    expires_at: str
    status: InvitationStatus


class SignInRefused(Exception):
    """Reasons: email_not_verified, not_invited, disabled."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class NotAllowed(Exception):
    pass


class OwnerCannotBeDisabled(NotAllowed):
    """The owner asked to disable or enable their own account. The owner's status cannot be changed, so that the
    installation always has someone who can sign in and manage it."""


@dataclass(frozen=True, slots=True)
class LearnerSummary:
    """A learner as the owner's screen for learners lists them (story E02-008). email is the address of the learner's
    Google account, or None when they have none."""

    uuid: str
    display_name: str
    email: str | None
    role: Literal["owner", "learner"]
    status: Literal["active", "disabled"]
    created_at: str


def normalise_email(email: str) -> str:
    """The form in which addresses are stored and compared: NFC and casefolded, as in the schema."""
    return unicodedata.normalize("NFC", email.strip()).casefold()


def record_event(connection: Connection, learner_id: int | None, event: str, now: datetime, detail: dict[str, str] | None = None) -> None:
    """Adds a security event to the audit log. The detail has no secrets in it."""
    connection.execute(
        text("INSERT INTO identity_audit_event (learner_id, event, detail, at) VALUES (:learner, :event, :detail, :now)"),
        {"learner": learner_id, "event": event, "detail": json.dumps(detail) if detail else None, "now": iso(now)},
    )


def _email_domain(email: str) -> str:
    """The part of an address after the @, which is the most of an address that the audit log keeps."""
    return normalise_email(email).rpartition("@")[2][:255]


def record_sign_in_failure(
    connection: Connection, learner_id: int | None, method: str, reason: str, now: datetime, *, email: str | None = None
) -> None:
    """Adds a refused sign-in to the audit log, with the learner when they are known and the domain of the address
    when there is one."""
    detail = {"method": method, "reason": reason}
    if email:
        detail["domain"] = _email_domain(email)
    record_event(connection, learner_id, "sign_in_failed", now, detail)


def _refuse(connection: Connection, reason: str, now: datetime, *, email: str, learner_id: int | None = None) -> SignInRefused:
    record_sign_in_failure(connection, learner_id, "google", reason, now, email=email)
    return SignInRefused(reason)


def _learner(row: Sequence[Any]) -> Learner:
    return Learner(int(row[0]), str(row[1]), str(row[2]), str(row[3]))


def _display_name(name: str | None, email: str) -> str:
    chosen = (name or "").strip() or email.split("@", 1)[0]
    return chosen[:60]


def _create_learner(connection: Connection, display_name: str, role: str, now: datetime) -> Learner:
    learner_uuid = str(uuid.uuid4())
    learner_id = connection.execute(
        text("INSERT INTO identity_learner (uuid, display_name, role, created_at) VALUES (:uuid, :name, :role, :now) RETURNING learner_id"),
        {"uuid": learner_uuid, "name": display_name, "role": role, "now": iso(now)},
    ).scalar_one()
    return Learner(learner_id, learner_uuid, display_name, role)


def sign_in_with_google(
    connection: Connection,
    *,
    subject: str,
    email: str,
    email_verified: bool,
    name: str | None,
    owner_email: str | None,
    now: datetime,
) -> Learner:
    """The learner for this Google account. A refusal is written to the audit log before SignInRefused is raised, so
    the caller commits the transaction also then."""
    if not email_verified:
        raise _refuse(connection, "email_not_verified", now, email=email)

    known = connection.execute(
        text(
            "SELECT l.learner_id, l.uuid, l.display_name, l.role, l.status FROM identity_external_identity e "
            "JOIN identity_learner l USING (learner_id) WHERE e.provider = 'google' AND e.subject = :subject"
        ),
        {"subject": subject},
    ).one_or_none()
    if known is not None:
        if known.status != "active":
            raise _refuse(connection, "disabled", now, email=email, learner_id=known.learner_id)
        connection.execute(
            text(
                "UPDATE identity_external_identity SET last_used_at = :now, email = :email WHERE provider = 'google' AND subject = :subject"
            ),
            {"now": iso(now), "email": email, "subject": subject},
        )
        record_event(connection, known.learner_id, "sign_in", now, {"method": "google"})
        return _learner(known[:4])

    email_norm = normalise_email(email)
    has_owner = connection.execute(text("SELECT 1 FROM identity_learner WHERE role = 'owner'")).first() is not None
    if owner_email and email_norm == normalise_email(owner_email) and not has_owner:
        learner = _create_learner(connection, _display_name(name, email), "owner", now)
    else:
        invitation_id = connection.execute(
            text(
                "SELECT invitation_id FROM identity_invitation WHERE email_norm = :email AND accepted_at IS NULL "
                "AND revoked_at IS NULL AND expires_at > :now ORDER BY created_at DESC LIMIT 1"
            ),
            {"email": email_norm, "now": iso(now)},
        ).scalar_one_or_none()
        if invitation_id is None:
            raise _refuse(connection, "not_invited", now, email=email)
        learner = _create_learner(connection, _display_name(name, email), "learner", now)
        connection.execute(
            text("UPDATE identity_invitation SET accepted_at = :now, accepted_learner_id = :learner WHERE invitation_id = :id"),
            {"now": iso(now), "learner": learner.learner_id, "id": invitation_id},
        )
        record_event(connection, learner.learner_id, "invitation_accepted", now, {"invitation": str(invitation_id)})

    connection.execute(
        text(
            "INSERT INTO identity_external_identity (learner_id, provider, subject, email, email_verified, created_at, last_used_at) "
            "VALUES (:learner, 'google', :subject, :email, 1, :now, :now)"
        ),
        {"learner": learner.learner_id, "subject": subject, "email": email, "now": iso(now)},
    )
    record_event(connection, learner.learner_id, "sign_in", now, {"method": "google"})
    return learner


# --- sign-in sessions


def _token_hash(token: str) -> bytes:
    return hashlib.sha256(token.encode()).digest()


def _device_kind(user_agent: str | None) -> str:
    agent = user_agent or ""
    if "iPad" in agent or "Tablet" in agent:
        return "tablet"
    if "Mobile" in agent or "Android" in agent:
        return "phone"
    return "desktop"


def _from_base64url(text_: str) -> bytes:
    return base64.urlsafe_b64decode(text_ + "=" * (-len(text_) % 4))


def start_session(connection: Connection, learner: Learner, user_agent: str | None, now: datetime, *, passkey_id: str | None = None) -> str:
    """Makes a sign-in session and returns its token. Only a hash of the token is stored. passkey_id (base64url) is
    the passkey the learner signed in with, so that the session ends when that passkey is removed. Sessions that ended
    more than ENDED_SESSION_RETENTION_DAYS ago are deleted here, so that the table does not grow without limit."""
    delete_ended_sessions(connection, now)
    token = secrets.token_urlsafe(32)
    connection.execute(
        text(
            "INSERT INTO identity_auth_session (learner_id, token_hash, device_kind, user_agent, created_at, last_seen_at, expires_at, "
            "passkey_credential_id) VALUES (:learner, :hash, :device, :agent, :now, :now, :expires, :passkey)"
        ),
        {
            "learner": learner.learner_id,
            "hash": _token_hash(token),
            "device": _device_kind(user_agent),
            "agent": (user_agent or "")[:200] or None,
            "now": iso(now),
            "expires": iso(now + timedelta(days=SESSION_DAYS)),
            "passkey": _from_base64url(passkey_id) if passkey_id else None,
        },
    )
    return token


def delete_ended_sessions(connection: Connection, now: datetime) -> int:
    """Deletes the sessions that were signed out or expired more than ENDED_SESSION_RETENTION_DAYS ago, with their
    user-agent strings, and returns how many.

    Two kinds of ended session are kept for now:
    - The session with the highest id. SQLite gives a new row the highest id plus one, so without it the id of a
      deleted session could be given to a new one, and the audit log, which names ended sessions by id, would then
      point at the wrong session.
    - A session that a claimed handover names. Deleting it would break the handover's CHECK. The purge job deletes
      expired handovers, and the session is deleted at the next sign-in after that.
    """
    before = iso(now - timedelta(days=ENDED_SESSION_RETENTION_DAYS))
    return int(
        connection.execute(
            text(
                "DELETE FROM identity_auth_session AS s WHERE (s.revoked_at < :before OR s.expires_at < :before) "
                "AND s.auth_session_id < (SELECT max(auth_session_id) FROM identity_auth_session) "
                "AND NOT EXISTS (SELECT 1 FROM study_handover h WHERE h.claimed_by_auth_session_id = s.auth_session_id)"
            ),
            {"before": before},
        ).rowcount
    )


def _parse_iso(moment: str) -> datetime:
    return datetime.fromisoformat(moment)


@dataclass(frozen=True, slots=True)
class SessionCheck:
    learner: Learner
    # True when the session was extended, so the browser's cookie is to be extended too.
    extended: bool
    # When the learner signed in, for steps that need a recent sign-in, such as adding a passkey.
    signed_in_at: str
    # When the session ends if it is not used again, which is also when the browser's cookie ends.
    expires_at: datetime


def learner_for_session(connection: Connection, token: str, now: datetime) -> SessionCheck | None:
    """The learner of a valid session. If the session was last used more than an hour ago, it is extended to
    30 days from now, but not past 90 days after the sign-in.

    When the session belongs to a disabled learner, all of that learner's sessions are ended here. Then a learner who
    was disabled straight in the database, and later enabled again, does not get the old sessions back."""
    row = connection.execute(
        text(
            "SELECT s.auth_session_id, s.last_seen_at, s.created_at, s.expires_at, l.status, "
            "l.learner_id, l.uuid, l.display_name, l.role FROM identity_auth_session s "
            "JOIN identity_learner l USING (learner_id) WHERE s.token_hash = :hash AND s.revoked_at IS NULL "
            "AND s.expires_at > :now AND s.created_at > :oldest"
        ),
        {"hash": _token_hash(token), "now": iso(now), "oldest": iso(now - timedelta(days=SESSION_MAX_DAYS))},
    ).one_or_none()
    if row is None:
        return None
    if row.status != "active":
        _end_all_sessions(connection, row.learner_id, now)
        return None
    learner = _learner(row[5:])
    if row.last_seen_at > iso(now - SESSION_REFRESH):
        return SessionCheck(learner, extended=False, signed_in_at=row.created_at, expires_at=_parse_iso(row.expires_at))
    expires = min(now + timedelta(days=SESSION_DAYS), _parse_iso(row.created_at) + timedelta(days=SESSION_MAX_DAYS))
    connection.execute(
        text("UPDATE identity_auth_session SET last_seen_at = :now, expires_at = :expires WHERE auth_session_id = :id"),
        {"now": iso(now), "expires": iso(expires), "id": row.auth_session_id},
    )
    return SessionCheck(learner, extended=True, signed_in_at=row.created_at, expires_at=expires)


def _end_all_sessions(connection: Connection, learner_id: int, now: datetime) -> int:
    return int(
        connection.execute(
            text("UPDATE identity_auth_session SET revoked_at = :now WHERE learner_id = :learner AND revoked_at IS NULL"),
            {"now": iso(now), "learner": learner_id},
        ).rowcount
    )


def session_id_for_token(connection: Connection, token: str, now: datetime) -> int | None:
    """The id of the open session with this token, or None."""
    found = connection.execute(
        text("SELECT auth_session_id FROM identity_auth_session WHERE token_hash = :hash AND revoked_at IS NULL AND expires_at > :now"),
        {"hash": _token_hash(token), "now": iso(now)},
    ).scalar_one_or_none()
    return int(found) if found is not None else None


def end_session_by_id(connection: Connection, session_id: int, now: datetime) -> None:
    connection.execute(
        text("UPDATE identity_auth_session SET revoked_at = :now WHERE auth_session_id = :id AND revoked_at IS NULL"),
        {"now": iso(now), "id": session_id},
    )


def end_session(connection: Connection, token: str, now: datetime) -> None:
    """Ends the session with this token, for example the earlier session in a browser that signs in again."""
    connection.execute(
        text("UPDATE identity_auth_session SET revoked_at = :now WHERE token_hash = :hash AND revoked_at IS NULL"),
        {"now": iso(now), "hash": _token_hash(token)},
    )


def sign_out(connection: Connection, token: str, now: datetime) -> None:
    """Ends the session with this token when the learner signs out on this device, and writes it to the audit log."""
    ended = connection.execute(
        text("UPDATE identity_auth_session SET revoked_at = :now WHERE token_hash = :hash AND revoked_at IS NULL RETURNING learner_id"),
        {"now": iso(now), "hash": _token_hash(token)},
    ).scalar_one_or_none()
    if ended is not None:
        record_event(connection, int(ended), "sign_out", now, {"scope": "this_device"})


@dataclass(frozen=True, slots=True)
class SessionInfo:
    """A signed-in device, as the learner sees it in the list of their devices."""

    session_id: int
    device_kind: str
    browser: str
    created_at: str
    last_seen_at: str
    current: bool


_BROWSERS = (("Edg/", "Edge"), ("Firefox/", "Firefox"), ("Chrome/", "Chrome"), ("Safari/", "Safari"))
_SYSTEMS = (("iPhone", "iPhone"), ("iPad", "iPad"), ("Android", "Android"), ("Windows", "Windows"), ("Mac OS X", "Mac"), ("Linux", "Linux"))


def _browser(user_agent: str | None) -> str:
    """A short name for the browser and system, such as "Chrome on Windows", read from the browser's User-Agent."""
    agent = user_agent or ""
    browser = next((name for marker, name in _BROWSERS if marker in agent), None)
    system = next((name for marker, name in _SYSTEMS if marker in agent), None)
    if browser and system:
        return f"{browser} on {system}"
    return browser or system or "Unknown browser"


def list_sessions(connection: Connection, learner: Learner, *, current_token: str | None, now: datetime) -> list[SessionInfo]:
    """The learner's open sessions, the most recently used first."""
    current_hash = _token_hash(current_token) if current_token else b""
    rows = connection.execute(
        text(
            "SELECT auth_session_id, device_kind, user_agent, created_at, last_seen_at, token_hash FROM identity_auth_session "
            "WHERE learner_id = :learner AND revoked_at IS NULL AND expires_at > :now AND created_at > :oldest "
            "ORDER BY last_seen_at DESC, auth_session_id DESC"
        ),
        {"learner": learner.learner_id, "now": iso(now), "oldest": iso(now - timedelta(days=SESSION_MAX_DAYS))},
    )
    return [
        SessionInfo(
            row.auth_session_id, row.device_kind, _browser(row.user_agent), row.created_at, row.last_seen_at, row.token_hash == current_hash
        )
        for row in rows
    ]


def end_learner_session(connection: Connection, learner: Learner, session_id: int, now: datetime) -> None:
    """Signs out one of the learner's devices. Raises LookupError when the learner has no open session with this id."""
    # An id that does not fit in a SQLite integer (64 bits) cannot be a session's id, and SQLite would refuse it.
    if not -(2**63) <= session_id < 2**63:
        raise LookupError("No such session")
    ended = connection.execute(
        text(
            "UPDATE identity_auth_session SET revoked_at = :now "
            "WHERE auth_session_id = :id AND learner_id = :learner AND revoked_at IS NULL AND expires_at > :now"
        ),
        {"now": iso(now), "id": session_id, "learner": learner.learner_id},
    ).rowcount
    if not ended:
        raise LookupError("No such session")
    record_event(connection, learner.learner_id, "sign_out", now, {"scope": "one_device", "session": str(session_id)})


def end_other_sessions(connection: Connection, learner: Learner, *, current_token: str, now: datetime) -> int:
    """Signs out every device of the learner except this one, and returns how many were signed out."""
    ended = connection.execute(
        text(
            "UPDATE identity_auth_session SET revoked_at = :now "
            "WHERE learner_id = :learner AND revoked_at IS NULL AND expires_at > :now AND token_hash != :current"
        ),
        {"now": iso(now), "learner": learner.learner_id, "current": _token_hash(current_token)},
    ).rowcount
    if ended:
        record_event(connection, learner.learner_id, "sign_out", now, {"scope": "other_devices", "sessions": str(ended)})
    return int(ended)


def end_passkey_sessions(connection: Connection, credential_id: bytes, now: datetime) -> int:
    """Ends the sessions that were started with this passkey, before the passkey is removed, and returns how many."""
    return int(
        connection.execute(
            text(
                "UPDATE identity_auth_session SET revoked_at = :now "
                "WHERE passkey_credential_id = :id AND revoked_at IS NULL AND expires_at > :now"
            ),
            {"now": iso(now), "id": credential_id},
        ).rowcount
    )


# --- invitations


def invite(connection: Connection, inviter: Learner, email: str, now: datetime) -> Invitation:
    if inviter.role != "owner":
        raise NotAllowed("Only the owner can invite learners")
    email_norm = normalise_email(email)
    expires = now + timedelta(days=INVITATION_DAYS)
    # An open invitation to the same address is withdrawn first.
    _withdraw(connection, inviter, email_norm, now, reason="replaced")
    invitation_id = connection.execute(
        text(
            "INSERT INTO identity_invitation (email_norm, invited_by_learner_id, created_at, expires_at) "
            "VALUES (:email, :inviter, :now, :expires) RETURNING invitation_id"
        ),
        {"email": email_norm, "inviter": inviter.learner_id, "now": iso(now), "expires": iso(expires)},
    ).scalar_one()
    record_event(
        connection, inviter.learner_id, "invitation_created", now, {"invitation": str(invitation_id), "domain": _email_domain(email)}
    )
    return Invitation(int(invitation_id), email_norm, iso(now), iso(expires), "open")


def _withdraw(connection: Connection, by: Learner, email_norm: str, now: datetime, *, reason: str) -> int:
    """Withdraws the open invitation to this address, if there is one, and returns how many were withdrawn."""
    withdrawn = connection.execute(
        text(
            "UPDATE identity_invitation SET revoked_at = :now WHERE email_norm = :email AND accepted_at IS NULL AND revoked_at IS NULL "
            "RETURNING invitation_id"
        ),
        {"now": iso(now), "email": email_norm},
    ).scalars()
    found = 0
    for invitation_id in withdrawn.all():
        record_event(connection, by.learner_id, "invitation_revoked", now, {"invitation": str(invitation_id), "reason": reason})
        found += 1
    return found


def withdraw_invitation(connection: Connection, by: Learner, invitation_id: int, now: datetime) -> None:
    """The owner withdraws an open invitation by its id, so that it cannot be used. Raises NotAllowed for other learners,
    and LookupError when there is no open invitation with this id: none at all, or one that is accepted, withdrawn or
    expired."""
    if by.role != "owner":
        raise NotAllowed("Only the owner can withdraw invitations")
    withdrawn = connection.execute(
        text(
            "UPDATE identity_invitation SET revoked_at = :now WHERE invitation_id = :id AND accepted_at IS NULL "
            "AND revoked_at IS NULL AND expires_at > :now RETURNING invitation_id"
        ),
        {"now": iso(now), "id": invitation_id},
    ).scalar_one_or_none()
    if withdrawn is None:
        raise LookupError("No open invitation with this id")
    record_event(connection, by.learner_id, "invitation_revoked", now, {"invitation": str(withdrawn), "reason": "withdrawn"})


# --- disabling learners (the owner's screen for this is story E02-008)


def _other_learner(connection: Connection, by: Learner, learner_uuid: str) -> tuple[int, str]:
    """The id and status of the learner with this UUID, for disabling or enabling them."""
    if by.role != "owner":
        raise NotAllowed("Only the owner can disable or enable learners")
    found = connection.execute(
        text("SELECT learner_id, role, status FROM identity_learner WHERE uuid = :uuid"), {"uuid": learner_uuid}
    ).one_or_none()
    if found is None:
        raise LookupError("No such learner")
    if found.role == "owner":
        raise OwnerCannotBeDisabled("The owner cannot be disabled")
    return int(found.learner_id), str(found.status)


def disable_learner(connection: Connection, by: Learner, learner_uuid: str, now: datetime) -> int:
    """The owner disables a learner. All of the learner's sessions are ended at once (ASVS 5.0 7.4.2), and the number
    that were ended is returned. Disabling a learner who is disabled already ends any session that is still open and
    writes no audit row."""
    learner_id, status = _other_learner(connection, by, learner_uuid)
    connection.execute(text("UPDATE identity_learner SET status = 'disabled' WHERE learner_id = :id"), {"id": learner_id})
    ended = _end_all_sessions(connection, learner_id, now)
    if status != "disabled":
        record_event(connection, learner_id, "learner_disabled", now, {"by": by.uuid, "sessions_ended": str(ended)})
    return ended


def enable_learner(connection: Connection, by: Learner, learner_uuid: str, now: datetime) -> None:
    """The owner enables a learner again. The sessions that were ended stay ended, so the learner signs in again.
    Enabling a learner who is active changes nothing and writes no audit row."""
    learner_id, status = _other_learner(connection, by, learner_uuid)
    if status == "active":
        return
    connection.execute(text("UPDATE identity_learner SET status = 'active' WHERE learner_id = :id"), {"id": learner_id})
    record_event(connection, learner_id, "learner_enabled", now, {"by": by.uuid})


def list_learners(connection: Connection, viewer: Learner) -> list[LearnerSummary]:
    """The owner and the other learners, the owner first and the others in the order they joined. Raises NotAllowed
    for anyone but the owner, because the list has the learners' e-mail addresses."""
    if viewer.role != "owner":
        raise NotAllowed("Only the owner can see the learners")
    rows = connection.execute(
        text(
            "SELECT l.uuid, l.display_name, g.email, l.role, l.status, l.created_at FROM identity_learner AS l "
            "LEFT JOIN identity_external_identity AS g ON g.learner_id = l.learner_id AND g.provider = 'google' "
            "ORDER BY l.role = 'owner' DESC, l.created_at, l.learner_id"
        )
    ).all()
    return [LearnerSummary(r.uuid, r.display_name, r.email, r.role, r.status, r.created_at) for r in rows]


def list_invitations(connection: Connection, viewer: Learner, now: datetime) -> list[Invitation]:
    if viewer.role != "owner":
        raise NotAllowed("Only the owner can see invitations")
    rows = connection.execute(
        text(
            "SELECT invitation_id, email_norm, created_at, expires_at, accepted_at, revoked_at FROM identity_invitation "
            "ORDER BY created_at DESC"
        )
    ).all()

    def status(accepted: str | None, revoked: str | None, expires: str) -> InvitationStatus:
        if accepted:
            return "accepted"
        if revoked:
            return "withdrawn"
        return "expired" if expires <= iso(now) else "open"

    return [
        Invitation(r.invitation_id, r.email_norm, r.created_at, r.expires_at, status(r.accepted_at, r.revoked_at, r.expires_at))
        for r in rows
    ]
