"""HTTP endpoints of the geometry module (spec 003, contracts/openapi.yaml)."""

from uuid import UUID

from fastapi import APIRouter
from fastapi.responses import FileResponse

from febio_platform.core.errors import ProblemError, problem_responses
from febio_platform.geometry.internal.errors import GeometryNotFound
from febio_platform.geometry.internal.service import open_preview

router = APIRouter(prefix="/api/v1/geometries", tags=["geometry"])

PREVIEW_MEDIA_TYPE = "model/gltf-binary"
#: A geometry's preview never changes after import (research R7), so browsers may keep it.
PREVIEW_CACHE_CONTROL = "private, max-age=31536000, immutable"


@router.get(
    "/{geometry_id}/preview",
    operation_id="getGeometryPreview",
    summary="3D preview of a ready geometry as binary glTF (REQ-SI-024)",
    description=(
        "One mesh node per body; the node name is the body ID (`Part.body_id`). The file "
        "never changes, so the response is cacheable. Coordinates are the ones of the CAD "
        "file: millimetres, in the file's own axes (often Z up). glTF viewers assume "
        "metres and Y up, so a viewer must not rescale or rotate the model on its own."
    ),
    response_class=FileResponse,
    responses={
        200: {
            "description": "Preview.",
            "content": {PREVIEW_MEDIA_TYPE: {"schema": {"type": "string", "format": "binary"}}},
        },
        **problem_responses(404, 422),
    },
)
def read_preview(geometry_id: UUID) -> FileResponse:
    try:
        path = open_preview(geometry_id)
    except GeometryNotFound:
        raise ProblemError(
            404, "Not Found", f"Geometry {geometry_id} does not exist or is not ready."
        ) from None
    return FileResponse(
        path, media_type=PREVIEW_MEDIA_TYPE, headers={"Cache-Control": PREVIEW_CACHE_CONTROL}
    )
