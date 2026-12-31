"""HTTP endpoints of the simulation_setup module (spec 003, contracts/openapi.yaml).

All endpoints are plain ``def``: database access is synchronous, and the upload reads the
already received file in FastAPI's thread pool.
"""

from collections.abc import Callable
from typing import Annotated, NoReturn
from uuid import UUID

from fastapi import APIRouter, Depends, Response, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse

from febio_platform import geometry, groups, identity, jobs
from febio_platform.core.config import get_settings
from febio_platform.core.errors import ProblemError, problem_responses
from febio_platform.core.http_preconditions import ETAG_HEADERS, IfMatch, etag
from febio_platform.jobs import QueueUnavailable
from febio_platform.simulation_setup.internal import mesh_service, service
from febio_platform.simulation_setup.internal.errors import (
    ContactExists,
    ContactNotFound,
    ContactPartUnknown,
    DismissConflict,
    DuplicateConflict,
    LoadConflict,
    MaterialUnknown,
    MeshSizeTooLarge,
    NotOwnersGroup,
    NotSetupOwner,
    PartNameTaken,
    PartNotFound,
    SetupNotFound,
    UploadConflict,
)
from febio_platform.simulation_setup.internal.mesh_stats import ElementLimitExceeded
from febio_platform.simulation_setup.schemas import (
    ContactInput,
    ContactUpdate,
    ContactView,
    Fixation,
    Force,
    MaterialAssignmentInput,
    MeshView,
    Movement,
    PartUpdate,
    PartView,
    ReadinessReport,
    SetupDetail,
    SetupDuplicateInput,
    SetupNameInput,
    SetupSummary,
)

router = APIRouter(prefix="/api/v1/setups")

#: The signed-in account; its ID is the ``actor`` of every change (spec 006).
SignedIn = Annotated[identity.CurrentAccount, Depends(identity.current_account)]

NOT_OWNER_MESSAGE = (
    "Only the owner of this setup can change it. Duplicate it to make your own copy."
)

#: Path of the upload endpoint as a pattern, for the request-body limit set up in ``app``.
UPLOAD_PATH_PATTERN = r"^/api/v1/setups/(?P<setup_id>[^/]+)/geometry$"


def _setup_not_found(setup_id: UUID) -> NoReturn:
    raise ProblemError(404, "Not Found", f"Setup {setup_id} does not exist.") from None


def _part_not_found(setup_id: UUID, part_id: UUID) -> NoReturn:
    raise ProblemError(404, "Not Found", f"Setup {setup_id} has no part {part_id}.") from None


def _not_owner() -> NoReturn:
    """The answer to a change by someone who may not change the setup (REQ-OW-021, research R4).

    The same words whether or not the setup is shared (spec 011, REQ-GR-033)."""
    raise ProblemError(403, "Forbidden", NOT_OWNER_MESSAGE) from None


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
def list_setups(account: SignedIn) -> list[SetupSummary]:
    return service.list_setups(viewer=account.account_id)


@router.post(
    "",
    operation_id="createSetup",
    tags=["setups"],
    summary="Create an empty setup (REQ-SI-001, REQ-SI-003)",
    status_code=201,
    response_model=SetupDetail,
    responses=problem_responses(422),
)
def create_setup(data: SetupNameInput, account: SignedIn) -> SetupDetail:
    return service.create_setup(data.name, actor=account.account_id)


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
    responses={200: {"headers": ETAG_HEADERS}, **problem_responses(404, 422)},
)
def read_setup(setup_id: UUID, account: SignedIn, response: Response) -> SetupDetail:
    try:
        setup = service.get_setup(setup_id, viewer=account.account_id)
    except SetupNotFound:
        _setup_not_found(setup_id)
    response.headers["ETag"] = etag(setup.version)
    return setup


@router.patch(
    "/{setup_id}",
    operation_id="renameSetup",
    tags=["setups"],
    summary="Rename a setup (REQ-SI-002, REQ-SI-003, REQ-OW-021)",
    response_model=SetupDetail,
    responses={200: {"headers": ETAG_HEADERS}, **problem_responses(400, 403, 404, 412, 422, 428)},
)
def rename_setup(
    setup_id: UUID, data: SetupNameInput, account: SignedIn, version: IfMatch, response: Response
) -> SetupDetail:
    try:
        changed = service.rename_setup(
            setup_id, data.name, actor=account.account_id, expected_version=version
        )
    except SetupNotFound:
        _setup_not_found(setup_id)
    except NotSetupOwner:
        _not_owner()
    response.headers["ETag"] = etag(changed.version)
    return changed


@router.delete(
    "/{setup_id}",
    operation_id="deleteSetup",
    tags=["setups"],
    summary="Delete a setup with its inputs and, if unused elsewhere, its geometry (REQ-SI-004)",
    status_code=204,
    responses=problem_responses(400, 403, 404, 412, 422, 428),
)
def delete_setup(setup_id: UUID, account: SignedIn, version: IfMatch) -> Response:
    try:
        service.delete_setup(setup_id, actor=account.account_id, expected_version=version)
    except SetupNotFound:
        _setup_not_found(setup_id)
    except NotSetupOwner:
        _not_owner()
    return Response(status_code=204)


@router.post(
    "/{setup_id}/duplicate",
    operation_id="duplicateSetup",
    tags=["setups"],
    summary="Create an independent full copy of a setup (REQ-SI-006 to REQ-SI-008)",
    description=(
        "The copy has the same geometry (the file is not stored again), parts and part "
        "names, materials, fixations, movements, forces, contacts and mesh sizes. Without "
        'a name it is called "<name> copy".'
    ),
    status_code=201,
    response_model=SetupDetail,
    responses={
        **problem_responses(404, 409, 422),
        # After the general entries, which would replace it; the Problem schema is kept.
        409: {
            **problem_responses(409)[409],
            "description": "The source setup has a geometry that is still being processed.",
        },
    },
)
def duplicate_setup(
    setup_id: UUID, account: SignedIn, data: SetupDuplicateInput | None = None
) -> SetupDetail:
    try:
        return service.duplicate_setup(
            setup_id, None if data is None else data.name, actor=account.account_id
        )
    except SetupNotFound:
        _setup_not_found(setup_id)
    except DuplicateConflict as exc:
        raise ProblemError(409, "Conflict", str(exc)) from None


def _group_not_found(group_id: UUID) -> NoReturn:
    raise ProblemError(404, "Not Found", f"Group {group_id} does not exist.") from None


@router.put(
    "/{setup_id}/shares/{group_id}",
    operation_id="shareSetup",
    tags=["setups"],
    summary="Share a setup with a group, whose members may then change it (REQ-GR-020)",
    description=(
        "Only the owner shares a setup, and only with groups they are a member of. Names no "
        "version and does not change it (REQ-GR-026). Can be repeated."
    ),
    status_code=204,
    responses=problem_responses(403, 404, 422),
)
def share_setup(setup_id: UUID, group_id: UUID, account: SignedIn) -> Response:
    try:
        service.share_setup(setup_id, group_id, actor=account.account_id)
    except SetupNotFound:
        _setup_not_found(setup_id)
    except groups.GroupNotFound:
        _group_not_found(group_id)
    except NotSetupOwner:
        _not_owner()
    except NotOwnersGroup:
        raise ProblemError(
            422, "Unprocessable Content", "You can share only with groups you are a member of."
        ) from None
    return Response(status_code=204)


@router.delete(
    "/{setup_id}/shares/{group_id}",
    operation_id="unshareSetup",
    tags=["setups"],
    summary="Take back the sharing of a setup with a group (REQ-GR-022)",
    description=(
        "As the owner of the setup or as a manager of the group. Names no version and does not "
        "change it (REQ-GR-026). Can be repeated."
    ),
    status_code=204,
    responses=problem_responses(403, 404, 422),
)
def unshare_setup(setup_id: UUID, group_id: UUID, account: SignedIn) -> Response:
    try:
        service.unshare_setup(setup_id, group_id, actor=account.account_id)
    except SetupNotFound:
        _setup_not_found(setup_id)
    except groups.GroupNotFound:
        _group_not_found(group_id)
    except NotSetupOwner:
        _not_owner()
    return Response(status_code=204)


@router.get(
    "/{setup_id}/readiness",
    operation_id="getSetupReadiness",
    tags=["setups"],
    summary="Deterministic readiness report (REQ-SI-080 to REQ-SI-089)",
    description="The same report as `readiness` of `getSetup`, for callers that need only it.",
    response_model=ReadinessReport,
    responses=problem_responses(404, 422),
)
def read_setup_readiness(setup_id: UUID, account: SignedIn) -> ReadinessReport:
    try:
        return service.get_readiness(setup_id, viewer=account.account_id)
    except SetupNotFound:
        _setup_not_found(setup_id)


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
        202: {"description": "File accepted; import queued.", "headers": ETAG_HEADERS},
        **problem_responses(400, 403, 404, 409, 412, 413, 415, 422, 428, 503),
    },
)
def upload_setup_geometry(
    setup_id: UUID,
    file: UploadFile,
    account: SignedIn,
    version: IfMatch,
    response: Response,
    replace: bool = False,
) -> SetupDetail:
    try:
        changed = service.start_geometry_upload(
            setup_id,
            file.filename or "",
            file.file,
            replace,
            actor=account.account_id,
            expected_version=version,
        )
    except SetupNotFound:
        _setup_not_found(setup_id)
    except NotSetupOwner:
        _not_owner()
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
    response.headers["ETag"] = etag(changed.version)
    return changed


@router.delete(
    "/{setup_id}/geometry-import",
    operation_id="dismissGeometryImport",
    tags=["geometry"],
    summary="Dismiss a failed upload (REQ-SI-105, REQ-SI-106)",
    description=(
        "Removes the failed upload from the setup, so that `geometry_import` is `null` "
        "afterwards. The setup's geometry, parts and inputs stay. Without a pending upload "
        "nothing changes, so the call can be repeated."
    ),
    response_model=SetupDetail,
    responses={
        200: {"headers": ETAG_HEADERS},
        **problem_responses(400, 403, 404, 409, 412, 422, 428),
        # After the general entries, which would replace it; the Problem schema is kept.
        409: {
            **problem_responses(409)[409],
            "description": "The upload is still being processed (REQ-SI-106).",
        },
    },
)
def dismiss_geometry_import(
    setup_id: UUID, account: SignedIn, version: IfMatch, response: Response
) -> SetupDetail:
    try:
        changed = service.dismiss_failed_import(
            setup_id, actor=account.account_id, expected_version=version
        )
    except SetupNotFound:
        _setup_not_found(setup_id)
    except NotSetupOwner:
        _not_owner()
    except DismissConflict as exc:
        raise ProblemError(409, "Conflict", str(exc)) from None
    response.headers["ETag"] = etag(changed.version)
    return changed


@router.patch(
    "/{setup_id}/parts/{part_id}",
    operation_id="updatePart",
    tags=["parts"],
    summary=(
        "Rename a part and/or set its maximum mesh size "
        "(REQ-SI-022, REQ-SI-023, REQ-SI-071, REQ-SI-072)"
    ),
    response_model=PartView,
    responses={200: {"headers": ETAG_HEADERS}, **problem_responses(400, 403, 404, 412, 422, 428)},
)
def update_part(
    setup_id: UUID,
    part_id: UUID,
    change: PartUpdate,
    account: SignedIn,
    version: IfMatch,
    response: Response,
) -> PartView:
    try:
        changed = service.update_part(
            setup_id, part_id, change, actor=account.account_id, expected_version=version
        )
    except SetupNotFound:
        _setup_not_found(setup_id)
    except PartNotFound:
        _part_not_found(setup_id, part_id)
    except NotSetupOwner:
        _not_owner()
    except PartNameTaken as exc:
        raise RequestValidationError(
            [{"loc": ("body", "name"), "msg": str(exc), "type": "value_error"}]
        ) from None
    except MeshSizeTooLarge as exc:
        raise RequestValidationError(
            [{"loc": ("body", "max_mesh_size_mm"), "msg": str(exc), "type": "value_error"}]
        ) from None
    response.headers["ETag"] = etag(changed.version)
    return changed.item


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
    responses={200: {"headers": ETAG_HEADERS}, **problem_responses(400, 403, 404, 412, 422, 428)},
)
def assign_part_material(
    setup_id: UUID,
    part_id: UUID,
    data: MaterialAssignmentInput,
    account: SignedIn,
    version: IfMatch,
    response: Response,
) -> PartView:
    try:
        changed = service.assign_material(
            setup_id, part_id, data.material_id, actor=account.account_id, expected_version=version
        )
    except SetupNotFound:
        _setup_not_found(setup_id)
    except PartNotFound:
        _part_not_found(setup_id, part_id)
    except NotSetupOwner:
        _not_owner()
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
    response.headers["ETag"] = etag(changed.version)
    return changed.item


@router.delete(
    "/{setup_id}/parts/{part_id}/material",
    operation_id="removePartMaterial",
    tags=["parts"],
    summary="Remove the material from a part (REQ-SI-046)",
    response_model=PartView,
    responses={200: {"headers": ETAG_HEADERS}, **problem_responses(400, 403, 404, 412, 422, 428)},
)
def remove_part_material(
    setup_id: UUID, part_id: UUID, account: SignedIn, version: IfMatch, response: Response
) -> PartView:
    try:
        changed = service.remove_material(
            setup_id, part_id, actor=account.account_id, expected_version=version
        )
    except SetupNotFound:
        _setup_not_found(setup_id)
    except PartNotFound:
        _part_not_found(setup_id, part_id)
    except NotSetupOwner:
        _not_owner()
    response.headers["ETag"] = etag(changed.version)
    return changed.item


def _part_change(
    response: Response,
    setup_id: UUID,
    part_id: UUID,
    change: Callable[[], service.Versioned[PartView]],
) -> PartView:
    """Run a change of a part's loads, state the new version of the setup, and turn errors
    into Problem Details."""
    try:
        changed = change()
    except SetupNotFound:
        _setup_not_found(setup_id)
    except PartNotFound:
        _part_not_found(setup_id, part_id)
    except NotSetupOwner:
        _not_owner()
    except LoadConflict as exc:
        raise ProblemError(409, "Conflict", str(exc)) from None
    response.headers["ETag"] = etag(changed.version)
    return changed.item


@router.put(
    "/{setup_id}/parts/{part_id}/fixation",
    operation_id="setPartFixation",
    tags=["parts"],
    summary="Fix a part in x, y and/or z (REQ-SI-050, REQ-SI-054)",
    description="Replaces an earlier fixation of the part (REQ-SI-059).",
    response_model=PartView,
    responses={
        200: {"headers": ETAG_HEADERS},
        **problem_responses(400, 403, 404, 409, 412, 422, 428),
    },
)
def set_part_fixation(
    setup_id: UUID,
    part_id: UUID,
    data: Fixation,
    account: SignedIn,
    version: IfMatch,
    response: Response,
) -> PartView:
    return _part_change(
        response,
        setup_id,
        part_id,
        lambda: service.set_fixation(
            setup_id, part_id, data, actor=account.account_id, expected_version=version
        ),
    )


@router.delete(
    "/{setup_id}/parts/{part_id}/fixation",
    operation_id="removePartFixation",
    tags=["parts"],
    summary="Remove the fixation (REQ-SI-055)",
    response_model=PartView,
    responses={200: {"headers": ETAG_HEADERS}, **problem_responses(400, 403, 404, 412, 422, 428)},
)
def remove_part_fixation(
    setup_id: UUID, part_id: UUID, account: SignedIn, version: IfMatch, response: Response
) -> PartView:
    return _part_change(
        response,
        setup_id,
        part_id,
        lambda: service.remove_fixation(
            setup_id, part_id, actor=account.account_id, expected_version=version
        ),
    )


@router.put(
    "/{setup_id}/parts/{part_id}/movement",
    operation_id="setPartMovement",
    tags=["parts"],
    summary="Prescribe a movement of a part in mm (REQ-SI-051, REQ-SI-053, REQ-SI-054)",
    description=(
        "The whole part moves by this vector; a component of 0 means that it does not move "
        "in that direction (REQ-SI-057). Replaces an earlier movement (REQ-SI-059)."
    ),
    response_model=PartView,
    responses={
        200: {"headers": ETAG_HEADERS},
        **problem_responses(400, 403, 404, 409, 412, 422, 428),
    },
)
def set_part_movement(
    setup_id: UUID,
    part_id: UUID,
    data: Movement,
    account: SignedIn,
    version: IfMatch,
    response: Response,
) -> PartView:
    return _part_change(
        response,
        setup_id,
        part_id,
        lambda: service.set_movement(
            setup_id, part_id, data, actor=account.account_id, expected_version=version
        ),
    )


@router.delete(
    "/{setup_id}/parts/{part_id}/movement",
    operation_id="removePartMovement",
    tags=["parts"],
    summary="Remove the prescribed movement (REQ-SI-055)",
    response_model=PartView,
    responses={200: {"headers": ETAG_HEADERS}, **problem_responses(400, 403, 404, 412, 422, 428)},
)
def remove_part_movement(
    setup_id: UUID, part_id: UUID, account: SignedIn, version: IfMatch, response: Response
) -> PartView:
    return _part_change(
        response,
        setup_id,
        part_id,
        lambda: service.remove_movement(
            setup_id, part_id, actor=account.account_id, expected_version=version
        ),
    )


@router.put(
    "/{setup_id}/parts/{part_id}/force",
    operation_id="setPartForce",
    tags=["parts"],
    summary="Put a force on a part in N (REQ-SI-052, REQ-SI-053)",
    description="Replaces an earlier force of the part (REQ-SI-059).",
    response_model=PartView,
    responses={200: {"headers": ETAG_HEADERS}, **problem_responses(400, 403, 404, 412, 422, 428)},
)
def set_part_force(
    setup_id: UUID,
    part_id: UUID,
    data: Force,
    account: SignedIn,
    version: IfMatch,
    response: Response,
) -> PartView:
    return _part_change(
        response,
        setup_id,
        part_id,
        lambda: service.set_force(
            setup_id, part_id, data, actor=account.account_id, expected_version=version
        ),
    )


@router.delete(
    "/{setup_id}/parts/{part_id}/force",
    operation_id="removePartForce",
    tags=["parts"],
    summary="Remove the force (REQ-SI-055)",
    response_model=PartView,
    responses={200: {"headers": ETAG_HEADERS}, **problem_responses(400, 403, 404, 412, 422, 428)},
)
def remove_part_force(
    setup_id: UUID, part_id: UUID, account: SignedIn, version: IfMatch, response: Response
) -> PartView:
    return _part_change(
        response,
        setup_id,
        part_id,
        lambda: service.remove_force(
            setup_id, part_id, actor=account.account_id, expected_version=version
        ),
    )


def _contact_not_found(setup_id: UUID, contact_id: UUID) -> NoReturn:
    raise ProblemError(404, "Not Found", f"Setup {setup_id} has no contact {contact_id}.") from None


@router.post(
    "/{setup_id}/contacts",
    operation_id="createContact",
    tags=["contacts"],
    summary="Define a contact between two different parts (REQ-SI-060 to REQ-SI-062)",
    description=(
        "A pair of parts has at most one contact, whichever part is named first. A "
        "coefficient of friction above 1 is stored and reported in `warnings`."
    ),
    status_code=201,
    response_model=ContactView,
    responses={
        201: {"headers": ETAG_HEADERS},
        **problem_responses(400, 403, 404, 409, 412, 422, 428),
    },
)
def create_contact(
    setup_id: UUID, data: ContactInput, account: SignedIn, version: IfMatch, response: Response
) -> ContactView:
    try:
        changed = service.create_contact(
            setup_id, data, actor=account.account_id, expected_version=version
        )
    except SetupNotFound:
        _setup_not_found(setup_id)
    except NotSetupOwner:
        _not_owner()
    except ContactExists as exc:
        raise ProblemError(409, "Conflict", str(exc)) from None
    except ContactPartUnknown as exc:
        raise RequestValidationError(
            [
                {
                    "loc": ("body", field),
                    "msg": "This part does not belong to the setup. Choose one of its parts.",
                    "type": "value_error",
                }
                for field in exc.fields
            ]
        ) from None
    response.headers["ETag"] = etag(changed.version)
    return changed.item


@router.patch(
    "/{setup_id}/contacts/{contact_id}",
    operation_id="updateContact",
    tags=["contacts"],
    summary="Change the coefficient of friction (REQ-SI-063)",
    response_model=ContactView,
    responses={200: {"headers": ETAG_HEADERS}, **problem_responses(400, 403, 404, 412, 422, 428)},
)
def update_contact(
    setup_id: UUID,
    contact_id: UUID,
    data: ContactUpdate,
    account: SignedIn,
    version: IfMatch,
    response: Response,
) -> ContactView:
    try:
        changed = service.update_contact(
            setup_id,
            contact_id,
            data.friction_coefficient,
            actor=account.account_id,
            expected_version=version,
        )
    except SetupNotFound:
        _setup_not_found(setup_id)
    except ContactNotFound:
        _contact_not_found(setup_id, contact_id)
    except NotSetupOwner:
        _not_owner()
    response.headers["ETag"] = etag(changed.version)
    return changed.item


@router.delete(
    "/{setup_id}/contacts/{contact_id}",
    operation_id="deleteContact",
    tags=["contacts"],
    summary="Remove a contact (REQ-SI-063)",
    status_code=204,
    responses={204: {"headers": ETAG_HEADERS}, **problem_responses(400, 403, 404, 412, 422, 428)},
)
def delete_contact(
    setup_id: UUID, contact_id: UUID, account: SignedIn, version: IfMatch
) -> Response:
    try:
        new_version = service.delete_contact(
            setup_id, contact_id, actor=account.account_id, expected_version=version
        )
    except SetupNotFound:
        _setup_not_found(setup_id)
    except ContactNotFound:
        _contact_not_found(setup_id, contact_id)
    except NotSetupOwner:
        _not_owner()
    return Response(status_code=204, headers={"ETag": etag(new_version)})


@router.post(
    "/{setup_id}/mesh",
    operation_id="startSetupMesh",
    tags=["mesh"],
    summary="Start mesh generation for a ready setup (REQ-ME-001, REQ-ME-003)",
    status_code=202,
    response_model=MeshView,
    responses=problem_responses(403, 404, 409, 422, 503),
)
def start_setup_mesh(setup_id: UUID, account: SignedIn) -> MeshView:
    try:
        return mesh_service.start_mesh_generation(setup_id, actor=account.account_id)
    except SetupNotFound:
        _setup_not_found(setup_id)
    except NotSetupOwner:
        _not_owner()
    except mesh_service.MeshNotFound:
        _setup_not_found(setup_id)
    except mesh_service.MeshNotReady as exc:
        raise ProblemError(409, "Conflict", str(exc)) from None
    except mesh_service.MeshConflict as exc:
        raise ProblemError(409, "Conflict", str(exc)) from None
    except ElementLimitExceeded as exc:
        raise ProblemError(422, "Unprocessable Entity", str(exc)) from None
    except mesh_service.MeshRefused as exc:
        raise ProblemError(422, "Unprocessable Entity", str(exc)) from None
    except QueueUnavailable:
        raise ProblemError(
            503, "Service Unavailable", "The job queue is temporarily unavailable."
        ) from None


@router.get(
    "/{setup_id}/mesh",
    operation_id="getSetupMesh",
    tags=["mesh"],
    summary="Mesh state and statistics (REQ-ME-030)",
    response_model=MeshView | None,
    responses=problem_responses(404),
)
def get_setup_mesh(setup_id: UUID, account: SignedIn) -> MeshView | None:
    try:
        return mesh_service.get_mesh(setup_id, viewer=account.account_id)
    except SetupNotFound:
        _setup_not_found(setup_id)


@router.delete(
    "/{setup_id}/mesh",
    operation_id="deleteSetupMesh",
    tags=["mesh"],
    summary="Delete the setup's mesh (REQ-ME-055)",
    status_code=204,
    responses=problem_responses(403, 404, 409),
)
def delete_setup_mesh(setup_id: UUID, account: SignedIn) -> Response:
    try:
        mesh_service.delete_mesh(setup_id, actor=account.account_id)
    except SetupNotFound:
        _setup_not_found(setup_id)
    except NotSetupOwner:
        _not_owner()
    except mesh_service.MeshConflict as exc:
        raise ProblemError(409, "Conflict", str(exc)) from None
    return Response(status_code=204)


@router.delete(
    "/{setup_id}/mesh/failure",
    operation_id="dismissSetupMeshFailure",
    tags=["mesh"],
    summary="Dismiss a failed generation note (REQ-ME-024)",
    status_code=204,
    responses=problem_responses(403, 404, 409),
)
def dismiss_setup_mesh_failure(setup_id: UUID, account: SignedIn) -> Response:
    try:
        mesh_service.dismiss_mesh_failure(setup_id, actor=account.account_id)
    except SetupNotFound:
        _setup_not_found(setup_id)
    except NotSetupOwner:
        _not_owner()
    except mesh_service.MeshConflict as exc:
        raise ProblemError(409, "Conflict", str(exc)) from None
    return Response(status_code=204)


@router.get(
    "/{setup_id}/mesh/preview",
    operation_id="getSetupMeshPreview",
    tags=["mesh"],
    summary="Binary glTF of mesh surface edges (REQ-ME-040)",
    responses=problem_responses(404, 409),
)
def get_setup_mesh_preview(setup_id: UUID, account: SignedIn) -> FileResponse:
    del account  # any signed-in user may view (REQ-ME-060)
    try:
        path = mesh_service.open_mesh_preview(setup_id)
    except mesh_service.MeshNotFound:
        raise ProblemError(
            404, "Not Found", "No mesh preview is available for this setup."
        ) from None
    return FileResponse(path, media_type="model/gltf-binary", filename="mesh-preview.glb")
