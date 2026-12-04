"""Check a generated .feb against the IGES solids ("Geometry vs IGES" in NOTES.md).

For every model node on the theta = 0 plane, print its distance to the surface of the solid
it should lie on:
- O-ring contact-surface nodes -> O-ring solid
- seating shell nodes, with the step-1 pull-back undone -> seating solid
- housing shell nodes -> housing solid

It also checks that every O-ring mesh node is inside the O-ring solid, and prints which body
gets the travel, the friction and the rubber constants as written in the file.

The parts are identified by shape, not by file order: the O-ring is the smallest solid, the
housing is the one reaching highest in y (it sits above and moves down), and the seating is
the remaining one.

    cd backend
    uv run python -I ../spikes/021-oring-febio/model/checks/check_geometry.py \
        path/to/CAD_oring_assembly.iges ../spikes/021-oring-febio/runs/mu0.01/oring_mu0.01.feb
"""

import math
import re
import sys
from pathlib import Path

from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeVertex
from OCP.BRepClass3d import BRepClass3d_SolidClassifier
from OCP.BRepExtrema import BRepExtrema_DistShapeShape
from OCP.TopAbs import TopAbs_IN
from OCP.gp import gp_Pnt

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
from build_model import SEAT_PULLBACK  # noqa: E402
from extract_profiles import bbox, read_solids, volume  # noqa: E402


def distance(shape, p) -> float:
    d = BRepExtrema_DistShapeShape(shape, BRepBuilderAPI_MakeVertex(gp_Pnt(*p)).Vertex())
    d.Perform()
    return d.Value()


def inside(shape, p) -> bool:
    return BRepClass3d_SolidClassifier(shape, gp_Pnt(*p), 1e-7).State() == TopAbs_IN


def main() -> None:
    solids = read_solids(sys.argv[1])
    feb = Path(sys.argv[2]).read_text()
    if len(solids) != 3:
        raise SystemExit(f"expected 3 solids, got {len(solids)}")
    oring = min(solids, key=volume)
    rest = [s for s in solids if s is not oring]
    housing = max(rest, key=lambda s: bbox(s)[4])
    seating = next(s for s in rest if s is not housing)

    wedge = float(re.search(r"wedge ([\d.]+) deg", feb).group(1))
    alpha = math.radians(wedge)
    bis = (math.cos(alpha / 2), 0.0, math.sin(alpha / 2))
    nodes = {int(i): tuple(map(float, c.split(","))) for i, c in re.findall(r'<node id="(\d+)">([^<]+)</node>', feb)}

    def ids(tag, name):
        block = re.search(rf'<{tag}[^>]*name="{name}">(.*?)</{tag}>', feb, re.S).group(1)
        return sorted({int(n) for c in re.findall(r">([\d,]+)</", block) for n in c.split(",")})

    def report(label, node_ids, shape, shift=0.0):
        found = []
        for n in node_ids:
            x, y, z = nodes[n]
            p = (x + shift * bis[0], y, z + shift * bis[2])
            if abs(math.atan2(p[2], p[0])) < 1e-6:
                found.append((distance(shape, p), p))
        found.sort()
        d_max, p_max = found[-1]
        print(f"{label}: {len(found)} nodes on theta=0, distance to IGES surface "
              f"median {found[len(found) // 2][0] * 1000:.2f} um, max {d_max * 1000:.2f} um "
              f"at r={math.hypot(p_max[0], p_max[2]):.4f} y={p_max[1]:.4f}")

    report("O-ring contact surface", ids("Surface", "oring_outer"), oring)
    report("seating shell (pull-back undone)", ids("Elements", "seating"), seating, SEAT_PULLBACK)
    report("housing shell", ids("Elements", "housing"), housing)

    ring = ids("Elements", "oring")
    outside = [n for n in ring if not inside(oring, nodes[n]) and distance(oring, nodes[n]) > 1e-6]
    print(f"O-ring mesh: {len(ring)} nodes, {len(outside)} outside the IGES O-ring solid")

    mats = dict(re.findall(r'<material id="(\d+)" name="(\w+)"', feb))
    travel = re.search(r'name="housing_travel".*?<rb>(\d+)</rb>.*?<value lc="\d+">([^<]+)</value>', feb)
    print(f"y travel {travel.group(2)} mm prescribed on rigid body {travel.group(1)} ('{mats[travel.group(1)]}'); "
          f"housing solid spans y {bbox(housing)[1]:.3f}..{bbox(housing)[4]:.3f}, "
          f"seating y {bbox(seating)[1]:.3f}..{bbox(seating)[4]:.3f}")
    print("friction per contact pair:", re.findall(r"<fric_coeff>([^<]+)</fric_coeff>", feb))
    print("rubber c1, c2, k:", re.search(r"<c1>([^<]+)</c1><c2>([^<]+)</c2><k>([^<]+)</k>", feb).groups())


if __name__ == "__main__":
    main()
