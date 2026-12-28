"""Sector-only meshing choice (REQ-ME-013, REQ-ME-015)."""

from unittest.mock import patch
from uuid import uuid4

import pytest

from febio_platform.simulation_setup.internal.sector import MeshRefusal, choose_mesh_kind

G = uuid4()
BODY = uuid4()


def _ready(
    *,
    is_revolution: bool = True,
    touches_axis: bool = False,
    axis_name: str = "y",
) -> dict[str, object]:
    return {
        "state": "ready",
        "failure_detail": None,
        "analysis_job_id": None,
        "bodies": [
            {
                "body_id": BODY,
                "is_revolution": is_revolution,
                "axis_name": axis_name if is_revolution else None,
                "axis_origin": (0.0, 0.0, 0.0) if is_revolution else None,
                "section_area_mm2": 10.0,
                "section_touches_axis": touches_axis,
            }
        ],
    }


def test_req_me_013_sector_when_all_solids_of_revolution_and_loads_along_axis() -> None:
    with patch(
        "febio_platform.simulation_setup.internal.sector.geometry.get_revolution_analysis",
        return_value=_ready(),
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


def test_req_me_013_refuse_when_part_is_not_revolution_or_axis_not_global() -> None:
    with patch(
        "febio_platform.simulation_setup.internal.sector.geometry.get_revolution_analysis",
        return_value=_ready(is_revolution=False),
    ):
        with pytest.raises(MeshRefusal) as exc:
            choose_mesh_kind(G, movements=[(0.0, -4.0, 0.0)], forces=[], sector_angle_deg=3.0)
    assert exc.value.reason == "not_revolution"
    assert "body of revolution" in str(exc.value).lower()


def test_req_me_013_refuse_when_load_is_sideways() -> None:
    with patch(
        "febio_platform.simulation_setup.internal.sector.geometry.get_revolution_analysis",
        return_value=_ready(),
    ):
        with pytest.raises(MeshRefusal) as exc:
            choose_mesh_kind(
                G,
                movements=[(0.0, -4.0, 0.0)],
                forces=[(1.0, 0.0, 0.0)],
                sector_angle_deg=3.0,
            )
    assert exc.value.reason == "sideways_load"


def test_req_me_013_load_within_1_degree_is_along_axis() -> None:
    with patch(
        "febio_platform.simulation_setup.internal.sector.geometry.get_revolution_analysis",
        return_value=_ready(),
    ):
        choice = choose_mesh_kind(
            G,
            movements=[(0.001, 1.0, 0.0)],
            forces=[],
            sector_angle_deg=3.0,
        )
    assert choice.kind == "sector"


def test_req_me_015_refuse_when_section_touches_axis() -> None:
    with patch(
        "febio_platform.simulation_setup.internal.sector.geometry.get_revolution_analysis",
        return_value=_ready(touches_axis=True),
    ):
        with pytest.raises(MeshRefusal) as exc:
            choose_mesh_kind(G, movements=[(0.0, -4.0, 0.0)], forces=[], sector_angle_deg=3.0)
    assert exc.value.reason == "axis_touch"
    assert str(BODY) in str(exc.value) or "axis" in str(exc.value).lower()
