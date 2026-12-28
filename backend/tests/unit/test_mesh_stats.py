"""Edge-length, volume, quality and outline checks for sector meshes (REQ-ME-005, 007, 021, 031)."""

import pytest

from febio_platform.simulation_setup.internal.mesh_stats import (
    _element_volume,
    has_nonpositive_volume,
    max_edge_ok,
    total_volume,
)


def _sector_hex(*, radius: float, angle_deg: float = 3.0) -> dict:
    """One hex from a section edge of length 0.4 revolved by ``angle_deg`` at ``radius``."""
    import math

    angle = math.radians(angle_deg)
    # Bottom quad in the section plane (edges ≤ 0.4); pillars are the long arcs.
    nodes0 = [
        [radius, 0.0, 0.0],
        [radius + 0.4, 0.0, 0.0],
        [radius + 0.4, 0.4, 0.0],
        [radius, 0.4, 0.0],
    ]
    nodes1 = [
        [radius * math.cos(angle), 0.0, radius * math.sin(angle)],
        [(radius + 0.4) * math.cos(angle), 0.0, (radius + 0.4) * math.sin(angle)],
        [(radius + 0.4) * math.cos(angle), 0.4, (radius + 0.4) * math.sin(angle)],
        [radius * math.cos(angle), 0.4, radius * math.sin(angle)],
    ]
    return {"dim": 3, "nodes": nodes0 + nodes1, "elements": {"hex8": [[0, 1, 2, 3, 4, 5, 6, 7]]}}


def _unit_cube_hex8() -> list[list[float]]:
    """Unit cube [0,1]^3 in right-handed hex8 order (bottom 0-1-2-3, top 4-5-6-7)."""
    return [
        [0.0, 0.0, 0.0],
        [1.0, 0.0, 0.0],
        [1.0, 1.0, 0.0],
        [0.0, 1.0, 0.0],
        [0.0, 0.0, 1.0],
        [1.0, 0.0, 1.0],
        [1.0, 1.0, 1.0],
        [0.0, 1.0, 1.0],
    ]


def test_req_me_005_sector_ignores_circumferential_edges() -> None:
    """Outer radius arcs exceed 1.25×0.4; section edges stay under the limit (R5)."""
    mesh = _sector_hex(radius=15.0)
    assert not max_edge_ok(mesh, 0.4)
    assert max_edge_ok(mesh, 0.4, section_plane_only=True)


def test_req_me_005_sector_path_checks_section_plane_edges_only() -> None:
    mesh = _sector_hex(radius=15.0)
    assert not max_edge_ok(mesh, 0.4, section_plane_only=False)
    assert max_edge_ok(mesh, 0.4, section_plane_only=True)


def test_req_me_021_hex8_volume_is_signed() -> None:
    """Signed hex8 volume: unit cube → 1.0; reversed node order → -1.0."""
    pts = _unit_cube_hex8()
    assert _element_volume("hex8", pts) == 1.0
    reversed_bottom = [pts[i] for i in (0, 3, 2, 1, 4, 7, 6, 5)]
    assert _element_volume("hex8", reversed_bottom) == -1.0


def test_req_me_031_hex8_quality_is_scaled_jacobian() -> None:
    from febio_platform.simulation_setup.internal.mesh_stats import quality_summary

    mesh = {"dim": 3, "nodes": _unit_cube_hex8(), "elements": {"hex8": [[0, 1, 2, 3, 4, 5, 6, 7]]}}
    qmin, qmean, below = quality_summary(mesh, threshold=0.3)
    assert qmin == pytest.approx(1.0, abs=1e-6)
    assert qmean == pytest.approx(1.0, abs=1e-6)
    assert below == 0


def test_req_me_031_skewed_hex_quality_drops_below_threshold() -> None:
    """A sheared hex has positive volume but scaled Jacobian below 0.3 (REQ-ME-031, 032)."""
    from febio_platform.simulation_setup.internal.mesh_stats import quality_summary

    skewed = [list(point) for point in _unit_cube_hex8()]
    for index in (4, 5, 6, 7):
        skewed[index][0] += 3.2
    mesh = {"dim": 3, "nodes": skewed, "elements": {"hex8": [[0, 1, 2, 3, 4, 5, 6, 7]]}}
    assert _element_volume("hex8", skewed) > 0
    qmin, _qmean, below = quality_summary(mesh, threshold=0.3)
    assert qmin < 0.3
    assert below == 1


def test_req_me_007_section_outline_nodes_within_0_001_mm() -> None:
    from febio_platform.simulation_setup.internal.mesh_stats import outline_nodes_within

    outline = [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]
    on_outline = [(0.0, 0.5), (0.5, 0.0), (1.0, 0.5)]
    assert outline_nodes_within(on_outline, outline, 0.001)
    assert not outline_nodes_within([(0.0, 0.5), (0.01, 0.5)], outline, 0.001)


def test_req_me_021_nonpositive_volume_detected() -> None:
    """One inverted hex8 makes has_nonpositive_volume True (REQ-ME-021)."""
    pts = _unit_cube_hex8()
    inverted = [pts[i] for i in (0, 3, 2, 1, 4, 7, 6, 5)]
    mesh = {"dim": 3, "nodes": inverted, "elements": {"hex8": [[0, 1, 2, 3, 4, 5, 6, 7]]}}
    assert has_nonpositive_volume(mesh) is True
    assert total_volume(mesh) == -1.0


def test_req_me_021_inverted_corner_with_positive_volume_detected() -> None:
    """A hex8 can have a positive total volume and still be inverted at a corner."""
    pts = [list(p) for p in _unit_cube_hex8()]
    for index in (2, 6):  # pull one edge of the cube past the opposite diagonal
        pts[index][0], pts[index][1] = 0.4, 0.4
    mesh = {"dim": 3, "nodes": pts, "elements": {"hex8": [[0, 1, 2, 3, 4, 5, 6, 7]]}}
    assert total_volume(mesh) > 0
    assert has_nonpositive_volume(mesh) is True
