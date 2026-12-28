"""Element estimate before starting a mesh (REQ-ME-012)."""

import math

import pytest

from febio_platform.simulation_setup.internal.mesh_stats import (
    ElementLimitExceeded,
    estimate_elements,
    refuse_if_over_limit,
)


def test_req_me_012_estimate_from_section_area_not_volume() -> None:
    """REQ-ME-012: ceil(1.5 × section_area / size²), not volume / size³."""
    area = 1.7733333333333334
    size = 0.1
    expected = math.ceil(1.5 * area / size**2)
    assert estimate_elements(area, size) == expected
    volume_estimate = math.ceil(1000.0 / size**3)
    assert estimate_elements(area, size) != volume_estimate


def test_req_me_012_reference_case_estimate_under_default_limit() -> None:
    """Planning numbers from research R10: 266 + 88 + 37 = 391, under 3000."""
    parts = [
        ("O-Ring", 1.7733333333333334, 0.1),
        ("Housing", 9.386666666666667, 0.4),
        ("Seating", 24.666666666666668, 1.0),
    ]
    total = refuse_if_over_limit(parts, limit=3000)
    assert total <= 391 + 3
    assert total < 3000


def test_req_me_012_estimate_refuses_when_over_limit() -> None:
    parts = [
        ("Housing", 1000.0, 0.01),
        ("O-Ring", 10.0, 0.01),
    ]
    with pytest.raises(ElementLimitExceeded) as exc:
        refuse_if_over_limit(parts, limit=100)
    assert exc.value.limit == 100
    assert "Housing" in str(exc.value)
    assert "O-Ring" in str(exc.value)


def test_req_me_012_actual_count_over_limit_fails_after_meshing() -> None:
    from febio_platform.simulation_setup.internal.mesh_stats import actual_count_over_limit

    with pytest.raises(ElementLimitExceeded) as exc:
        actual_count_over_limit([("Housing", 2000), ("O-Ring", 1001)], limit=3000)
    message = str(exc.value)
    assert "3001" in message
    assert "3000" in message
    assert "estimated" not in message.lower()
    assert "Housing" in message
    assert "mesh" not in message.lower() or "generated mesh" in message.lower()
    actual_count_over_limit([("Housing", 2000), ("O-Ring", 1000)], limit=3000)


def test_req_me_012_estimate_allows_under_limit() -> None:
    total = refuse_if_over_limit([("Seating", 1.0, 1.0)], limit=1000)
    assert total >= 1
