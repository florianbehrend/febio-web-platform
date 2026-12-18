"""Start, read, delete and dismiss setup meshes (spec 009)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from pathlib import Path

import structlog

from febio_platform import jobs
from febio_platform.core.config import get_settings
from febio_platform.core.db import session_scope
from febio_platform.jobs import JobNotFound, QueueUnavailable
from febio_platform.simulation_setup.internal import mesh_repository as mesh_repo
from febio_platform.simulation_setup.internal import repository as repo
from febio_platform.simulation_setup.internal.errors import SetupNotFound
from febio_platform.simulation_setup.internal.mesh_state import (
    api_state,
    build_fingerprint,
    failure_message,
    job_within_wait,
)
from febio_platform.simulation_setup.internal.mesh_stats import (
    ElementLimitExceeded,
    refuse_if_over_limit,
)
from febio_platform.simulation_setup.internal.mesh_storage import delete_mesh_files, preview_path
from febio_platform.simulation_setup.internal.models import SetupPart
from febio_platform.simulation_setup.internal.sector import MeshKindChoice, choose_mesh_kind
from febio_platform.simulation_setup.schemas import MeshPartStats, MeshView

log = structlog.get_logger(__name__)


class MeshNotReady(Exception):
    """Setup is not ready for meshing (REQ-ME-002)."""


class MeshConflict(Exception):
    """Already generating, or delete/dismiss while generating (REQ-ME-004, REQ-ME-025)."""


class MeshNotFound(Exception):
    """No mesh / preview for this setup."""


def _active_generation(
    mesh_job_id: uuid.UUID | None,
    *,
    max_wait_seconds: int,
) -> bool:
    """True if a mesh job is still inside the wait window (REQ-ME-004, REQ-ME-022)."""
    if mesh_job_id is None:
        return False
    try:
        job = jobs.get_job(mesh_job_id)
    except JobNotFound:
        return False
    status = job.status.value if hasattr(job.status, "value") else str(job.status)
    return job_within_wait(
        job_status=status,
        started_at=job.created_at,
        now=datetime.now(UTC),
        max_wait_seconds=max_wait_seconds,
    )


def _current_fingerprint_and_choice(
    setup_id: uuid.UUID, geometry_id: uuid.UUID
) -> tuple[dict[str, object], MeshKindChoice, list[SetupPart]]:
    settings = get_settings()
    from febio_platform.simulation_setup.internal.service import _read_inputs

    with session_scope() as s:
        inputs = _read_inputs(s, setup_id)
        parts = inputs.parts
        mov_dirs = [(m.dx_mm, m.dy_mm, m.dz_mm) for m in inputs.movements.values()]
        force_dirs = [(f.fx_n, f.fy_n, f.fz_n) for f in inputs.forces.values()]
        part_sizes = [(p.id, p.max_mesh_size_mm) for p in parts]

    choice = choose_mesh_kind(
        geometry_id,
        movements=mov_dirs,
        forces=force_dirs,
        sector_angle_deg=settings.mesh_sector_angle_deg,
    )
    fingerprint = build_fingerprint(
        geometry_id=geometry_id,
        parts=part_sizes,
        sector_angle_deg=settings.mesh_sector_angle_deg,
        kind=choice.kind,
        axis_name=choice.axis_name,
        movement_dirs=mov_dirs,
        force_dirs=force_dirs,
    )
    return fingerprint, choice, parts


def _mesh_view(
    setup_id: uuid.UUID,
    *,
    viewer: uuid.UUID,
    owner_id: uuid.UUID | None,
) -> MeshView | None:
    settings = get_settings()
    with session_scope() as s:
        setup = repo.get_setup(s, setup_id)
        if setup is None:
            raise SetupNotFound(str(setup_id))
        mesh = mesh_repo.get_by_setup(s, setup_id)
        if mesh is None:
            return None
        parts_rows = mesh_repo.list_parts(s, mesh.id)
        part_names = {p.id: p.name for p in repo.list_parts(s, setup_id)}
        job_status = None
        started_at = None
        if mesh.job_id is not None:
            try:
                job = jobs.get_job(mesh.job_id)
                job_status = job.status.value
                started_at = job.created_at
            except JobNotFound:
                job_status = None
        geometry_id = setup.geometry_id

    current_fp = None
    if geometry_id is not None:
        try:
            current_fp, _, _ = _current_fingerprint_and_choice(setup_id, geometry_id)
        except Exception:
            current_fp = None

    now = datetime.now(UTC)
    max_wait = settings.mesh_generation_max_wait_seconds
    state = api_state(
        mesh,
        current_fingerprint=current_fp,
        job_status=job_status,
        now=now,
        max_wait_seconds=max_wait,
        started_at=started_at,
    )
    if state is None:
        return None

    out_of_date_reason = None
    if state == "out_of_date":
        out_of_date_reason = "An input of the mesh has changed. Generate the mesh again."

    failure = failure_message(
        mesh,
        job_status=job_status,
        started_at=started_at,
        now=now,
        max_wait_seconds=max_wait,
    )

    return MeshView(
        state=state,
        kind=mesh.kind,
        sector_angle_deg=mesh.sector_angle_deg,
        generated_at=mesh.generated_at,
        duration_ms=mesh.duration_ms,
        total_elements=mesh.total_elements,
        total_nodes=mesh.total_nodes,
        preview_available=mesh.preview_available,
        out_of_date_reason=out_of_date_reason,
        failure_detail=failure,
        started_at=started_at,
        may_change=owner_id is not None and owner_id == viewer,
        parts=[
            MeshPartStats(
                part_id=row.setup_part_id,
                part_name=part_names.get(row.setup_part_id, ""),
                max_mesh_size_mm=row.max_mesh_size_mm,
                element_count=row.element_count,
                node_count=row.node_count,
                element_types=row.element_types,
                quality_min=row.quality_min,
                quality_mean=row.quality_mean,
                quality_below_threshold=row.quality_below_threshold,
            )
            for row in parts_rows
        ],
    )


def get_mesh(setup_id: uuid.UUID, *, viewer: uuid.UUID) -> MeshView | None:
    with session_scope() as s:
        setup = repo.get_setup(s, setup_id)
        if setup is None:
            raise SetupNotFound(str(setup_id))
        owner_id = setup.owner_id
    return _mesh_view(setup_id, viewer=viewer, owner_id=owner_id)


def start_mesh_generation(setup_id: uuid.UUID, *, actor: uuid.UUID) -> MeshView:
    """Confirm start within the request; work runs as ``mesh_generation`` (REQ-ME-001…004)."""
    from febio_platform.simulation_setup.internal.mesh_job import (
        MESH_GENERATION_JOB_TYPE,
        MeshGenerationParams,
    )
    from febio_platform.simulation_setup.internal.service import get_setup

    # Ownership before readiness so a non-owner always gets 403 (REQ-ME-060, REQ-OW-020).
    with session_scope() as s:
        repo.lock_setup_for_change(s, setup_id, actor)

    detail = get_setup(setup_id, viewer=actor)
    if not detail.readiness.ready or detail.geometry is None:
        raise MeshNotReady("The setup must be ready for simulation before generating a mesh.")

    settings = get_settings()
    with session_scope() as s:
        setup = repo.lock_setup_for_change(s, setup_id, actor)
        mesh = mesh_repo.get_by_setup(s, setup_id)
        if mesh is not None and _active_generation(
            mesh.job_id, max_wait_seconds=settings.mesh_generation_max_wait_seconds
        ):
            raise MeshConflict("A mesh is already being generated for this setup.")

        fingerprint, _choice, _parts = _current_fingerprint_and_choice(
            setup_id, detail.geometry.geometry_id
        )
        estimate_parts = [(p.name, p.volume_mm3, p.max_mesh_size_mm) for p in detail.parts]
        try:
            refuse_if_over_limit(estimate_parts, settings.mesh_element_limit)
        except ElementLimitExceeded:
            log.info(
                "mesh_generation_refused",
                setup_id=str(setup_id),
                account_id=str(actor),
                reason="element_limit",
            )
            raise

        mesh_id = mesh.id if mesh is not None else uuid.uuid4()
        params = MeshGenerationParams(setup_id=setup_id, mesh_id=mesh_id)
        try:
            job = jobs.submit_job(MESH_GENERATION_JOB_TYPE, params)
        except QueueUnavailable:
            log.info(
                "mesh_generation_refused",
                setup_id=str(setup_id),
                account_id=str(actor),
                reason="queue_unavailable",
            )
            raise

        mesh_repo.create_generating(
            s,
            setup_id=setup_id,
            job_id=job.job_id,
            fingerprint=fingerprint,
        )
        repo.touch(setup)

    log.info(
        "mesh_generation_started",
        setup_id=str(setup_id),
        account_id=str(actor),
        job_id=str(job.job_id),
        kind=fingerprint.get("kind"),
    )
    view = get_mesh(setup_id, viewer=actor)
    if view is None:
        raise MeshNotFound
    return view


def delete_mesh(setup_id: uuid.UUID, *, actor: uuid.UUID) -> None:
    settings = get_settings()
    with session_scope() as s:
        setup = repo.lock_setup_for_change(s, setup_id, actor)
        mesh = mesh_repo.get_by_setup(s, setup_id)
        if mesh is None:
            return
        if _active_generation(
            mesh.job_id, max_wait_seconds=settings.mesh_generation_max_wait_seconds
        ):
            raise MeshConflict("Wait until the mesh generation has finished.")
        mesh_repo.delete_mesh(s, setup_id)
        repo.touch(setup)
    delete_mesh_files(setup_id)
    log.info("mesh_deleted", setup_id=str(setup_id), account_id=str(actor))


def dismiss_mesh_failure(setup_id: uuid.UUID, *, actor: uuid.UUID) -> None:
    settings = get_settings()
    with session_scope() as s:
        setup = repo.lock_setup_for_change(s, setup_id, actor)
        mesh = mesh_repo.get_by_setup(s, setup_id)
        if mesh is None:
            return
        if _active_generation(
            mesh.job_id, max_wait_seconds=settings.mesh_generation_max_wait_seconds
        ):
            raise MeshConflict("Wait until the mesh generation has finished.")
        mesh.failure_detail = None
        mesh.failure_dismissed = True
        repo.touch(setup)


def open_mesh_preview(setup_id: uuid.UUID) -> Path:
    with session_scope() as s:
        mesh = mesh_repo.get_by_setup(s, setup_id)
        if mesh is None or not mesh.preview_available:
            raise MeshNotFound
    path = preview_path(setup_id)
    if not path.is_file():
        raise MeshNotFound
    return path


def delete_mesh_for_setup(setup_id: uuid.UUID) -> None:
    """Called when geometry is replaced or setup deleted (REQ-ME-053, REQ-ME-054)."""
    with session_scope() as s:
        mesh_repo.delete_mesh(s, setup_id)
    delete_mesh_files(setup_id)
