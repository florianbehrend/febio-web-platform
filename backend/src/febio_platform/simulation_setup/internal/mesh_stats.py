"""Mesh quality, edge/volume checks and element estimates (spec 009 research R5–R7, R10)."""

from __future__ import annotations

import math
from typing import Any


def estimate_elements(section_area_mm2: float, max_mesh_size_mm: float) -> int:
    """Sector element estimate: ceil(1.5 × section area / size²) (REQ-ME-012)."""
    if max_mesh_size_mm <= 0:
        return 10**9
    return max(1, int(math.ceil(1.5 * section_area_mm2 / (max_mesh_size_mm**2))))


def estimate_total(
    parts: list[tuple[str, float, float]],
    limit: int,
) -> tuple[int, list[tuple[str, int]]]:
    """Return (total, parts sorted by estimate descending). Raise if over ``limit``.

    Each part is ``(name, section_area_mm2, max_mesh_size_mm)``.
    """
    ranked = [(name, estimate_elements(area, size)) for name, area, size in parts]
    ranked.sort(key=lambda item: item[1], reverse=True)
    total = sum(count for _, count in ranked)
    return total, ranked


class ElementLimitExceeded(Exception):
    """Estimated mesh exceeds MESH_ELEMENT_LIMIT (REQ-ME-012)."""

    def __init__(self, total: int, limit: int, ranked: list[tuple[str, int]]) -> None:
        self.total = total
        self.limit = limit
        self.ranked = ranked
        top = ", ".join(f"{name} (~{count})" for name, count in ranked[:3])
        super().__init__(
            f"The estimated mesh has about {total} elements, above the limit of {limit}. "
            f"Parts with the most elements: {top}. Use larger maximum mesh sizes."
        )


def refuse_if_over_limit(
    parts: list[tuple[str, float, float]],
    limit: int,
) -> int:
    total, ranked = estimate_total(parts, limit)
    if total > limit:
        raise ElementLimitExceeded(total, limit, ranked)
    return total


def actual_count_over_limit(ranked: list[tuple[str, int]], limit: int) -> None:
    """Fail after meshing when the actual element count exceeds the limit (REQ-ME-012)."""
    ordered = sorted(ranked, key=lambda item: item[1], reverse=True)
    total = sum(count for _name, count in ordered)
    if total > limit:
        raise ActualElementLimitExceeded(total, limit, ordered)


class ActualElementLimitExceeded(ElementLimitExceeded):
    """Actual mesh exceeds MESH_ELEMENT_LIMIT after generation (REQ-ME-012)."""

    def __init__(self, total: int, limit: int, ranked: list[tuple[str, int]]) -> None:
        self.total = total
        self.limit = limit
        self.ranked = ranked
        top = ", ".join(f"{name} ({count})" for name, count in ranked[:3])
        Exception.__init__(
            self,
            f"The generated mesh has {total} elements, above the limit of {limit}. "
            f"Parts with the most elements: {top}. Use larger maximum mesh sizes.",
        )


def outline_nodes_within(
    nodes: list[tuple[float, float]],
    outline: list[tuple[float, float]],
    tolerance_mm: float,
) -> bool:
    """True when every node lies on the closed outline within ``tolerance_mm`` (REQ-ME-007)."""
    if len(outline) < 2:
        return False
    segments = list(zip(outline, outline[1:] + outline[:1], strict=True))
    for point in nodes:
        best = min(_distance_to_segment(point, a, b) for a, b in segments)
        if best > tolerance_mm + 1e-12:
            return False
    return True


def _distance_to_segment(
    point: tuple[float, float], a: tuple[float, float], b: tuple[float, float]
) -> float:
    dx, dy = b[0] - a[0], b[1] - a[1]
    length2 = dx * dx + dy * dy
    if length2 == 0:
        return math.dist(point, a)
    t = max(0.0, min(1.0, ((point[0] - a[0]) * dx + (point[1] - a[1]) * dy) / length2))
    return math.dist(point, (a[0] + t * dx, a[1] + t * dy))


def edge_lengths(mesh: dict[str, Any], *, section_plane_only: bool = False) -> list[float]:
    """Edge lengths of the mesh.

    When ``section_plane_only`` is true (sector hex path, research R5), skip the
    circumferential extrusion edges that come from revolving the section.
    """
    nodes = mesh["nodes"]
    lengths: list[float] = []
    for kind, conn in mesh["elements"].items():
        edges = _edges_for(kind, section_plane_only=section_plane_only)
        for element in conn:
            for a, b in edges:
                pa, pb = nodes[element[a]], nodes[element[b]]
                lengths.append(math.dist(pa, pb))
    return lengths


def max_edge_ok(
    mesh: dict[str, Any],
    max_mesh_size_mm: float,
    factor: float = 1.25,
    *,
    section_plane_only: bool = False,
) -> bool:
    """REQ-ME-005: no edge longer than factor × size (section-plane edges for sector, R5)."""
    limit = factor * max_mesh_size_mm
    return all(
        length <= limit + 1e-9
        for length in edge_lengths(mesh, section_plane_only=section_plane_only)
    )


def element_volumes(mesh: dict[str, Any]) -> list[float]:
    nodes = mesh["nodes"]
    volumes: list[float] = []
    for kind, conn in mesh["elements"].items():
        for element in conn:
            pts = [nodes[i] for i in element]
            volumes.append(_element_volume(kind, pts))
    return volumes


def total_volume(mesh: dict[str, Any]) -> float:
    return sum(element_volumes(mesh))


def has_nonpositive_volume(mesh: dict[str, Any]) -> bool:
    """REQ-ME-021: no element is flat or inverted, not even at a single corner of a hex8."""
    if any(v <= 0 for v in element_volumes(mesh)):
        return True
    nodes = mesh["nodes"]
    return any(
        _hex_scaled_jacobian([nodes[i] for i in element]) <= 0
        for element in mesh["elements"].get("hex8") or []
    )


def quality_summary(
    mesh: dict[str, Any],
    threshold: float,
) -> tuple[float, float, int]:
    """Return (min, mean, count_below_threshold) in [0, 1] (REQ-ME-031)."""
    values: list[float] = []
    nodes = mesh["nodes"]
    for kind, conn in mesh["elements"].items():
        for element in conn:
            pts = [nodes[i] for i in element]
            values.append(_element_quality(kind, pts))
    if not values:
        return 0.0, 0.0, 0
    return min(values), sum(values) / len(values), sum(1 for v in values if v < threshold)


def element_type_counts(mesh: dict[str, Any]) -> dict[str, int]:
    return {kind: len(conn) for kind, conn in mesh["elements"].items()}


def _edges_for(kind: str, *, section_plane_only: bool = False) -> list[tuple[int, int]]:
    if kind == "tri3":
        return [(0, 1), (1, 2), (2, 0)]
    if kind == "quad4":
        return [(0, 1), (1, 2), (2, 3), (3, 0)]
    if kind == "tet4":
        return [(0, 1), (1, 2), (2, 0), (0, 3), (1, 3), (2, 3)]
    if kind == "hex8":
        # Bottom and top faces are the section (and its rotate); pillars are extrusion.
        section = [
            (0, 1),
            (1, 2),
            (2, 3),
            (3, 0),
            (4, 5),
            (5, 6),
            (6, 7),
            (7, 4),
        ]
        if section_plane_only:
            return section
        return [
            *section,
            (0, 4),
            (1, 5),
            (2, 6),
            (3, 7),
        ]
    if kind == "penta6":
        return [
            (0, 1),
            (1, 2),
            (2, 0),
            (3, 4),
            (4, 5),
            (5, 3),
            (0, 3),
            (1, 4),
            (2, 5),
        ]
    if kind == "tet10":
        return [(0, 1), (1, 2), (2, 0), (0, 3), (1, 3), (2, 3)]
    return []


def _element_volume(kind: str, pts: list[list[float]]) -> float:
    if kind in {"tet4", "tet10"}:
        a = _sub(pts[1], pts[0])
        b = _sub(pts[2], pts[0])
        c = _sub(pts[3], pts[0])
        # Signed; Netgen tet4 order is reordered in mesher._netgen_to_dict so positive.
        return _dot(a, _cross(b, c)) / 6.0
    if kind == "hex8":
        # Six-tet decomposition of a hex; signed sum detects inverted elements (REQ-ME-021).
        tets = [
            (0, 1, 2, 6),
            (0, 2, 3, 6),
            (0, 3, 7, 6),
            (0, 7, 4, 6),
            (0, 4, 5, 6),
            (0, 5, 1, 6),
        ]
        return sum(
            _dot(_sub(pts[b], pts[a]), _cross(_sub(pts[c], pts[a]), _sub(pts[d], pts[a]))) / 6.0
            for a, b, c, d in tets
        )
    if kind == "penta6":
        edge = _cross(_sub(pts[2], pts[0]), _sub(pts[3], pts[0]))
        return abs(_dot(_sub(pts[1], pts[0]), edge)) / 2.0
    if kind in {"tri3", "quad4"}:
        return 0.0
    return 0.0


def _element_quality(kind: str, pts: list[list[float]]) -> float:
    if kind == "quad4":
        return max(0.0, min(1.0, _quad_scaled_jacobian_2d(pts)))
    if kind == "hex8":
        return max(0.0, min(1.0, _hex_scaled_jacobian(pts)))
    if kind in {"tri3", "tet4", "tet10"}:
        return _radius_ratio(kind, pts)
    if kind == "penta6":
        vol = _element_volume(kind, pts)
        return 0.0 if vol <= 0 else min(1.0, vol)
    return 0.0


def _hex_scaled_jacobian(pts: list[list[float]]) -> float:
    """Minimum scaled Jacobian at the eight hex corners (research R7)."""
    corners = (
        (0, 1, 3, 4),
        (1, 2, 0, 5),
        (2, 3, 1, 6),
        (3, 0, 2, 7),
        (4, 7, 5, 0),
        (5, 4, 6, 1),
        (6, 5, 7, 2),
        (7, 6, 4, 3),
    )
    worst = 1.0
    for i, a, b, c in corners:
        e1 = _sub(pts[a], pts[i])
        e2 = _sub(pts[b], pts[i])
        e3 = _sub(pts[c], pts[i])
        denom = _norm(e1) * _norm(e2) * _norm(e3)
        if denom == 0:
            return 0.0
        worst = min(worst, _dot(e1, _cross(e2, e3)) / denom)
    return worst


def _quad_scaled_jacobian_2d(pts: list[list[float]]) -> float:
    worst = 1.0
    for k in range(4):
        a, b, c = pts[k - 1], pts[k], pts[(k + 1) % 4]
        e1 = (c[0] - b[0], c[1] - b[1])
        e2 = (a[0] - b[0], a[1] - b[1])
        denom = math.hypot(*e1) * math.hypot(*e2)
        if denom == 0:
            return 0.0
        worst = min(worst, (e1[0] * e2[1] - e1[1] * e2[0]) / denom)
    return worst


def _radius_ratio(kind: str, pts: list[list[float]]) -> float:
    if kind == "tri3":
        a, b, c = math.dist(pts[1], pts[2]), math.dist(pts[0], pts[2]), math.dist(pts[0], pts[1])
        s = (a + b + c) / 2
        area = math.sqrt(max(s * (s - a) * (s - b) * (s - c), 0.0))
        return 0.0 if area == 0 else min(1.0, 2 * (area / s) / (a * b * c / (4 * area)))
    # tet (distinct names: tri3 branch above binds a/b/c as floats)
    va = _sub(pts[1], pts[0])
    vb = _sub(pts[2], pts[0])
    vc = _sub(pts[3], pts[0])
    vol = abs(_dot(va, _cross(vb, vc))) / 6.0
    if vol == 0:
        return 0.0
    faces = [(0, 1, 2), (0, 1, 3), (0, 2, 3), (1, 2, 3)]
    area = 0.0
    for i, j, k in faces:
        area += _norm(_cross(_sub(pts[j], pts[i]), _sub(pts[k], pts[i]))) / 2.0
    num = _norm(
        _add(
            _scale(_cross(vb, vc), _dot(va, va)),
            _add(
                _scale(_cross(vc, va), _dot(vb, vb)),
                _scale(_cross(va, vb), _dot(vc, vc)),
            ),
        )
    )
    circum = num / (12 * vol) if vol > 0 else float("inf")
    inradius = 3 * vol / area if area > 0 else 0.0
    return 0.0 if circum == 0 else min(1.0, 3 * inradius / circum)


def _sub(a: list[float], b: list[float]) -> list[float]:
    return [a[0] - b[0], a[1] - b[1], a[2] - b[2]]


def _add(a: list[float], b: list[float]) -> list[float]:
    return [a[0] + b[0], a[1] + b[1], a[2] + b[2]]


def _scale(a: list[float], s: float) -> list[float]:
    return [a[0] * s, a[1] * s, a[2] * s]


def _dot(a: list[float], b: list[float]) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a: list[float], b: list[float]) -> list[float]:
    return [
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    ]


def _norm(a: list[float]) -> float:
    return math.sqrt(_dot(a, a))
