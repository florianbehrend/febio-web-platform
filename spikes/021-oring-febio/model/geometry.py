"""Part profiles of the O-ring mounting case, loaded from a local file that is not in git.

The profiles were read from the project partner's CAD model, which is not in the repository,
so they are not either. Write them once to ``model/geometry.json`` (git-ignored), or point the
environment variable ``ORING_GEOMETRY`` at another file. ``checks/extract_profiles.py``
prints the section edges of the CAD solids to take the points from. Format (mm):

    {
      "oring":   {"rc": <centre radius>, "yc": <centre y>, "r": <section radius>},
      "seating": [[r, y], ...],
      "housing": [[r, y], ...]
    }

Seating and housing are contact profiles in the (r, y) plane, traversed so that the outward
normal (towards the O-ring) is (-dy, dr). See "Geometry" in NOTES.md.
"""

import json
import os
from pathlib import Path

PATH = Path(os.environ.get("ORING_GEOMETRY", Path(__file__).with_name("geometry.json")))

if not PATH.is_file():
    raise SystemExit(
        f"{PATH} not found. The part profiles are not in the repository; "
        "see 'Geometry' in spikes/021-oring-febio/NOTES.md."
    )

_DATA = json.loads(PATH.read_text())

ORING_RC: float = float(_DATA["oring"]["rc"])
ORING_YC: float = float(_DATA["oring"]["yc"])
ORING_R: float = float(_DATA["oring"]["r"])
SEATING: list[tuple[float, float]] = [(float(r), float(y)) for r, y in _DATA["seating"]]
HOUSING: list[tuple[float, float]] = [(float(r), float(y)) for r, y in _DATA["housing"]]
