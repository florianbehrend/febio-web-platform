"""Public schemas of the geometry module (spec 003, contracts/module-interfaces.md)."""

from datetime import datetime
from enum import StrEnum
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict

Vector = tuple[float, float, float]
#: A point of a section: radius from the axis and position along it, both in mm.
SectionPoint = tuple[float, float]

_UNIT = {"x": (1.0, 0.0, 0.0), "y": (0.0, 1.0, 0.0), "z": (0.0, 0.0, 1.0)}
#: The radial direction at angle 0 for each axis; sections and meshes lie in that half-plane.
_RADIAL = {"x": (0.0, 1.0, 0.0), "y": (1.0, 0.0, 0.0), "z": (1.0, 0.0, 0.0)}


class Axis(BaseModel):
    """The common axis of revolution: a global axis through ``origin`` (spec 009, REQ-ME-013).

    The section half-plane at angle 0 is spanned by :attr:`radial` and :attr:`vector`; angles
    grow by the right-hand rule about :attr:`vector`, towards :attr:`tangential`.
    """

    model_config = ConfigDict(frozen=True)

    name: Literal["x", "y", "z"]
    origin: Vector

    @property
    def vector(self) -> Vector:
        return _UNIT[self.name]

    @property
    def radial(self) -> Vector:
        return _RADIAL[self.name]

    @property
    def tangential(self) -> Vector:
        a, u = self.vector, self.radial
        return (a[1] * u[2] - a[2] * u[1], a[2] * u[0] - a[0] * u[2], a[0] * u[1] - a[1] * u[0])


class Outline(BaseModel):
    """The boundary of a solid's half-plane section as a closed polyline (spec 010, R3).

    Points are ``(r, z)``: ``r`` along :attr:`Axis.radial`, ``z`` along the axis from its
    origin, in mm. The polyline runs clockwise, so the outward normal of a segment
    ``(dr, dz)`` is ``(-dz, dr)``; the first point is not repeated at the end.
    """

    model_config = ConfigDict(frozen=True)

    points: tuple[SectionPoint, ...]
    area_mm2: float
    centroid: SectionPoint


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
