"""The geometry module's functions (spec 003, contracts/module-interfaces.md).

Who may write and delete a geometry's files is fixed in data-model.md ("Files"): the row
decides, the worker finishes under a row lock, and a delete removes the row before the files.
"""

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
    ContentMismatch,
    EmptyFile,
    FileTooLarge,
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
from febio_platform.geometry.schemas import BodyView, GeometryFormat, GeometryStatus, GeometryView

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
        # Store once at import so request handlers never open the CAD (REQ-ME-013).
        revolution = cad_kernel.find_common_revolution_axis(source, fmt)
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
            if revolution is None:
                row.revolution_axis = None
                row.revolution_origin_x = None
                row.revolution_origin_y = None
                row.revolution_origin_z = None
            else:
                axis_name, origin, _worst = revolution
                row.revolution_axis = axis_name
                row.revolution_origin_x = origin[0]
                row.revolution_origin_y = origin[1]
                row.revolution_origin_z = origin[2]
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
    cad_kernel.write_body_brep(storage.source_path(geometry_id), fmt, index, dest)


def analyse_revolution(
    geometry_id: uuid.UUID,
) -> tuple[str, tuple[float, float, float], float] | None:
    """Common revolution axis stored at import, or ``None`` (ADR-014 / REQ-ME-013).

    Reads only the geometry row — never opens the CAD file (request-path safe).
    """
    with session_scope() as s:
        row = repo.get(s, geometry_id)
        if row is None or row.status != GeometryStatus.READY.value:
            raise GeometryNotFound
        if row.revolution_axis is None:
            return None
        if (
            row.revolution_origin_x is None
            or row.revolution_origin_y is None
            or row.revolution_origin_z is None
        ):
            return None
        return (
            row.revolution_axis,
            (row.revolution_origin_x, row.revolution_origin_y, row.revolution_origin_z),
            0.0,
        )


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
    cad_kernel.write_section_brep(
        storage.source_path(geometry_id), fmt, index, axis_name, origin, dest
    )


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
