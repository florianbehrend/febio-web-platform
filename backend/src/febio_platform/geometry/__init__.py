"""Geometry: uploaded CAD files, their solids and their 3D preview (spec 003).

Public API (``specs/003-simulation-input-setup/contracts/module-interfaces.md``):

- :func:`store_upload` checks an uploaded STEP or IGES file without parsing it and stores it;
- :func:`process_geometry` reads it with the CAD kernel in a worker and writes the preview;
- :func:`get_geometry`, :func:`open_preview`, :func:`attach_job`, :func:`delete_geometry`,
  :func:`remove_orphan_files`;
- :func:`export_body_brep`, :func:`analyse_revolution`, :func:`get_revolution_analysis`,
  :func:`export_section_brep`, :func:`export_section_breps`, :func:`set_analysis_job_id`,
  :func:`begin_revolution_analysis`, :func:`record_analysis_failure`,
  :func:`list_ready_geometries_missing_analysis`, :func:`project_section_points`,
  :func:`distances_to_section_outline` for mesh generation (spec 009);
- ``GENERIC_IMPORT_ERROR``, the sentence shown when an import fails for an internal reason;
- ``router`` serves ``GET /api/v1/geometries/{geometry_id}/preview``.

Uploaded files are untrusted: they are never parsed in the API process, and storage paths are
built only from server-generated IDs. The CAD kernel (``OCP``) is imported only in
``internal/cad_kernel.py`` (ADR-007). Everything in ``internal/`` is private (ADR-006).
"""

from febio_platform.geometry.internal.errors import (
    ContentMismatch,
    EmptyFile,
    FileTooLarge,
    GeometryError,
    GeometryImportError,
    GeometryInUse,
    GeometryNotFound,
    UnsupportedFormat,
)
from febio_platform.geometry.internal.service import (
    GENERIC_IMPORT_ERROR,
    analyse_revolution,
    attach_job,
    begin_revolution_analysis,
    delete_geometry,
    distances_to_section_outline,
    export_body_brep,
    export_section_brep,
    export_section_breps,
    get_geometry,
    get_revolution_analysis,
    list_ready_geometries_missing_analysis,
    open_preview,
    process_geometry,
    project_section_points,
    record_analysis_failure,
    remove_orphan_files,
    set_analysis_job_id,
    store_upload,
)
from febio_platform.geometry.router import router
from febio_platform.geometry.schemas import BodyView, GeometryFormat, GeometryStatus, GeometryView

__all__ = [
    "BodyView",
    "ContentMismatch",
    "EmptyFile",
    "GENERIC_IMPORT_ERROR",
    "FileTooLarge",
    "GeometryError",
    "GeometryFormat",
    "GeometryImportError",
    "GeometryInUse",
    "GeometryNotFound",
    "GeometryStatus",
    "GeometryView",
    "UnsupportedFormat",
    "analyse_revolution",
    "attach_job",
    "begin_revolution_analysis",
    "distances_to_section_outline",
    "get_revolution_analysis",
    "list_ready_geometries_missing_analysis",
    "project_section_points",
    "record_analysis_failure",
    "set_analysis_job_id",
    "delete_geometry",
    "export_body_brep",
    "export_section_brep",
    "export_section_breps",
    "get_geometry",
    "open_preview",
    "process_geometry",
    "remove_orphan_files",
    "router",
    "store_upload",
]
