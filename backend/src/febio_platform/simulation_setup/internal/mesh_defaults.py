"""Smallest and default maximum mesh size of a part (REQ-SI-070, REQ-SI-072, research R14)."""

from collections.abc import Sequence
from math import floor, log10

#: No maximum mesh size may be smaller, entered or default (REQ-SI-072).
MIN_MESH_SIZE_MM = 0.01


def default_max_mesh_size(extents: Sequence[float]) -> float:
    """A tenth of the smallest bounding-box extent, 2 significant digits, at least 0.01 mm."""
    value = min(extents) / 10
    if value <= MIN_MESH_SIZE_MM:
        return MIN_MESH_SIZE_MM
    digits = 1 - floor(log10(value))
    return max(round(value, digits), MIN_MESH_SIZE_MM)
