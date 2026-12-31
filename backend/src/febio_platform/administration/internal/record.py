"""The administration record: insert and read, nothing else (research R10, REQ-AD-060..063).

An entry is inserted in the transaction of the action it describes (research R9), so an
action that happened is in the record. A refused action is rolled back; its entry is written
by the caller in a second, short transaction.
"""

import uuid
from collections.abc import Mapping
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from febio_platform.administration.internal.models import AdministrationRecord
from febio_platform.identity import CurrentAccount

TARGET_NAME_MAX = 200


def _name(value: str | None) -> str | None:
    """A name as stored: trimmed, at most 200 characters, ``None`` when empty."""
    trimmed = (value or "").strip()[:TARGET_NAME_MAX]
    return trimmed or None


def add_entry(
    session: Session,
    *,
    actor: CurrentAccount | None,
    action: str,
    target_kind: str,
    target_id: uuid.UUID | None,
    target_name: str | None,
    details: Mapping[str, Any] | None = None,
    outcome: str = "done",
    reason: str | None = None,
) -> AdministrationRecord:
    """Insert one entry. ``actor`` is the acting administrator, or ``None`` for a server
    command. Names are stored as text, so the entry stays readable after a rename or a
    deletion (REQ-AD-061). ``details`` never holds a password (REQ-AD-066)."""
    entry = AdministrationRecord(
        actor_kind="administrator" if actor is not None else "server_command",
        actor_account_id=actor.account_id if actor is not None else None,
        actor_name=_name(actor.display_name) if actor is not None else None,
        action=action,
        target_kind=target_kind,
        target_id=target_id,
        target_name=_name(target_name),
        details=dict(details or {}),
        outcome=outcome,
        reason=reason,
    )
    session.add(entry)
    session.flush()
    return entry


def record_command(
    session: Session,
    action: str,
    *,
    target_kind: str,
    target_id: uuid.UUID | None,
    target_name: str | None,
    details: Mapping[str, Any] | None = None,
) -> None:
    """Record a change made by a server command, in the command's transaction (research R11,
    REQ-AD-065). The entry has no account and the actor kind ``server_command``."""
    add_entry(
        session,
        actor=None,
        action=action,
        target_kind=target_kind,
        target_id=target_id,
        target_name=target_name,
        details=details,
    )


def list_entries(
    session: Session, *, limit: int, cursor: int | None
) -> tuple[list[AdministrationRecord], int | None]:
    """One page, newest first, and the cursor of the next page or ``None`` (REQ-AD-062).

    Keyset paging on the identity column: entries added while someone reads do not shift
    the pages.
    """
    statement = select(AdministrationRecord).order_by(AdministrationRecord.id.desc())
    if cursor is not None:
        statement = statement.where(AdministrationRecord.id < cursor)
    rows = list(session.scalars(statement.limit(limit + 1)))
    if len(rows) <= limit:
        return rows, None
    page = rows[:limit]
    return page, page[-1].id
