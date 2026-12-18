"""Choose sector vs full-3D meshing (REQ-ME-013, research R4)."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal
from uuid import UUID

from febio_platform import geometry


@dataclass(frozen=True)
class MeshKindChoice:
    kind: Literal["sector", "full3d"]
    axis_name: str | None = None
    origin: tuple[float, float, float] | None = None
    axis_vector: tuple[float, float, float] | None = None
    sector_angle_deg: float | None = None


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
    """Sector only if all parts revolve about one axis and all drives point along it."""
    analysis = geometry.analyse_revolution(geometry_id)
    if analysis is None:
        return MeshKindChoice(kind="full3d")
    axis_name, origin, _worst = analysis
    axis = _AXIS_VECTORS[axis_name]
    for vector in (*movements, *forces):
        if _is_zero(vector):
            continue
        if not _parallel(vector, axis):
            return MeshKindChoice(kind="full3d")
    return MeshKindChoice(
        kind="sector",
        axis_name=axis_name,
        origin=origin,
        axis_vector=axis,
        sector_angle_deg=sector_angle_deg,
    )


def _is_zero(v: tuple[float, float, float], eps: float = 1e-12) -> bool:
    return abs(v[0]) <= eps and abs(v[1]) <= eps and abs(v[2]) <= eps


def _parallel(
    a: tuple[float, float, float], b: tuple[float, float, float], eps: float = 1e-9
) -> bool:
    ax, ay, az = a
    bx, by, bz = b
    cross = (ay * bz - az * by, az * bx - ax * bz, ax * by - ay * bx)
    return math.sqrt(cross[0] ** 2 + cross[1] ** 2 + cross[2] ** 2) <= eps * (
        math.sqrt(ax * ax + ay * ay + az * az) * math.sqrt(bx * bx + by * by + bz * bz) + eps
    )
