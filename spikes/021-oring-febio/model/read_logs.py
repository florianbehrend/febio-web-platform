"""Write the mounting-force curve of one run as CSV (forces scaled from the wedge to 360 deg).

    python read_logs.py <run dir> [wedge_deg=3] [k_total=0.003] [ground_travel] > curve.csv

ground_travel defaults to SPRING_GROUND_TRAVEL from geometry.py.

Columns: time, housing travel [mm], mounting force [N] (positive = resists mounting),
stabilising spring force [N] (positive = pulls the ring down), y of the O-ring's innermost
and r of its outermost probe point.
"""

import sys
from pathlib import Path

from geometry import HOUSING_COM_Y as HOUSING_Y0
from geometry import ORING_YC, SPRING_GROUND_TRAVEL


def blocks(fn: Path) -> list[tuple[float, list[list[float]]]]:
    out, t, rows = [], None, []
    for line in fn.read_text().splitlines():
        if line.startswith("*Time"):
            if t is not None:
                out.append((t, rows))
            t, rows = float(line.split("=")[1]), []
        elif line[:1].isdigit():
            rows.append([float(v) for v in line.split(",")])
    out.append((t, rows))
    return out


def ground_curve(t: float) -> float:
    return 0.0 if t <= 0.5 else min(1.0, (t - 0.5) / 0.5)


def main() -> None:
    d = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(".")
    wedge = float(sys.argv[2]) if len(sys.argv) > 2 else 3.0
    k_total = float(sys.argv[3]) if len(sys.argv) > 3 else 0.003
    ground = float(sys.argv[4]) if len(sys.argv) > 4 else SPRING_GROUND_TRAVEL
    scale = 360.0 / wedge
    h = blocks(d / "housing_fy.txt")
    p = blocks(d / "probe.txt")
    print("time,travel_mm,force_N,spring_N,ring_inner_y,ring_outer_r")
    for (t, rh), (_, rp) in zip(h, p):
        travel = HOUSING_Y0 - rh[0][1]
        force = -rh[0][2] * scale
        uy = ((rp[0][2] - ORING_YC) + (rp[1][2] - ORING_YC)) / 2
        # spring stretch = ring displacement minus ground displacement (-ground * curve);
        # positive stretch = tension = the spring pulls the ring down
        spring = k_total * (uy + ground * ground_curve(t)) * scale
        print(f"{t:.5f},{travel:.4f},{force:.4f},{spring:.4f},{rp[0][2]:.4f},{rp[1][1]:.4f}")


if __name__ == "__main__":
    main()
