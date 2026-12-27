"""Mesh input fingerprint and API-facing state (REQ-ME-027, REQ-ME-050, REQ-ME-051)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Literal
from uuid import UUID

from febio_platform.jobs import JobStatus
from febio_platform.simulation_setup.internal.mesh_models import SetupMesh

MeshApiState = Literal["generating", "ready", "out_of_date", "failed"]

TIMEOUT_MESSAGE = "Mesh generation did not finish in time. Start it again."
WORKER_LOST_MESSAGE = "Mesh generation stopped unexpectedly. Start it again."
INTERNAL_FAILURE_MESSAGE = (
    "Mesh generation failed because of an internal error. Try again, or use "
    "a larger maximum mesh size."
)


def build_fingerprint(
    *,
    geometry_id: UUID,
    parts: list[tuple[UUID, float]],
    sector_angle_deg: float,
    kind: str,
    axis_name: str | None,
    loads_along_axis: bool,
    axis_origin: tuple[float, float, float] | None = None,
) -> dict[str, Any]:
    """Inputs of REQ-ME-050 (excludes materials, friction, names, fixations — REQ-ME-052)."""
    return {
        "geometry_id": str(geometry_id),
        "parts": [
            {"part_id": str(pid), "max_mesh_size_mm": size}
            for pid, size in sorted(parts, key=lambda item: str(item[0]))
        ],
        "sector_angle_deg": sector_angle_deg,
        "kind": kind,
        "axis_name": axis_name,
        "axis_origin": list(axis_origin) if axis_origin is not None else None,
        "loads_along_axis": loads_along_axis,
    }


def job_within_wait(
    *,
    job_status: str | None,
    started_at: datetime | None,
    now: datetime,
    max_wait_seconds: int,
) -> bool:
    """True while a queued/running job is still inside the wait window (REQ-ME-022)."""
    if job_status not in {JobStatus.QUEUED.value, JobStatus.RUNNING.value}:
        return False
    if started_at is None:
        return True
    age = (now - started_at.astimezone(UTC)).total_seconds()
    return age <= max_wait_seconds


def timed_out_generation(
    *,
    job_status: str | None,
    started_at: datetime | None,
    now: datetime,
    max_wait_seconds: int,
) -> bool:
    """Queued/running job past the wait limit (REQ-ME-022)."""
    if job_status not in {JobStatus.QUEUED.value, JobStatus.RUNNING.value}:
        return False
    if started_at is None:
        return False
    age = (now - started_at.astimezone(UTC)).total_seconds()
    return age > max_wait_seconds


def api_state(
    mesh: SetupMesh | None,
    *,
    current_fingerprint: dict[str, Any] | None,
    job_status: str | None,
    now: datetime,
    max_wait_seconds: int,
    started_at: datetime | None,
) -> MeshApiState | None:
    """Derive the mesh state shown to the user (data-model.md)."""
    if mesh is None:
        return None
    has_mesh_files = mesh.generated_at is not None and mesh.total_elements is not None
    if job_within_wait(
        job_status=job_status,
        started_at=started_at,
        now=now,
        max_wait_seconds=max_wait_seconds,
    ):
        return "generating"
    timed_out = timed_out_generation(
        job_status=job_status,
        started_at=started_at,
        now=now,
        max_wait_seconds=max_wait_seconds,
    )
    pending_dead = mesh.pending_job_id is not None and job_status in {
        None,
        JobStatus.FAILED.value,
    }
    if has_mesh_files:
        if current_fingerprint is not None and current_fingerprint != mesh.input_fingerprint:
            return "out_of_date"
        return "ready"
    if timed_out or pending_dead or (mesh.failure_detail and not mesh.failure_dismissed):
        return "failed"
    return None


def failure_message(
    mesh: SetupMesh,
    *,
    job_status: str | None,
    started_at: datetime | None,
    now: datetime,
    max_wait_seconds: int,
) -> str | None:
    """User-facing failure text, including wait-limit timeout (REQ-ME-022, REQ-ME-027)."""
    if timed_out_generation(
        job_status=job_status,
        started_at=started_at,
        now=now,
        max_wait_seconds=max_wait_seconds,
    ):
        return TIMEOUT_MESSAGE
    if mesh.failure_detail and not mesh.failure_dismissed:
        return mesh.failure_detail
    if mesh.pending_job_id is not None and job_status in {None, JobStatus.FAILED.value}:
        return WORKER_LOST_MESSAGE
    return None
