"""Element estimate before starting a mesh (REQ-ME-012)."""

import pytest

from febio_platform.simulation_setup.internal.mesh_stats import (
    ElementLimitExceeded,
    refuse_if_over_limit,
)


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


def test_req_me_012_estimate_allows_under_limit() -> None:
    total = refuse_if_over_limit([("Seating", 1.0, 1.0)], limit=1000)
    assert total >= 1
