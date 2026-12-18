"""Fingerprint of mesh inputs (REQ-ME-050, REQ-ME-052)."""

from uuid import UUID

from febio_platform.simulation_setup.internal.mesh_state import build_fingerprint

G = UUID(int=1)
P1 = UUID(int=2)
P2 = UUID(int=3)


def test_req_me_050_fingerprint_includes_geometry_parts_sizes_kind_axis() -> None:
    fp = build_fingerprint(
        geometry_id=G,
        parts=[(P1, 0.1), (P2, 1.0)],
        sector_angle_deg=3.0,
        kind="sector",
        axis_name="y",
        movement_dirs=[(0.0, -4.0, 0.0)],
        force_dirs=[],
    )
    assert fp["geometry_id"] == str(G)
    assert fp["parts"] == [
        {"part_id": str(P1), "max_mesh_size_mm": 0.1},
        {"part_id": str(P2), "max_mesh_size_mm": 1.0},
    ]
    assert fp["kind"] == "sector"
    assert fp["axis_name"] == "y"
    assert fp["sector_angle_deg"] == 3.0
    assert fp["movement_dirs"] == [[0.0, -4.0, 0.0]]


def test_req_me_052_fingerprint_ignores_friction_material_names_fixation() -> None:
    """Only REQ-ME-050 fields are present — no friction, materials or names."""
    fp = build_fingerprint(
        geometry_id=G,
        parts=[(P1, 0.4)],
        sector_angle_deg=3.0,
        kind="full3d",
        axis_name=None,
        movement_dirs=[],
        force_dirs=[],
    )
    assert "friction" not in fp
    assert "material" not in fp
    assert "name" not in fp
    assert "fixation" not in fp
