"""Mesh input fingerprint and API-facing state (REQ-ME-027, REQ-ME-050, REQ-ME-051)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Literal
from uuid import UUID

from febio_platform.jobs import JobStatus
from febio_platform.simulation_setup.internal.mesh_models import SetupMesh

MeshApiState = Literal["generating", "ready", "out_of_date", "failed"]


def build_fingerprint(
    *,
    geometry_id: UUID,
    parts: list[tuple[UUID, float]],
    sector_angle_deg: float,
    kind: str,
    axis_name: str | None,
    movement_dirs: list[tuple[float, float, float]],
    force_dirs: list[tuple[float, float, float]],
) -> dict[str, Any]:
    """Inputs of REQ-ME-050 (excludes materials, friction, names, fixations — REQ-ME-052)."""
    return {
        "geometry_id": str(geometry_id),
        "parts": [{"part_id": str(pid), "max_mesh_size_mm": size} for pid, size in parts],
        "sector_angle_deg": sector_angle_deg,
        "kind": kind,
        "axis_name": axis_name,
        "movement_dirs": [list(v) for v in movement_dirs],
        "force_dirs": [list(v) for v in force_dirs],
    }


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
    generating = False
    if job_status in {JobStatus.QUEUED.value, JobStatus.RUNNING.value}:
        if started_at is not None:
            age = (now - started_at.astimezone(UTC)).total_seconds()
            generating = age <= max_wait_seconds
        else:
            generating = True
    if generating:
        return "generating"
    if has_mesh_files:
        if current_fingerprint is not None and current_fingerprint != mesh.input_fingerprint:
            return "out_of_date"
        return "ready"
    if mesh.failure_detail and not mesh.failure_dismissed:
        return "failed"
    return None
