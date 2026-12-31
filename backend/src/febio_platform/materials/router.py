"""HTTP endpoints of the materials module (spec 003, contracts/openapi.yaml, tag ``materials``).

All endpoints are plain ``def``: database access is synchronous.
"""

from typing import Annotated, NoReturn
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response

from febio_platform import identity
from febio_platform.core.errors import ProblemError, problem_responses
from febio_platform.core.history import DEFAULT_PAGE_SIZE, MAX_PAGE_SIZE, HistoryPage
from febio_platform.core.http_preconditions import ETAG_HEADERS, IfMatch, etag
from febio_platform.materials.internal import service
from febio_platform.materials.internal.errors import (
    MaterialNameTaken,
    MaterialNotFound,
    MaterialReadOnly,
    NotMaterialOwner,
)
from febio_platform.materials.internal.hardness import estimate_neo_hooke_from_shore_a
from febio_platform.materials.schemas import (
    HardnessEstimate,
    HardnessInput,
    MaterialInput,
    MaterialView,
)

router = APIRouter(prefix="/api/v1/materials", tags=["materials"])

SignedIn = Annotated[identity.CurrentAccount, Depends(identity.current_account)]

NOT_OWNER_MESSAGE = (
    "Only the owner of this material can change it. Copy it to make your own version."
)


def _not_found(material_id: UUID) -> NoReturn:
    raise ProblemError(404, "Not Found", f"Material {material_id} does not exist.") from None


def _read_only(exc: MaterialReadOnly) -> NoReturn:
    raise ProblemError(403, "Forbidden", str(exc)) from None


def _name_taken(exc: MaterialNameTaken) -> NoReturn:
    raise ProblemError(409, "Conflict", str(exc)) from None


def _not_owner() -> NoReturn:
    """The answer to a change by someone who does not own the material (REQ-OW-020)."""
    raise ProblemError(403, "Forbidden", NOT_OWNER_MESSAGE) from None


@router.get(
    "",
    operation_id="listMaterials",
    summary="The material library, predefined materials first (REQ-SI-030)",
    response_model=list[MaterialView],
)
def list_materials(account: SignedIn) -> list[MaterialView]:
    return service.list_materials(viewer=account.account_id)


@router.post(
    "",
    operation_id="createMaterial",
    summary="Create a user material (REQ-SI-033 to REQ-SI-035, REQ-SI-043)",
    status_code=201,
    response_model=MaterialView,
    responses=problem_responses(409, 422),
)
def create_material(data: MaterialInput, account: SignedIn) -> MaterialView:
    try:
        return service.create_material(data, actor=account.account_id)
    except MaterialNameTaken as exc:
        _name_taken(exc)


# Declared before "/{material_id}" so that the fixed path is not read as an ID.
@router.post(
    "/estimate-from-hardness",
    operation_id="estimateNeoHookeFromHardness",
    summary="Estimate Neo-Hooke coefficients from Shore A hardness (REQ-SI-041, REQ-SI-042)",
    description="Fixed formula (research R12). Nothing is stored.",
    response_model=HardnessEstimate,
    responses=problem_responses(422),
)
def estimate_from_hardness(data: HardnessInput) -> HardnessEstimate:
    return estimate_neo_hooke_from_shore_a(data.shore_a)


@router.get(
    "/{material_id}",
    operation_id="getMaterial",
    summary="One material",
    response_model=MaterialView,
    responses={200: {"headers": ETAG_HEADERS}, **problem_responses(404, 422)},
)
def read_material(material_id: UUID, account: SignedIn, response: Response) -> MaterialView:
    try:
        view = service.get_material(material_id, viewer=account.account_id)
    except MaterialNotFound:
        _not_found(material_id)
    response.headers["ETag"] = etag(view.version)
    return view


@router.get(
    "/{material_id}/history",
    operation_id="listMaterialHistory",
    summary="The changes of a material, newest first (REQ-CH-040, REQ-CH-041)",
    description=(
        "Who changed which value of the material and when, with the old and the new value. "
        "Every signed-in user may read it. A predefined material has no entries (REQ-CH-044). "
        "Entries cannot be changed or restored."
    ),
    response_model=HistoryPage,
    responses=problem_responses(404, 422),
)
def list_material_history(
    material_id: UUID,
    account: SignedIn,
    limit: Annotated[
        int, Query(ge=1, le=MAX_PAGE_SIZE, description="Entries per page.")
    ] = DEFAULT_PAGE_SIZE,
    cursor: Annotated[
        str | None, Query(description="`next_cursor` of the previous page, for older entries.")
    ] = None,
    after_version: Annotated[
        int | None,
        # The largest value of the column; a larger one would be a database error.
        Query(ge=1, le=2**31 - 1, description="Only entries with a version above this one."),
    ] = None,
) -> HistoryPage:
    try:
        return service.list_history(
            material_id,
            limit=limit,
            cursor=cursor,
            after_version=after_version,
            viewer=account.account_id,
        )
    except MaterialNotFound:
        _not_found(material_id)


@router.put(
    "/{material_id}",
    operation_id="updateMaterial",
    summary=(
        "Replace a user material; existing assignments keep their copy (REQ-SI-036, REQ-SI-038)"
    ),
    description=(
        "Only the owner may replace a material (REQ-OW-020); predefined materials and materials "
        "without an owner answer 403 for everyone (REQ-OW-005, REQ-OW-022)."
    ),
    response_model=MaterialView,
    responses={
        200: {"headers": ETAG_HEADERS},
        **problem_responses(400, 403, 404, 409, 412, 422, 428),
    },
)
def update_material(
    material_id: UUID,
    data: MaterialInput,
    account: SignedIn,
    version: IfMatch,
    response: Response,
) -> MaterialView:
    try:
        view = service.update_material(
            material_id, data, actor=account.account_id, expected_version=version
        )
    except MaterialNotFound:
        _not_found(material_id)
    except MaterialReadOnly as exc:
        _read_only(exc)
    except NotMaterialOwner:
        _not_owner()
    except MaterialNameTaken as exc:
        _name_taken(exc)
    response.headers["ETag"] = etag(view.version)
    return view


@router.delete(
    "/{material_id}",
    operation_id="deleteMaterial",
    summary=(
        "Delete a user material; existing assignments keep their copy (REQ-SI-036, REQ-SI-038)"
    ),
    description=(
        "Only the owner may delete a material (REQ-OW-020); predefined materials and materials "
        "without an owner answer 403 for everyone (REQ-OW-005, REQ-OW-022)."
    ),
    status_code=204,
    responses=problem_responses(400, 403, 404, 412, 422, 428),
)
def delete_material(material_id: UUID, account: SignedIn, version: IfMatch) -> Response:
    try:
        service.delete_material(material_id, actor=account.account_id, expected_version=version)
    except MaterialNotFound:
        _not_found(material_id)
    except MaterialReadOnly as exc:
        _read_only(exc)
    except NotMaterialOwner:
        _not_owner()
    return Response(status_code=204)


@router.post(
    "/{material_id}/copy",
    operation_id="copyMaterial",
    summary="Create an editable copy of any material that belongs to the caller (REQ-OW-003)",
    status_code=201,
    response_model=MaterialView,
    responses=problem_responses(404, 409, 422),
)
def copy_material(material_id: UUID, account: SignedIn) -> MaterialView:
    try:
        return service.copy_material(material_id, actor=account.account_id)
    except MaterialNotFound:
        _not_found(material_id)
    except MaterialNameTaken as exc:
        # Two copies made at the same time chose the same name; the index refused one.
        _name_taken(exc)
