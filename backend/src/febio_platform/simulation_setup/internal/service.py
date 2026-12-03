"""Setups and their parts (spec 003, data-model.md "Lifecycle rules").

Every function that changes a setup locks the setup row first (REQ-SI-096). Geometries are
never deleted by "check that nobody uses it, then delete": the delete is tried and the
database's refusal means "still in use".
"""

import contextlib
import uuid
from datetime import UTC, datetime
from typing import BinaryIO

import structlog

from febio_platform import geometry, jobs, materials
from febio_platform.core.config import get_settings
from febio_platform.core.db import session_scope
from febio_platform.geometry import GeometryNotFound, GeometryStatus, GeometryView
from febio_platform.simulation_setup.internal import repository as repo
from febio_platform.simulation_setup.internal.errors import (
    MaterialUnknown,
    PartNameTaken,
    PartNotFound,
    SetupNotFound,
    UploadConflict,
)
from febio_platform.simulation_setup.internal.import_state import import_state
from febio_platform.simulation_setup.internal.models import Setup, SetupPart
from febio_platform.simulation_setup.internal.readiness import evaluate_readiness
from febio_platform.simulation_setup.schemas import (
    Dimensions,
    GeometryImport,
    GeometryInfo,
    ImportStatus,
    LibraryState,
    MaterialAssignment,
    PartUpdate,
    PartView,
    ReadinessReport,
    SetupDetail,
    SetupSummary,
)

log = structlog.get_logger(__name__)

GEOMETRY_IMPORT_JOB_TYPE = "geometry_import"


def utcnow() -> datetime:
    """The clock of the import time limit; a function so tests can move it (REQ-SI-029)."""
    return datetime.now(UTC)


def delete_geometry_if_unused(geometry_id: uuid.UUID | None) -> None:
    """Delete a geometry unless another setup still references it (research R7)."""
    if geometry_id is None:
        return
    with contextlib.suppress(geometry.GeometryInUse):
        geometry.delete_geometry(geometry_id)


def _geometry_or_none(geometry_id: uuid.UUID | None) -> GeometryView | None:
    if geometry_id is None:
        return None
    try:
        return geometry.get_geometry(geometry_id)
    except GeometryNotFound:
        return None


def _pending_import(pending: GeometryView | None) -> GeometryImport | None:
    if pending is None:
        return None
    job = None
    if pending.job_id is not None:
        with contextlib.suppress(jobs.JobNotFound):
            job = jobs.get_job(pending.job_id)
    status, message = import_state(
        pending, job, utcnow(), get_settings().geometry_import_max_wait_seconds
    )
    return GeometryImport(
        geometry_id=pending.id,
        original_filename=pending.original_filename,
        format=pending.format,
        status=status,
        error_message=message,
        job_id=pending.job_id,
        uploaded_at=pending.uploaded_at,
    )


def _material_views(parts: list[SetupPart]) -> dict[uuid.UUID, MaterialAssignment]:
    """The parts' material copies with their state against the library (REQ-SI-039).

    One read of the library for all parts of the setup.
    """
    assigned = [part for part in parts if part.material_snapshot is not None]
    versions = materials.material_versions(
        {part.material_source_id for part in assigned if part.material_source_id is not None}
    )
    views = {}
    for part in assigned:
        current_version = versions.get(part.material_source_id) if part.material_source_id else None
        if current_version is None:
            state = LibraryState.DELETED
        elif current_version > (part.material_source_version or 0):
            state = LibraryState.CHANGED
        else:
            state = LibraryState.CURRENT
        views[part.id] = MaterialAssignment.model_validate(
            {
                **(part.material_snapshot or {}),
                "source_material_id": part.material_source_id,
                "library_state": state,
            }
        )
    return views


def _detail(setup: Setup, parts: list[SetupPart]) -> SetupDetail:
    current = _geometry_or_none(setup.geometry_id)
    info = None
    part_views: list[PartView] = []
    if current is not None and current.status is GeometryStatus.READY:
        info = GeometryInfo(
            geometry_id=current.id,
            original_filename=current.original_filename,
            format=current.format,
            size_bytes=current.size_bytes,
            uploaded_at=current.uploaded_at,
            preview_url=f"/api/v1/geometries/{current.id}/preview",
        )
        by_body = {part.body_id: part for part in parts}
        material_views = _material_views(parts)
        for body in current.bodies:  # in file order
            part = by_body.get(body.id)
            if part is None:
                continue
            x, y, z = body.extents
            part_views.append(
                PartView(
                    part_id=part.id,
                    body_id=body.id,
                    name=part.name,
                    source_name=body.source_name,
                    dimensions_mm=Dimensions(x=x, y=y, z=z),
                    volume_mm3=body.volume_mm3,
                    max_mesh_size_mm=part.max_mesh_size_mm,
                    material=material_views.get(part.id),
                )
            )
    detail = SetupDetail(
        setup_id=setup.id,
        name=setup.name,
        geometry=info,
        geometry_import=_pending_import(_geometry_or_none(setup.pending_geometry_id)),
        parts=part_views,
        readiness=ReadinessReport(ready=False, findings=[]),
        created_at=setup.created_at,
        updated_at=setup.updated_at,
    )
    return detail.model_copy(update={"readiness": evaluate_readiness(detail)})


def get_setup(setup_id: uuid.UUID) -> SetupDetail:
    """Full view of a setup with parts, import state and readiness."""
    with session_scope() as s:
        setup = repo.get_setup(s, setup_id)
        if setup is None:
            raise SetupNotFound(str(setup_id))
        parts = repo.list_parts(s, setup_id)
    return _detail(setup, parts)


def list_setups() -> list[SetupSummary]:
    """All setups, newest change first (REQ-SI-002)."""
    with session_scope() as s:
        rows = [(setup, repo.list_parts(s, setup.id)) for setup in repo.list_setups(s)]
    summaries = []
    for setup, parts in rows:
        detail = _detail(setup, parts)
        summaries.append(
            SetupSummary(
                setup_id=detail.setup_id,
                name=detail.name,
                ready=detail.readiness.ready,
                part_count=len(detail.parts),
                geometry_filename=detail.geometry.original_filename if detail.geometry else None,
                created_at=detail.created_at,
                updated_at=detail.updated_at,
            )
        )
    return summaries


def create_setup(name: str) -> SetupDetail:
    with session_scope() as s:
        setup = repo.create_setup(s, name)
    log.info("setup_changed", setup_id=str(setup.id), change="created")
    return _detail(setup, [])


def rename_setup(setup_id: uuid.UUID, name: str) -> SetupDetail:
    with session_scope() as s:
        setup = repo.lock_setup(s, setup_id)
        if setup is None:
            raise SetupNotFound(str(setup_id))
        setup.name = name
        repo.touch(setup)
    log.info("setup_changed", setup_id=str(setup_id), change="renamed")
    return get_setup(setup_id)


def delete_setup(setup_id: uuid.UUID) -> None:
    """Delete the setup with its inputs and, if unused elsewhere, its geometries.

    Answers at once even while an import is running: the worker later finds no row and
    discards its work (REQ-SI-004, REQ-SI-009).
    """
    with session_scope() as s:
        setup = repo.lock_setup(s, setup_id)
        if setup is None:
            raise SetupNotFound(str(setup_id))
        geometry_ids = (setup.geometry_id, setup.pending_geometry_id)
        s.delete(setup)
    for geometry_id in geometry_ids:
        delete_geometry_if_unused(geometry_id)
    log.info("setup_changed", setup_id=str(setup_id), change="deleted")


def update_part(setup_id: uuid.UUID, part_id: uuid.UUID, change: PartUpdate) -> PartView:
    """Rename a part; names are unique within a setup, ignoring letter case (REQ-SI-023)."""
    with session_scope() as s:
        setup = repo.lock_setup(s, setup_id)
        if setup is None:
            raise SetupNotFound(str(setup_id))
        part = repo.get_part(s, setup_id, part_id)
        if part is None:
            raise PartNotFound(str(part_id))
        if change.name is not None:
            if repo.part_name_taken(s, setup_id, change.name, except_part_id=part_id):
                raise PartNameTaken("Another part of this setup already has this name.")
            part.name = change.name
        repo.touch(setup)
    log.info("setup_changed", setup_id=str(setup_id), change="part_renamed", part_id=str(part_id))
    return _part_view(setup_id, part_id)


def _part_view(setup_id: uuid.UUID, part_id: uuid.UUID) -> PartView:
    for view in get_setup(setup_id).parts:
        if view.part_id == part_id:
            return view
    raise PartNotFound(str(part_id))


def assign_material(setup_id: uuid.UUID, part_id: uuid.UUID, material_id: uuid.UUID) -> PartView:
    """Copy the library material's current values into the part (REQ-SI-045, REQ-SI-048).

    The part keeps its copy when the library material is changed or deleted later
    (REQ-SI-038). Assigning the material the part already came from updates the copy
    (REQ-SI-049). Raises ``SetupNotFound``, ``PartNotFound``, ``MaterialUnknown``.
    """
    # Read before the setup is locked: the library uses its own session, and a request must
    # not hold the lock and one connection while it waits for a second connection.
    try:
        material = materials.get_material(material_id)
    except materials.MaterialNotFound:
        material = None
    with session_scope() as s:
        setup = repo.lock_setup(s, setup_id)
        if setup is None:
            raise SetupNotFound(str(setup_id))
        part = repo.get_part(s, setup_id, part_id)
        if part is None:
            raise PartNotFound(str(part_id))
        if material is None:  # reported after an unknown setup or part
            raise MaterialUnknown(str(material_id))
        part.material_snapshot = {
            "name": material.name,
            "model": material.model.value,
            "density_kg_m3": material.density_kg_m3,
            "parameters": material.parameters.model_dump(),
            "estimated_from_shore_a": material.estimated_from_shore_a,
        }
        part.material_source_id = material.material_id
        part.material_source_version = material.version
        repo.touch(setup)
    log.info(
        "setup_changed", setup_id=str(setup_id), change="material_assigned", part_id=str(part_id)
    )
    return _part_view(setup_id, part_id)


def remove_material(setup_id: uuid.UUID, part_id: uuid.UUID) -> PartView:
    """Leave the part without a material (REQ-SI-046).

    Raises ``SetupNotFound``, ``PartNotFound``.
    """
    with session_scope() as s:
        setup = repo.lock_setup(s, setup_id)
        if setup is None:
            raise SetupNotFound(str(setup_id))
        part = repo.get_part(s, setup_id, part_id)
        if part is None:
            raise PartNotFound(str(part_id))
        part.material_snapshot = None
        part.material_source_id = None
        part.material_source_version = None
        repo.touch(setup)
    log.info(
        "setup_changed", setup_id=str(setup_id), change="material_removed", part_id=str(part_id)
    )
    return _part_view(setup_id, part_id)


def _is_processing(geometry_id: uuid.UUID) -> bool:
    pending = _pending_import(_geometry_or_none(geometry_id))
    return pending is not None and pending.status is ImportStatus.PROCESSING


def start_geometry_upload(
    setup_id: uuid.UUID, filename: str, stream: BinaryIO, replace: bool
) -> SetupDetail:
    """Store an uploaded file for the setup and queue its import (REQ-SI-014, REQ-SI-018).

    The previous geometry and the inputs that refer to it stay until the new one is ready.
    Raises ``SetupNotFound``, ``UploadConflict``, the geometry module's upload errors, and
    ``jobs.QueueUnavailable`` (then nothing was stored).
    """
    structlog.contextvars.bind_contextvars(setup_id=str(setup_id))
    try:
        return _start_geometry_upload(setup_id, filename, stream, replace)
    finally:
        structlog.contextvars.unbind_contextvars("setup_id")


def _start_geometry_upload(
    setup_id: uuid.UUID, filename: str, stream: BinaryIO, replace: bool
) -> SetupDetail:
    from febio_platform.simulation_setup.internal.import_job import GeometryImportParams

    new_id: uuid.UUID | None = None
    try:
        with session_scope() as s:
            setup = repo.lock_setup(s, setup_id)
            if setup is None:
                raise SetupNotFound(str(setup_id))
            previous_pending = setup.pending_geometry_id
            if previous_pending is not None and _is_processing(previous_pending):
                raise UploadConflict(
                    "A geometry file of this setup is still being processed. "
                    "Wait until it has finished."
                )
            if setup.geometry_id is not None and not replace:
                raise UploadConflict(
                    "The setup already has a geometry. Confirm that the geometry and the "
                    "inputs that refer to its parts are to be replaced."
                )
            new_id = geometry.store_upload(filename, stream, session=s).id
            setup.pending_geometry_id = new_id
            repo.touch(setup)
    except Exception:
        if new_id is not None:
            geometry.delete_geometry(new_id)  # the row was rolled back; this removes the file
        raise

    try:
        job = jobs.submit_job(
            GEOMETRY_IMPORT_JOB_TYPE,
            GeometryImportParams(setup_id=setup_id, geometry_id=new_id),
        )
    except jobs.QueueUnavailable:
        with session_scope() as s:
            setup = repo.lock_setup(s, setup_id)
            if setup is not None and setup.pending_geometry_id == new_id:
                setup.pending_geometry_id = previous_pending
        delete_geometry_if_unused(new_id)
        raise
    geometry.attach_job(new_id, job.job_id)
    # The earlier upload had failed; its files are no longer needed. A job of it that still
    # runs later finds that it is no longer pending and discards its work.
    delete_geometry_if_unused(previous_pending)
    log.info("setup_changed", setup_id=str(setup_id), change="geometry_uploaded")
    return get_setup(setup_id)
