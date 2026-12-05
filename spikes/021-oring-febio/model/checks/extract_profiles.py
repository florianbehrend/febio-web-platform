"""Print the profiles of the parts in a Freudenberg O-ring IGES file.

This is how the SEATING / HOUSING / ORING_* constants in build_model.py were obtained. The
IGES faces are sewn into closed shells (tolerance 0.01 mm, as in spec 003 research R2), each
shell becomes a solid, and each solid is cut with the plane z = 0. Every section edge on the
x > 0 side is printed as 7 sample points (r = x, y). All parts are solids of revolution
about the y axis.

Needs the CAD kernel (cadquery-ocp), which the backend environment has:

    cd backend
    uv run python -I ../spikes/021-oring-febio/model/checks/extract_profiles.py path/to/CAD_oring_assembly.iges

The CAD file is not in the repository (#17, question 9); pass its path.
"""

import sys

from OCP.BRepAdaptor import BRepAdaptor_Curve
from OCP.BRepAlgoAPI import BRepAlgoAPI_Section
from OCP.BRepBndLib import BRepBndLib
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeSolid, BRepBuilderAPI_Sewing
from OCP.BRepGProp import BRepGProp
from OCP.Bnd import Bnd_Box
from OCP.GProp import GProp_GProps
from OCP.gp import gp_Dir, gp_Pln, gp_Pnt
from OCP.IGESControl import IGESControl_Reader
from OCP.ShapeFix import ShapeFix_Solid
from OCP.TopAbs import TopAbs_EDGE, TopAbs_SHELL
from OCP.TopExp import TopExp_Explorer
from OCP.TopoDS import TopoDS


def read_solids(path: str) -> list:
    """Sew the IGES faces and return one solid per closed shell (open shells are reported)."""
    reader = IGESControl_Reader()
    if reader.ReadFile(path) != 1:
        raise SystemExit(f"cannot read {path}")
    reader.TransferRoots()
    sew = BRepBuilderAPI_Sewing(0.01)
    sew.Add(reader.OneShape())
    sew.Perform()
    solids = []
    exp = TopExp_Explorer(sew.SewedShape(), TopAbs_SHELL)
    while exp.More():
        shell = TopoDS.Shell(exp.Current())
        if shell.Closed():
            fix = ShapeFix_Solid(BRepBuilderAPI_MakeSolid(shell).Solid())
            fix.Perform()  # also corrects inside-out shells (negative volume)
            solids.append(fix.Solid())
        else:
            print("open shell skipped (its part cannot be used)")
        exp.Next()
    return solids


def volume(shape) -> float:
    props = GProp_GProps()
    BRepGProp.VolumeProperties_s(shape, props)
    return props.Mass()


def bbox(shape) -> tuple[float, float, float, float, float, float]:
    box = Bnd_Box()
    BRepBndLib.Add_s(shape, box)
    lo, hi = box.CornerMin(), box.CornerMax()
    return lo.X(), lo.Y(), lo.Z(), hi.X(), hi.Y(), hi.Z()


def profile_edges(shape, samples: int = 6) -> list[list[tuple[float, float]]]:
    """Edges of the section with the plane z = 0 on the x > 0 side, as (r, y) samples."""
    section = BRepAlgoAPI_Section(shape, gp_Pln(gp_Pnt(0, 0, 0), gp_Dir(0, 0, 1))).Shape()
    edges, seen = [], set()
    exp = TopExp_Explorer(section, TopAbs_EDGE)
    while exp.More():
        curve = BRepAdaptor_Curve(TopoDS.Edge(exp.Current()))
        t0, t1 = curve.FirstParameter(), curve.LastParameter()
        pts = [curve.Value(t0 + k * (t1 - t0) / samples) for k in range(samples + 1)]
        if all(p.X() > -1e-6 for p in (pts[0], pts[-1])):
            key = tuple(round(v, 4) for p in (pts[0], pts[-1]) for v in (p.X(), p.Y()))
            if key not in seen:
                seen.add(key)
                edges.append([(p.X(), p.Y()) for p in pts])
        exp.Next()
    return edges


def main() -> None:
    for i, solid in enumerate(read_solids(sys.argv[1])):
        x0, y0, z0, x1, y1, z1 = bbox(solid)
        print(f"\n=== solid {i}: volume {volume(solid):.3f} mm3")
        print(f"bbox x[{x0:.4f},{x1:.4f}] y[{y0:.4f},{y1:.4f}] z[{z0:.4f},{z1:.4f}]")
        for pts in profile_edges(solid):
            print("  " + " ".join(f"({r:.4f},{y:.4f})" for r, y in pts))


if __name__ == "__main__":
    main()
