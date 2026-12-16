"""Idealise an assembly of solids of revolution for the mounting simulation (spike 2, #42).

Reads a STEP file with the CAD kernel (ADR-007) and derives, without manual input:

1. the common axis of revolution (the solids are B-spline surfaces, so the axis is found by
   rotating sampled surface points about each global axis and measuring their distance to
   the surface, not from surface types or from boolean sections at several angles);
2. the half-plane section of every part as a planar face, and its boundary as a polyline;
3. the interference between the seal and the part it sits on, as the radial pull-back that
   separates them, and the axial move that seats the seal on the flank it will be pushed to;
4. a wedge solid of the seal (the section revolved by the wedge angle) and the full ring.

Everything is written to ``local/`` (git-ignored: the geometry comes from the project
partner's CAD file).

    python -I idealise.py path/to/assembly.step [--wedge 3] [--out local]
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

from OCP.BRepAdaptor import BRepAdaptor_Curve
from OCP.BRepAlgoAPI import BRepAlgoAPI_Common
from OCP.BRepBndLib import BRepBndLib
from OCP.BRep import BRep_Tool
from OCP.BRepBuilderAPI import (
    BRepBuilderAPI_MakeFace,
    BRepBuilderAPI_MakePolygon,
    BRepBuilderAPI_MakeVertex,
    BRepBuilderAPI_Transform,
)
from OCP.BRepExtrema import BRepExtrema_DistShapeShape
from OCP.BRepGProp import BRepGProp
from OCP.BRepMesh import BRepMesh_IncrementalMesh
from OCP.BRepPrimAPI import BRepPrimAPI_MakeRevol
from OCP.BRepTools import BRepTools, BRepTools_WireExplorer
from OCP.Bnd import Bnd_Box
from OCP.GCPnts import GCPnts_TangentialDeflection
from OCP.GProp import GProp_GProps
from OCP.STEPControl import STEPControl_Reader
from OCP.TopAbs import TopAbs_FACE, TopAbs_REVERSED, TopAbs_SHELL, TopAbs_SOLID
from OCP.TopExp import TopExp_Explorer
from OCP.TopLoc import TopLoc_Location
from OCP.TopoDS import TopoDS
from OCP.gp import gp_Ax1, gp_Dir, gp_Pnt, gp_Trsf, gp_Vec

# a rotated surface point may be this far from the surface (mm); the sewing tolerance of
# spec 003 research R2 is 0.01 mm
AXIS_TOL = 0.01
AXES = {"x": (1, 0, 0), "y": (0, 1, 0), "z": (0, 0, 1)}
# radial direction at theta = 0 and the third direction, so that (u, a, w) is right-handed
RADIAL = {"x": ((0, 1, 0), (0, 0, 1)), "y": ((1, 0, 0), (0, 0, 1)), "z": ((1, 0, 0), (0, 1, 0))}


def read_solids(path: str) -> list:
    reader = STEPControl_Reader()
    if reader.ReadFile(path) != 1:
        raise SystemExit(f"cannot read {path}")
    reader.TransferRoots()
    solids, exp = [], TopExp_Explorer(reader.OneShape(), TopAbs_SOLID)
    while exp.More():
        solids.append(TopoDS.Solid(exp.Current()))
        exp.Next()
    return solids


def props(shape, kind: str):
    g = GProp_GProps()
    (BRepGProp.VolumeProperties_s if kind == "volume" else BRepGProp.SurfaceProperties_s)(shape, g)
    c = g.CentreOfMass()
    return abs(g.Mass()), (c.X(), c.Y(), c.Z())


def bbox(shapes) -> tuple[tuple[float, float, float], tuple[float, float, float]]:
    box = Bnd_Box()
    for s in shapes:
        BRepBndLib.Add_s(s, box)
    lo, hi = box.CornerMin(), box.CornerMax()
    return (lo.X(), lo.Y(), lo.Z()), (hi.X(), hi.Y(), hi.Z())


def half_plane(origin, axis, theta: float, size: float):
    """A rectangular face in the half-plane at angle theta about the axis through origin."""
    a = AXES[axis]
    u0, w0 = RADIAL[axis]
    u = tuple(u0[k] * math.cos(theta) + w0[k] * math.sin(theta) for k in range(3))
    pts = []
    for r, y in ((0, -size), (size, -size), (size, size), (0, size)):
        pts.append(gp_Pnt(*(origin[k] + r * u[k] + y * a[k] for k in range(3))))
    wire = BRepBuilderAPI_MakePolygon(*pts, True).Wire()
    return BRepBuilderAPI_MakeFace(wire).Face()


def section(solid, origin, axis, theta, size):
    return BRepAlgoAPI_Common(half_plane(origin, axis, theta, size), solid).Shape()


def surface_points(solid, n: int = 40) -> list[tuple[float, float, float]]:
    """About n points spread over the faces of a solid (from its triangulation)."""
    BRepMesh_IncrementalMesh(solid, 0.05, False, 0.3)
    pts, exp = [], TopExp_Explorer(solid, TopAbs_FACE)
    while exp.More():
        loc = TopLoc_Location()
        tri = BRep_Tool.Triangulation_s(TopoDS.Face(exp.Current()), loc)
        if tri is not None:
            trsf = loc.Transformation()
            for i in range(1, tri.NbNodes() + 1):
                p = tri.Node(i).Transformed(trsf)
                pts.append((p.X(), p.Y(), p.Z()))
        exp.Next()
    step = max(1, len(pts) // n)
    return pts[::step]


def find_axis(solids) -> tuple[str, tuple[float, float, float], float]:
    """The global axis through the bounding-box centre about which every solid is a body of
    revolution: surface points, rotated by three angles, must stay on the surface. Returns
    the largest distance (mm) for the best axis.

    The partner's solids are made of B-spline faces, so the axis cannot be read from
    cylinders or tori, and boolean sections at arbitrary angles fail on some of them."""
    lo, hi = bbox(solids)
    origin = tuple((lo[k] + hi[k]) / 2 for k in range(3))
    samples = [(BRepBuilderAPI_MakeShell_of(solid), surface_points(solid)) for solid in solids]
    best = None
    for axis in AXES:
        ax = gp_Ax1(gp_Pnt(*origin), gp_Dir(*AXES[axis]))
        worst = 0.0
        for shell, pts in samples:
            for theta in (0.65, 1.57, 3.5):
                for p in pts:
                    q = gp_Pnt(*p).Rotated(ax, theta)
                    d = BRepExtrema_DistShapeShape(BRepBuilderAPI_MakeVertex(q).Vertex(), shell).Value()
                    worst = max(worst, d)
                if worst > 1.0:
                    break
        if best is None or worst < best[2]:
            best = (axis, origin, worst)
    return best


def BRepBuilderAPI_MakeShell_of(solid):
    """The boundary of a solid (distances to a solid are zero for points inside it)."""
    exp = TopExp_Explorer(solid, TopAbs_SHELL)
    return exp.Current()


def to_ry(p, origin, axis) -> tuple[float, float]:
    a, (u0, _) = AXES[axis], RADIAL[axis]
    d = (p.X() - origin[0], p.Y() - origin[1], p.Z() - origin[2])
    return (sum(d[k] * u0[k] for k in range(3)), sum(d[k] * a[k] for k in range(3)))


def outline(face, origin, axis, deflection=0.002, angle=0.08) -> list[tuple[float, float]]:
    """Outer boundary of a section face as a closed clockwise polyline in (r, y); with that
    orientation the outward normal of a segment (dr, dy) is (-dy, dr)."""
    from OCP.BRepTools import BRepTools as BT

    wire = BT.OuterWire_s(face)
    pts: list[tuple[float, float]] = []
    exp = BRepTools_WireExplorer(wire, face)
    while exp.More():
        edge = exp.Current()
        curve = BRepAdaptor_Curve(edge)
        disc = GCPnts_TangentialDeflection(curve, angle, deflection)
        seg = [to_ry(disc.Value(i), origin, axis) for i in range(1, disc.NbPoints() + 1)]
        if edge.Orientation() == TopAbs_REVERSED:
            seg.reverse()
        if pts and math.dist(pts[-1], seg[0]) < 1e-6:
            seg = seg[1:]
        pts += seg
        exp.Next()
    if math.dist(pts[0], pts[-1]) < 1e-6:
        pts.pop()
    area2 = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(pts, pts[1:] + pts[:1]))
    if area2 > 0:
        pts.reverse()
    return pts


def moved(shape, vec):
    t = gp_Trsf()
    t.SetTranslation(gp_Vec(*vec))
    return BRepBuilderAPI_Transform(shape, t, True).Shape()


def clearance(a, b) -> float:
    """Signed: the distance between two section faces, or minus the overlap area's square
    root if they overlap."""
    area, _ = props(BRepAlgoAPI_Common(a, b).Shape(), "area")
    if area > 1e-9:
        return -math.sqrt(area)
    return BRepExtrema_DistShapeShape(a, b).Value()


def separate(a, b, direction, hi: float, gap: float) -> float:
    """Smallest move of ``a`` along ``direction`` (at most ``hi``) that leaves ``gap``
    between ``a`` and ``b``. Bisection on the signed clearance."""
    lo = 0.0
    if clearance(moved(a, tuple(hi * d for d in direction)), b) < gap:
        raise SystemExit("parts cannot be separated in this direction")
    for _ in range(40):
        mid = (lo + hi) / 2
        if clearance(moved(a, tuple(mid * d for d in direction)), b) < gap:
            lo = mid
        else:
            hi = mid
    return hi


def touch(a, b, direction, hi: float) -> float:
    """Largest move of ``a`` along ``direction`` (at most ``hi``) before it touches ``b``."""
    lo = 0.0
    for _ in range(40):
        mid = (lo + hi) / 2
        if clearance(moved(a, tuple(mid * d for d in direction)), b) > 0:
            lo = mid
        else:
            hi = mid
    return lo


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("step")
    ap.add_argument("--wedge", type=float, default=3.0)
    ap.add_argument("--out", type=Path, default=Path(__file__).with_name("local"))
    ap.add_argument("--travel", default="-", help="direction of the mounting travel along the axis (+ or -)")
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)

    solids = read_solids(args.step)
    axis, origin, err = find_axis(solids)
    print(f"{len(solids)} solids; axis of revolution: {axis} through {tuple(round(c, 4) for c in origin)}, "
          f"largest deviation {err:.4f} mm")
    if err > AXIS_TOL:
        raise SystemExit("not a body of revolution: a wedge model is not valid")
    lo, hi = bbox(solids)
    size = 2 * max(hi[k] - lo[k] for k in range(3))
    a, (u0, _) = AXES[axis], RADIAL[axis]

    parts = []
    for i, solid in enumerate(solids):
        vol, com = props(solid, "volume")
        face = section(solid, origin, axis, 0.0, size)
        faces, exp = [], TopExp_Explorer(face, TopAbs_FACE)
        while exp.More():
            faces.append(TopoDS.Face(exp.Current()))
            exp.Next()
        assert len(faces) == 1, f"solid {i}: section has {len(faces)} faces"
        area, c = props(faces[0], "area")
        parts.append({"index": i, "volume": vol, "area": area, "face": faces[0], "solid": solid,
                      "com_axial": sum((com[k] - origin[k]) * a[k] for k in range(3)),
                      "centroid": to_ry(gp_Pnt(*c), origin, axis),
                      "outline": outline(faces[0], origin, axis)})

    # roles: the seal is the smallest section; it overlaps (or touches) the part it sits on
    seal = min(parts, key=lambda p: p["area"])
    others = [p for p in parts if p is not seal]
    seat = min(others, key=lambda p: clearance(seal["face"], p["face"]))
    mover = next(p for p in others if p is not seat)
    overlap = props(BRepAlgoAPI_Common(seal["solid"], seat["solid"]).Shape(), "volume")[0]
    print(f"seal: solid {seal['index']}, seat: solid {seat['index']}, moving part: solid {mover['index']}; "
          f"overlap volume seal/seat {overlap:.3f} mm3")

    # interference: move the seat radially inward until it clears the seal
    inward = tuple(-c for c in u0)
    interference = separate(seat["face"], seal["face"], inward, hi=2.0, gap=0.0)
    pullback = separate(seat["face"], seal["face"], inward, hi=2.0, gap=0.02)
    # seating: with the seal stretched outward by the interference, how far along the travel
    # direction until it touches the seat's flank
    sign = -1.0 if args.travel == "-" else 1.0
    stretched = moved(seal["face"], tuple((interference + 0.005) * c for c in u0))
    along = tuple(sign * c for c in a)
    to_flank = touch(stretched, seat["face"], along, hi=5.0)
    # is the seal section a circle?
    rc, yc = seal["centroid"]
    radii = [math.hypot(r - rc, y - yc) for r, y in seal["outline"]]
    circle = (max(radii) - min(radii)) < 1e-3 * max(radii)
    print(f"interference {interference:.4f} mm (pull-back {pullback:.4f}), axial play to the flank {to_flank:.4f} mm, "
          f"seal section {'circle' if circle else 'not a circle'}: centre r {rc:.4f}, radius {sum(radii) / len(radii):.4f}")

    case = {
        "axis": axis, "origin": origin, "wedge_deg": args.wedge, "travel_sign": sign,
        "seal": {"rc": rc, "yc": yc, "r": sum(radii) / len(radii), "circle": circle, "outline": seal["outline"]},
        "seat": {"outline": seat["outline"], "com_y": seat["com_axial"]},
        "mover": {"outline": mover["outline"], "com_y": mover["com_axial"]},
        "interference": interference, "seat_pullback": pullback, "ring_to_flank": to_flank,
    }
    (args.out / "case.json").write_text(json.dumps(case))

    # shapes for the meshers, in a canonical frame: axis = y through the origin, section in
    # the plane z = 0 with r = x, wedge towards +z
    assert axis == "y", "canonical-frame transform for other axes is not implemented in the spike"
    t = gp_Trsf()
    t.SetTranslation(gp_Vec(-origin[0], -origin[1], -origin[2]))
    face = BRepBuilderAPI_Transform(seal["face"], t, True).Shape()
    ax = gp_Ax1(gp_Pnt(0, 0, 0), gp_Dir(0, -1, 0))
    shapes = {
        "seal_section": face,
        "seal_wedge": BRepPrimAPI_MakeRevol(face, ax, math.radians(args.wedge)).Shape(),
        "seal_full": BRepPrimAPI_MakeRevol(face, ax).Shape(),
        "seal_cad": BRepBuilderAPI_Transform(seal["solid"], t, True).Shape(),
    }
    for name, shape in shapes.items():
        BRepTools.Write_s(shape, str(args.out / f"{name}.brep"))
    print(f"written to {args.out}/: case.json, " + ", ".join(f"{n}.brep" for n in shapes))


if __name__ == "__main__":
    main()
