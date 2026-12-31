"""The ``geometry_import`` job type (contracts/module-interfaces.md; research R5).

The handler lives here, not in the geometry module, because the layers let
``simulation_setup`` call ``geometry`` and not the reverse.
"""

import uuid
from typing import Any

import structlog
from pydantic import BaseModel, ConfigDict

from febio_platform import geometry, jobs
from febio_platform.core.config import Settings, get_settings
from febio_platform.core.db import session_scope
from febio_platform.simulation_setup.internal import repository as repo
from febio_platform.simulation_setup.internal import service
from febio_platform.simulation_setup.internal.mesh_defaults import default_max_mesh_size
from febio_platform.simulation_setup.internal.models import SetupPart
from febio_platform.simulation_setup.internal.naming import initial_part_names
from febio_platform.simulation_setup.internal.service import (
    GEOMETRY_IMPORT_JOB_TYPE,
    delete_geometry_if_unused,
)

log = structlog.get_logger(__name__)


class GeometryImportParams(BaseModel):
    """Parameters of the ``geometry_import`` job."""

    model_config = ConfigDict(extra="forbid")

    setup_id: uuid.UUID
    geometry_id: uuid.UUID
    #: The account that uploaded the file; ``None`` in jobs from before spec 011.
    requested_by: uuid.UUID | None = None


def run_geometry_import(params: GeometryImportParams) -> dict[str, Any]:
    """Read the geometry, then take it over into the setup (data-model.md "Import succeeds").

    Safe to run again: a second run for a geometry that was already taken over changes
    nothing, and a run after a worker stopped between "geometry ready" and the take-over
    completes the take-over.
    """
    structlog.contextvars.bind_contextvars(setup_id=str(params.setup_id))
    try:
        return _run(params)
    finally:
        structlog.contextvars.unbind_contextvars("setup_id")


def _discarded(params: GeometryImportParams, reason: str) -> dict[str, Any]:
    log.info(
        "geometry_import_discarded",
        geometry_id=str(params.geometry_id),
        setup_id=str(params.setup_id),
        reason=reason,
    )
    return {"geometry_id": str(params.geometry_id), "part_count": 0, "discarded": reason}


def _run(params: GeometryImportParams) -> dict[str, Any]:
    try:
        view = geometry.process_geometry(params.geometry_id)
    except geometry.GeometryImportError as exc:
        # The setup keeps its previous geometry; the reason is shown to the designer.
        raise jobs.JobHandlerError(str(exc)) from exc
    if view is None:
        return _discarded(params, "geometry_deleted")

    replaced: uuid.UUID | None = None
    discard_reason: str | None = None
    took_over = False
    max_wait_seconds = get_settings().geometry_import_max_wait_seconds
    with session_scope() as s:
        setup = repo.lock_setup(s, params.setup_id)
        if setup is None:
            discard_reason = "setup_deleted"
        elif setup.geometry_id == params.geometry_id:
            pass  # taken over by an earlier run of this job
        elif setup.pending_geometry_id != params.geometry_id:
            discard_reason = "superseded"
        elif (service.utcnow() - view.uploaded_at).total_seconds() > max_wait_seconds:
            # The designer has already been told that this import failed and that the
            # previous geometry is kept (REQ-SI-029). The setup stays as it is, and keeps
            # pointing at this geometry so that it goes on reporting the failure; the next
            # upload removes the geometry.
            discard_reason = "timed_out"
        else:
            took_over = True
            replaced = setup.geometry_id
            # Parts of the old geometry go, with everything entered for them (REQ-SI-018).
            repo.delete_parts(s, setup.id)
            names = initial_part_names([body.source_name for body in view.bodies])
            for body, name in zip(view.bodies, names, strict=True):
                s.add(
                    SetupPart(
                        id=uuid.uuid4(),
                        setup_id=setup.id,
                        body_id=body.id,
                        name=name,
                        max_mesh_size_mm=default_max_mesh_size(body.extents),
                    )
                )
            setup.geometry_id = params.geometry_id
            setup.pending_geometry_id = None
            # Recorded for the account that uploaded; a change made on the version before the
            # parts arrived is refused (REQ-GR-051).
            repo.touch(setup, params.requested_by, source="processing")
            from febio_platform.simulation_setup.internal import mesh_repository as mesh_repo

            # New geometry ready: drop any previous mesh in this take-over (REQ-ME-053).
            mesh_repo.delete_mesh(s, setup.id)

    if discard_reason is not None:
        delete_geometry_if_unused(params.geometry_id)
        return _discarded(params, discard_reason)
    from febio_platform.simulation_setup.internal.analysis_job import (
        submit_revolution_analysis_if_needed,
    )
    from febio_platform.simulation_setup.internal.mesh_storage import delete_mesh_files

    if took_over:
        delete_mesh_files(params.setup_id)
        delete_geometry_if_unused(replaced)
    # After take-over, analyse revolution if the stored result is missing (REQ-ME-016).
    submit_revolution_analysis_if_needed(params.geometry_id)
    return {"geometry_id": str(params.geometry_id), "part_count": len(view.bodies)}


def register_job_types(settings: Settings | None = None) -> None:
    """Register ``geometry_import`` once; safe to call repeatedly.

    The composition root passes its settings, so building the app needs no environment.
    """
    settings = settings or get_settings()
    if not jobs.is_job_type_registered(GEOMETRY_IMPORT_JOB_TYPE):
        jobs.register_job_type(
            GEOMETRY_IMPORT_JOB_TYPE,
            GeometryImportParams,
            run_geometry_import,
            max_runtime_seconds=settings.geometry_import_max_runtime_seconds,
            settings=settings,
        )
