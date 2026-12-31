"""Queries of the materials module."""

import uuid
from collections.abc import Collection, Sequence
from datetime import UTC, datetime
from typing import Any, cast

import structlog
from sqlalchemy import CursorResult, func, select, update
from sqlalchemy.orm import Session, object_session

from febio_platform import identity
from febio_platform.core.history import KINDS_WITHOUT_CHANGES, Change, Kind, Source
from febio_platform.core.http_preconditions import (
    MALFORMED_VERSION,
    NO_VERSION_CHECK,
    ExpectedVersion,
    MalformedVersion,
    PreconditionFailed,
    PreconditionRequired,
)
from febio_platform.core.ownership import FromAccount, OwnerSource, SingleItem, Unowned
from febio_platform.materials.internal.errors import (
    READ_ONLY_MESSAGE,
    MaterialNotFound,
    MaterialReadOnly,
    NotMaterialOwner,
)
from febio_platform.materials.internal.models import Material, MaterialHistory

log = structlog.get_logger(__name__)


def list_materials(session: Session) -> list[Material]:
    """Predefined materials first, then by name without regard to letter case."""
    return list(
        session.scalars(
            select(Material).order_by(
                Material.predefined.desc(), func.lower(Material.name), Material.id
            )
        )
    )


def get_material(session: Session, material_id: uuid.UUID) -> Material | None:
    return session.get(Material, material_id, populate_existing=True)


def lock_material(session: Session, material_id: uuid.UUID) -> Material | None:
    """Lock the row, so that two changes of one material run one after the other."""
    return session.scalars(
        select(Material)
        .where(Material.id == material_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).first()


def check_owner(material: Material, actor: uuid.UUID) -> None:
    """Refuse a change unless ``actor`` owns the material (REQ-OW-020, REQ-OW-022, REQ-OW-024).

    Call it after :func:`lock_material`, so the owner is the one at the moment of the change,
    and before anything is written. A material without an owner refuses everyone. Logs one
    ``ownership_refused`` event without names or request content (REQ-OW-051).
    """
    if material.owner_id is None or material.owner_id != actor:
        log.warning(
            "ownership_refused",
            account_id=str(actor),
            item_kind="material",
            item_id=str(material.id),
        )
        raise NotMaterialOwner(str(material.id))


def check_version(material: Material, actor: uuid.UUID, expected_version: ExpectedVersion) -> None:
    """Refuse a change that was not made on the current version (spec 011, REQ-GR-052,
    REQ-GR-053).

    Call it after :func:`check_owner`, so that someone who may not change the material gets that
    refusal whatever version they name (REQ-GR-055), and before anything is written. Raises
    ``PreconditionRequired`` without a version, ``MalformedVersion`` with something else than
    a version and ``PreconditionFailed`` with another one.
    Logs IDs and versions only (REQ-GR-113).
    """
    if expected_version is NO_VERSION_CHECK or expected_version == material.version:
        return
    if expected_version is MALFORMED_VERSION:
        raise MalformedVersion
    item = {"account_id": str(actor), "item_kind": "material", "item_id": str(material.id)}
    if expected_version is None:
        log.info("version_missing", **item)
        raise PreconditionRequired
    log.info(
        "version_conflict",
        **item,
        expected_version=expected_version,
        current_version=material.version,
    )
    # No processing changes a material, so the last change was always a request.
    session = _session_of(material)
    changed_by = material.last_changed_by
    names = identity.display_names({changed_by} if changed_by else (), session=session)
    raise PreconditionFailed(
        current_version=material.version,
        last_changed_by=names.get(changed_by) if changed_by else None,
        last_changed_at=material.updated_at,
        last_changed_by_me=changed_by == actor,
        last_change_source="request",
        changes_since=_count_after(session, material.id, expected_version),
    )


def lock_material_for_change(
    session: Session,
    material_id: uuid.UUID,
    actor: uuid.UUID,
    *,
    expected_version: ExpectedVersion,
) -> Material:
    """Lock the material row, then check that ``actor`` may change it on this version
    (REQ-OW-024, REQ-GR-055).

    Raises ``MaterialNotFound`` (REQ-OW-023), then ``MaterialReadOnly`` for a predefined
    material with the message of REQ-SI-037 (REQ-OW-005), then ``NotMaterialOwner``, then as
    :func:`check_version`.
    """
    material = lock_material(session, material_id)
    if material is None:
        raise MaterialNotFound(str(material_id))
    if material.predefined:
        raise MaterialReadOnly(READ_ONLY_MESSAGE)
    check_owner(material, actor)
    check_version(material, actor, expected_version)
    return material


def transfer_materials(session: Session, to: uuid.UUID, source: OwnerSource) -> int:
    """Give the user materials that ``source`` selects to ``to``; return how many (REQ-OW-040).

    Never selects a predefined material (REQ-OW-043); a ``SingleItem`` that names one raises
    ``MaterialReadOnly`` with the message of the transfer command. One ``UPDATE``, which locks
    each row it changes (REQ-OW-024). Leaves ``version`` and ``updated_at`` alone: the values
    did not change.
    """
    statement = update(Material).values(owner_id=to).where(Material.predefined.is_(False))
    match source:
        case FromAccount(account_id=account_id):
            statement = statement.where(Material.owner_id == account_id)
        case Unowned():
            statement = statement.where(Material.owner_id.is_(None))
        case SingleItem(item_id=item_id):
            named = session.get(Material, item_id)
            if named is not None and named.predefined:
                raise MaterialReadOnly(
                    f"{named.name} is a predefined material and cannot have an owner."
                )
            statement = statement.where(Material.id == item_id)
    result = cast(
        CursorResult[Any],
        session.execute(statement.execution_options(synchronize_session=False)),
    )
    return result.rowcount


def _session_of(material: Material) -> Session:
    session = object_session(material)
    if session is None:
        raise RuntimeError("the material belongs to no session")
    return session


def _add_entry(
    material: Material,
    kind: Kind,
    actor: uuid.UUID | None,
    source: Source,
    changes: Sequence[Change],
    at: datetime,
) -> int:
    session = _session_of(material)
    entry = MaterialHistory(
        material_id=material.id,
        version=material.version,
        kind=kind,
        source=source,
        account_id=actor,
        changes=list(changes),
        created_at=at,
    )
    session.add(entry)
    session.flush()
    return entry.seq


def touch(
    material: Material, actor: uuid.UUID | None, source: Source, changes: Sequence[Change]
) -> int:
    """Raise the material's version for a change of its values and write the history entry of
    that change in the same transaction; return the entry's ``seq``.

    The only place that raises a material's version (REQ-GR-050, REQ-GR-051), so no version is
    without an entry (REQ-CH-001, REQ-CH-008). Refuses empty ``changes``: a request that changed
    nothing must not call this (REQ-CH-006). The caller holds the material's row lock.
    """
    if not changes:
        raise ValueError("a new version needs its changes")
    now = datetime.now(UTC)
    material.version += 1
    material.last_changed_by = actor
    material.updated_at = now
    return _add_entry(material, "changed", actor, source, changes, now)


def record(
    material: Material,
    kind: Kind,
    actor: uuid.UUID | None,
    source: Source,
    changes: Sequence[Change],
) -> int:
    """Write an entry that does not raise the version, with the current one; return its ``seq``.

    For the first entry of a new material, sharing and ownership (spec 014 research R4). The
    caller holds the material's row lock, or has just created the material.
    """
    if not changes and kind not in KINDS_WITHOUT_CHANGES:
        raise ValueError(f"an entry of kind {kind} needs its changes")
    return _add_entry(material, kind, actor, source, changes, datetime.now(UTC))


def list_history(
    session: Session,
    material_id: uuid.UUID,
    *,
    limit: int,
    before_seq: int | None = None,
    after_version: int | None = None,
) -> list[MaterialHistory]:
    """The newest ``limit`` entries, older than ``before_seq`` and above ``after_version``
    (REQ-CH-040, REQ-CH-041)."""
    query = select(MaterialHistory).where(MaterialHistory.material_id == material_id)
    if before_seq is not None:
        query = query.where(MaterialHistory.seq < before_seq)
    if after_version is not None:
        query = query.where(MaterialHistory.version > after_version)
    return list(session.scalars(query.order_by(MaterialHistory.seq.desc()).limit(limit)))


def _count_after(session: Session, material_id: uuid.UUID, version: int) -> int:
    """How many entries :func:`list_history` has above a version (REQ-CH-045)."""
    return (
        session.scalar(
            select(func.count())
            .select_from(MaterialHistory)
            .where(MaterialHistory.material_id == material_id, MaterialHistory.version > version)
        )
        or 0
    )


def name_taken(session: Session, name: str, except_id: uuid.UUID | None = None) -> bool:
    query = (
        select(func.count()).select_from(Material).where(func.lower(Material.name) == name.lower())
    )
    if except_id is not None:
        query = query.where(Material.id != except_id)
    return (session.scalar(query) or 0) > 0


def versions(session: Session, ids: Collection[uuid.UUID]) -> dict[uuid.UUID, int]:
    if not ids:
        return {}
    rows = session.execute(select(Material.id, Material.version).where(Material.id.in_(ids)))
    return {material_id: version for material_id, version in rows}
