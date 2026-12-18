"""Edge-length checks for sector vs full-3D meshes (REQ-ME-005, research R5)."""

from febio_platform.simulation_setup.internal.mesh_stats import max_edge_ok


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


def test_req_me_005_sector_ignores_circumferential_edges() -> None:
    """Outer radius arcs exceed 1.25×0.4; section edges stay under the limit (R5)."""
    mesh = _sector_hex(radius=15.0)
    assert not max_edge_ok(mesh, 0.4)
    assert max_edge_ok(mesh, 0.4, section_plane_only=True)


def test_req_me_005_full3d_checks_all_edges() -> None:
    mesh = _sector_hex(radius=15.0)
    assert not max_edge_ok(mesh, 0.4, section_plane_only=False)
