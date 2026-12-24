"""Section triangle split → quads → hex8 (REQ-ME-013, ADR-013 / research R2)."""

from __future__ import annotations

import math

import pytest

from febio_platform.simulation_setup.internal import mesher
from febio_platform.simulation_setup.internal.mesh_stats import element_volumes, total_volume


def _unit_triangle() -> dict:
    return {
        "dim": 2,
        "nodes": [[0.0, 0.0, 0.0], [2.0, 0.0, 0.0], [0.0, 2.0, 0.0]],
        "elements": {"tri3": [[0, 1, 2]]},
    }


def _section_quad(*, axis: tuple[float, float, float]) -> dict:
    """Unit-square section in a plane containing ``axis`` (area 1), offset from the origin."""
    ax, ay, az = axis
    # Radial direction in the section plane, perpendicular to the axis.
    if abs(ay) < 0.9:
        radial = (0.0, 1.0, 0.0)
    else:
        radial = (1.0, 0.0, 0.0)
    # Orthonormalise radial against axis.
    r_dot = radial[0] * ax + radial[1] * ay + radial[2] * az
    radial = (radial[0] - r_dot * ax, radial[1] - r_dot * ay, radial[2] - r_dot * az)
    rlen = math.sqrt(sum(c * c for c in radial))
    radial = (radial[0] / rlen, radial[1] / rlen, radial[2] / rlen)
    r0, r1 = 1.0, 2.0
    a0, a1 = 0.0, 1.0
    corners = [
        [r0 * radial[0] + a0 * ax, r0 * radial[1] + a0 * ay, r0 * radial[2] + a0 * az],
        [r1 * radial[0] + a0 * ax, r1 * radial[1] + a0 * ay, r1 * radial[2] + a0 * az],
        [r1 * radial[0] + a1 * ax, r1 * radial[1] + a1 * ay, r1 * radial[2] + a1 * az],
        [r0 * radial[0] + a1 * ax, r0 * radial[1] + a1 * ay, r0 * radial[2] + a1 * az],
    ]
    return {"dim": 2, "nodes": corners, "elements": {"quad4": [[0, 1, 2, 3]]}}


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


def test_req_me_013_rodrigues_rotation_about_y() -> None:
    """Rodrigues cross-product z-term must use px (not pz); else y-axis sectors collapse."""
    rotated = mesher._rotate([1.0, 0.0, 0.0], (0.0, 0.0, 0.0), (0.0, 1.0, 0.0), math.pi / 2)
    assert rotated[0] == pytest.approx(0.0, abs=1e-9)
    assert rotated[1] == pytest.approx(0.0, abs=1e-9)
    assert rotated[2] == pytest.approx(-1.0, abs=1e-9)


def test_req_me_013_generated_section_meshes_to_hex8(geometry_fixtures, tmp_path) -> None:  # type: ignore[no-untyped-def]
    pytest.importorskip("netgen")
    from febio_platform.geometry.internal import cad_kernel
    from febio_platform.geometry.schemas import GeometryFormat

    dest = tmp_path / "oring-section.brep"
    cad_kernel.write_section_brep(
        geometry_fixtures / "assembly.step",
        GeometryFormat.STEP,
        2,
        "y",
        (0.0, 0.0, 0.0),
        dest,
    )
    mesh = mesher.mesh_section_to_hex8(dest, 0.4, 3.0, (0.0, 1.0, 0.0), (0.0, 0.0, 0.0))
    assert set(mesh["elements"]) == {"hex8"}
    assert mesh["elements"]["hex8"]
    assert all(v > 0 for v in element_volumes(mesh))


def test_req_me_013_sector_hex8_positive_for_x_y_z_axes() -> None:
    """Revolve a unit-area quad about each axis; all hex8 volumes > 0 and within 1% of expected."""
    angle_deg = 3.0
    angle = math.radians(angle_deg)
    area = 1.0
    r_mean = 1.5
    expected = area * r_mean * angle
    origin = (0.0, 0.0, 0.0)
    for axis in ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)):
        section = _section_quad(axis=axis)
        hex_mesh = mesher._revolve_quads_to_hex8(
            section, sector_angle_deg=angle_deg, axis=axis, origin=origin
        )
        vols = element_volumes(hex_mesh)
        assert all(v > 0 for v in vols), f"non-positive volumes for axis {axis}: {vols}"
        assert abs(total_volume(hex_mesh) - expected) / expected < 0.01
