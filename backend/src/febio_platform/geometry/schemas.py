"""Public schemas of the geometry module (spec 003, contracts/module-interfaces.md)."""

from datetime import datetime
from enum import StrEnum
from uuid import UUID

from pydantic import BaseModel

Vector = tuple[float, float, float]


class GeometryFormat(StrEnum):
    """Supported CAD file formats (REQ-SI-010)."""

    STEP = "step"
    IGES = "iges"


class GeometryStatus(StrEnum):
    """State of a geometry row; ``ready`` and ``failed`` are final."""

    PROCESSING = "processing"
    READY = "ready"
    FAILED = "failed"


class BodyView(BaseModel):
    """One solid found in a geometry. Lengths in mm, volume in mm³."""

    id: UUID
    index: int
    source_name: str | None
    bbox_min: Vector
    bbox_max: Vector
    volume_mm3: float

    @property
    def extents(self) -> Vector:
        """Bounding-box size along x, y and z."""
        return (
            self.bbox_max[0] - self.bbox_min[0],
            self.bbox_max[1] - self.bbox_min[1],
            self.bbox_max[2] - self.bbox_min[2],
        )


class GeometryView(BaseModel):
    """One uploaded CAD file. ``bodies`` is filled only when ``status`` is ``ready``."""

    id: UUID
    original_filename: str
    format: GeometryFormat
    size_bytes: int
    sha256: str
    status: GeometryStatus
    error_message: str | None
    job_id: UUID | None
    uploaded_at: datetime
    processed_at: datetime | None
    bodies: list[BodyView]
