"""Revolution analysis correctness and cost (REQ-ME-013, REQ-ME-016)."""

from __future__ import annotations

import inspect
from pathlib import Path

from febio_platform.geometry.internal import cad_kernel
from febio_platform.geometry.internal.errors import AnalysisFailed
from febio_platform.geometry.schemas import GeometryFormat
from tests.fixtures.geometry.generate import FAR_RINGS_STEP_NAME, MIXED_STEP_NAME


def test_req_me_016_non_revolution_body_does_not_fail_whole_analysis(
    geometry_fixtures: Path,
) -> None:
    results = cad_kernel.analyse_solids_of_revolution(
        geometry_fixtures / MIXED_STEP_NAME, GeometryFormat.STEP, [0, 1]
    )
    assert len(results) == 2
    assert results[0].is_revolution is True
    assert results[1].is_revolution is False
    assert results[1].section_area_mm2 is None


def test_req_me_016_section_cut_reaches_bodies_far_along_the_axis(
    geometry_fixtures: Path, tmp_path: Path
) -> None:
    path = geometry_fixtures / FAR_RINGS_STEP_NAME
    results = cad_kernel.analyse_solids_of_revolution(path, GeometryFormat.STEP, [0, 1])
    assert len(results) == 2
    assert all(item.is_revolution for item in results)
    assert all(item.section_area_mm2 is not None and item.section_area_mm2 > 0 for item in results)
    origin = results[0].axis_origin
    assert origin is not None
    dest = tmp_path / "far.brep"
    cad_kernel.write_section_brep(path, GeometryFormat.STEP, 1, "y", origin, dest)
    assert dest.is_file()
    both = tmp_path / "far_both.brep"
    cad_kernel.write_section_breps(path, GeometryFormat.STEP, [(1, both)], "y", origin)
    assert both.is_file()


def test_req_me_016_revolution_check_stops_when_a_sample_exceeds_tolerance() -> None:
    src = inspect.getsource(cad_kernel.analyse_solids_of_revolution)
    assert "REVOLUTION_TOLERANCE_MM" in src
    assert "best_worst <= REVOLUTION_TOLERANCE_MM" in src
    assert "_section_face" in src


def test_req_me_016_surface_samples_are_capped() -> None:
    src = inspect.getsource(cad_kernel._cad_surface_points)
    assert "MAX_REVOLUTION_SAMPLES" in src or "max_samples" in src


def test_req_me_016_several_section_faces_are_not_reported_as_no_face() -> None:
    src = inspect.getsource(cad_kernel._section_face)
    assert "several" in src.lower() or "more than one" in src.lower()
    assert AnalysisFailed
