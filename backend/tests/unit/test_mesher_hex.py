"""Section triangle split → quads → hex8 (REQ-ME-013, ADR-013 / research R2)."""

from febio_platform.simulation_setup.internal import mesher


def _unit_triangle() -> dict:
    return {
        "dim": 2,
        "nodes": [[0.0, 0.0, 0.0], [2.0, 0.0, 0.0], [0.0, 2.0, 0.0]],
        "elements": {"tri3": [[0, 1, 2]]},
    }


def test_req_me_013_trisplit_revolve_all_hex8() -> None:
    quads = mesher._split_triangles_to_quads(_unit_triangle())
    assert set(quads["elements"]) == {"quad4"}
    assert len(quads["elements"]["quad4"]) == 3

    hex_mesh = mesher._revolve_quads_to_hex8(
        quads, sector_angle_deg=3.0, axis=(0.0, 1.0, 0.0), origin=(0.0, 0.0, 0.0)
    )
    assert set(hex_mesh["elements"]) == {"hex8"}
    assert len(hex_mesh["elements"]["hex8"]) == 3
    assert len(hex_mesh["nodes"]) == 2 * len(quads["nodes"])


def test_req_me_013_section_size_rule_uses_twice_max_for_triangles() -> None:
    """Documented R2: triangles at 2× size before split (constant used by mesh_section_to_hex8)."""
    max_size = 0.1
    assert 2.0 * max_size == 0.2
    assert mesher.SECTOR_TRIANGLE_SIZE_FACTORS[0] == 2.0
