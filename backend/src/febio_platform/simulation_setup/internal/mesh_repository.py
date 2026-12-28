"""Persistence for setup meshes (spec 009)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from febio_platform.simulation_setup.internal.mesh_models import SetupMesh, SetupMeshPart


def get_by_setup(
    session: Session, setup_id: uuid.UUID, for_update: bool = False
) -> SetupMesh | None:
    query = select(SetupMesh).where(SetupMesh.setup_id == setup_id)
    if for_update:
        query = query.with_for_update()
    return session.scalars(query).first()


def list_pending_setup_ids(session: Session) -> list[uuid.UUID]:
    return list(
        session.scalars(select(SetupMesh.setup_id).where(SetupMesh.pending_job_id.is_not(None)))
    )


def list_parts(session: Session, setup_mesh_id: uuid.UUID) -> list[SetupMeshPart]:
    return list(
        session.scalars(select(SetupMeshPart).where(SetupMeshPart.setup_mesh_id == setup_mesh_id))
    )


def create_generating(
    session: Session,
    *,
    setup_id: uuid.UUID,
    job_id: uuid.UUID,
    fingerprint: dict[str, Any],
    pending_generation_id: uuid.UUID,
) -> SetupMesh:
    existing = get_by_setup(session, setup_id, for_update=True)
    now = datetime.now(UTC)
    if existing is None:
        row = SetupMesh(
            id=uuid.uuid4(),
            setup_id=setup_id,
            pending_job_id=job_id,
            pending_generation_id=pending_generation_id,
            pending_fingerprint=fingerprint,
            failure_detail=None,
            failure_dismissed=False,
            preview_available=False,
        )
        session.add(row)
        session.flush()
        return row
    existing.pending_job_id = job_id
    existing.pending_generation_id = pending_generation_id
    existing.pending_fingerprint = fingerprint
    existing.failure_detail = None
    existing.failure_dismissed = False
    existing.updated_at = now
    session.flush()
    return existing


def replace_parts(
    session: Session,
    mesh: SetupMesh,
    parts: list[SetupMeshPart],
) -> None:
    for old in list_parts(session, mesh.id):
        session.delete(old)
    session.flush()
    for part in parts:
        session.add(part)
    session.flush()


def delete_mesh(session: Session, setup_id: uuid.UUID) -> bool:
    row = get_by_setup(session, setup_id, for_update=True)
    if row is None:
        return False
    session.delete(row)
    session.flush()
    return True
