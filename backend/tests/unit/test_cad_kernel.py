"""US1 reading CAD files with the kernel (REQ-SI-015, REQ-SI-016, REQ-SI-028, SC-002).

The first group uses files generated for the test session. The second group checks the
models Freudenberg provided and is skipped where they are not available
(tests/fixtures/geometry/README.md).
"""

from pathlib import Path

import pytest

from febio_platform.geometry.internal import cad_kernel
from febio_platform.geometry.internal.cad_kernel import KernelBody, read_bodies
from febio_platform.geometry.internal.errors import (
    DegeneratePartError,
    NoSolidsError,
    OpenSurfacesError,
    UnreadableFileError,
)
from febio_platform.geometry.schemas import GeometryFormat
from tests.conftest import reference_model
from tests.fixtures.geometry.generate import EXPECTED_BODIES


def _extents(body: KernelBody) -> tuple[float, float, float]:
    return (
        body.bbox_max[0] - body.bbox_min[0],
        body.bbox_max[1] - body.bbox_min[1],
        body.bbox_max[2] - body.bbox_min[2],
    )


def _assert_displayable(bodies: list[KernelBody]) -> None:
    for body in bodies:
        vertex_count = len(body.positions) // 3
        assert vertex_count > 0 and len(body.positions) % 3 == 0
        assert len(body.normals) == len(body.positions)
        assert len(body.indices) > 0 and len(body.indices) % 3 == 0
        assert 0 <= min(body.indices) and max(body.indices) < vertex_count
        for i in range(0, len(body.normals), 3):
            length = sum(component**2 for component in body.normals[i : i + 3]) ** 0.5
            assert length == pytest.approx(1.0, abs=1e-4)
        # The mesh stays inside the part's bounding box (plus the meshing tolerance).
        for axis in range(3):
            values = body.positions[axis::3]
            assert min(values) >= body.bbox_min[axis] - 0.05
            assert max(values) <= body.bbox_max[axis] + 0.05


def _outward_volume(body: KernelBody) -> float:
    """Signed volume of the triangle mesh; positive when triangles face outwards."""
    p, total = body.positions, 0.0
    for t in range(0, len(body.indices), 3):
        a, b, c = (body.indices[t + k] * 3 for k in range(3))
        total += (
            p[a] * (p[b + 1] * p[c + 2] - p[b + 2] * p[c + 1])
            - p[a + 1] * (p[b] * p[c + 2] - p[b + 2] * p[c])
            + p[a + 2] * (p[b] * p[c + 1] - p[b + 1] * p[c])
        )
    return total / 6


def test_req_si_015_step_gives_one_body_per_solid(geometry_fixtures: Path) -> None:
    bodies = read_bodies(geometry_fixtures / "assembly.step", GeometryFormat.STEP)
    assert len(bodies) == 3
    for body, expected in zip(bodies, EXPECTED_BODIES, strict=True):
        assert body.source_name == expected.source_name
        assert body.volume_mm3 == pytest.approx(expected.volume_mm3, rel=0.01)
        assert _extents(body) == pytest.approx(expected.extents, abs=0.01)
    _assert_displayable(bodies)


def test_req_si_024_triangles_face_outwards(geometry_fixtures: Path) -> None:
    for name, fmt in (
        ("assembly.step", GeometryFormat.STEP),
        ("assembly.iges", GeometryFormat.IGES),
    ):
        for body in read_bodies(geometry_fixtures / name, fmt):
            # A coarse mesh of a round part is a little smaller than the part itself.
            assert _outward_volume(body) == pytest.approx(body.volume_mm3, rel=0.05)


def test_req_si_015_iges_surfaces_are_sewn_into_parts(geometry_fixtures: Path) -> None:
    bodies = read_bodies(geometry_fixtures / "assembly.iges", GeometryFormat.IGES)
    assert len(bodies) == 3
    assert sorted(round(b.volume_mm3, 0) for b in bodies) == sorted(
        round(e.volume_mm3, 0) for e in EXPECTED_BODIES
    )
    assert all(body.source_name is None for body in bodies)
    _assert_displayable(bodies)


def test_req_si_028_open_surfaces_fail_the_whole_import(geometry_fixtures: Path) -> None:
    with pytest.raises(OpenSurfacesError) as exc:
        read_bodies(geometry_fixtures / "open_surfaces.igs", GeometryFormat.IGES)
    assert "closed" in str(exc.value)
    assert exc.value.reason == "open_surfaces"


def test_req_si_016_content_that_is_not_cad_is_unreadable(geometry_fixtures: Path) -> None:
    with pytest.raises(UnreadableFileError) as exc:
        read_bodies(geometry_fixtures / "not_step_content.stp", GeometryFormat.STEP)
    assert "STEP" in str(exc.value)
    assert exc.value.reason == "unreadable"


def test_req_si_016_truncated_step_is_unreadable(geometry_fixtures: Path, tmp_path: Path) -> None:
    data = (geometry_fixtures / "assembly.step").read_bytes()
    broken = tmp_path / "source"
    broken.write_bytes(data[: len(data) // 3])
    with pytest.raises(UnreadableFileError):
        read_bodies(broken, GeometryFormat.STEP)


def test_req_si_016_file_without_any_surface_has_no_parts(geometry_fixtures: Path) -> None:
    with pytest.raises(NoSolidsError) as exc:
        read_bodies(geometry_fixtures / "wire_only.step", GeometryFormat.STEP)
    assert "solid" in str(exc.value)
    assert exc.value.reason == "no_solids"


@pytest.mark.parametrize(
    ("filename", "fmt"),
    [
        # A single flat face.
        ("face_only.step", GeometryFormat.STEP),
        # One part with a face missing: no closed part at all in the file.
        ("single_part_open.igs", GeometryFormat.IGES),
        # Two solids and a third part whose surfaces do not close: no part may be lost.
        ("solids_and_open_surfaces.step", GeometryFormat.STEP),
    ],
)
def test_req_si_028_surfaces_outside_a_closed_part_fail_the_whole_import(
    geometry_fixtures: Path, filename: str, fmt: GeometryFormat
) -> None:
    with pytest.raises(OpenSurfacesError) as exc:
        read_bodies(geometry_fixtures / filename, fmt)
    assert "do not form a closed part" in str(exc.value)
    assert exc.value.reason == "open_surfaces"


def test_req_si_028_closed_surfaces_next_to_solids_become_a_part(geometry_fixtures: Path) -> None:
    bodies = read_bodies(geometry_fixtures / "solids_and_closed_surfaces.step", GeometryFormat.STEP)
    assert len(bodies) == 3
    assert sorted(round(b.volume_mm3, 0) for b in bodies) == sorted(
        round(e.volume_mm3, 0) for e in EXPECTED_BODIES
    )
    _assert_displayable(bodies)
    assert all(_outward_volume(body) > 0 for body in bodies)


def test_req_si_016_part_without_volume_is_named_as_such(
    geometry_fixtures: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(cad_kernel, "_volume", lambda shape: 0.0)
    with pytest.raises(DegeneratePartError) as exc:
        read_bodies(geometry_fixtures / "assembly.step", GeometryFormat.STEP)
    assert "no volume" in str(exc.value)
    assert "no solid parts" not in str(exc.value)
    assert exc.value.reason == "degenerate_part"


def test_req_si_024_mirrored_placement_keeps_triangles_facing_outwards() -> None:
    """A part placed by a mirroring transformation must not come out inside-out."""
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
    from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt, gp_Trsf
    from OCP.TopLoc import TopLoc_Location

    mirror = gp_Trsf()
    mirror.SetMirror(gp_Ax2(gp_Pnt(0.0, 0.0, 0.0), gp_Dir(1.0, 0.0, 0.0)))
    assert mirror.IsNegative()
    box = BRepPrimAPI_MakeBox(gp_Pnt(1.0, 0.0, 0.0), 2.0, 3.0, 4.0).Shape()
    mirrored = box.Moved(TopLoc_Location(mirror), False)

    solid, volume = cad_kernel._outward(mirrored)
    positions, normals, indices = cad_kernel._triangulate(solid, 0.01)
    body = KernelBody(None, (-3.0, 0.0, 0.0), (-1.0, 3.0, 4.0), volume, positions, normals, indices)
    assert volume == pytest.approx(24.0)
    assert min(positions[0::3]) == pytest.approx(-3.0) and max(positions[0::3]) == pytest.approx(
        -1.0
    )
    assert _outward_volume(body) == pytest.approx(24.0, rel=1e-6)


# --------------------------------------------------------------- provided models (SC-002)


def test_sc_002_provided_oring_assembly_step() -> None:
    bodies = read_bodies(reference_model("CAD_oring_assembly.step"), GeometryFormat.STEP)
    assert [round(b.volume_mm3, 1) for b in bodies] == pytest.approx([579.7, 775.0, 91.0], rel=0.01)
    expected = [(21.84, 4.48, 21.84), (17.29, 4.00, 17.29), (17.90, 1.50, 17.90)]
    for body, extents in zip(bodies, expected, strict=True):
        assert _extents(body) == pytest.approx(extents, abs=0.01)
    assert [b.source_name for b in bodies] == ["Assembly", "Assembly.2", "Assembly.3"]
    _assert_displayable(bodies)


def test_sc_002_provided_circular_model_step() -> None:
    bodies = read_bodies(reference_model("3D-Model-circular.stp"), GeometryFormat.STEP)
    assert len(bodies) == 3
    _assert_displayable(bodies)


def test_sc_002_provided_oring_assembly_iges() -> None:
    bodies = read_bodies(reference_model("CAD_oring_assembly.iges"), GeometryFormat.IGES)
    assert len(bodies) == 3
    assert all(body.volume_mm3 > 0 for body in bodies)
    _assert_displayable(bodies)


def test_sc_002_provided_circular_model_iges_has_open_surfaces() -> None:
    with pytest.raises(OpenSurfacesError):
        read_bodies(reference_model("3D-Model-circular.igs"), GeometryFormat.IGES)


def test_sc_002_provided_file_with_step_name_but_other_content() -> None:
    with pytest.raises(UnreadableFileError):
        read_bodies(reference_model("CAD_oring_assembly.stp"), GeometryFormat.STEP)
