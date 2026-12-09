"""Hand checks of a finished run ("Is the model right?" in NOTES.md). Plain Python, reads the
FEBio log files of one run directory:

1. Wedge scaling and material: after the interference step (t = 0.5) the O-ring is a
   stretched ring. Thin-ring theory gives the hoop force T = E * A * eps and a radial
   resultant T * alpha on the wedge. Compare that with FEBio's seating reaction.
2. Equilibrium: the housing and seating axial reactions on the O-ring must balance (the rest
   is the stabilising springs and penalty contact).
3. Mechanics: the ratio of axial to radial housing force over the travel (tan 15 deg = 0.27
   while the chamfer acts).
4. Squeeze: the radial force at full travel against Lindley's empirical O-ring formula
   F/L = E * d * (1.25 eps^1.5 + 50 eps^6) for the same E.

    python check_mechanics.py ../../runs/mu0.01
"""

import math
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from build_model import HOUSING, ORING_R, ORING_RC, ORING_YC, SEATING  # noqa: E402

HOUSING_Y0 = -113.0  # housing centre of mass in build_model.py
GROOVE_BOTTOM_R = min(r for r, _ in SEATING)


def blocks(path: Path) -> list[tuple[float, list[list[float]]]]:
    out, t, rows = [], None, []
    for line in path.read_text().splitlines():
        if line.startswith("*Time"):
            if t is not None:
                out.append((t, rows))
            t, rows = float(line.split("=")[1]), []
        elif line[:1].isdigit():
            rows.append([float(v) for v in line.split(",")])
    out.append((t, rows))
    return out


def at(series, t):
    return min(series, key=lambda b: abs(b[0] - t))


def housing_r(y: float) -> float:
    """Housing profile radius at height y (initial position), by linear interpolation."""
    for (r0, y0), (r1, y1) in zip(HOUSING, HOUSING[1:]):
        if min(y0, y1) <= y <= max(y0, y1) and y0 != y1:
            return r0 + (r1 - r0) * (y - y0) / (y1 - y0)
    raise ValueError(f"y {y} outside the housing profile")


def main() -> None:
    d = Path(sys.argv[1])
    feb = next(d.glob("*.feb")).read_text()
    wedge = float(re.search(r"wedge ([\d.]+) deg", feb).group(1))
    alpha = math.radians(wedge)
    scale = 360.0 / wedge
    c10 = float(re.search(r"<c1>([^<]+)</c1>", feb).group(1))
    E = 6 * c10  # E = 3 G, G = 2 C10 (incompressible Neo-Hooke)
    A = math.pi * ORING_R**2

    seat, probe = blocks(d / "seating_f.txt"), blocks(d / "probe.txt")
    hfy, hfxz = blocks(d / "housing_fy.txt"), blocks(d / "housing_fxz.txt")

    # 1. thin ring after the interference step
    t, ps = at(probe, 0.5)
    _, ss = at(seat, 0.5)
    ri, ro = ps[0][1], ps[1][1]
    rc = (ri + ro) / 2
    eps = math.log(rc / ORING_RC)
    T = E * A * eps
    febio = math.hypot(ss[0][2], ss[0][4])
    print(f"1. t={t}: ring r {ri:.4f}..{ro:.4f}, centroid {rc:.4f} mm, hoop strain {eps * 100:.2f} %")
    print(f"   thin ring: T*alpha = {T * alpha:.5f} N on the wedge; FEBio seating reaction {febio:.5f} N "
          f"({(febio / (T * alpha) - 1) * 100:+.1f} %)")

    # 2. + 3. during mounting
    print("2./3. travel | housing Fy | seating Fy | imbalance | radial (360 deg) | axial/radial")
    peak = max(hfy, key=lambda b: -b[1][0][2])
    for target in (1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 4.0 * (peak[0] - 1)):
        tt = 1 + target / 4
        (th, rh), (_, rs), (_, rx) = at(hfy, tt), at(seat, tt), at(hfxz, tt)
        fy_h, fy_s = rh[0][2], rs[0][3]
        fr = math.hypot(rx[0][1], rx[0][2]) * scale
        imb = (fy_h + fy_s) / fy_h if fy_h else 0.0
        ratio = -fy_h * scale / fr if fr else 0.0
        label = " (peak)" if target == 4.0 * (peak[0] - 1) else ""
        print(f"   {HOUSING_Y0 - rh[0][1]:5.2f} mm{label} | {fy_h * scale:+7.3f} N | {fy_s * scale:+7.3f} N | "
              f"{imb * 100:5.1f} % | {fr:6.2f} N | {ratio:.3f}")

    # 4. squeeze at full travel vs Lindley
    t, ps = probe[-1]
    _, rx = hfxz[-1]
    travel = 4.0 * (t - 1)
    y_ring = (ps[0][2] + ps[1][2]) / 2
    r_bore = housing_r(y_ring + travel)
    _, ps0 = at(probe, 0.5)
    section = ps0[1][1] - ps0[0][1]
    gland = r_bore - GROOVE_BOTTOM_R
    sq = (section - gland) / section
    per_mm = E * section * (1.25 * sq**1.5 + 50 * sq**6)
    lindley = per_mm * 2 * math.pi * r_bore
    fr = math.hypot(rx[0][1], rx[0][2]) * scale
    print(f"4. travel {travel:.2f} mm: bore r {r_bore:.4f}, gland {gland:.4f} mm, stretched section {section:.4f} mm, "
          f"squeeze {sq * 100:.1f} %")
    print(f"   Lindley {per_mm:.3f} N/mm -> {lindley:.1f} N; FEBio radial force {fr:.1f} N ({fr / lindley:.2f}x)")
    print(f"   (ring centre initially at r {ORING_RC}, y {ORING_YC})")


if __name__ == "__main__":
    main()
