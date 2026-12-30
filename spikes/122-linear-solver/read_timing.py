"""Print one table row per run directory of solver spike 3 (#122).

    python3 read_timing.py runs/<name> [...]

Reads FEBio's log (model.log) and the output of GNU time (stdout.txt). A run that was
stopped by the time limit has no timing summary; its counts are then taken from the last
converged step in the log and the row is marked "stopped".
"""

from __future__ import annotations

import re
import sys
from pathlib import Path


def last(pattern: str, text: str) -> str | None:
    found = re.findall(pattern, text)
    return found[-1] if found else None


def row(run: Path) -> str:
    log = (run / "model.log").read_text(errors="replace") if (run / "model.log").exists() else ""
    out = (run / "stdout.txt").read_text(errors="replace") if (run / "stdout.txt").exists() else ""
    equations = last(r"Nr of equations \.+ : (\d+)", log)
    solver = last(r"Default linear solver \.+ : (\S+)", log)
    done = "N O R M A L   T E R M I N A T I O N" in log
    # Each step of the model prints its own summary and the last summary is the total.
    steps = int(last(r"Number of time steps completed \.+ : (\d+)", log) or 0)
    reforms = int(last(r"Total number of stiffness reformations \.+ : (\d+)", log) or 0)
    if not done:
        steps = len(re.findall(r"------- converged at time", log))
        reforms = len(re.findall(r"^Reforming stiffness matrix", log, flags=re.M))
    linear = last(r"time in linear solver \.+ : \S+ \(([\d.e+-]+) sec\)", log)
    total = last(r"Total elapsed time \.+ : \S+ \(([\d.e+-]+) sec\)", log)
    wall = last(r"Elapsed \(wall clock\) time[^\n]*: ([\d:.]+)", out)
    rss = last(r"Maximum resident set size \(kbytes\): (\d+)", out)
    time_reached = last(r"converged at time : ([\d.e+-]+)", log)
    per_solve = f"{1000 * float(linear) / reforms:.1f}" if linear and reforms else "-"
    return (
        f"{run.name:28s} {solver or '-':10s} eq {equations or '-':>6s}  "
        f"{'finished' if done else 'stopped':8s} t={time_reached or '-':>6s}  steps {steps:4d}  "
        f"reforms {reforms:5d}  linear {linear or '-':>8s} s  total {total or '-':>8s} s  "
        f"wall {wall or '-':>9s}  ms/reform {per_solve:>7s}  "
        f"peak {int(rss) // 1024 if rss else 0:5d} MB"
    )


if __name__ == "__main__":
    for arg in sys.argv[1:]:
        print(row(Path(arg)))
