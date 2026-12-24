"""Queries of the geometry module."""

import uuid
from collections.abc import Collection

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from febio_platform.geometry.internal.models import Geometry, GeometryBody


def create(
    session: Session,
    geometry_id: uuid.UUID,
    original_filename: str,
    fmt: str,
    size_bytes: int,
    sha256: str,
) -> Geometry:
    row = Geometry(
        id=geometry_id,
        original_filename=original_filename,
        format=fmt,
        size_bytes=size_bytes,
        sha256=sha256,
        status="processing",
    )
    session.add(row)
    session.flush()
    session.refresh(row)
    return row


def get(session: Session, geometry_id: uuid.UUID, for_update: bool = False) -> Geometry | None:
    query = (
        select(Geometry).where(Geometry.id == geometry_id).execution_options(populate_existing=True)
    )
    if for_update:
        query = query.with_for_update()
    return session.scalars(query).first()


def list_bodies(session: Session, geometry_id: uuid.UUID) -> list[GeometryBody]:
    return list(
        session.scalars(
            select(GeometryBody)
            .where(GeometryBody.geometry_id == geometry_id)
            .order_by(GeometryBody.index)
        )
    )


def set_job(session: Session, geometry_id: uuid.UUID, job_id: uuid.UUID) -> None:
    session.execute(update(Geometry).where(Geometry.id == geometry_id).values(job_id=job_id))


def delete_geometry(session: Session, geometry_id: uuid.UUID) -> bool:
    """Delete the row (bodies cascade). Waits for a transaction that holds the row lock."""
    deleted = session.execute(
        delete(Geometry).where(Geometry.id == geometry_id).returning(Geometry.id)
    ).first()
    return deleted is not None


def existing_ids(session: Session, ids: Collection[uuid.UUID]) -> set[uuid.UUID]:
    if not ids:
        return set()
    return set(session.scalars(select(Geometry.id).where(Geometry.id.in_(ids))))


def list_ready_missing_analysis(session: Session) -> list[uuid.UUID]:
    """Ready geometries with at least one body whose analysis columns are still null."""
    pending = (
        select(GeometryBody.geometry_id).where(GeometryBody.is_revolution.is_(None)).distinct()
    )
    rows = session.scalars(
        select(Geometry.id).where(
            Geometry.status == "ready",
            Geometry.analysis_failure_detail.is_(None),
            Geometry.id.in_(pending),
        )
    )
    return list(rows)
