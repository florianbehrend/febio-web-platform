"""Netgen meshing: the only module that may import ``netgen`` (ADR-013, spec 009 research R2).

Sector path: triangles at twice the requested size, split into quads, boundary midpoints
projected onto the outline, revolved to one layer of hex8. No free tetrahedra.
Held-stiff parts are meshed as solids like every other part (REQ-ME-006).
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

from febio_platform import geometry

# Sector triangles start at twice the requested size (R2). If Netgen produces a section
# whose split/revolved edges overshoot the 1.25× acceptance limit (R5), retry more finely.
SECTOR_TRIANGLE_SIZE_FACTORS = (2.0, 1.5, 1.25, 1.0, 0.75, 0.5)


def _netgen() -> tuple[Any, Any]:
    """Netgen's ``MeshingParameters`` and ``OCCGeometry``, imported after the CAD kernel so
    that OCP keeps its own Open CASCADE (``geometry.load_cad_kernel``)."""
    geometry.load_cad_kernel()
    from netgen.meshing import MeshingParameters
    from netgen.occ import OCCGeometry

    return MeshingParameters, OCCGeometry


def mesh_section_to_hex8(
    section_brep: Path,
    max_mesh_size_mm: float,
    sector_angle_deg: float,
    axis: tuple[float, float, float],
    origin: tuple[float, float, float],
) -> dict[str, Any]:
    """Mesh a planar section and revolve it into one layer of hex8 (REQ-ME-005, REQ-ME-013)."""
    MeshingParameters, OCCGeometry = _netgen()  # noqa: N806

    from febio_platform.simulation_setup.internal.mesh_stats import max_edge_ok

    geo = OCCGeometry(str(section_brep), dim=2)
    for size_factor in SECTOR_TRIANGLE_SIZE_FACTORS:
        tri_size = size_factor * max_mesh_size_mm
        mesh = geo.GenerateMesh(MeshingParameters(maxh=tri_size, quad_dominated=False))
        section = _netgen_to_dict(mesh, dim=2)
        if "tri3" not in section["elements"]:
            raise MesherError(
                "The section mesh did not contain triangles; check Netgen parameters "
                "(use quad_dominated, not quad_dominant)."
            )
        quads = _split_triangles_to_quads(section, section_brep)
        if set(quads["elements"]) != {"quad4"} or not quads["elements"]["quad4"]:
            raise MesherError("Section mesh is not all-quadrilateral after triangle split.")
        sector_mesh = _revolve_quads_to_hex8(quads, sector_angle_deg, axis, origin)
        if max_edge_ok(sector_mesh, max_mesh_size_mm, section_plane_only=True):
            return sector_mesh
    raise MesherError(
        "The sector mesh could not meet the 1.25-times maximum mesh-size edge limit "
        "after progressively finer remeshing."
    )


class MesherError(Exception):
    """Readable meshing failure for a part (REQ-ME-020)."""


def _netgen_to_dict(mesh: object, *, dim: int) -> dict[str, Any]:
    points = mesh.Points()  # type: ignore[attr-defined]
    nodes = [[float(p[0]), float(p[1]), float(p[2])] for p in points]
    elements: dict[str, list[list[int]]] = {}
    if dim == 2:
        for el in mesh.Elements2D():  # type: ignore[attr-defined]
            v = [x.nr - 1 for x in el.vertices]
            kind = {3: "tri3", 4: "quad4"}.get(len(v))
            if kind is None:
                raise MesherError(f"Unsupported 2D element with {len(v)} vertices.")
            elements.setdefault(kind, []).append(v)
    else:
        for el in mesh.Elements3D():  # type: ignore[attr-defined]
            v = [x.nr - 1 for x in el.points]
            kind = {4: "tet4", 10: "tet10", 8: "hex8", 6: "penta6"}.get(len(v))
            if kind is None:
                raise MesherError(f"Unsupported 3D element with {len(v)} vertices.")
            # Netgen tet4 vertex order has negative signed volume; swap to right-handed.
            if kind == "tet4":
                v = [v[0], v[2], v[1], v[3]]
            elements.setdefault(kind, []).append(v)
    return {"dim": dim, "nodes": nodes, "elements": elements}


def _quad_scaled_jacobian(points: list[list[float]]) -> float:
    worst = 1.0
    for k in range(4):
        a, b, c = points[k - 1], points[k], points[(k + 1) % 4]
        e1 = (c[0] - b[0], c[1] - b[1])
        e2 = (a[0] - b[0], a[1] - b[1])
        denom = math.hypot(*e1) * math.hypot(*e2)
        if denom == 0:
            return 0.0
        worst = min(worst, (e1[0] * e2[1] - e1[1] * e2[0]) / denom)
    return worst


def _split_triangles_to_quads(
    mesh: dict[str, Any], section_brep: Path | None = None
) -> dict[str, Any]:
    """Every triangle → three quads via edge midpoints and centroid (ADR-013).

    Midpoints of boundary edges are projected onto the section outline (research R6).
    """
    from febio_platform import geometry

    nodes = [list(p) for p in mesh["nodes"]]
    tris = mesh["elements"]["tri3"]
    count: dict[tuple[int, int], int] = {}
    for tri in tris:
        for a, b in zip(tri, tri[1:] + tri[:1], strict=True):
            key = (min(a, b), max(a, b))
            count[key] = count.get(key, 0) + 1
    mids: dict[tuple[int, int], int] = {}
    boundary: list[tuple[tuple[int, int], tuple[float, float, float]]] = []
    seen: set[tuple[int, int]] = set()
    for tri in tris:
        for a, b in zip(tri, tri[1:] + tri[:1], strict=True):
            key = (min(a, b), max(a, b))
            if key in seen or count[key] != 1:
                continue
            seen.add(key)
            point = (
                (nodes[a][0] + nodes[b][0]) / 2,
                (nodes[a][1] + nodes[b][1]) / 2,
                (nodes[a][2] + nodes[b][2]) / 2,
            )
            boundary.append((key, point))
    projected_by_key: dict[tuple[int, int], tuple[float, float, float]] = {}
    if section_brep is not None and boundary:
        projected = geometry.project_section_points(
            section_brep, [point for _key, point in boundary]
        )
        projected_by_key = {key: projected[i] for i, (key, _point) in enumerate(boundary)}

    def mid(a: int, b: int) -> int:
        key = (min(a, b), max(a, b))
        if key not in mids:
            if key in projected_by_key:
                point_t = projected_by_key[key]
                point = [point_t[0], point_t[1], point_t[2]]
            else:
                point = [(nodes[a][k] + nodes[b][k]) / 2 for k in range(3)]
            mids[key] = len(nodes)
            nodes.append(point)
        return mids[key]

    quads: list[list[int]] = []
    for a, b, c in tris:
        ab, bc, ca = mid(a, b), mid(b, c), mid(c, a)
        nodes.append([(nodes[a][k] + nodes[b][k] + nodes[c][k]) / 3 for k in range(3)])
        g = len(nodes) - 1
        quads += [[a, ab, g, ca], [b, bc, g, ab], [c, ca, g, bc]]
    for q in quads:
        if _quad_scaled_jacobian([nodes[i] for i in q]) < 0:
            q.reverse()
    return {"dim": 2, "nodes": nodes, "elements": {"quad4": quads}}


def _oriented_along_sweep(
    quad: list[int],
    nodes0: list[list[float]],
    axis: tuple[float, float, float],
    origin: tuple[float, float, float],
) -> list[int]:
    """Order the quad so its Newell normal aligns with the sweep (axis × radial).

    Without this, sector hex8 about the y axis (and any section not in x-y) end up
    inverted (negative Jacobian / volume). Flips to ``[q0, q3, q2, q1]`` when needed.
    """
    q0, q1, q2, q3 = quad
    pts = [nodes0[i] for i in quad]
    # Newell normal of the polygon.
    nx = ny = nz = 0.0
    for i in range(4):
        x1, y1, z1 = pts[i]
        x2, y2, z2 = pts[(i + 1) % 4]
        nx += (y1 - y2) * (z1 + z2)
        ny += (z1 - z2) * (x1 + x2)
        nz += (x1 - x2) * (y1 + y2)
    cx = (pts[0][0] + pts[1][0] + pts[2][0] + pts[3][0]) / 4.0
    cy = (pts[0][1] + pts[1][1] + pts[2][1] + pts[3][1]) / 4.0
    cz = (pts[0][2] + pts[1][2] + pts[2][2] + pts[3][2]) / 4.0
    rx, ry, rz = cx - origin[0], cy - origin[1], cz - origin[2]
    # Sweep direction at the centroid: axis × (centroid − origin).
    sx = axis[1] * rz - axis[2] * ry
    sy = axis[2] * rx - axis[0] * rz
    sz = axis[0] * ry - axis[1] * rx
    if nx * sx + ny * sy + nz * sz < 0:
        return [q0, q3, q2, q1]
    return [q0, q1, q2, q3]


def _revolve_quads_to_hex8(
    mesh: dict[str, Any],
    sector_angle_deg: float,
    axis: tuple[float, float, float],
    origin: tuple[float, float, float],
) -> dict[str, Any]:
    """Extrude the section by one element around the axis into hex8."""
    angle = math.radians(sector_angle_deg)
    ax = _unit(axis)
    nodes0 = [list(p) for p in mesh["nodes"]]
    nodes1 = [_rotate(p, origin, ax, angle) for p in nodes0]
    n0 = len(nodes0)
    nodes = nodes0 + nodes1
    hexes: list[list[int]] = []
    for quad in mesh["elements"]["quad4"]:
        a, b, c, d = _oriented_along_sweep(quad, nodes0, ax, origin)
        # Bottom a-b-c-d, top a'-b'-c'-d'
        hexes.append([a, b, c, d, a + n0, b + n0, c + n0, d + n0])
    return {"dim": 3, "nodes": nodes, "elements": {"hex8": hexes}}


def _unit(v: tuple[float, float, float]) -> tuple[float, float, float]:
    length = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])
    if length == 0:
        raise MesherError("Revolution axis has zero length.")
    return (v[0] / length, v[1] / length, v[2] / length)


def _rotate(
    point: list[float],
    origin: tuple[float, float, float],
    axis: tuple[float, float, float],
    angle: float,
) -> list[float]:
    """Rodrigues rotation of ``point`` about ``axis`` through ``origin``."""
    px, py, pz = point[0] - origin[0], point[1] - origin[1], point[2] - origin[2]
    ux, uy, uz = axis
    cos_a, sin_a = math.cos(angle), math.sin(angle)
    dot = ux * px + uy * py + uz * pz
    cx, cy, cz = uy * pz - uz * py, uz * px - ux * pz, ux * py - uy * px
    rx = px * cos_a + cx * sin_a + ux * dot * (1 - cos_a)
    ry = py * cos_a + cy * sin_a + uy * dot * (1 - cos_a)
    rz = pz * cos_a + cz * sin_a + uz * dot * (1 - cos_a)
    return [rx + origin[0], ry + origin[1], rz + origin[2]]
