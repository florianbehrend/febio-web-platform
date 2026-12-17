"""Summarise runs: peak mounting force against the project partner's full-model reference.

    python curve.py runs/*        # one line per run; writes curve.csv into each run directory

Reference peaks (spikes/021-oring-febio/NOTES.md): 3.893 N at mu 0.01, 5.177 N at mu 0.05.
"""

import json
import re
import sys
from pathlib import Path

REFERENCE = {0.01: 3.893, 0.05: 5.177}


def blocks(fn: Path):
    out, t = [], None
    for line in fn.read_text().splitlines():
        if line.startswith("*Time"):
            t = float(line.split("=")[1])
        elif line[:1].isdigit() and t is not None:
            out.append((t, [float(v) for v in line.split(",")]))
    return out


def gap_blocks(fn: Path) -> dict[float, list[list[float]]]:
    """Contact gap of every seal facet, per output time."""
    out: dict[float, list[list[float]]] = {}
    for t, values in blocks(fn) if fn.is_file() else []:
        out.setdefault(t, []).append(values[1:])
    return out


def main() -> None:
    print(f"{'run':34} {'elements':24} {'peak N':>7} {'at mm':>6} {'vs ref':>7} {'gap um':>6} {'end mm':>6} {'steps':>5} "
          f"{'time':>7}  status")
    for d in map(Path, sys.argv[1:]):
        if not (d / "info.json").is_file():
            continue
        info = json.loads((d / "info.json").read_text())
        scale = 360.0 / info["wedge_deg"]
        rows = [(t, abs(info["mover_com_y"] - r[1]), abs(r[2]) * scale) for t, r in blocks(d / "mover_fy.txt")] \
            if (d / "mover_fy.txt").is_file() else []
        (d / "curve.csv").write_text("time,travel_mm,force_N\n" + "".join(f"{t:.5f},{x:.4f},{f:.4f}\n" for t, x, f in rows))
        log = (d / "model.log").read_text(errors="replace") if (d / "model.log").is_file() else ""
        status = "ok" if "N O R M A L   T E R M I N A T I O N" in log else ("FAILED" if "E R R O R" in log else "running?")
        m = re.search(r"Elapsed time\s*:\s*([\d:]+)", log)
        steps = len(re.findall(r"converged at time", log))
        els = ", ".join(f"{n} {k}" for k, n in info["elements"].items())
        # a run that stops early gives a partial curve; its highest force is not the peak (ADR-014)
        if status == "FAILED" and rows:
            status = f"INCOMPLETE, stopped at {rows[-1][1]:.2f} mm"
        if rows:
            t, x, f = max(rows, key=lambda r: r[2])
            ref = REFERENCE.get(info["mu"]) if status == "ok" else None
            dev = f"{(f / ref - 1) * 100:+.1f}%" if ref else ""
            # largest penetration of the seal at the peak (positive contact gap), in micrometres
            gaps = {g_t: max(v[0] for v in vals) for g_t, vals in gap_blocks(d / "gap.txt").items()}
            gap = f"{max(0.0, gaps[min(gaps, key=lambda g_t: abs(g_t - t))]) * 1000:.1f}" if gaps else ""
            print(f"{d.name:34} {els:24} {f:7.3f} {x:6.2f} {dev:>7} {gap:>6} {rows[-1][1]:6.2f} {steps:5} "
                  f"{m.group(1) if m else '':>7}  {status}")
        else:
            print(f"{d.name:34} {els:24} {'':7} {'':6} {'':7} {'':6} {'':6} {steps:5} {'':>7}  {status}")


if __name__ == "__main__":
    main()
