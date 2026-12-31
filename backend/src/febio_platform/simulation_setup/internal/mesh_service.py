"""Start, read, delete and dismiss setup meshes (spec 009)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal, cast

import structlog

from febio_platform import geometry, jobs
from febio_platform.core.config import get_settings
from febio_platform.core.db import session_scope
from febio_platform.core.http_preconditions import NO_VERSION_CHECK
from febio_platform.jobs import JobNotFound, JobStatus, QueueUnavailable
from febio_platform.simulation_setup.internal import mesh_repository as mesh_repo
from febio_platform.simulation_setup.internal import repository as repo
from febio_platform.simulation_setup.internal.analysis_job import (
    reconcile_geometry_analysis,
    submit_revolution_analysis_if_needed,
)
from febio_platform.simulation_setup.internal.errors import SetupNotFound
from febio_platform.simulation_setup.internal.mesh_state import (
    TIMEOUT_MESSAGE,
    WORKER_LOST_MESSAGE,
    api_state,
    build_fingerprint,
    failed_job_message,
    failure_message,
    job_within_wait,
    out_of_date_message,
    timed_out_generation,
)
from febio_platform.simulation_setup.internal.mesh_stats import (
    ElementLimitExceeded,
    refuse_if_over_limit,
)
from febio_platform.simulation_setup.internal.mesh_storage import (
    delete_generation_files,
    delete_mesh_files,
    preview_path,
)
from febio_platform.simulation_setup.internal.models import SetupPart
from febio_platform.simulation_setup.internal.sector import (
    MeshRefusal,
    choose_mesh_kind,
    loads_are_along_axis,
)
from febio_platform.simulation_setup.schemas import GeometryAnalysis, MeshPartStats, MeshView

log = structlog.get_logger(__name__)


class MeshNotReady(Exception):
    """Setup is not ready for meshing (REQ-ME-002)."""


class MeshConflict(Exception):
    """Already generating, or delete/dismiss while generating (REQ-ME-004, REQ-ME-025)."""


class MeshNotFound(Exception):
    """No mesh / preview for this setup."""


class MeshRefused(Exception):
    """Start refused with a readable reason (REQ-ME-012, 013, 015, 016)."""

    def __init__(self, message: str, *, reason: str) -> None:
        super().__init__(message)
        self.reason = reason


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


def geometry_analysis_view(
    geometry_id: uuid.UUID | None, *, reconcile: bool = True
) -> GeometryAnalysis | None:
    """Computed analysis state for the setup response (REQ-ME-016)."""
    if geometry_id is None:
        return None
    try:
        stored = (
            reconcile_geometry_analysis(geometry_id)
            if reconcile
            else geometry.get_revolution_analysis(geometry_id)
        )
    except geometry.GeometryNotFound:
        return GeometryAnalysis(state="pending", failure_detail=None)
    raw_state = str(stored.get("state") or "pending")
    if raw_state not in {"pending", "ready", "failed"}:
        raw_state = "pending"
    state = cast(Literal["pending", "ready", "failed"], raw_state)
    return GeometryAnalysis(
        state=state,
        failure_detail=stored.get("failure_detail") if stored.get("failure_detail") else None,
    )


def _current_fingerprint_and_choice(
    setup_id: uuid.UUID, geometry_id: uuid.UUID, *, reconcile: bool = False
) -> tuple[dict[str, object], object, list[SetupPart]]:
    settings = get_settings()
    from febio_platform.simulation_setup.internal.service import _read_inputs

    with session_scope() as s:
        inputs = _read_inputs(s, setup_id)
        parts = inputs.parts
        mov_dirs = [(m.dx_mm, m.dy_mm, m.dz_mm) for m in inputs.movements.values()]
        force_dirs = [(f.fx_n, f.fy_n, f.fz_n) for f in inputs.forces.values()]
        part_sizes = [(p.id, p.max_mesh_size_mm) for p in parts]

    stored = (
        reconcile_geometry_analysis(geometry_id)
        if reconcile
        else geometry.get_revolution_analysis(geometry_id)
    )
    axis_name = None
    axis_origin = None
    along = False
    if stored.get("state") == "ready":
        raw_bodies = stored.get("bodies") or []
        bodies = raw_bodies if isinstance(raw_bodies, list) else []
        names = {
            body.get("axis_name")
            for body in bodies
            if isinstance(body, dict) and body.get("is_revolution")
        }
        if len(names) == 1:
            candidate = next(iter(names))
            if candidate in {"x", "y", "z"}:
                axis_name = str(candidate)
                along = loads_are_along_axis(axis_name, mov_dirs, force_dirs)
                for body in bodies:
                    if isinstance(body, dict) and body.get("axis_origin") is not None:
                        origin_raw = body.get("axis_origin")
                        if isinstance(origin_raw, list | tuple) and len(origin_raw) == 3:
                            axis_origin = (
                                float(origin_raw[0]),
                                float(origin_raw[1]),
                                float(origin_raw[2]),
                            )
                            break
    fingerprint = build_fingerprint(
        geometry_id=geometry_id,
        parts=part_sizes,
        sector_angle_deg=settings.mesh_sector_angle_deg,
        kind="sector",
        axis_name=axis_name,
        loads_along_axis=along,
        axis_origin=axis_origin,
    )
    return fingerprint, None, parts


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
        job_error_code = None
        started_at = None
        if mesh.pending_job_id is not None:
            try:
                job = jobs.get_job(mesh.pending_job_id)
                job_status = job.status.value
                job_error_code = job.error.code if job.error else None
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
    if state == "out_of_date" and current_fp is not None:
        out_of_date_reason = out_of_date_message(mesh.input_fingerprint, current_fp, part_names)

    failure = failure_message(
        mesh,
        job_status=job_status,
        job_error_code=job_error_code,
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
        geometry_analysis=geometry_analysis_view(geometry_id, reconcile=False),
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


#: Short code of ``mesh_generation_failed`` for a failure found by reconciling (REQ-ME-066).
_FAILURE_REASONS = {
    TIMEOUT_MESSAGE: "timeout",
    WORKER_LOST_MESSAGE: "worker_lost",
}


def reconcile_mesh_generation(setup_id: uuid.UUID) -> None:
    """Store a readable failure when the pending mesh job is gone, failed or late.

    Mirrors ``reconcile_geometry_analysis`` (REQ-ME-022, REQ-ME-027).
    """
    settings = get_settings()
    pending_generation_id: uuid.UUID | None = None
    with session_scope() as s:
        setup = repo.lock_setup(s, setup_id)
        if setup is None:
            return
        mesh = mesh_repo.get_by_setup(s, setup_id, for_update=True)
        if mesh is None or mesh.pending_job_id is None:
            return
        try:
            job = jobs.get_job(mesh.pending_job_id)
        except JobNotFound:
            job = None
        status = None
        created_at = None
        if job is not None:
            status = job.status.value if hasattr(job.status, "value") else str(job.status)
            created_at = job.created_at
        now = datetime.now(UTC)
        dead = (
            job is None
            or status == JobStatus.FAILED.value
            or timed_out_generation(
                job_status=status,
                started_at=created_at,
                now=now,
                max_wait_seconds=settings.mesh_generation_max_wait_seconds,
            )
        )
        if not dead:
            return
        if timed_out_generation(
            job_status=status,
            started_at=created_at,
            now=now,
            max_wait_seconds=settings.mesh_generation_max_wait_seconds,
        ):
            detail = TIMEOUT_MESSAGE
        elif job is not None and status == JobStatus.FAILED.value:
            detail = mesh.failure_detail or failed_job_message(
                job.error.code if job.error else None
            )
        else:
            detail = WORKER_LOST_MESSAGE
        job_id = mesh.pending_job_id
        account_id = job.params.get("account_id") if job is not None else None
        pending_generation_id = mesh.pending_generation_id
        mesh.failure_detail = detail
        mesh.failure_dismissed = False
        mesh.pending_job_id = None
        mesh.pending_generation_id = None
        mesh.pending_fingerprint = None
        mesh.updated_at = now
    if pending_generation_id is not None:
        delete_generation_files(setup_id, pending_generation_id)
    log.warning(
        "mesh_generation_failed",
        setup_id=str(setup_id),
        account_id=account_id,
        job_id=str(job_id),
        reason=_FAILURE_REASONS.get(detail, "internal"),
    )


def get_mesh(setup_id: uuid.UUID, *, viewer: uuid.UUID) -> MeshView | None:
    reconcile_mesh_generation(setup_id)
    with session_scope() as s:
        setup = repo.get_setup(s, setup_id)
        geometry_id = None if setup is None else setup.geometry_id
    if geometry_id is not None:
        try:
            reconcile_geometry_analysis(geometry_id)
        except geometry.GeometryNotFound:
            pass
    return read_mesh(setup_id, viewer=viewer)


def read_mesh(setup_id: uuid.UUID, *, viewer: uuid.UUID) -> MeshView | None:
    """Mesh view without locking or writing (GET setup)."""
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

    with session_scope() as s:
        repo.lock_setup_for_change(s, setup_id, actor, expected_version=NO_VERSION_CHECK)

    reconcile_mesh_generation(setup_id)
    detail = get_setup(setup_id, viewer=actor)
    if not detail.readiness.ready or detail.geometry is None:
        raise MeshNotReady("The setup must be ready for simulation before generating a mesh.")

    geometry_id = detail.geometry.geometry_id
    stored = reconcile_geometry_analysis(geometry_id)
    if stored.get("state") != "ready":
        failed_detail = stored.get("failure_detail")
        was_failed = stored.get("state") == "failed"
        submit_revolution_analysis_if_needed(geometry_id, retry_if_failed=was_failed)
        if was_failed:
            detail_text = str(failed_detail or "The geometry analysis did not finish.")
            log.info(
                "mesh_generation_refused",
                setup_id=str(setup_id),
                account_id=str(actor),
                reason="analysis_failed",
            )
            raise MeshRefused(detail_text, reason="analysis_failed")
        log.info(
            "mesh_generation_refused",
            setup_id=str(setup_id),
            account_id=str(actor),
            reason="analysis_not_ready",
        )
        raise MeshRefused(
            "The geometry analysis is not ready. Wait until it has finished, then start again.",
            reason="analysis_not_ready",
        )

    settings = get_settings()
    with session_scope() as s:
        repo.lock_setup_for_change(s, setup_id, actor, expected_version=NO_VERSION_CHECK)
        mesh = mesh_repo.get_by_setup(s, setup_id)
        if mesh is not None and _active_generation(
            mesh.pending_job_id, max_wait_seconds=settings.mesh_generation_max_wait_seconds
        ):
            raise MeshConflict("A mesh is already being generated for this setup.")

        from febio_platform.simulation_setup.internal.service import _read_inputs

        inputs = _read_inputs(s, setup_id)
        mov_dirs = [(m.dx_mm, m.dy_mm, m.dz_mm) for m in inputs.movements.values()]
        force_dirs = [(f.fx_n, f.fy_n, f.fz_n) for f in inputs.forces.values()]
        try:
            choice = choose_mesh_kind(
                geometry_id,
                movements=mov_dirs,
                forces=force_dirs,
                sector_angle_deg=settings.mesh_sector_angle_deg,
            )
        except MeshRefusal as exc:
            log.info(
                "mesh_generation_refused",
                setup_id=str(setup_id),
                account_id=str(actor),
                reason=exc.reason,
            )
            if exc.reason == "axis_touch":
                names = {p.body_id: p.name for p in detail.parts}
                named = next(
                    (
                        names.get(body_id, str(body_id))
                        for body_id, _area in choice_areas_touching(stored)
                    ),
                    None,
                )
                message = str(exc)
                if named:
                    message = (
                        f"The section of part {named} touches the revolution axis. "
                        "This version cannot mesh a section that meets the axis."
                    )
                raise MeshRefused(message, reason=exc.reason) from exc
            raise MeshRefused(str(exc), reason=exc.reason) from exc

        fingerprint = build_fingerprint(
            geometry_id=geometry_id,
            parts=[(p.id, p.max_mesh_size_mm) for p in inputs.parts],
            sector_angle_deg=settings.mesh_sector_angle_deg,
            kind="sector",
            axis_name=choice.axis_name,
            loads_along_axis=choice.loads_along_axis,
            axis_origin=choice.origin,
        )
        estimate_parts = []
        for part in detail.parts:
            area = choice.section_areas.get(part.body_id)
            if area is None:
                raise MeshRefused(
                    "The geometry analysis is not ready. "
                    "Wait until it has finished, then start again.",
                    reason="analysis_not_ready",
                )
            estimate_parts.append((part.name, area, part.max_mesh_size_mm))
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

        pending_generation_id = uuid.uuid4()
        params = MeshGenerationParams(
            setup_id=setup_id,
            pending_generation_id=pending_generation_id,
            account_id=actor,
        )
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
            pending_generation_id=pending_generation_id,
        )

    log.info(
        "mesh_generation_started",
        setup_id=str(setup_id),
        account_id=str(actor),
        job_id=str(job.job_id),
        kind="sector",
    )
    view = get_mesh(setup_id, viewer=actor)
    if view is None:
        raise MeshNotFound
    return view


def choice_areas_touching(stored: dict[str, object]) -> list[tuple[uuid.UUID, float]]:
    found: list[tuple[uuid.UUID, float]] = []
    raw_bodies = stored.get("bodies") or []
    bodies = raw_bodies if isinstance(raw_bodies, list) else []
    for body in bodies:
        if not isinstance(body, dict):
            continue
        if body.get("section_touches_axis") and isinstance(body.get("body_id"), uuid.UUID):
            area = body.get("section_area_mm2")
            found.append((body["body_id"], float(area) if isinstance(area, int | float) else 0.0))
    return found


def delete_mesh(setup_id: uuid.UUID, *, actor: uuid.UUID) -> None:
    settings = get_settings()
    reconcile_mesh_generation(setup_id)
    with session_scope() as s:
        repo.lock_setup_for_change(s, setup_id, actor, expected_version=NO_VERSION_CHECK)
        mesh = mesh_repo.get_by_setup(s, setup_id)
        if mesh is None:
            return
        if _active_generation(
            mesh.pending_job_id, max_wait_seconds=settings.mesh_generation_max_wait_seconds
        ):
            raise MeshConflict("Wait until the mesh generation has finished.")
        mesh_repo.delete_mesh(s, setup_id)
    delete_mesh_files(setup_id)
    log.info("mesh_deleted", setup_id=str(setup_id), account_id=str(actor))


def dismiss_mesh_failure(setup_id: uuid.UUID, *, actor: uuid.UUID) -> None:
    settings = get_settings()
    reconcile_mesh_generation(setup_id)
    with session_scope() as s:
        repo.lock_setup_for_change(s, setup_id, actor, expected_version=NO_VERSION_CHECK)
        mesh = mesh_repo.get_by_setup(s, setup_id)
        if mesh is None:
            return
        if _active_generation(
            mesh.pending_job_id, max_wait_seconds=settings.mesh_generation_max_wait_seconds
        ):
            raise MeshConflict("Wait until the mesh generation has finished.")
        mesh.failure_detail = None
        mesh.failure_dismissed = True


def open_mesh_preview(setup_id: uuid.UUID) -> Path:
    with session_scope() as s:
        mesh = mesh_repo.get_by_setup(s, setup_id)
        if mesh is None or not mesh.preview_available or mesh.generation_id is None:
            raise MeshNotFound
        generation_id = mesh.generation_id
    path = preview_path(setup_id, generation_id)
    if not path.is_file():
        raise MeshNotFound
    return path


def delete_mesh_for_setup(setup_id: uuid.UUID) -> None:
    """Called when geometry is replaced or setup deleted (REQ-ME-053, REQ-ME-054)."""
    with session_scope() as s:
        repo.lock_setup(s, setup_id)
        mesh_repo.delete_mesh(s, setup_id)
    delete_mesh_files(setup_id)


def reconcile_pending_mesh_generations() -> int:
    """Worker: persist failures for pending mesh jobs that died (REQ-ME-022)."""
    with session_scope() as s:
        setup_ids = mesh_repo.list_pending_setup_ids(s)
    for setup_id in setup_ids:
        reconcile_mesh_generation(setup_id)
    return len(setup_ids)
