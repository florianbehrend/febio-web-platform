"""Mesh the seal with the candidate meshers and compare (spike 2, #42).

Input: the shapes ``idealise.py`` wrote to ``local/``. Output: ``local/mesh_<name>.json``
with ``{"dim": 2 | 3, "nodes": [[x, y, z], ...], "elements": {"quad4": [[...]], ...}}``
(0-based node indices) and one table row per mesh: counts, quality and time.

2D meshes are meshes of the half-plane section (r = x, axis = y); ``build_feb.py`` revolves
them into one layer of hex8 / penta6. 3D meshes are meshes of the wedge solid or the full ring.

    python -I meshers.py [--h 0.1] [--only gmsh netgen ogrid] [--full]
"""

from __future__ import annotations

import argparse
import json
import math
import time
from pathlib import Path

LOCAL = Path(__file__).with_name("local")


# ---------------------------------------------------------------- quality
def quad_scaled_jacobian(p) -> float:
    worst = 1.0
    for k in range(4):
        a, b, c = p[k - 1], p[k], p[(k + 1) % 4]
        e1 = (c[0] - b[0], c[1] - b[1])
        e2 = (a[0] - b[0], a[1] - b[1])
        worst = min(worst, (e1[0] * e2[1] - e1[1] * e2[0]) / (math.hypot(*e1) * math.hypot(*e2)))
    return worst


def tri_quality(p) -> float:
    """2 * inradius / circumradius: 1 for an equilateral triangle."""
    a, b, c = math.dist(p[1], p[2]), math.dist(p[0], p[2]), math.dist(p[0], p[1])
    s = (a + b + c) / 2
    area = math.sqrt(max(s * (s - a) * (s - b) * (s - c), 0.0))
    return 0.0 if area == 0 else 2 * (area / s) / (a * b * c / (4 * area))


def tet_quality(p) -> float:
    """3 * inradius / circumradius: 1 for a regular tetrahedron."""
    import numpy as np

    p = np.asarray(p[:4], dtype=float)
    a, b, c = p[1] - p[0], p[2] - p[0], p[3] - p[0]
    vol = abs(np.dot(a, np.cross(b, c))) / 6
    faces = [(0, 1, 2), (0, 1, 3), (0, 2, 3), (1, 2, 3)]
    area = sum(np.linalg.norm(np.cross(p[j] - p[i], p[k] - p[i])) / 2 for i, j, k in faces)
    num = np.linalg.norm(np.dot(a, a) * np.cross(b, c) + np.dot(b, b) * np.cross(c, a) + np.dot(c, c) * np.cross(a, b))
    circum = num / (12 * vol) if vol > 0 else float("inf")
    return 0.0 if vol == 0 else 3 * (3 * vol / area) / circum


def report(name: str, mesh: dict, seconds: float) -> dict:
    nodes, els = mesh["nodes"], mesh["elements"]
    q = []
    for kind, conn in els.items():
        f = {"quad4": quad_scaled_jacobian, "tri3": tri_quality, "tet4": tet_quality, "tet10": tet_quality}[kind]
        q += [f([nodes[i] for i in c]) for c in conn]
    counts = ", ".join(f"{len(c)} {k}" for k, c in els.items())
    row = {"mesh": name, "nodes": len(nodes), "elements": counts, "min_quality": round(min(q), 3),
           "mean_quality": round(sum(q) / len(q), 3), "seconds": round(seconds, 2)}
    print(f"{name:28} {len(nodes):8} nodes  {counts:32} quality min {row['min_quality']:.3f} "
          f"mean {row['mean_quality']:.3f}  {seconds:6.2f} s")
    (LOCAL / f"mesh_{name}.json").write_text(json.dumps(mesh))
    return row


# ---------------------------------------------------------------- own structured mesh
def ogrid(h: float) -> dict:
    """The O-grid of spike 1: inner square plus four blocks. Circular sections only."""
    case = json.loads((LOCAL / "case.json").read_text())
    rc, r = case["seal"]["rc"], case["seal"]["r"]
    assert case["seal"]["circle"], "the O-grid needs a circular section"
    n = max(4, 2 * round(math.pi * r / (4 * h)))  # elements per quarter of the circle
    m = max(2, round(0.53 * r / h))
    a = 0.47 * r
    nodes, index, quads = [], {}, []

    def node(x, y):
        key = (round(x * 1e7), round(y * 1e7))
        if key not in index:
            index[key] = len(nodes)
            nodes.append([x, y, 0.0])
        return index[key]

    def sq(u, v):
        return (rc + a * u, a * v)

    for i in range(n):
        for j in range(n):
            c = [(-1 + 2 * i / n, -1 + 2 * j / n), (-1 + 2 * (i + 1) / n, -1 + 2 * j / n),
                 (-1 + 2 * (i + 1) / n, -1 + 2 * (j + 1) / n), (-1 + 2 * i / n, -1 + 2 * (j + 1) / n)]
            quads.append([node(*sq(u, v)) for u, v in c])
    for (cu, cv), (du, dv) in (((1, -1), (0, 1)), ((1, 1), (-1, 0)), ((-1, 1), (0, -1)), ((-1, -1), (1, 0))):
        def pt(i, k):
            u, v = cu + 2 * i / n * du, cv + 2 * i / n * dv
            ps, ang = sq(u, v), math.atan2(v, u)
            pc = (rc + r * math.cos(ang), r * math.sin(ang))
            return (ps[0] + k / m * (pc[0] - ps[0]), ps[1] + k / m * (pc[1] - ps[1]))
        for k in range(m):
            for i in range(n):
                quads.append([node(*pt(i, k)), node(*pt(i, k + 1)), node(*pt(i + 1, k + 1)), node(*pt(i + 1, k))])
    yc = case["seal"]["yc"]
    for p in nodes:
        p[1] += yc
    for q in quads:  # counter-clockwise
        if quad_scaled_jacobian([nodes[i] for i in q]) < 0:
            q.reverse()
    return {"dim": 2, "nodes": nodes, "elements": {"quad4": quads}}


# ---------------------------------------------------------------- Gmsh
def gmsh_mesh(shape: str, h: float, dim: int, quads: bool = False, order: int = 1) -> dict:
    import gmsh

    gmsh.initialize()
    gmsh.option.setNumber("General.Terminal", 0)
    gmsh.model.occ.importShapes(str(LOCAL / f"{shape}.brep"))
    gmsh.model.occ.synchronize()
    gmsh.option.setNumber("Mesh.MeshSizeMax", h)
    gmsh.option.setNumber("Mesh.MeshSizeMin", h / 2)
    if quads:
        gmsh.option.setNumber("Mesh.Algorithm", 8)  # frontal-Delaunay for quads
        gmsh.option.setNumber("Mesh.RecombineAll", 1)
        gmsh.option.setNumber("Mesh.RecombinationAlgorithm", 2)  # simple full-quad
    gmsh.model.mesh.generate(dim)
    if order == 2:
        gmsh.model.mesh.setOrder(2)
    tags, coords, _ = gmsh.model.mesh.getNodes()
    index = {int(t): i for i, t in enumerate(tags)}
    nodes = [[float(coords[3 * i + k]) for k in range(3)] for i in range(len(tags))]
    names = {2: "tri3", 3: "quad4", 4: "tet4", 11: "tet10"}
    width = {2: 3, 3: 4, 4: 4, 11: 10}
    elements: dict[str, list[list[int]]] = {}
    types, _, conn = gmsh.model.mesh.getElements(dim)
    for t, c in zip(types, conn):
        w = width[int(t)]
        rows = [[index[int(v)] for v in c[k:k + w]] for k in range(0, len(c), w)]
        if int(t) == 11:  # Gmsh orders the last two mid-edge nodes differently from FEBio
            rows = [r[:8] + [r[9], r[8]] for r in rows]
        elements[names[int(t)]] = rows
    gmsh.finalize()
    used = sorted({i for rows in elements.values() for r in rows for i in r})
    remap = {old: new for new, old in enumerate(used)}
    return {"dim": dim, "nodes": [nodes[i] for i in used],
            "elements": {k: [[remap[i] for i in r] for r in rows] for k, rows in elements.items()}}


# ---------------------------------------------------------------- Netgen
def netgen_mesh(shape: str, h: float, dim: int, quads: bool = False, order: int = 1) -> dict:
    from netgen.meshing import MeshingParameters
    from netgen.occ import OCCGeometry

    geo = OCCGeometry(str(LOCAL / f"{shape}.brep"), dim=dim) if dim == 2 else OCCGeometry(str(LOCAL / f"{shape}.brep"))
    mesh = geo.GenerateMesh(MeshingParameters(maxh=h, quad_dominated=quads))
    if order == 2:
        mesh.SecondOrder()
    nodes = [[p[0], p[1], p[2]] for p in mesh.Points()]
    elements: dict[str, list[list[int]]] = {}
    if dim == 2:
        for el in mesh.Elements2D():
            v = [x.nr - 1 for x in el.vertices]
            elements.setdefault({3: "tri3", 4: "quad4"}[len(v)], []).append(v)
    else:
        for el in mesh.Elements3D():
            v = [x.nr - 1 for x in el.points]
            if len(v) == 10:  # Netgen: mid-edge nodes on edges 12 13 14 23 24 34 -> FEBio 12 23 31 14 24 34
                v = v[:4] + [v[4], v[7], v[5], v[6], v[8], v[9]]
            elements.setdefault({4: "tet4", 10: "tet10"}[len(v)], []).append(v)
    return {"dim": dim, "nodes": nodes, "elements": elements}


def split_to_quads(mesh: dict) -> dict:
    """Turn a triangle mesh into an all-quad mesh: every triangle becomes three quads (edge
    midpoints and the centroid). Midpoints of boundary edges are moved onto the section
    outline, so the boundary keeps its shape."""
    case = json.loads((LOCAL / "case.json").read_text())
    outline = case["seal"]["outline"]
    segs = list(zip(outline, outline[1:] + outline[:1]))

    def project(p):
        best = None
        for (ax, ay), (bx, by) in segs:
            dx, dy = bx - ax, by - ay
            t = max(0.0, min(1.0, ((p[0] - ax) * dx + (p[1] - ay) * dy) / (dx * dx + dy * dy)))
            q = (ax + t * dx, ay + t * dy)
            d = math.dist(p[:2], q)
            if best is None or d < best[0]:
                best = (d, q)
        return [best[1][0], best[1][1], 0.0]

    nodes = [list(p) for p in mesh["nodes"]]
    tris = mesh["elements"]["tri3"]
    count: dict[tuple[int, int], int] = {}
    for t in tris:
        for a, b in zip(t, t[1:] + t[:1]):
            count[(min(a, b), max(a, b))] = count.get((min(a, b), max(a, b)), 0) + 1
    mids: dict[tuple[int, int], int] = {}

    def mid(a, b):
        key = (min(a, b), max(a, b))
        if key not in mids:
            p = [(nodes[a][k] + nodes[b][k]) / 2 for k in range(3)]
            mids[key] = len(nodes)
            nodes.append(project(p) if count[key] == 1 else p)
        return mids[key]

    quads = []
    for a, b, c in tris:
        ab, bc, ca = mid(a, b), mid(b, c), mid(c, a)
        nodes.append([(nodes[a][k] + nodes[b][k] + nodes[c][k]) / 3 for k in range(3)])
        g = len(nodes) - 1
        quads += [[a, ab, g, ca], [b, bc, g, ab], [c, ca, g, bc]]
    for q in quads:
        if quad_scaled_jacobian([nodes[i] for i in q]) < 0:
            q.reverse()
    return {"dim": 2, "nodes": nodes, "elements": {"quad4": quads}}


def main() -> None:
    global LOCAL
    ap = argparse.ArgumentParser()
    ap.add_argument("--local", type=Path, default=LOCAL, help="directory written by idealise.py")
    ap.add_argument("--h", type=float, default=0.1, help="maximum mesh size in mm")
    ap.add_argument("--only", nargs="*", default=["ogrid", "gmsh", "netgen"])
    ap.add_argument("--full", action="store_true", help="also mesh the full 3D ring (large)")
    args = ap.parse_args()
    LOCAL = args.local
    h = args.h
    jobs = []
    if "ogrid" in args.only:
        jobs.append((f"ogrid_h{h:g}", lambda: ogrid(h)))
    for tool, f in (("gmsh", gmsh_mesh), ("netgen", netgen_mesh)):
        if tool not in args.only:
            continue
        jobs += [
            (f"{tool}_quad_h{h:g}", lambda f=f: f("seal_section", h, 2, quads=True)),
            (f"{tool}_tri_h{h:g}", lambda f=f: f("seal_section", h, 2)),
            (f"{tool}_trisplit_h{h:g}", lambda f=f: split_to_quads(f("seal_section", 2 * h, 2))),
            (f"{tool}_wedge_tet4_h{h:g}", lambda f=f: f("seal_wedge", h, 3)),
            (f"{tool}_wedge_tet10_h{2 * h:g}", lambda f=f: f("seal_wedge", 2 * h, 3, order=2)),
        ]
        if args.full:
            jobs += [(f"{tool}_full_tet4_h{h:g}", lambda f=f: f("seal_full", h, 3)),
                     (f"{tool}_cad_tet4_h{h:g}", lambda f=f: f("seal_cad", h, 3))]
    rows = []
    for name, job in jobs:
        t0 = time.perf_counter()
        try:
            mesh = job()
        except Exception as exc:  # a failed candidate is a result, not a crash
            print(f"{name:28} FAILED: {type(exc).__name__}: {exc}")
            continue
        rows.append(report(name, mesh, time.perf_counter() - t0))
    (LOCAL / f"meshers_h{h:g}.json").write_text(json.dumps(rows, indent=1))


if __name__ == "__main__":
    main()
