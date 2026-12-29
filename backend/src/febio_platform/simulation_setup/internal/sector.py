"""Sector-only meshing choice from stored revolution analysis (REQ-ME-013, REQ-ME-015)."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal, cast
from uuid import UUID

from febio_platform import geometry

ALONG_AXIS_DEG = 1.0


class MeshRefusal(Exception):
    """Readable start refusal (REQ-ME-013, REQ-ME-015, REQ-ME-016)."""

    def __init__(self, reason: str, message: str) -> None:
        super().__init__(message)
        self.reason = reason


@dataclass(frozen=True)
class MeshKindChoice:
    kind: Literal["sector"]
    axis_name: str
    origin: tuple[float, float, float]
    axis_vector: tuple[float, float, float]
    sector_angle_deg: float
    loads_along_axis: bool
    section_areas: dict[UUID, float]


_AXIS_VECTORS = {
    "x": (1.0, 0.0, 0.0),
    "y": (0.0, 1.0, 0.0),
    "z": (0.0, 0.0, 1.0),
}


def choose_mesh_kind(
    geometry_id: UUID,
    *,
    movements: list[tuple[float, float, float]],
    forces: list[tuple[float, float, float]],
    sector_angle_deg: float,
) -> MeshKindChoice:
    """Sector hex8 only. Refuse missing analysis, non-revolution, sideways load, axis touch."""
    analysis = geometry.get_revolution_analysis(geometry_id)
    state = str(analysis.get("state"))
    if state == "failed":
        detail = analysis.get("failure_detail") or "The geometry analysis did not finish."
        raise MeshRefusal("analysis_failed", str(detail))
    if state != "ready":
        raise MeshRefusal(
            "analysis_not_ready",
            "The geometry analysis is not ready. Wait until it has finished, then start again.",
        )
    bodies = list(cast(list[dict[str, object]], analysis.get("bodies") or []))
    if not bodies:
        raise MeshRefusal(
            "analysis_not_ready",
            "The geometry analysis is not ready. Wait until it has finished, then start again.",
        )
    axis_names = {body.get("axis_name") for body in bodies if body.get("is_revolution")}
    if any(not body.get("is_revolution") for body in bodies) or len(axis_names) != 1:
        raise MeshRefusal(
            "not_revolution",
            "A part is not a body of revolution about one common axis. "
            "This version meshes only solids of revolution.",
        )
    axis_name = str(next(iter(axis_names)))
    if axis_name not in _AXIS_VECTORS:
        raise MeshRefusal(
            "not_revolution",
            "A part is not a body of revolution about one common axis. "
            "This version meshes only solids of revolution.",
        )
    origin_raw = next(
        (body.get("axis_origin") for body in bodies if body.get("axis_origin") is not None),
        (0.0, 0.0, 0.0),
    )
    origin = _as_vector(origin_raw)
    for body in bodies:
        if body.get("section_touches_axis"):
            body_id = body.get("body_id")
            raise MeshRefusal(
                "axis_touch",
                f"The section of part {body_id} touches the revolution axis. "
                "This version cannot mesh a section that meets the axis.",
            )
    along = loads_are_along_axis(axis_name, movements, forces)
    if not along:
        raise MeshRefusal(
            "sideways_load",
            "A prescribed movement or force is more than 1° off the revolution axis. "
            "This version meshes only loads along that axis.",
        )
    areas: dict[UUID, float] = {}
    for body in bodies:
        body_id = body.get("body_id")
        area = body.get("section_area_mm2")
        if isinstance(body_id, UUID) and isinstance(area, int | float):
            areas[body_id] = float(area)
    return MeshKindChoice(
        kind="sector",
        axis_name=axis_name,
        origin=origin,
        axis_vector=_AXIS_VECTORS[axis_name],
        sector_angle_deg=sector_angle_deg,
        loads_along_axis=True,
        section_areas=areas,
    )


def loads_are_along_axis(
    axis_name: str,
    movements: list[tuple[float, float, float]],
    forces: list[tuple[float, float, float]],
) -> bool:
    """True when every non-zero load is within 1° of the axis or its opposite (REQ-ME-013)."""
    axis = _AXIS_VECTORS[axis_name]
    for vector in (*movements, *forces):
        if _is_zero(vector):
            continue
        if _angle_to_axis_deg(vector, axis) > ALONG_AXIS_DEG + 1e-12:
            return False
    return True


def _as_vector(value: object) -> tuple[float, float, float]:
    coords = cast(tuple[float, float, float], value)
    return (float(coords[0]), float(coords[1]), float(coords[2]))


def _is_zero(v: tuple[float, float, float], eps: float = 1e-12) -> bool:
    return abs(v[0]) <= eps and abs(v[1]) <= eps and abs(v[2]) <= eps


def _angle_to_axis_deg(
    vector: tuple[float, float, float], axis: tuple[float, float, float]
) -> float:
    vx, vy, vz = vector
    ax, ay, az = axis
    vlen = math.sqrt(vx * vx + vy * vy + vz * vz)
    alen = math.sqrt(ax * ax + ay * ay + az * az)
    if vlen == 0 or alen == 0:
        return 180.0
    cosine = abs((vx * ax + vy * ay + vz * az) / (vlen * alen))
    cosine = min(1.0, max(0.0, cosine))
    return math.degrees(math.acos(cosine))
