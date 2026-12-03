"""US1 default maximum mesh size of a new part (REQ-SI-070, research R14)."""

import pytest

from febio_platform.simulation_setup.internal.mesh_defaults import default_max_mesh_size


@pytest.mark.parametrize(
    ("extents", "expected"),
    [
        ((17.9, 1.5, 17.9), 0.15),
        ((0.05, 10.0, 10.0), 0.01),
        ((21.84, 4.48, 21.84), 0.45),
        ((17.29, 4.0, 17.29), 0.4),
        ((1234.0, 5678.0, 2000.0), 120.0),
        ((0.0, 0.0, 0.0), 0.01),
    ],
)
def test_req_si_070_default_is_a_tenth_of_the_smallest_extent(
    extents: tuple[float, float, float], expected: float
) -> None:
    assert default_max_mesh_size(extents) == pytest.approx(expected)
