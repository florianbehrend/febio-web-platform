"""Queries of the simulation_setup module."""

import uuid
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any, cast

import structlog
from sqlalchemy import ColumnElement, CursorResult, delete, func, select, update
from sqlalchemy.orm import Session, object_session

from febio_platform import identity
from febio_platform.core.history import KINDS_WITHOUT_CHANGES, Change, Kind, Source
from febio_platform.core.http_preconditions import (
    MALFORMED_VERSION,
    NO_VERSION_CHECK,
    ChangeSource,
    ExpectedVersion,
    MalformedVersion,
    PreconditionFailed,
    PreconditionRequired,
)
from febio_platform.core.ownership import FromAccount, OwnerSource, SingleItem, Unowned
from febio_platform.simulation_setup.internal.errors import NotSetupOwner, SetupNotFound
from febio_platform.simulation_setup.internal.models import (
    Contact,
    Fixation,
    Force,
    PrescribedMovement,
    Setup,
    SetupHistory,
    SetupPart,
)

log = structlog.get_logger(__name__)


def lock_setup(session: Session, setup_id: uuid.UUID) -> Setup | None:
    """Lock the setup row for this transaction (REQ-SI-096).

    Every function that changes a setup calls this first and reads what it checks afterwards,
    so writes to one setup run one after the other.
    """
    return session.scalars(
        select(Setup)
        .where(Setup.id == setup_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).first()


def check_owner(setup: Setup, actor: uuid.UUID) -> None:
    """Refuse a change unless ``actor`` owns the setup (REQ-OW-021, REQ-OW-022, REQ-OW-024).

    Call it after :func:`lock_setup`, so the owner is the one at the moment of the change,
    and before anything is written. A setup without an owner refuses everyone. Logs one
    ``ownership_refused`` event without names or request content (REQ-OW-051).
    """
    if setup.owner_id is None or setup.owner_id != actor:
        log.warning(
            "ownership_refused", account_id=str(actor), item_kind="setup", item_id=str(setup.id)
        )
        raise NotSetupOwner(str(setup.id))


def check_version(setup: Setup, actor: uuid.UUID, expected_version: ExpectedVersion) -> None:
    """Refuse a change that was not made on the current version (spec 011, REQ-GR-052,
    REQ-GR-053).

    Call it after :func:`check_owner`, so that someone who may not change the setup gets that
    refusal whatever version they name (REQ-GR-055), and before anything is written. Raises
    ``PreconditionRequired`` without a version, ``MalformedVersion`` with something else than
    a version and ``PreconditionFailed`` with another one.
    Logs IDs and versions only (REQ-GR-113).
    """
    if expected_version is NO_VERSION_CHECK or expected_version == setup.version:
        return
    if expected_version is MALFORMED_VERSION:
        raise MalformedVersion
    item = {"account_id": str(actor), "item_kind": "setup", "item_id": str(setup.id)}
    if expected_version is None:
        log.info("version_missing", **item)
        raise PreconditionRequired
    log.info(
        "version_conflict",
        **item,
        expected_version=expected_version,
        current_version=setup.version,
    )
    session = _session_of(setup)
    changed_by = setup.last_changed_by
    names = identity.display_names({changed_by} if changed_by else (), session=session)
    raise PreconditionFailed(
        current_version=setup.version,
        last_changed_by=names.get(changed_by) if changed_by else None,
        last_changed_at=setup.updated_at,
        last_changed_by_me=changed_by == actor,
        last_change_source=setup.last_change_source or "request",
        # No entry is above the current version. The database would refuse a number that the
        # column cannot hold, which ``If-Match`` allows.
        changes_since=(
            _count_after(session, setup.id, expected_version)
            if expected_version < setup.version
            else 0
        ),
    )


def lock_setup_for_change(
    session: Session, setup_id: uuid.UUID, actor: uuid.UUID, *, expected_version: ExpectedVersion
) -> Setup:
    """Lock the setup row, then check the owner and the version (REQ-SI-096, REQ-OW-024,
    REQ-GR-055).

    Raises ``SetupNotFound``, then ``NotSetupOwner``, then as :func:`check_version`. Changes
    that name a part or contact use :func:`lock_setup`, look it up, then call
    :func:`check_owner` and :func:`check_version`, so that "not found" comes first
    (REQ-OW-023). ``expected_version`` is the version in ``If-Match``; operations that change
    no input pass ``NO_VERSION_CHECK`` (REQ-GR-054).
    """
    setup = lock_setup(session, setup_id)
    if setup is None:
        raise SetupNotFound(str(setup_id))
    check_owner(setup, actor)
    check_version(setup, actor, expected_version)
    return setup


def get_setup(session: Session, setup_id: uuid.UUID) -> Setup | None:
    return session.get(Setup, setup_id, populate_existing=True)


def list_setups(session: Session) -> list[Setup]:
    return list(session.scalars(select(Setup).order_by(Setup.updated_at.desc(), Setup.id)))


def setup_names(session: Session) -> set[str]:
    """The names of all setups, to give a copy a name that is not in use (REQ-SI-006)."""
    return set(session.scalars(select(Setup.name)))


def create_setup(session: Session, name: str, owner_id: uuid.UUID) -> Setup:
    """A new setup that belongs to ``owner_id`` (REQ-OW-002, REQ-OW-003)."""
    setup = Setup(
        id=uuid.uuid4(),
        name=name,
        owner_id=owner_id,
        last_changed_by=owner_id,
        last_change_source="request",
    )
    session.add(setup)
    session.flush()
    session.refresh(setup)
    return setup


def transfer_setups(session: Session, to: uuid.UUID, source: OwnerSource) -> int:
    """Give the setups that ``source`` selects to ``to``; return how many (REQ-OW-040).

    One ``UPDATE``, which locks each row it changes, so a change waiting on a setup's lock
    sees the new owner afterwards (REQ-OW-024). Setups that already belong to ``to`` count
    too. Leaves the version and the last change alone: the inputs did not change.
    """
    # The condition of the preview's count, so the number stated is the number moved
    # (REQ-AD-031).
    statement = update(Setup).values(owner_id=to).where(_selected_by(source))
    result = cast(
        CursorResult[Any],
        session.execute(statement.execution_options(synchronize_session=False)),
    )
    return result.rowcount


def _session_of(setup: Setup) -> Session:
    session = object_session(setup)
    if session is None:
        raise RuntimeError("the setup belongs to no session")
    return session


def _add_entry(
    setup: Setup,
    kind: Kind,
    actor: uuid.UUID | None,
    source: Source,
    changes: Sequence[Change],
    at: datetime,
) -> None:
    session = _session_of(setup)
    entry = SetupHistory(
        setup_id=setup.id,
        version=setup.version,
        kind=kind,
        source=source,
        account_id=actor,
        changes=list(changes),
        created_at=at,
    )
    session.add(entry)
    session.flush()  # ``seq`` follows the order of the calls


def touch(
    setup: Setup,
    actor: uuid.UUID | None,
    source: ChangeSource,
    changes: Sequence[Change],
    kind: Kind = "changed",
) -> None:
    """Raise the setup's version for a change of its inputs and write the history entry of that
    change in the same transaction.

    The only place that raises a setup's version (REQ-GR-050, REQ-GR-051), so no version is
    without an entry (REQ-CH-001, REQ-CH-008). Refuses empty ``changes``: a request that
    changed nothing must not call this (REQ-CH-006). Processing that runs later passes
    ``source="processing"`` and the account whose request started it, or ``None`` when that is
    not known. Not called for the setup's mesh (REQ-GR-054).
    """
    if not changes:
        raise ValueError("a new version needs its changes")
    now = datetime.now(UTC)
    setup.version += 1
    setup.last_changed_by = actor
    setup.last_change_source = source
    setup.updated_at = now
    _add_entry(setup, kind, actor, source, changes, now)


def record(
    setup: Setup,
    kind: Kind,
    actor: uuid.UUID | None,
    source: Source,
    changes: Sequence[Change],
) -> None:
    """Write an entry that does not raise the version, with the current one.

    For the first entry of a new setup, a failed import, sharing and ownership (spec 014
    research R4). The caller holds the setup's row lock, or has just created the setup.
    """
    if not changes and kind not in KINDS_WITHOUT_CHANGES:
        raise ValueError(f"an entry of kind {kind} needs its changes")
    _add_entry(setup, kind, actor, source, changes, datetime.now(UTC))


def list_history(
    session: Session,
    setup_id: uuid.UUID,
    *,
    limit: int,
    before_seq: int | None = None,
    after_version: int | None = None,
) -> list[SetupHistory]:
    """The newest ``limit`` entries, older than ``before_seq`` and above ``after_version``
    (REQ-CH-040, REQ-CH-041)."""
    query = select(SetupHistory).where(SetupHistory.setup_id == setup_id)
    if before_seq is not None:
        query = query.where(SetupHistory.seq < before_seq)
    if after_version is not None:
        query = query.where(SetupHistory.version > after_version)
    return list(session.scalars(query.order_by(SetupHistory.seq.desc()).limit(limit)))


def _count_after(session: Session, setup_id: uuid.UUID, version: int) -> int:
    """How many entries :func:`list_history` has above a version (REQ-CH-045)."""
    return (
        session.scalar(
            select(func.count())
            .select_from(SetupHistory)
            .where(SetupHistory.setup_id == setup_id, SetupHistory.version > version)
        )
        or 0
    )


def list_parts(session: Session, setup_id: uuid.UUID) -> list[SetupPart]:
    return list(session.scalars(select(SetupPart).where(SetupPart.setup_id == setup_id)))


def get_part(session: Session, setup_id: uuid.UUID, part_id: uuid.UUID) -> SetupPart | None:
    return session.scalars(
        select(SetupPart).where(SetupPart.id == part_id, SetupPart.setup_id == setup_id)
    ).first()


def part_name_taken(
    session: Session, setup_id: uuid.UUID, name: str, except_part_id: uuid.UUID
) -> bool:
    return (
        session.scalar(
            select(func.count())
            .select_from(SetupPart)
            .where(
                SetupPart.setup_id == setup_id,
                func.lower(SetupPart.name) == name.lower(),
                SetupPart.id != except_part_id,
            )
        )
        or 0
    ) > 0


def delete_parts(session: Session, setup_id: uuid.UUID) -> None:
    session.execute(delete(SetupPart).where(SetupPart.setup_id == setup_id))


def loads_by_part[Load: (Fixation, PrescribedMovement, Force)](
    session: Session, model: type[Load], setup_id: uuid.UUID
) -> dict[uuid.UUID, Load]:
    """All rows of one kind of load for the parts of a setup, by part ID."""
    rows = session.scalars(
        select(model)
        .join(SetupPart, SetupPart.id == model.part_id)
        .where(SetupPart.setup_id == setup_id)
    )
    return {row.part_id: row for row in rows}


def list_contacts(session: Session, setup_id: uuid.UUID) -> list[Contact]:
    return list(session.scalars(select(Contact).where(Contact.setup_id == setup_id)))


def get_contact(session: Session, setup_id: uuid.UUID, contact_id: uuid.UUID) -> Contact | None:
    return session.scalars(
        select(Contact).where(Contact.id == contact_id, Contact.setup_id == setup_id)
    ).first()


def contact_of_pair(
    session: Session, setup_id: uuid.UUID, part_a_id: uuid.UUID, part_b_id: uuid.UUID
) -> Contact | None:
    return session.scalars(
        select(Contact).where(
            Contact.setup_id == setup_id,
            Contact.part_a_id == part_a_id,
            Contact.part_b_id == part_b_id,
        )
    ).first()


def _selected_by(source: OwnerSource) -> ColumnElement[bool]:
    """The condition for the setups that ``source`` selects."""
    match source:
        case FromAccount(account_id=account_id):
            return Setup.owner_id == account_id
        case Unowned():
            return Setup.owner_id.is_(None)
        case SingleItem(item_id=item_id):
            return Setup.id == item_id


def count_setups(session: Session, source: OwnerSource) -> int:
    """How many setups a transfer of ``source`` would move (REQ-AD-031)."""
    statement = select(func.count()).select_from(Setup)
    return int(session.scalar(statement.where(_selected_by(source))) or 0)


def owner_counts(session: Session) -> dict[uuid.UUID | None, int]:
    """The number of setups per owner; the key ``None`` counts those without an owner
    (REQ-AD-033)."""
    statement = select(Setup.owner_id, func.count())
    rows = session.execute(statement.group_by(Setup.owner_id))
    return {owner_id: count for owner_id, count in rows}


def name_and_owner(
    session: Session, setup_id: uuid.UUID, *, lock: bool
) -> tuple[str, uuid.UUID | None] | None:
    """The setup's name and owner, or ``None``; locks the row when ``lock`` (REQ-AD-030)."""
    if lock:
        setup = lock_setup(session, setup_id)
        return (setup.name, setup.owner_id) if setup is not None else None
    row = session.execute(select(Setup.name, Setup.owner_id).where(Setup.id == setup_id)).first()
    return (row.name, row.owner_id) if row is not None else None
