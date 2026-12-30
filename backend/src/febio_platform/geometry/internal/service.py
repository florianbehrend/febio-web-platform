"""The geometry module's functions (spec 003, contracts/module-interfaces.md).

Who may write and delete a geometry's files is fixed in data-model.md ("Files"): the row
decides, the worker finishes under a row lock, and a delete removes the row before the files.
"""

import importlib
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import BinaryIO

import structlog
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from febio_platform.core.config import get_settings
from febio_platform.core.db import session_scope
from febio_platform.geometry.internal import glb, storage
from febio_platform.geometry.internal import repository as repo
from febio_platform.geometry.internal.errors import (
    AnalysisFailed,
    ContentMismatch,
    EmptyFile,
    FileTooLarge,
    GeometryError,
    GeometryImportError,
    GeometryInUse,
    GeometryNotFound,
    KernelError,
    UnsupportedFormat,
)
from febio_platform.geometry.internal.models import Geometry, GeometryBody
from febio_platform.geometry.internal.validation import (
    FORMAT_LABELS,
    display_filename,
    format_for_filename,
    sniff_format,
)
from febio_platform.geometry.schemas import (
    Axis,
    BodyView,
    GeometryFormat,
    GeometryStatus,
    GeometryView,
    Outline,
)

log = structlog.get_logger(__name__)

#: Shown when an import fails for a reason the designer cannot act on. The only place
#: this sentence is written; ``simulation_setup`` uses it through the public surface.
GENERIC_IMPORT_ERROR = "The file could not be processed. Upload the file again."
#: SQLSTATE of a refused delete: foreign_key_violation and restrict_violation.
_STILL_REFERENCED = {"23503", "23001"}
_LOGGED_FILENAME_LENGTH = 100


def _view(row: Geometry, bodies: list[GeometryBody]) -> GeometryView:
    return GeometryView(
        id=row.id,
        original_filename=row.original_filename,
        format=GeometryFormat(row.format),
        size_bytes=row.size_bytes,
        sha256=row.sha256,
        status=GeometryStatus(row.status),
        error_message=row.error_message,
        job_id=row.job_id,
        uploaded_at=row.uploaded_at,
        processed_at=row.processed_at,
        bodies=[
            BodyView(
                id=body.id,
                index=body.index,
                source_name=body.source_name,
                bbox_min=(body.bbox_min_x, body.bbox_min_y, body.bbox_min_z),
                bbox_max=(body.bbox_max_x, body.bbox_max_y, body.bbox_max_z),
                volume_mm3=body.volume_mm3,
            )
            for body in bodies
        ],
    )


def store_upload(
    filename: str, stream: BinaryIO, *, session: Session | None = None
) -> GeometryView:
    """Check and store an uploaded file and create its row with status ``processing``.

    Checks the extension, the size (while copying) and the file signature; never parses CAD
    content (REQ-SI-011 to REQ-SI-014, REQ-SI-017). With ``session`` the row is added to the
    caller's transaction; if that transaction fails, the caller removes the stored file with
    :func:`delete_geometry`. A refused upload leaves no row and no file.
    """
    max_bytes = get_settings().max_upload_bytes
    try:
        fmt = format_for_filename(filename)
    except UnsupportedFormat:
        log.warning("geometry_upload_rejected", reason="unsupported_format")
        raise
    geometry_id = uuid.uuid4()
    try:
        written = storage.write_stream(geometry_id, stream, max_bytes)
    except FileTooLarge:
        log.warning("geometry_upload_rejected", reason="too_large")
        raise
    except EmptyFile:
        log.warning("geometry_upload_rejected", reason="empty", size_bytes=0)
        raise
    if sniff_format(written.first_bytes) is not fmt:
        storage.delete(geometry_id)
        log.warning(
            "geometry_upload_rejected", reason="content_mismatch", size_bytes=written.size_bytes
        )
        raise ContentMismatch(
            f"The file is not a readable {FORMAT_LABELS[fmt]} file. "
            "Export the model again from your CAD program and upload it."
        )
    name = display_filename(filename)
    try:
        if session is None:
            with session_scope() as own_session:
                row = repo.create(
                    own_session, geometry_id, name, fmt.value, written.size_bytes, written.sha256
                )
        else:
            row = repo.create(
                session, geometry_id, name, fmt.value, written.size_bytes, written.sha256
            )
    except Exception:
        storage.delete(geometry_id)
        raise
    log.info(
        "geometry_upload_accepted",
        geometry_id=str(geometry_id),
        format=fmt.value,
        size_bytes=written.size_bytes,
        filename=name[:_LOGGED_FILENAME_LENGTH],
    )
    return _view(row, [])


def attach_job(geometry_id: uuid.UUID, job_id: uuid.UUID) -> None:
    """Record the import job of a geometry."""
    with session_scope() as s:
        repo.set_job(s, geometry_id, job_id)


def get_geometry(geometry_id: uuid.UUID) -> GeometryView:
    """Return the geometry, with its bodies when it is ready."""
    with session_scope() as s:
        row = repo.get(s, geometry_id)
        if row is None:
            raise GeometryNotFound(str(geometry_id))
        return _view(row, repo.list_bodies(s, geometry_id))


def open_preview(geometry_id: uuid.UUID) -> Path:
    """Path of the preview file of a ready geometry (REQ-SI-024)."""
    with session_scope() as s:
        row = repo.get(s, geometry_id)
        ready = row is not None and row.status == GeometryStatus.READY
    path = storage.preview_path(geometry_id)
    if not ready or not path.is_file():
        raise GeometryNotFound(str(geometry_id))
    return path


def delete_geometry(geometry_id: uuid.UUID) -> None:
    """Delete the row, commit, then remove the files. Unknown IDs are ignored.

    Raises :class:`GeometryInUse`, and removes nothing, while a setup references the
    geometry: the foreign keys of ``setup`` refuse the delete. Waits for a worker that is
    finishing the import under the row lock.
    """
    try:
        with session_scope() as s:
            existed = repo.delete_geometry(s, geometry_id)
    except IntegrityError as exc:
        if getattr(exc.orig, "sqlstate", None) in _STILL_REFERENCED:
            raise GeometryInUse("The geometry is still used by a setup.") from None
        raise
    removed = storage.delete(geometry_id)
    if existed or removed:
        log.info("geometry_deleted", geometry_id=str(geometry_id))


def _fail(geometry_id: uuid.UUID, message: str) -> bool:
    """Set the row to ``failed``. Returns False when the row no longer exists."""
    with session_scope() as s:
        row = repo.get(s, geometry_id, for_update=True)
        if row is None:
            return False
        if row.status == GeometryStatus.PROCESSING:
            row.status = GeometryStatus.FAILED.value
            row.error_message = message
            row.processed_at = datetime.now(UTC)
        return True


def process_geometry(geometry_id: uuid.UUID) -> GeometryView | None:
    """Read the file with the CAD kernel and make the geometry ``ready``. Runs in a worker.

    Computes without a lock and writes only ``preview.glb.tmp``; then locks the row, renames
    the preview, stores the bodies and sets ``ready`` in one transaction. Returns ``None``
    (after removing the folder) when the row was deleted meanwhile. On failure the row
    becomes ``failed`` with a readable message and :class:`GeometryImportError` is raised.
    Calling it again for a ready geometry returns it unchanged.
    """
    # Imported here, so only a process that imports a geometry loads the CAD kernel: the API
    # process never does (research R4, ADR-007).
    from febio_platform.geometry.internal import cad_kernel

    started = time.perf_counter()
    with session_scope() as s:
        row = repo.get(s, geometry_id)
        if row is None:
            storage.delete(geometry_id)
            return None
        if row.status == GeometryStatus.READY:
            return _view(row, repo.list_bodies(s, geometry_id))
        if row.status == GeometryStatus.FAILED:
            raise GeometryImportError(row.error_message or GENERIC_IMPORT_ERROR)
        fmt = GeometryFormat(row.format)

    try:
        source = storage.source_path(geometry_id)
        kernel_bodies = cad_kernel.read_bodies(source, fmt)
        body_ids = [uuid.uuid4() for _ in kernel_bodies]
        glb.write_glb(
            [
                glb.GlbMesh(str(body_id), body.positions, body.normals, body.indices)
                for body_id, body in zip(body_ids, kernel_bodies, strict=True)
            ],
            storage.preview_tmp_path(geometry_id),
        )
    except KernelError as exc:
        if not _fail(geometry_id, str(exc)):
            storage.delete(geometry_id)
            return None
        log.warning("geometry_import_failed", geometry_id=str(geometry_id), reason=exc.reason)
        raise GeometryImportError(str(exc)) from exc
    except Exception:
        if not _fail(geometry_id, GENERIC_IMPORT_ERROR):
            storage.delete(geometry_id)
            return None
        log.warning("geometry_import_failed", geometry_id=str(geometry_id), reason="internal")
        raise

    with session_scope() as s:
        row = repo.get(s, geometry_id, for_update=True)
        if row is None:
            # Deleted while this worker was computing: nothing is imported (REQ-SI-009).
            storage.delete(geometry_id)
            return None
        if row.status != GeometryStatus.READY:
            for index, (body_id, body) in enumerate(zip(body_ids, kernel_bodies, strict=True)):
                s.add(
                    GeometryBody(
                        id=body_id,
                        geometry_id=geometry_id,
                        index=index,
                        source_name=body.source_name,
                        bbox_min_x=body.bbox_min[0],
                        bbox_min_y=body.bbox_min[1],
                        bbox_min_z=body.bbox_min[2],
                        bbox_max_x=body.bbox_max[0],
                        bbox_max_y=body.bbox_max[1],
                        bbox_max_z=body.bbox_max[2],
                        volume_mm3=body.volume_mm3,
                    )
                )
            row.status = GeometryStatus.READY.value
            row.error_message = None
            row.processed_at = datetime.now(UTC)
            s.flush()
            storage.preview_tmp_path(geometry_id).replace(storage.preview_path(geometry_id))
        view = _view(row, repo.list_bodies(s, geometry_id))
    log.info(
        "geometry_import_succeeded",
        geometry_id=str(geometry_id),
        body_count=len(view.bodies),
        duration_ms=round((time.perf_counter() - started) * 1000, 2),
    )
    return view


def export_body_brep(geometry_id: uuid.UUID, body_id: uuid.UUID, dest: Path) -> None:
    """Write one solid of a ready geometry as BREP for meshing (spec 009)."""
    from febio_platform.geometry.internal import cad_kernel

    fmt, index = _ready_body_index(geometry_id, body_id)
    try:
        cad_kernel.write_body_brep(storage.source_path(geometry_id), fmt, index, dest)
    except KernelError as exc:
        raise GeometryError(str(exc)) from exc


def get_revolution_analysis(geometry_id: uuid.UUID) -> dict[str, object]:
    """Stored revolution analysis (REQ-ME-016).

    Reads only stored columns — never opens the CAD file (request-path safe).
    """
    with session_scope() as s:
        row = repo.get(s, geometry_id)
        if row is None or row.status != GeometryStatus.READY.value:
            raise GeometryNotFound
        if row.analysis_failure_detail:
            return {
                "state": "failed",
                "failure_detail": row.analysis_failure_detail,
                "analysis_job_id": row.analysis_job_id,
                "bodies": [],
            }
        bodies = repo.list_bodies(s, geometry_id)
        if not bodies or any(body.is_revolution is None for body in bodies):
            return {
                "state": "pending",
                "failure_detail": None,
                "analysis_job_id": row.analysis_job_id,
                "bodies": [],
            }
        return {
            "state": "ready",
            "failure_detail": None,
            "analysis_job_id": row.analysis_job_id,
            "bodies": [
                {
                    "body_id": body.id,
                    "is_revolution": bool(body.is_revolution),
                    "axis_name": body.axis_name,
                    "axis_origin": (
                        (body.axis_origin_x, body.axis_origin_y, body.axis_origin_z)
                        if body.axis_origin_x is not None
                        and body.axis_origin_y is not None
                        and body.axis_origin_z is not None
                        else None
                    ),
                    "section_area_mm2": body.section_area_mm2,
                    "section_touches_axis": body.section_touches_axis,
                }
                for body in bodies
            ],
        }


def analyse_revolution(geometry_id: uuid.UUID) -> None:
    """Analyse a ready geometry with the CAD kernel and store the result (REQ-ME-016).

    Runs in a worker. A failed analysis stores ``analysis_failure_detail`` and does not
    change the geometry import status.
    """
    from febio_platform.geometry.internal import cad_kernel

    with session_scope() as s:
        row = repo.get(s, geometry_id)
        if row is None:
            return
        if row.status != GeometryStatus.READY.value:
            raise GeometryNotFound
        fmt = GeometryFormat(row.format)
        bodies = repo.list_bodies(s, geometry_id)
        body_indexes = [(body.id, body.index) for body in bodies]

    try:
        results = cad_kernel.analyse_solids_of_revolution(
            storage.source_path(geometry_id), fmt, [index for _id, index in body_indexes]
        )
    except AnalysisFailed as exc:
        _store_analysis_failure(geometry_id, str(exc))
        return
    except KernelError as exc:
        _store_analysis_failure(geometry_id, str(exc) or "The geometry analysis did not finish.")
        return

    with session_scope() as s:
        row = repo.get(s, geometry_id, for_update=True)
        if row is None:
            return
        stored = {body.id: body for body in repo.list_bodies(s, geometry_id)}
        for (body_id, _index), result in zip(body_indexes, results, strict=True):
            body = stored.get(body_id)
            if body is None:
                continue
            body.is_revolution = result.is_revolution
            body.axis_name = result.axis_name
            if result.axis_origin is None:
                body.axis_origin_x = body.axis_origin_y = body.axis_origin_z = None
            else:
                body.axis_origin_x, body.axis_origin_y, body.axis_origin_z = result.axis_origin
            body.section_area_mm2 = result.section_area_mm2
            body.section_touches_axis = result.section_touches_axis
        row.analysis_failure_detail = None


def set_analysis_job_id(geometry_id: uuid.UUID, job_id: uuid.UUID) -> None:
    """Record the one active or last analysis job (REQ-ME-016)."""
    with session_scope() as s:
        row = repo.get(s, geometry_id, for_update=True)
        if row is None:
            return
        row.analysis_job_id = job_id


def begin_revolution_analysis(
    geometry_id: uuid.UUID,
    *,
    job_is_active: object,
    submit_job: object,
) -> uuid.UUID | None:
    """Lock the geometry, submit at most one analysis job, and store its id (REQ-ME-016)."""
    from collections.abc import Callable

    if not callable(job_is_active) or not callable(submit_job):
        raise TypeError("job_is_active and submit_job must be callables")
    active_fn: Callable[[uuid.UUID], bool] = job_is_active
    submit_fn: Callable[[], uuid.UUID] = submit_job
    with session_scope() as s:
        row = repo.get(s, geometry_id, for_update=True)
        if row is None:
            return None
        bodies = repo.list_bodies(s, geometry_id)
        ready = bool(bodies) and all(body.is_revolution is not None for body in bodies)
        if ready and row.analysis_failure_detail is None:
            return row.analysis_job_id
        current = row.analysis_job_id
        if current is not None and active_fn(current):
            return current
        row.analysis_failure_detail = None
        new_id = submit_fn()
        row.analysis_job_id = new_id
        return new_id


def record_analysis_failure(geometry_id: uuid.UUID, detail: str) -> None:
    """Store a readable analysis-failure reason without failing the import (REQ-ME-016)."""
    _store_analysis_failure(geometry_id, detail)


def list_ready_geometries_missing_analysis() -> list[uuid.UUID]:
    """Ready geometries whose revolution analysis is not stored yet (REQ-ME-016)."""
    with session_scope() as s:
        return repo.list_ready_missing_analysis(s)


def _store_analysis_failure(geometry_id: uuid.UUID, detail: str) -> None:
    with session_scope() as s:
        row = repo.get(s, geometry_id, for_update=True)
        if row is None:
            return
        row.analysis_failure_detail = detail
        for body in repo.list_bodies(s, geometry_id):
            body.is_revolution = None
            body.axis_name = None
            body.axis_origin_x = body.axis_origin_y = body.axis_origin_z = None
            body.section_area_mm2 = None
            body.section_touches_axis = None


def project_section_points(
    section_brep: Path, points: list[tuple[float, float, float]]
) -> list[tuple[float, float, float]]:
    """Project points onto a stored section BREP outline (REQ-ME-007)."""
    from febio_platform.geometry.internal import cad_kernel

    try:
        return cad_kernel.project_points_onto_section_outline(section_brep, points)
    except KernelError as exc:
        raise GeometryError(str(exc)) from exc


def distances_to_section_outline(
    section_brep: Path, points: list[tuple[float, float, float]]
) -> list[float]:
    """Distance of each point to the section outline, in mm (REQ-ME-007)."""
    from febio_platform.geometry.internal import cad_kernel

    try:
        return cad_kernel.distances_to_section_outline_mm(section_brep, points)
    except KernelError as exc:
        raise GeometryError(str(exc)) from exc


def load_cad_kernel() -> None:
    """Load the CAD kernel into this process; call it before importing Netgen (ADR-013).

    Netgen ships its own Open CASCADE libraries and whichever copy loads first serves both;
    with Netgen's, the CAD kernel can neither read nor write STEP and IGES.
    """
    importlib.import_module("febio_platform.geometry.internal.cad_kernel")


def export_section_brep(
    geometry_id: uuid.UUID,
    body_id: uuid.UUID,
    axis_name: str,
    origin: tuple[float, float, float],
    dest: Path,
) -> None:
    """Half-plane section BREP of one body for Netgen (spec 009 sector path)."""
    from febio_platform.geometry.internal import cad_kernel

    fmt, index = _ready_body_index(geometry_id, body_id)
    try:
        cad_kernel.write_section_brep(
            storage.source_path(geometry_id), fmt, index, axis_name, origin, dest
        )
    except KernelError as exc:
        raise GeometryError(str(exc)) from exc


def export_section_breps(
    geometry_id: uuid.UUID,
    cuts: list[tuple[uuid.UUID, Path]],
    axis_name: str,
    origin: tuple[float, float, float],
) -> None:
    """Section BREPs for several bodies, reading the CAD file once."""
    from febio_platform.geometry.internal import cad_kernel

    indexed: list[tuple[int, Path]] = []
    fmt: GeometryFormat | None = None
    for body_id, dest in cuts:
        body_fmt, index = _ready_body_index(geometry_id, body_id)
        fmt = body_fmt
        indexed.append((index, dest))
    if fmt is None:
        return
    try:
        cad_kernel.write_section_breps(
            storage.source_path(geometry_id), fmt, indexed, axis_name, origin
        )
    except KernelError as exc:
        raise GeometryError(str(exc)) from exc


def _ready_format(geometry_id: uuid.UUID) -> GeometryFormat:
    with session_scope() as s:
        row = repo.get(s, geometry_id)
        if row is None or row.status != GeometryStatus.READY.value:
            raise GeometryNotFound
        return GeometryFormat(row.format)


def _ready_body_index(geometry_id: uuid.UUID, body_id: uuid.UUID) -> tuple[GeometryFormat, int]:
    with session_scope() as s:
        row = repo.get(s, geometry_id)
        if row is None or row.status != GeometryStatus.READY.value:
            raise GeometryNotFound
        bodies = repo.list_bodies(s, geometry_id)
        for body in bodies:
            if body.id == body_id:
                return GeometryFormat(row.format), body.index
    raise GeometryNotFound


def _ready_body_indexes(geometry_id: uuid.UUID) -> tuple[GeometryFormat, dict[uuid.UUID, int]]:
    with session_scope() as s:
        row = repo.get(s, geometry_id)
        if row is None or row.status != GeometryStatus.READY.value:
            raise GeometryNotFound
        return GeometryFormat(row.format), {b.id: b.index for b in repo.list_bodies(s, geometry_id)}


def _body_index(indexes: dict[uuid.UUID, int], body_id: uuid.UUID) -> int:
    try:
        return indexes[body_id]
    except KeyError:
        raise GeometryNotFound from None


# Section outlines, interference and axial play for the model of a run (spec 010, research
# R3). They read the CAD file, so they are called only from job handlers, never in a request.


def section_outlines(geometry_id: uuid.UUID, axis: Axis) -> dict[uuid.UUID, Outline]:
    """The half-plane section of every body as a closed (r, z) polyline, by body id."""
    from febio_platform.geometry.internal import cad_kernel

    fmt, indexes = _ready_body_indexes(geometry_id)
    try:
        outlines = cad_kernel.section_outlines(
            storage.source_path(geometry_id), fmt, axis.name, axis.origin
        )
    except KernelError as exc:
        raise GeometryError(str(exc)) from exc
    return {body_id: outlines[index] for body_id, index in indexes.items()}


def radial_interference(
    geometry_id: uuid.UUID, body_a: uuid.UUID, body_b: uuid.UUID, axis: Axis
) -> float | None:
    """Smallest radial move of ``body_b`` that clears ``body_a`` (mm, positive towards the
    axis, negative away from it), or ``None`` when they do not overlap (REQ-RN-008)."""
    from febio_platform.geometry.internal import cad_kernel

    fmt, indexes = _ready_body_indexes(geometry_id)
    try:
        return cad_kernel.radial_interference(
            storage.source_path(geometry_id),
            fmt,
            _body_index(indexes, body_a),
            _body_index(indexes, body_b),
            axis.name,
            axis.origin,
        )
    except KernelError as exc:
        raise GeometryError(str(exc)) from exc


def axial_play(
    geometry_id: uuid.UUID,
    body_a: uuid.UUID,
    body_b: uuid.UUID,
    axis: Axis,
    direction: int,
    *,
    radial_offset_mm: float = 0.0,
) -> float | None:
    """How far ``body_a`` moves along the axis (``direction`` +1 or -1) before it touches
    ``body_b``, after a radial move of ``radial_offset_mm``; ``None`` beyond 10 mm
    (REQ-RN-009)."""
    from febio_platform.geometry.internal import cad_kernel

    fmt, indexes = _ready_body_indexes(geometry_id)
    try:
        return cad_kernel.axial_play(
            storage.source_path(geometry_id),
            fmt,
            _body_index(indexes, body_a),
            _body_index(indexes, body_b),
            axis.name,
            axis.origin,
            direction=direction,
            radial_offset_mm=radial_offset_mm,
        )
    except KernelError as exc:
        raise GeometryError(str(exc)) from exc


def remove_orphan_files() -> int:
    """Remove storage folders that have no row and are older than the import time limit.

    Such folders are left when a process stops between deleting a row and removing its
    folder, or during an upload. Called when a worker starts.
    """
    candidates = storage.list_folders_older_than(get_settings().geometry_import_max_wait_seconds)
    if not candidates:
        return 0
    with session_scope() as s:
        known = repo.existing_ids(s, candidates)
    count = sum(
        storage.delete(geometry_id) for geometry_id in candidates if geometry_id not in known
    )
    if count:
        log.info("geometry_orphans_removed", count=count)
    return count
