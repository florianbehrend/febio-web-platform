"""Part profiles of the O-ring mounting case, loaded from a local file that is not in git.

The profiles were read from the project partner's CAD model, which is not in the repository,
so they are not either. Write them once to ``model/geometry.json`` (git-ignored), or point the
environment variable ``ORING_GEOMETRY`` at another file. ``checks/extract_profiles.py``
prints the section edges of the CAD solids to take the points from. Format (mm):

    {
      "oring":   {"rc": <centre radius>, "yc": <centre y>, "r": <section radius>},
      "seating": [[r, y], ...],
      "housing": [[r, y], ...],
      "model":   {"seating_com_y": ..., "housing_com_y": ..., "seat_pullback": ...,
                  "ring_to_flank": ..., "spring_ground_travel": ...,
                  "plot_window": [r0, r1, y0, y1]}
    }

Seating and housing are contact profiles in the (r, y) plane, traversed so that the outward
normal (towards the O-ring) is (-dy, dr). The "model" values depend on the geometry: the
rigid bodies' centres of mass, how far the seating starts inward (interference ramp), how far
the O-ring core is moved onto the lower flank, how far the spring ground points move, and the
(r, y) window of the section picture. See "Geometry" and "Steps" in NOTES.md.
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

_MODEL = _DATA["model"]
SEATING_COM_Y: float = float(_MODEL["seating_com_y"])
HOUSING_COM_Y: float = float(_MODEL["housing_com_y"])
SEAT_PULLBACK: float = float(_MODEL["seat_pullback"])
RING_TO_FLANK: float = float(_MODEL["ring_to_flank"])
SPRING_GROUND_TRAVEL: float = float(_MODEL["spring_ground_travel"])
PLOT_WINDOW: tuple[float, float, float, float] = tuple(float(v) for v in _MODEL["plot_window"])  # type: ignore[assignment]
