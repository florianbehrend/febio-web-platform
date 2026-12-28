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
    ActualElementLimitExceeded,
    actual_count_over_limit,
    element_type_counts,
    has_nonpositive_volume,
    max_edge_ok,
    quality_summary,
    total_volume,
)
from febio_platform.simulation_setup.internal.mesh_storage import (
    delete_generation_files,
    write_part_mesh,
)
from febio_platform.simulation_setup.internal.mesher import MesherError, mesh_section_to_hex8
from febio_platform.simulation_setup.internal.sector import MeshRefusal, choose_mesh_kind
from febio_platform.simulation_setup.internal.service import _read_inputs

log = structlog.get_logger(__name__)

MESH_GENERATION_JOB_TYPE = "mesh_generation"
OUTLINE_TOLERANCE_MM = 0.001


class MeshGenerationParams(BaseModel):
    model_config = ConfigDict(extra="forbid")

    setup_id: uuid.UUID
    pending_generation_id: uuid.UUID
    account_id: uuid.UUID | None = None


def run_mesh_generation(params: MeshGenerationParams) -> dict[str, Any]:
    structlog.contextvars.bind_contextvars(setup_id=str(params.setup_id))
    try:
        try:
            return _run(params)
        except jobs.JobHandlerError:
            raise
        except Exception as exc:
            if type(exc).__name__ == "SoftTimeLimitExceeded":
                raise
            log.exception(
                "mesh_generation_failed",
                setup_id=str(params.setup_id),
                reason="internal",
                error=str(exc),
            )
            _fail(
                params,
                "Mesh generation failed because of an internal error. Try again, or use "
                "a larger maximum mesh size.",
            )
            raise
    finally:
        structlog.contextvars.unbind_contextvars("setup_id")


def _fail(params: MeshGenerationParams, detail: str, *, part_id: uuid.UUID | None = None) -> None:
    with session_scope() as s:
        repo.lock_setup(s, params.setup_id)
        mesh = mesh_repo.get_by_setup(s, params.setup_id, for_update=True)
        if mesh is None:
            delete_generation_files(params.setup_id, params.pending_generation_id)
            raise jobs.JobHandlerError(detail)
        if mesh.pending_generation_id != params.pending_generation_id:
            delete_generation_files(params.setup_id, params.pending_generation_id)
            raise jobs.JobHandlerError(detail)
        mesh.failure_detail = detail
        mesh.failure_dismissed = False
        mesh.pending_job_id = None
        mesh.pending_generation_id = None
        mesh.pending_fingerprint = None
        mesh.updated_at = datetime.now(UTC)
    delete_generation_files(params.setup_id, params.pending_generation_id)
    log.warning(
        "mesh_generation_failed",
        setup_id=str(params.setup_id),
        account_id=str(params.account_id) if params.account_id else None,
        reason="part_failed" if part_id else "internal",
        part_id=str(part_id) if part_id else None,
        job_id=structlog.contextvars.get_contextvars().get("job_id"),
    )
    raise jobs.JobHandlerError(detail)


def _start_part_sizes(fingerprint: dict[str, Any]) -> dict[uuid.UUID, float]:
    """Part mesh sizes recorded when generation started (REQ-ME-057)."""
    sizes: dict[uuid.UUID, float] = {}
    raw = fingerprint.get("parts")
    if not isinstance(raw, list):
        return sizes
    for item in raw:
        if not isinstance(item, dict):
            continue
        part_id = item.get("part_id")
        size = item.get("max_mesh_size_mm")
        if part_id is None or not isinstance(size, int | float):
            continue
        sizes[uuid.UUID(str(part_id))] = float(size)
    return sizes


def _outline_nodes(mesh: dict[str, Any]) -> list[tuple[float, float, float]]:
    """Nodes of the section outline: vertices on boundary edges of the first cut plane."""
    nodes = mesh["nodes"]
    hexes = mesh["elements"].get("hex8") or []
    if not hexes:
        return []
    n0 = len(nodes) // 2
    counts: dict[tuple[int, int], int] = {}
    for element in hexes:
        bottom = element[:4]
        for a, b in zip(bottom, bottom[1:] + bottom[:1], strict=True):
            key = (min(a, b), max(a, b))
            counts[key] = counts.get(key, 0) + 1
    outline_ids = {i for edge, n in counts.items() if n == 1 for i in edge}
    return [(nodes[i][0], nodes[i][1], nodes[i][2]) for i in sorted(outline_ids) if i < n0]


def _cut_plane_nodes(mesh: dict[str, Any]) -> dict[str, list[int]]:
    n0 = len(mesh["nodes"]) // 2
    return {
        "plane_0": list(range(n0)),
        "plane_1": list(range(n0, len(mesh["nodes"]))),
    }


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
            delete_generation_files(params.setup_id, params.pending_generation_id)
            return {"discarded": "setup_deleted"}
        geometry_id = setup.geometry_id
    if geometry_id is None:
        # Outside the session above: _fail locks the setup row itself.
        _fail(params, "The setup has no geometry to mesh.")
        return {"discarded": "no_geometry"}

    with session_scope() as s:
        if repo.lock_setup(s, params.setup_id) is None:
            delete_generation_files(params.setup_id, params.pending_generation_id)
            return {"discarded": "setup_deleted"}
        inputs = _read_inputs(s, params.setup_id)
        mesh_row = mesh_repo.get_by_setup(s, params.setup_id, for_update=True)
        if mesh_row is None:
            delete_generation_files(params.setup_id, params.pending_generation_id)
            return {"discarded": "mesh_row_missing"}
        if mesh_row.pending_generation_id != params.pending_generation_id:
            log.info(
                "mesh_generation_discarded",
                setup_id=str(params.setup_id),
                reason="stale_generation",
            )
            delete_generation_files(params.setup_id, params.pending_generation_id)
            return {"discarded": "stale_generation"}
        fingerprint = dict(mesh_row.pending_fingerprint or mesh_row.input_fingerprint or {})
        previous_generation_id = mesh_row.generation_id
        start_sizes = _start_part_sizes(fingerprint)
        sector_angle = fingerprint.get("sector_angle_deg")
        if not isinstance(sector_angle, int | float):
            sector_angle = settings.mesh_sector_angle_deg

    # The start accepted only loads along the axis. A load changed since then must not stop
    # this generation; it makes the finished mesh out of date (REQ-ME-057).
    try:
        choice = choose_mesh_kind(
            geometry_id,
            movements=[],
            forces=[],
            sector_angle_deg=float(sector_angle),
        )
    except MeshRefusal as exc:
        _fail(params, str(exc))

    geo = geometry.get_geometry(geometry_id)
    body_by_id = {b.id: b for b in geo.bodies}
    part_meshes: list[tuple[uuid.UUID, str, float, dict[str, Any], float]] = []
    cut_planes: dict[str, dict[str, list[int]]] = {}

    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        cuts: list[tuple[uuid.UUID, Path]] = []
        for part in inputs.parts:
            body = body_by_id.get(part.body_id)
            if body is None:
                _fail(params, f"Part {part.name} has no geometry body.", part_id=part.id)
                return {"discarded": "missing_body"}
            cuts.append((part.body_id, tmp_path / f"{part.id}_section.brep"))
        try:
            geometry.export_section_breps(geometry_id, cuts, choice.axis_name, choice.origin)
        except (geometry.GeometryNotFound, geometry.GeometryError) as exc:
            _fail(params, f"Could not cut part sections: {exc}. Try a smaller maximum mesh size.")
        for part, (_body_id, section) in zip(inputs.parts, cuts, strict=True):
            body = body_by_id[part.body_id]
            size = start_sizes.get(part.id)
            if size is None:
                _fail(
                    params,
                    f"Part {part.name} has no mesh size recorded at the start of generation.",
                    part_id=part.id,
                )
                return {"discarded": "missing_start_size"}
            try:
                mesh = mesh_section_to_hex8(
                    section,
                    size,
                    float(sector_angle),
                    choice.axis_vector,
                    choice.origin,
                )
                expected_volume = body.volume_mm3 * (float(sector_angle) / 360.0)
                outline = _outline_nodes(mesh)
                if outline:
                    distances = geometry.distances_to_section_outline(section, outline)
                    if any(distance > OUTLINE_TOLERANCE_MM for distance in distances):
                        _fail(
                            params,
                            f"The mesh of part {part.name} has section-outline nodes farther "
                            "than 0.001 mm from the part outline. "
                            "Try a smaller maximum mesh size.",
                            part_id=part.id,
                        )
            except (MesherError, geometry.GeometryNotFound, geometry.GeometryError) as exc:
                _fail(
                    params,
                    f"Could not mesh part {part.name}: {exc}. Try a smaller maximum mesh size.",
                    part_id=part.id,
                )
            if has_nonpositive_volume(mesh):
                _fail(
                    params,
                    f"Meshing part {part.name} produced an invalid element. "
                    "Try a smaller maximum mesh size.",
                    part_id=part.id,
                )
            if not max_edge_ok(mesh, size, section_plane_only=True):
                _fail(
                    params,
                    f"The mesh of part {part.name} has edges longer than allowed for its "
                    "maximum mesh size. Try a smaller maximum mesh size.",
                    part_id=part.id,
                )
            vol = total_volume(mesh)
            if expected_volume > 0 and abs(vol - expected_volume) / expected_volume > 0.01:
                _fail(
                    params,
                    f"The mesh of part {part.name} does not match the part volume closely enough. "
                    "Try a smaller maximum mesh size.",
                    part_id=part.id,
                )
            part_meshes.append((part.id, part.name, size, mesh, body.volume_mm3))
            cut_planes[str(part.id)] = _cut_plane_nodes(mesh)

    ranked = [
        (name, sum(element_type_counts(mesh).values()))
        for _pid, name, _size, mesh, _vol in part_meshes
    ]
    try:
        actual_count_over_limit(ranked, settings.mesh_element_limit)
    except ActualElementLimitExceeded as exc:
        _fail(params, str(exc))

    duration_ms = int((time.perf_counter() - started) * 1000)
    with session_scope() as s:
        setup = repo.lock_setup(s, params.setup_id)
        if setup is None or setup.geometry_id != geometry_id:
            delete_generation_files(params.setup_id, params.pending_generation_id)
            log.info(
                "mesh_generation_discarded",
                setup_id=str(params.setup_id),
                reason="geometry_replaced" if setup else "setup_deleted",
            )
            return {"discarded": "geometry_replaced" if setup else "setup_deleted"}
        mesh_row = mesh_repo.get_by_setup(s, params.setup_id, for_update=True)
        if mesh_row is None:
            delete_generation_files(params.setup_id, params.pending_generation_id)
            return {"discarded": "mesh_row_missing"}
        if mesh_row.pending_generation_id != params.pending_generation_id:
            delete_generation_files(params.setup_id, params.pending_generation_id)
            return {"discarded": "stale_generation"}

        part_rows: list[SetupMeshPart] = []
        total_elements = 0
        total_nodes = 0
        for part_id, _name, size, mesh, _vol in part_meshes:
            qmin, qmean, below = quality_summary(mesh, settings.mesh_quality_threshold)
            key = write_part_mesh(params.setup_id, params.pending_generation_id, part_id, mesh)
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
            [
                (body_by_part[pid], mesh)
                for pid, _n, _s, mesh, _v in part_meshes
                if pid in body_by_part
            ],
            settings.mesh_view_surface_element_limit,
            params.pending_generation_id,
        )
        mesh_repo.replace_parts(s, mesh_row, part_rows)
        mesh_row.generation_id = params.pending_generation_id
        mesh_row.kind = "sector"
        mesh_row.sector_angle_deg = float(sector_angle)
        mesh_row.axis = {
            "name": choice.axis_name,
            "origin": list(choice.origin),
            "vector": list(choice.axis_vector),
        }
        mesh_row.cut_plane_nodes = cut_planes
        mesh_row.generated_at = datetime.now(UTC)
        mesh_row.duration_ms = duration_ms
        mesh_row.total_elements = total_elements
        mesh_row.total_nodes = total_nodes
        mesh_row.preview_available = preview_ok
        mesh_row.failure_detail = None
        mesh_row.failure_dismissed = True
        mesh_row.input_fingerprint = fingerprint
        mesh_row.pending_job_id = None
        mesh_row.pending_generation_id = None
        mesh_row.pending_fingerprint = None
        mesh_row.updated_at = datetime.now(UTC)
        repo.touch(setup)

    if (
        previous_generation_id is not None
        and previous_generation_id != params.pending_generation_id
    ):
        delete_generation_files(params.setup_id, previous_generation_id)

    log.info(
        "mesh_generation_succeeded",
        setup_id=str(params.setup_id),
        account_id=str(params.account_id) if params.account_id else None,
        duration_ms=duration_ms,
        total_elements=total_elements,
        total_nodes=total_nodes,
        kind="sector",
        job_id=structlog.contextvars.get_contextvars().get("job_id"),
    )
    return {
        "total_elements": total_elements,
        "total_nodes": total_nodes,
        "kind": "sector",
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
    """Register geometry_import, mesh_generation and geometry_revolution_analysis."""
    from febio_platform.simulation_setup.internal import analysis_job, import_job

    import_job.register_job_types(settings)
    register_mesh_job_type(settings)
    analysis_job.register_analysis_job_type(settings)
