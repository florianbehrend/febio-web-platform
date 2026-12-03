"""HTTP endpoints of the simulation_setup module (spec 003, contracts/openapi.yaml).

All endpoints are plain ``def``: database access is synchronous, and the upload reads the
already received file in FastAPI's thread pool.
"""

from typing import NoReturn
from uuid import UUID

from fastapi import APIRouter, Response, UploadFile
from fastapi.exceptions import RequestValidationError

from febio_platform import geometry, jobs
from febio_platform.core.config import get_settings
from febio_platform.core.errors import ProblemError, problem_responses
from febio_platform.simulation_setup.internal import service
from febio_platform.simulation_setup.internal.errors import (
    MaterialUnknown,
    PartNameTaken,
    PartNotFound,
    SetupNotFound,
    UploadConflict,
)
from febio_platform.simulation_setup.schemas import (
    MaterialAssignmentInput,
    PartUpdate,
    PartView,
    SetupDetail,
    SetupNameInput,
    SetupSummary,
)

router = APIRouter(prefix="/api/v1/setups")

#: Path of the upload endpoint as a pattern, for the request-body limit set up in ``app``.
UPLOAD_PATH_PATTERN = r"^/api/v1/setups/(?P<setup_id>[^/]+)/geometry$"


def _setup_not_found(setup_id: UUID) -> NoReturn:
    raise ProblemError(404, "Not Found", f"Setup {setup_id} does not exist.") from None


def _part_not_found(setup_id: UUID, part_id: UUID) -> NoReturn:
    raise ProblemError(404, "Not Found", f"Setup {setup_id} has no part {part_id}.") from None


def _megabytes(size_bytes: int) -> str:
    return f"{size_bytes / (1024 * 1024):g} MB"


def upload_too_large_detail() -> str:
    """The 413 message; also used by the request-body limit (REQ-SI-013)."""
    limit = _megabytes(get_settings().max_upload_bytes)
    return f"The file is larger than the limit of {limit}. Upload a smaller file."


@router.get(
    "",
    operation_id="listSetups",
    tags=["setups"],
    summary="List all setups, newest change first (REQ-SI-002)",
    response_model=list[SetupSummary],
)
def list_setups() -> list[SetupSummary]:
    return service.list_setups()


@router.post(
    "",
    operation_id="createSetup",
    tags=["setups"],
    summary="Create an empty setup (REQ-SI-001, REQ-SI-003)",
    status_code=201,
    response_model=SetupDetail,
    responses=problem_responses(422),
)
def create_setup(data: SetupNameInput) -> SetupDetail:
    return service.create_setup(data.name)


@router.get(
    "/{setup_id}",
    operation_id="getSetup",
    tags=["setups"],
    summary="Everything about one setup, including parts, import state and readiness",
    description=(
        "The single read the input screens use; polled once per second while "
        "`geometry_import.status` is `processing` (REQ-SI-014, REQ-SI-086)."
    ),
    response_model=SetupDetail,
    responses=problem_responses(404, 422),
)
def read_setup(setup_id: UUID) -> SetupDetail:
    try:
        return service.get_setup(setup_id)
    except SetupNotFound:
        _setup_not_found(setup_id)


@router.patch(
    "/{setup_id}",
    operation_id="renameSetup",
    tags=["setups"],
    summary="Rename a setup (REQ-SI-002, REQ-SI-003)",
    response_model=SetupDetail,
    responses=problem_responses(404, 422),
)
def rename_setup(setup_id: UUID, data: SetupNameInput) -> SetupDetail:
    try:
        return service.rename_setup(setup_id, data.name)
    except SetupNotFound:
        _setup_not_found(setup_id)


@router.delete(
    "/{setup_id}",
    operation_id="deleteSetup",
    tags=["setups"],
    summary="Delete a setup with its inputs and, if unused elsewhere, its geometry (REQ-SI-004)",
    status_code=204,
    responses=problem_responses(404, 422),
)
def delete_setup(setup_id: UUID) -> Response:
    try:
        service.delete_setup(setup_id)
    except SetupNotFound:
        _setup_not_found(setup_id)
    return Response(status_code=204)


@router.post(
    "/{setup_id}/geometry",
    operation_id="uploadSetupGeometry",
    tags=["geometry"],
    summary="Upload a STEP or IGES file for a setup (REQ-SI-010 to REQ-SI-018)",
    description=(
        "Validates extension, size and file signature, stores the file and queues the "
        "import. Answers without waiting for the import. If the setup already has a "
        "geometry, `replace=true` is required; the old geometry and inputs stay until the "
        "new one is ready."
    ),
    status_code=202,
    response_model=SetupDetail,
    responses={
        202: {"description": "File accepted; import queued."},
        **problem_responses(404, 409, 413, 415, 422, 503),
    },
)
def upload_setup_geometry(setup_id: UUID, file: UploadFile, replace: bool = False) -> SetupDetail:
    try:
        return service.start_geometry_upload(setup_id, file.filename or "", file.file, replace)
    except SetupNotFound:
        _setup_not_found(setup_id)
    except UploadConflict as exc:
        raise ProblemError(409, "Conflict", str(exc)) from None
    except (geometry.UnsupportedFormat, geometry.ContentMismatch) as exc:
        raise ProblemError(415, "Unsupported Media Type", str(exc)) from None
    except geometry.FileTooLarge:
        raise ProblemError(413, "Content Too Large", upload_too_large_detail()) from None
    except geometry.EmptyFile as exc:
        raise RequestValidationError(
            [{"loc": ("body", "file"), "msg": str(exc), "type": "value_error"}]
        ) from None
    except jobs.QueueUnavailable:
        raise ProblemError(
            503, "Service Unavailable", "The job queue is unreachable. Try again later."
        ) from None


@router.patch(
    "/{setup_id}/parts/{part_id}",
    operation_id="updatePart",
    tags=["parts"],
    summary="Rename a part (REQ-SI-022, REQ-SI-023)",
    response_model=PartView,
    responses=problem_responses(404, 422),
)
def update_part(setup_id: UUID, part_id: UUID, change: PartUpdate) -> PartView:
    try:
        return service.update_part(setup_id, part_id, change)
    except SetupNotFound:
        _setup_not_found(setup_id)
    except PartNotFound:
        _part_not_found(setup_id, part_id)
    except PartNameTaken as exc:
        raise RequestValidationError(
            [{"loc": ("body", "name"), "msg": str(exc), "type": "value_error"}]
        ) from None


@router.put(
    "/{setup_id}/parts/{part_id}/material",
    operation_id="assignPartMaterial",
    tags=["parts"],
    summary="Assign a library material; stores a copy of its values (REQ-SI-045, REQ-SI-048)",
    description=(
        "Sending the ID of the material the part already came from updates the copy to the "
        "current library values (REQ-SI-049)."
    ),
    response_model=PartView,
    responses=problem_responses(404, 422),
)
def assign_part_material(setup_id: UUID, part_id: UUID, data: MaterialAssignmentInput) -> PartView:
    try:
        return service.assign_material(setup_id, part_id, data.material_id)
    except SetupNotFound:
        _setup_not_found(setup_id)
    except PartNotFound:
        _part_not_found(setup_id, part_id)
    except MaterialUnknown:
        raise RequestValidationError(
            [
                {
                    "loc": ("body", "material_id"),
                    "msg": "This material is not in the library. Choose another one.",
                    "type": "value_error",
                }
            ]
        ) from None


@router.delete(
    "/{setup_id}/parts/{part_id}/material",
    operation_id="removePartMaterial",
    tags=["parts"],
    summary="Remove the material from a part (REQ-SI-046)",
    response_model=PartView,
    responses=problem_responses(404, 422),
)
def remove_part_material(setup_id: UUID, part_id: UUID) -> PartView:
    try:
        return service.remove_material(setup_id, part_id)
    except SetupNotFound:
        _setup_not_found(setup_id)
    except PartNotFound:
        _part_not_found(setup_id, part_id)
