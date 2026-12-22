"""Draw the mounting-force curves of the runs as a standalone SVG (no plotting library).

    python plot_curves.py ../runs/mu0.01/curve_mu0.01.csv ../runs/mu0.05/curve_mu0.05.csv > ../force_displacement.svg

The reference points are the project partner's full-model peaks (3.89 N at 2.43 mm for mu 0.01,
5.18 N at 2.62 mm for mu 0.05; #75). The partner's results table itself is not committed.
"""

import csv
import re
import sys

W, H = 720, 420
L, R, T, B = 64, 150, 24, 52
XMAX = 4.0
COLORS = ["#2a6fdb", "#d9480f"]
REFERENCE = {"0.01": (2.43, 3.89), "0.05": (2.62, 5.18)}  # (travel mm, force N), full model


def load(path: str) -> list[tuple[float, float]]:
    with open(path) as f:
        rows = [r for r in csv.DictReader(f) if float(r["time"]) >= 1.0]
    return [(float(r["travel_mm"]), float(r["force_N"])) for r in rows]


def main() -> None:
    series = [(re.search(r"mu([0-9.]+?)\.csv", p).group(1), load(p)) for p in sys.argv[1:]]
    ymax = max(max(f for _, f in s) for _, s in series)
    ymax = max(ymax, max(f for _, f in REFERENCE.values()))
    ymax = (int(ymax) + 1) * 1.0

    def px(x: float) -> float:
        return L + (W - L - R) * x / XMAX

    def py(y: float) -> float:
        return T + (H - T - B) * (1 - y / ymax)

    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" font-family="sans-serif" font-size="12">',
           f'<rect width="{W}" height="{H}" fill="white"/>']
    for i in range(int(XMAX) + 1):
        out.append(f'<line x1="{px(i)}" y1="{py(0)}" x2="{px(i)}" y2="{py(ymax)}" stroke="#e5e5e5"/>')
        out.append(f'<text x="{px(i)}" y="{py(0) + 18}" text-anchor="middle" fill="#555">{i}</text>')
    for j in range(int(ymax) + 1):
        out.append(f'<line x1="{px(0)}" y1="{py(j)}" x2="{px(XMAX)}" y2="{py(j)}" stroke="#e5e5e5"/>')
        out.append(f'<text x="{px(0) - 8}" y="{py(j) + 4}" text-anchor="end" fill="#555">{j}</text>')
    out.append(f'<text x="{(px(0) + px(XMAX)) / 2}" y="{H - 12}" text-anchor="middle" fill="#333">housing travel [mm]</text>')
    out.append(f'<text x="18" y="{(py(0) + py(ymax)) / 2}" text-anchor="middle" fill="#333" '
               f'transform="rotate(-90 18 {(py(0) + py(ymax)) / 2})">mounting force [N]</text>')
    for k, (mu, pts) in enumerate(series):
        c = COLORS[k % len(COLORS)]
        d = " ".join(f"{px(x):.1f},{py(max(f, 0)):.1f}" for x, f in pts if x <= XMAX + 1e-9)
        out.append(f'<polyline points="{d}" fill="none" stroke="{c}" stroke-width="2"/>')
        if mu in REFERENCE:
            cx, cy = px(REFERENCE[mu][0]), py(REFERENCE[mu][1])
            out.append(f'<circle cx="{cx}" cy="{cy}" r="5" fill="none" stroke="{c}" stroke-width="2"/>')
        ly = T + 18 + 40 * k
        out.append(f'<line x1="{W - R + 14}" y1="{ly}" x2="{W - R + 38}" y2="{ly}" stroke="{c}" stroke-width="2"/>')
        out.append(f'<text x="{W - R + 44}" y="{ly + 4}" fill="#333">FEBio, μ {mu}</text>')
        out.append(f'<circle cx="{W - R + 26}" cy="{ly + 18}" r="5" fill="none" stroke="{c}" stroke-width="2"/>')
        out.append(f'<text x="{W - R + 44}" y="{ly + 22}" fill="#333">reference peak</text>')
    out.append("</svg>")
    sys.stdout.reconfigure(encoding="utf-8")  # the legend uses "μ"; Windows consoles default to cp1252
    print("\n".join(out))


if __name__ == "__main__":
    main()
