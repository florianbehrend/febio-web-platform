"""Corners of rigid profiles: the reachable-corner rule, rounding and subdivision.

Ported from ``spikes/042-mesher-idealisation/build_feb.py`` (#117, research R4). Profiles are
``(r, z)`` polylines of ``geometry.Outline``: clockwise, so a convex corner turns right.

The rule (REQ-RN-013): a corner of a moving rigid part is sharp when the angle between its
two profile segments, inside the part, is below 160° (it turns by more than 20°). It is
reachable when it lies strictly inside the radial band of the seal stretched over its seat
and ahead of the seal within the travel plus the seal's size. No tolerance is added: the
reference assembly's lead-in opens 3 µm outside the band (spike 2), and the second example
model's corner lies 0.130 mm inside it.
"""

from __future__ import annotations

import math
from collections.abc import Sequence

from febio_platform.simulation.schemas import SharpCorner

Point = tuple[float, float]

#: Corners with a smaller angle between their segments are sharp (research R4).
SHARP_ANGLE_DEG = 160.0
_TURN = math.radians(180.0 - SHARP_ANGLE_DEG)
#: Points of an arc that rounds a corner.
ARC_STEPS = 6
#: A corner is left as it is if its arc would use more than this share of a segment.
MAX_ARC_SHARE = 0.45


def _turn(a: Point, b: Point, c: Point) -> float:
    """Signed turn at ``b`` (radians); negative is a right turn."""
    u = (b[0] - a[0], b[1] - a[1])
    v = (c[0] - b[0], c[1] - b[1])
    return math.atan2(u[0] * v[1] - u[1] * v[0], u[0] * v[0] + u[1] * v[1])


def _corners(points: Sequence[Point]) -> list[tuple[Point, Point, Point]]:
    n = len(points)
    return [(points[i - 1], points[i], points[(i + 1) % n]) for i in range(n)]


def reachable_corners(
    part_id: str,
    outline: Sequence[Point],
    seal_outline: Sequence[Point],
    *,
    seal_offset_mm: float,
    travel_mm: float,
    direction: int,
) -> list[SharpCorner]:
    """Sharp convex corners of a moving part's ``outline`` that land on the seal.

    ``seal_offset_mm`` is the radial stretch of the seal over its seat (its interference),
    ``direction`` the sign of the part's travel along the axis. Sorted by position, so the
    result does not depend on where the outline starts.
    """
    r_low = min(p[0] for p in seal_outline) + seal_offset_mm
    r_high = max(p[0] for p in seal_outline) + seal_offset_mm
    z_mid = (min(p[1] for p in seal_outline) + max(p[1] for p in seal_outline)) / 2
    size = max(math.dist(p, ((r_low + r_high) / 2 - seal_offset_mm, z_mid)) for p in seal_outline)
    found = []
    for a, b, c in _corners(outline):
        turn = _turn(a, b, c)
        inside_band = r_low < b[0] < r_high
        ahead = (z_mid - b[1]) * direction
        if turn < -_TURN and inside_band and 0 < ahead < travel_mm + size:
            found.append(
                SharpCorner(
                    part_id=part_id,
                    r_mm=b[0],
                    z_mm=b[1],
                    angle_deg=180.0 - math.degrees(-turn),
                )
            )
    return sorted(found, key=lambda c: (c.r_mm, c.z_mm))


def round_corners(points: Sequence[Point], radius: float, *, closed: bool = False) -> list[Point]:
    """Replace sharp corners (convex or concave) by arcs of ``radius``.

    A rigid profile with a sharp corner can stop the solver where the seal first touches it
    (#117). An open polyline keeps its end points.
    """
    points = list(points)
    if radius <= 0 or len(points) < 3:
        return points
    triples = (
        _corners(points) if closed else list(zip(points, points[1:], points[2:], strict=False))
    )
    out: list[Point] = [] if closed else [points[0]]
    for a, b, c in triples:
        u = (b[0] - a[0], b[1] - a[1])
        v = (c[0] - b[0], c[1] - b[1])
        lu, lv = math.hypot(*u), math.hypot(*v)
        turn = _turn(a, b, c)
        cut = radius * math.tan(abs(turn) / 2)
        if abs(turn) <= _TURN or cut > MAX_ARC_SHARE * min(lu, lv):
            out.append(b)
            continue
        start = (b[0] - u[0] / lu * cut, b[1] - u[1] / lu * cut)
        side = 1.0 if turn > 0 else -1.0
        centre = (start[0] - side * u[1] / lu * radius, start[1] + side * u[0] / lu * radius)
        angle = math.atan2(start[1] - centre[1], start[0] - centre[0])
        out += [
            (
                centre[0] + radius * math.cos(angle + turn * k / ARC_STEPS),
                centre[1] + radius * math.sin(angle + turn * k / ARC_STEPS),
            )
            for k in range(ARC_STEPS + 1)
        ]
    if not closed:
        out.append(points[-1])
    return out


def subdivide(points: Sequence[Point], max_length: float, *, closed: bool = False) -> list[Point]:
    """Split segments so none is longer than ``max_length``; original points stay."""
    points = list(points)
    ends = points[1:] + points[:1] if closed else points[1:]
    pairs = zip(points, ends, strict=False)  # open: one pair fewer than points
    out = [points[0]]
    for (r0, z0), (r1, z1) in pairs:
        n = max(1, math.ceil(math.hypot(r1 - r0, z1 - z0) / max_length - 1e-9))
        out += [(r0 + (r1 - r0) * k / n, z0 + (z1 - z0) * k / n) for k in range(1, n + 1)]
    if closed:
        out.pop()  # the first point again
    return out


def near_runs(outline: Sequence[Point], reach: Sequence[tuple[Point, float]]) -> list[list[Point]]:
    """The parts of a closed outline within reach, as open polylines.

    ``reach`` lists ``(centre, distance)`` pairs; a point is kept when it is within the
    distance of any centre and off the axis. The whole outline comes back closed (its first
    point repeated) when every point is kept.
    """
    points = list(outline)
    n = len(points)
    keep = [
        p[0] > 1e-6 and any(math.dist(p, centre) <= distance for centre, distance in reach)
        for p in points
    ]
    if all(keep):
        return [[*points, points[0]]]
    if not any(keep):
        return []
    start = next(i for i in range(n) if keep[i] and not keep[i - 1])
    runs: list[list[Point]] = []
    run: list[Point] = []
    for k in range(n + 1):
        i = (start + k) % n
        if keep[i] and k < n:
            run.append(points[i])
        elif run:
            if len(run) > 1:
                runs.append(run)
            run = []
    return runs
