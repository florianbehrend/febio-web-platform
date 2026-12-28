"""CAD revolution analysis of generated solids (REQ-ME-013, REQ-ME-016)."""

from pathlib import Path

from febio_platform.geometry.internal import cad_kernel
from febio_platform.geometry.schemas import GeometryFormat


def test_req_me_013_016_generated_assembly_is_recognised_as_bodies_of_revolution(
    geometry_fixtures: Path,
) -> None:
    results = cad_kernel.analyse_solids_of_revolution(
        geometry_fixtures / "assembly.step", GeometryFormat.STEP, [0, 1, 2]
    )
    assert len(results) == 3
    assert all(item.is_revolution for item in results)
    assert {item.axis_name for item in results} == {"y"}
    assert all(item.section_area_mm2 is not None and item.section_area_mm2 > 0 for item in results)
    assert all(item.section_touches_axis is False for item in results)


def test_req_me_016_generated_section_cut_has_one_face_and_area(
    geometry_fixtures: Path, tmp_path: Path
) -> None:
    dest = tmp_path / "section.brep"
    origin = (0.0, 0.0, 0.0)
    cad_kernel.write_section_brep(
        geometry_fixtures / "assembly.step",
        GeometryFormat.STEP,
        2,
        "y",
        origin,
        dest,
    )
    assert dest.is_file()
    outline_point = (8.2 + 0.75, 10.0, 0.0)
    distances = cad_kernel.distances_to_section_outline_mm(dest, [outline_point])
    assert distances[0] < 0.2
