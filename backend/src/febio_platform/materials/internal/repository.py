"""Queries of the materials module."""

import uuid
from collections.abc import Collection

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from febio_platform.materials.internal.models import Material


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
