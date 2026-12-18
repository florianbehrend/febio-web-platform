"""Job type ``mesh_generation`` (spec 009)."""

from __future__ import annotations

import tempfile
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import structlog
from pydantic import BaseModel, ConfigDict

from febio_platform import geometry, jobs
from febio_platform.core.config import Settings, get_settings
from febio_platform.core.db import session_scope
from febio_platform.simulation_setup.internal import mesh_repository as mesh_repo
from febio_platform.simulation_setup.internal import repository as repo
from febio_platform.simulation_setup.internal.mesh_models import SetupMeshPart
from febio_platform.simulation_setup.internal.mesh_preview import write_preview_glb
from febio_platform.simulation_setup.internal.mesh_stats import (
    element_type_counts,
    has_nonpositive_volume,
    max_edge_ok,
    quality_summary,
    total_volume,
)
from febio_platform.simulation_setup.internal.mesh_storage import delete_mesh_files, write_part_mesh
from febio_platform.simulation_setup.internal.mesher import (
    MesherError,
    mesh_section_to_hex8,
    mesh_solid_volume,
)
from febio_platform.simulation_setup.internal.sector import choose_mesh_kind
from febio_platform.simulation_setup.internal.service import _read_inputs

log = structlog.get_logger(__name__)

MESH_GENERATION_JOB_TYPE = "mesh_generation"


class MeshGenerationParams(BaseModel):
    model_config = ConfigDict(extra="forbid")

    setup_id: uuid.UUID
    mesh_id: uuid.UUID


def run_mesh_generation(params: MeshGenerationParams) -> dict[str, Any]:
    structlog.contextvars.bind_contextvars(setup_id=str(params.setup_id))
    try:
        try:
            return _run(params)
        except jobs.JobHandlerError:
            raise
        except Exception as exc:
            # REQ-ME-023: generic user-facing text; details only in the log.
            log.exception(
                "mesh_generation_failed",
                setup_id=str(params.setup_id),
                reason="internal",
                error=str(exc),
            )
            _fail(
                params.setup_id,
                "Mesh generation failed because of an internal error. Try again, or use "
                "a larger maximum mesh size.",
            )
            raise  # unreachable; _fail always raises
    finally:
        structlog.contextvars.unbind_contextvars("setup_id")


def _fail(setup_id: uuid.UUID, detail: str, *, part_id: uuid.UUID | None = None) -> None:
    with session_scope() as s:
        mesh = mesh_repo.get_by_setup(s, setup_id, for_update=True)
        if mesh is None:
            return
        # Keep previous mesh files/stats if present (REQ-ME-027).
        mesh.failure_detail = detail
        mesh.failure_dismissed = False
        mesh.updated_at = datetime.now(UTC)
    log.warning(
        "mesh_generation_failed",
        setup_id=str(setup_id),
        reason="part_failed" if part_id else "internal",
        part_id=str(part_id) if part_id else None,
        job_id=structlog.contextvars.get_contextvars().get("job_id"),
    )
    raise jobs.JobHandlerError(detail)


def _run(params: MeshGenerationParams) -> dict[str, Any]:
    settings = get_settings()
    started = time.perf_counter()
    with session_scope() as s:
        setup = repo.lock_setup(s, params.setup_id)
        if setup is None:
            log.info(
                "mesh_generation_discarded",
                setup_id=str(params.setup_id),
                reason="setup_deleted",
            )
            return {"discarded": "setup_deleted"}
        geometry_id = setup.geometry_id
        if geometry_id is None:
            _fail(params.setup_id, "The setup has no geometry to mesh.")
            return {"discarded": "no_geometry"}
        inputs = _read_inputs(s, params.setup_id)
        mesh_row = mesh_repo.get_by_setup(s, params.setup_id, for_update=True)
        if mesh_row is None:
            return {"discarded": "mesh_row_missing"}
        fingerprint = dict(mesh_row.input_fingerprint)

    mov_dirs = [(m.dx_mm, m.dy_mm, m.dz_mm) for m in inputs.movements.values()]
    force_dirs = [(f.fx_n, f.fy_n, f.fz_n) for f in inputs.forces.values()]
    choice = choose_mesh_kind(
        geometry_id,
        movements=mov_dirs,
        forces=force_dirs,
        sector_angle_deg=settings.mesh_sector_angle_deg,
    )

    geo = geometry.get_geometry(geometry_id)
    body_by_id = {b.id: b for b in geo.bodies}
    part_meshes: list[tuple[uuid.UUID, float, dict[str, Any], float]] = []

    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        for part in inputs.parts:
            body = body_by_id.get(part.body_id)
            if body is None:
                _fail(params.setup_id, f"Part {part.name} has no geometry body.", part_id=part.id)
                continue
            try:
                if choice.kind == "sector":
                    if not (choice.axis_name and choice.origin and choice.axis_vector):
                        _fail(
                            params.setup_id,
                            f"Could not determine a revolution axis for part {part.name}.",
                            part_id=part.id,
                        )
                        continue
                    section = tmp_path / f"{part.id}_section.brep"
                    geometry.export_section_brep(
                        geometry_id, part.body_id, choice.axis_name, choice.origin, section
                    )
                    mesh = mesh_section_to_hex8(
                        section,
                        part.max_mesh_size_mm,
                        settings.mesh_sector_angle_deg,
                        choice.axis_vector,
                        choice.origin,
                    )
                    expected_volume = body.volume_mm3 * (settings.mesh_sector_angle_deg / 360.0)
                else:
                    solid = tmp_path / f"{part.id}_solid.brep"
                    geometry.export_body_brep(geometry_id, part.body_id, solid)
                    mesh = mesh_solid_volume(solid, part.max_mesh_size_mm)
                    expected_volume = body.volume_mm3
            except (MesherError, geometry.GeometryNotFound) as exc:
                _fail(
                    params.setup_id,
                    f"Could not mesh part {part.name}: {exc}. Try a smaller maximum mesh size.",
                    part_id=part.id,
                )
            if has_nonpositive_volume(mesh):
                _fail(
                    params.setup_id,
                    f"Meshing part {part.name} produced an invalid element. "
                    "Try a smaller maximum mesh size.",
                    part_id=part.id,
                )
            # Sector: check section-plane edges only; circumferential pitch is set by the
            # sector angle, not max_mesh_size_mm (research R5 / REQ-ME-005).
            if not max_edge_ok(
                mesh,
                part.max_mesh_size_mm,
                section_plane_only=choice.kind == "sector",
            ):
                _fail(
                    params.setup_id,
                    f"The mesh of part {part.name} has edges longer than allowed for its "
                    "maximum mesh size. Try a smaller maximum mesh size.",
                    part_id=part.id,
                )
            vol = total_volume(mesh)
            if expected_volume > 0 and abs(vol - expected_volume) / expected_volume > 0.01:
                _fail(
                    params.setup_id,
                    f"The mesh of part {part.name} does not match the part volume closely enough.",
                    part_id=part.id,
                )
            part_meshes.append((part.id, part.max_mesh_size_mm, mesh, body.volume_mm3))

    # Commit success under lock; discard if setup/geometry changed.
    duration_ms = int((time.perf_counter() - started) * 1000)
    with session_scope() as s:
        setup = repo.lock_setup(s, params.setup_id)
        if setup is None or setup.geometry_id != geometry_id:
            delete_mesh_files(params.setup_id)
            log.info(
                "mesh_generation_discarded",
                setup_id=str(params.setup_id),
                reason="geometry_replaced" if setup else "setup_deleted",
            )
            return {"discarded": "geometry_replaced" if setup else "setup_deleted"}
        mesh_row = mesh_repo.get_by_setup(s, params.setup_id, for_update=True)
        if mesh_row is None:
            return {"discarded": "mesh_row_missing"}

        delete_mesh_files(params.setup_id)
        part_rows: list[SetupMeshPart] = []
        total_elements = 0
        total_nodes = 0
        for part_id, size, mesh, _vol in part_meshes:
            qmin, qmean, below = quality_summary(mesh, settings.mesh_quality_threshold)
            key = write_part_mesh(params.setup_id, part_id, mesh)
            counts = element_type_counts(mesh)
            n_el = sum(counts.values())
            n_nodes = len(mesh["nodes"])
            total_elements += n_el
            total_nodes += n_nodes
            part_rows.append(
                SetupMeshPart(
                    id=uuid.uuid4(),
                    setup_mesh_id=mesh_row.id,
                    setup_part_id=part_id,
                    max_mesh_size_mm=size,
                    element_count=n_el,
                    node_count=n_nodes,
                    element_types=counts,
                    quality_min=qmin,
                    quality_mean=qmean,
                    quality_below_threshold=below,
                    storage_key=key,
                )
            )
        body_by_part = {p.id: p.body_id for p in inputs.parts}
        preview_ok = write_preview_glb(
            params.setup_id,
            [(body_by_part[pid], mesh) for pid, _s, mesh, _v in part_meshes if pid in body_by_part],
            settings.mesh_view_surface_element_limit,
        )
        mesh_repo.replace_parts(s, mesh_row, part_rows)
        mesh_row.kind = choice.kind
        mesh_row.sector_angle_deg = (
            settings.mesh_sector_angle_deg if choice.kind == "sector" else None
        )
        mesh_row.axis = (
            {
                "name": choice.axis_name,
                "origin": list(choice.origin or ()),
                "vector": list(choice.axis_vector or ()),
            }
            if choice.kind == "sector"
            else None
        )
        mesh_row.generated_at = datetime.now(UTC)
        mesh_row.duration_ms = duration_ms
        mesh_row.total_elements = total_elements
        mesh_row.total_nodes = total_nodes
        mesh_row.preview_available = preview_ok
        mesh_row.failure_detail = None
        mesh_row.failure_dismissed = True
        mesh_row.input_fingerprint = fingerprint
        mesh_row.updated_at = datetime.now(UTC)
        repo.touch(setup)

    log.info(
        "mesh_generation_succeeded",
        setup_id=str(params.setup_id),
        duration_ms=duration_ms,
        total_elements=total_elements,
        total_nodes=total_nodes,
        kind=choice.kind,
    )
    return {
        "total_elements": total_elements,
        "total_nodes": total_nodes,
        "kind": choice.kind,
        "duration_ms": duration_ms,
    }


def register_mesh_job_type(settings: Settings | None = None) -> None:
    settings = settings or get_settings()
    if not jobs.is_job_type_registered(MESH_GENERATION_JOB_TYPE):
        jobs.register_job_type(
            MESH_GENERATION_JOB_TYPE,
            MeshGenerationParams,
            run_mesh_generation,
            max_runtime_seconds=settings.mesh_generation_max_runtime_seconds,
            settings=settings,
        )


def register_job_types(settings: Settings | None = None) -> None:
    """Register geometry_import and mesh_generation (composition root entry)."""
    from febio_platform.simulation_setup.internal import import_job

    import_job.register_job_types(settings)
    register_mesh_job_type(settings)
