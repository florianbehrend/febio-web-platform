"""Fingerprint of mesh inputs (REQ-ME-050, REQ-ME-052)."""

from uuid import UUID

from febio_platform.simulation_setup.internal.mesh_state import build_fingerprint

G = UUID(int=1)
P1 = UUID(int=2)
P2 = UUID(int=3)


def test_req_me_050_fingerprint_includes_geometry_parts_sizes_sector_axis_and_loads_along_axis() -> (  # noqa: E501
    None
):
    fp = build_fingerprint(
        geometry_id=G,
        parts=[(P1, 0.1), (P2, 1.0)],
        sector_angle_deg=3.0,
        kind="sector",
        axis_name="y",
        loads_along_axis=True,
        axis_origin=(0.0, 0.0, 0.0),
    )
    assert fp["geometry_id"] == str(G)
    assert fp["parts"] == [
        {"part_id": str(P1), "max_mesh_size_mm": 0.1},
        {"part_id": str(P2), "max_mesh_size_mm": 1.0},
    ]
    assert fp["kind"] == "sector"
    assert fp["axis_name"] == "y"
    assert fp["axis_origin"] == [0.0, 0.0, 0.0]
    assert fp["sector_angle_deg"] == 3.0
    assert fp["loads_along_axis"] is True
    assert "movement_dirs" not in fp
    assert "force_dirs" not in fp


def test_req_me_052_fingerprint_ignores_friction_material_names_fixation_and_raw_load_directions() -> (  # noqa: E501
    None
):
    """Only REQ-ME-050 fields are present — no friction, materials, names or raw directions."""
    fp = build_fingerprint(
        geometry_id=G,
        parts=[(P1, 0.4)],
        sector_angle_deg=3.0,
        kind="sector",
        axis_name="y",
        loads_along_axis=True,
        axis_origin=(0.0, 0.0, 0.0),
    )
    assert "friction" not in fp
    assert "material" not in fp
    assert "name" not in fp
    assert "fixation" not in fp
    assert "movement_dirs" not in fp
    assert "force_dirs" not in fp


def test_req_me_052_fingerprint_treats_load_within_1_degree_as_along_axis() -> None:
    from febio_platform.simulation_setup.internal.sector import loads_are_along_axis

    assert loads_are_along_axis("y", movements=[(0.001, 1.0, 0.0)], forces=[]) is True
    first = build_fingerprint(
        geometry_id=G,
        parts=[(P1, 0.1)],
        sector_angle_deg=3.0,
        kind="sector",
        axis_name="y",
        loads_along_axis=loads_are_along_axis("y", [(0.0, 1.0, 0.0)], []),
        axis_origin=(0.0, 0.0, 0.0),
    )
    second = build_fingerprint(
        geometry_id=G,
        parts=[(P1, 0.1)],
        sector_angle_deg=3.0,
        kind="sector",
        axis_name="y",
        loads_along_axis=loads_are_along_axis("y", [(0.001, 1.0, 0.0)], []),
        axis_origin=(0.0, 0.0, 0.0),
    )
    assert first == second
    assert first["loads_along_axis"] is True
    sideways = loads_are_along_axis("y", movements=[(1.0, 0.0, 0.0)], forces=[])
    assert sideways is False
