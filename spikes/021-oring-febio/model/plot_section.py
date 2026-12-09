"""Draw the O-ring section (theta = 0 plane) with the seating and housing profiles at several
housing travels, as an SVG. Needs a run whose logfile has

    <node_data data="x;y;z" node_set="oring_z0" file="section.txt" delim=","/>

    python plot_section.py <run dir with model .feb and section.txt> > section.svg
"""

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from build_model import HOUSING, SEATING  # noqa: E402
from geometry import PLOT_WINDOW  # noqa: E402

TRAVELS = [0.0, 1.5, 2.0, 2.5, 3.0, 4.0]
R0, R1, Y0, Y1 = PLOT_WINDOW  # window in (r, y), mm
PW, PH, GAP = 210, 280, 14  # panel size in px


def main() -> None:
    d = Path(sys.argv[1])
    feb = next(d.glob("*.feb")).read_text()
    z0 = {int(n) for n in re.search(r'<NodeSet name="oring_z0">([^<]+)', feb).group(1).split(",")}
    hexes = re.search(r'<Elements type="hex8" name="oring">(.*?)</Elements>', feb, re.S).group(1)
    quads = []
    for c in re.findall(r">([\d,]+)</elem>", hexes):
        h = [int(n) for n in c.split(",")]
        for face in (h[:4], h[4:]):
            if all(n in z0 for n in face):
                quads.append(face)

    frames, t, rows = [], None, {}
    for line in (d / "section.txt").read_text().splitlines():
        if line.startswith("*Time"):
            if t is not None:
                frames.append((t, rows))
            t, rows = float(line.split("=")[1]), {}
        elif line[:1].isdigit():
            v = line.split(",")
            rows[int(v[0])] = (float(v[1]), float(v[2]))
    frames.append((t, rows))

    def travel(t: float) -> float:
        return max(0.0, 4.0 * (t - 1.0))

    W = len(TRAVELS) * (PW + GAP) + GAP
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {PH + 60}" font-family="sans-serif" font-size="12">',
           f'<rect width="{W}" height="{PH + 60}" fill="white"/>']
    for k, tr in enumerate(TRAVELS):
        # frame closest to this travel (travel 0 = end of step 1, ring seated on the flank)
        t, pos = min((f for f in frames if f[0] >= 1.0), key=lambda f: abs(travel(f[0]) - tr))
        ox = GAP + k * (PW + GAP)

        def px(r: float, y: float) -> str:
            return f"{ox + (r - R0) / (R1 - R0) * PW:.1f},{20 + (Y1 - y) / (Y1 - Y0) * PH:.1f}"

        out.append(f'<rect x="{ox}" y="20" width="{PW}" height="{PH}" fill="none" stroke="#ccc"/>')
        out.append(f'<clipPath id="c{k}"><rect x="{ox}" y="20" width="{PW}" height="{PH}"/></clipPath><g clip-path="url(#c{k})">')
        seat = " ".join(px(r, y) for r, y in SEATING)
        out.append(f'<polyline points="{seat}" fill="none" stroke="#555" stroke-width="2"/>')
        hous = " ".join(px(r, y - travel(t)) for r, y in HOUSING)
        out.append(f'<polyline points="{hous}" fill="none" stroke="#d9480f" stroke-width="2"/>')
        for q in quads:
            out.append('<polygon points="' + " ".join(px(*pos[n]) for n in q) + '" fill="#cfe0fb" stroke="#2a6fdb" stroke-width="0.4"/>')
        out.append("</g>")
        out.append(f'<text x="{ox + PW / 2}" y="14" text-anchor="middle" fill="#333">travel {travel(t):.2f} mm</text>')
    out.append(f'<text x="{GAP}" y="{PH + 44}" fill="#555">θ = 0 plane, r {R0}–{R1} mm (→), y {Y0}–{Y1} mm (↑). '
               'Grey: seating (fixed). Orange: housing (moves down). Blue: O-ring mesh.</text>')
    out.append("</svg>")
    sys.stdout.reconfigure(encoding="utf-8")
    print("\n".join(out))


if __name__ == "__main__":
    main()
