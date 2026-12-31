"""Queries of the materials module."""

import uuid
from collections.abc import Collection
from typing import Any, cast

import structlog
from sqlalchemy import ColumnElement, CursorResult, func, select, update
from sqlalchemy.orm import Session, object_session

from febio_platform import identity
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
from febio_platform.materials.internal.models import Material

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
    changed_by = material.last_changed_by
    names = identity.display_names(
        {changed_by} if changed_by else (), session=object_session(material)
    )
    raise PreconditionFailed(
        current_version=material.version,
        last_changed_by=names.get(changed_by) if changed_by else None,
        last_changed_at=material.updated_at,
        last_changed_by_me=changed_by == actor,
        last_change_source="request",
        changes_since=0,  # materials get their history with PR B of spec 014 (#176)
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
    if isinstance(source, SingleItem):
        named = session.get(Material, source.item_id)
        if named is not None and named.predefined:
            raise MaterialReadOnly(
                f"{named.name} is a predefined material and cannot have an owner."
            )
    # The condition of the preview's count, so the number stated is the number moved
    # (REQ-AD-031).
    statement = (
        update(Material)
        .values(owner_id=to)
        .where(Material.predefined.is_(False), _selected_by(source))
    )
    result = cast(
        CursorResult[Any],
        session.execute(statement.execution_options(synchronize_session=False)),
    )
    return result.rowcount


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


def _selected_by(source: OwnerSource) -> ColumnElement[bool]:
    """The condition for the materials that ``source`` selects."""
    match source:
        case FromAccount(account_id=account_id):
            return Material.owner_id == account_id
        case Unowned():
            return Material.owner_id.is_(None)
        case SingleItem(item_id=item_id):
            return Material.id == item_id


def count_materials(session: Session, source: OwnerSource) -> int:
    """How many materials a transfer of ``source`` would move (REQ-AD-031)."""
    statement = select(func.count()).select_from(Material).where(Material.predefined.is_(False))
    return int(session.scalar(statement.where(_selected_by(source))) or 0)


def owner_counts(session: Session) -> dict[uuid.UUID | None, int]:
    """The number of materials per owner; the key ``None`` counts those without an owner
    (REQ-AD-033)."""
    statement = select(Material.owner_id, func.count()).where(Material.predefined.is_(False))
    rows = session.execute(statement.group_by(Material.owner_id))
    return {owner_id: count for owner_id, count in rows}
