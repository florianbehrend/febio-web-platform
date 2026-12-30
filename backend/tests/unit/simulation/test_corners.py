"""Sharp corners of rigid profiles (spec 010, REQ-RN-013, REQ-RN-041, research R4).

Cases ported from ``spikes/042-mesher-idealisation/build_feb.py``.
"""

import math

import pytest

from febio_platform.simulation.internal.corners import (
    SHARP_ANGLE_DEG,
    near_runs,
    reachable_corners,
    round_corners,
    subdivide,
)
from tests.unit.simulation import cases

SEAL = cases.SEAL_OUTLINE.points


def _turns(run: list[tuple[float, float]]) -> list[float]:
    out = []
    for a, b, c in zip(run, run[1:], run[2:], strict=False):
        u = (b[0] - a[0], b[1] - a[1])
        v = (c[0] - b[0], c[1] - b[1])
        out.append(
            abs(math.degrees(math.atan2(u[0] * v[1] - u[1] * v[0], u[0] * v[0] + u[1] * v[1])))
        )
    return out


def test_req_rn_013_reachable_corner_rule() -> None:
    """REQ-RN-013: a corner below 160° in the stretched seal's path is reported."""
    assert SHARP_ANGLE_DEG == 160.0
    housing = cases.HOUSING_OUTLINE.points
    found = reachable_corners(
        "housing", housing, SEAL, seal_offset_mm=0.05, travel_mm=4.0, direction=-1
    )
    # the bore's lower corner (8.4, 1.0) is 90° and lies in the seal's radial band
    assert [(c.part_id, c.r_mm, c.z_mm, c.angle_deg) for c in found] == [
        ("housing", 8.4, 1.0, pytest.approx(90.0))
    ]
    # moving away from the seal: out of reach
    assert (
        reachable_corners("housing", housing, SEAL, seal_offset_mm=0.05, travel_mm=4.0, direction=1)
        == []
    )
    # a bore that opens outside the stretched seal (8.5 + 0.05 mm): out of reach
    wide = [(8.6, 1.0), (8.6, 6.0), (10.0, 6.0), (10.0, 1.0)]
    assert (
        reachable_corners("housing", wide, SEAL, seal_offset_mm=0.05, travel_mm=4.0, direction=-1)
        == []
    )
    # too far ahead for the travel
    assert (
        reachable_corners(
            "housing", housing, SEAL, seal_offset_mm=0.05, travel_mm=0.2, direction=-1
        )
        == []
    )


def test_req_rn_013_lead_in_is_not_sharp() -> None:
    """A 15° lead-in turns by 15°, so its corners are above 160° and are not reported."""
    slope = math.tan(math.radians(15))
    lead_in = [(8.4, 1.0 + 0.4 / slope), (8.4, 6.0), (10.0, 6.0), (10.0, 1.0), (8.8, 1.0)]
    found = reachable_corners("h", lead_in, SEAL, seal_offset_mm=0.05, travel_mm=4.0, direction=-1)
    # the mouth (8.8, 1.0) is sharp but opens outside the seal; the slope's top is gentle
    assert found == []


def test_req_rn_013_independent_of_input_order() -> None:
    housing = list(cases.HOUSING_OUTLINE.points)
    rotated = housing[2:] + housing[:2]
    a = reachable_corners("h", housing, SEAL, seal_offset_mm=0.05, travel_mm=4.0, direction=-1)
    b = reachable_corners("h", rotated, SEAL, seal_offset_mm=0.05, travel_mm=4.0, direction=-1)
    assert a == b


def test_req_rn_041_round_corners_of_a_closed_outline() -> None:
    rounded = round_corners(list(cases.SEAT_OUTLINE.points), 0.1, closed=True)
    assert len(rounded) == 4 * 7
    assert max(_turns([*rounded, *rounded[:2]])) < 180 - SHARP_ANGLE_DEG


def test_req_rn_041_round_corners() -> None:
    """REQ-RN-041: a 0.1 mm radius rounds sharp corners only."""
    run = [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0)]  # one 90° corner
    rounded = round_corners(run, 0.1)
    assert rounded[0] == run[0] and rounded[-1] == run[-1]
    assert len(rounded) > len(run)
    assert max(_turns(rounded)) < 180 - SHARP_ANGLE_DEG
    # every arc point is 0.1 mm from the arc's centre (0.9, 0.1)
    arc = [p for p in rounded if p not in run]
    assert all(math.dist(p, (0.9, 0.1)) == pytest.approx(0.1) for p in arc)
    gentle = [(0.0, 0.0), (1.0, 0.0), (2.0, math.tan(math.radians(15)))]
    assert round_corners(gentle, 0.1) == gentle


def test_req_rn_041_subdivide() -> None:
    """No segment longer than the limit; the end points stay."""
    run = [(0.0, 0.0), (1.0, 0.0), (1.0, 0.07)]
    out = subdivide(run, 0.03)
    assert out[0] == run[0] and out[-1] == run[-1]
    assert max(math.dist(a, b) for a, b in zip(out, out[1:], strict=False)) <= 0.03 + 1e-12
    assert (1.0, 0.0) in out


def test_req_rn_041_subdivide_closed_outline() -> None:
    out = subdivide(list(cases.SEAT_OUTLINE.points), 0.05, closed=True)
    assert out[0] == cases.SEAT_OUTLINE.points[0]
    assert out[-1] != out[0]  # still closed implicitly
    assert max(math.dist(a, b) for a, b in zip(out, out[1:] + out[:1], strict=True)) <= 0.05 + 1e-12


def test_req_rn_003_near_runs() -> None:
    """Only the parts of an outline within reach become rigid surface; the outline is
    subdivided first, so a long straight edge keeps its part near the seal."""
    outline = subdivide(list(cases.SEAT_OUTLINE.points), 0.05, closed=True)
    runs = near_runs(outline, [((8.25, 0.25), 1.0)])
    assert len(runs) == 1
    assert len(runs[0]) > 10
    assert all(math.dist(p, (8.25, 0.25)) <= 1.0 for p in runs[0])
    # the whole outline, when everything is within reach
    assert near_runs(list(cases.SEAL_OUTLINE.points), [((8.25, 0.25), 5.0)]) == [
        [*cases.SEAL_OUTLINE.points, cases.SEAL_OUTLINE.points[0]]
    ]
