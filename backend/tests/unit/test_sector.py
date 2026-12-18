"""Sector vs full3d choice (REQ-ME-013)."""

from unittest.mock import patch
from uuid import uuid4

from febio_platform.simulation_setup.internal.sector import choose_mesh_kind

G = uuid4()


def test_req_me_013_sector_when_all_solids_of_revolution_and_loads_along_axis() -> None:
    with patch(
        "febio_platform.simulation_setup.internal.sector.geometry.analyse_revolution",
        return_value=("y", (0.0, 0.0, 0.0), 0.0),
    ):
        choice = choose_mesh_kind(
            G,
            movements=[(0.0, -4.0, 0.0)],
            forces=[],
            sector_angle_deg=3.0,
        )
    assert choice.kind == "sector"
    assert choice.axis_name == "y"
    assert choice.sector_angle_deg == 3.0
    assert choice.axis_vector == (0.0, 1.0, 0.0)


def test_req_me_013_full3d_when_off_axis_force_or_non_revolution_part() -> None:
    with patch(
        "febio_platform.simulation_setup.internal.sector.geometry.analyse_revolution",
        return_value=None,
    ):
        assert (
            choose_mesh_kind(G, movements=[(0.0, -4.0, 0.0)], forces=[], sector_angle_deg=3.0).kind
            == "full3d"
        )

    with patch(
        "febio_platform.simulation_setup.internal.sector.geometry.analyse_revolution",
        return_value=("y", (0.0, 0.0, 0.0), 0.0),
    ):
        choice = choose_mesh_kind(
            G,
            movements=[(0.0, -4.0, 0.0)],
            forces=[(1.0, 0.0, 0.0)],
            sector_angle_deg=3.0,
        )
    assert choice.kind == "full3d"
