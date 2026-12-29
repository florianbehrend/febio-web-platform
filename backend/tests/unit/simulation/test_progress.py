"""Progress of an attempt as travel (spec 010, REQ-RN-053, research R8)."""

import pytest

from febio_platform.simulation import progress_at


def test_req_rn_053_travel_from_sim_time() -> None:
    """0 during step 1, linear in step 2, clamped to the total travel."""
    kw = {"step2_start_time": 1.0, "total_time": 2.0, "total_travel_mm": 4.0}
    assert progress_at(None, **kw).travel_mm == 0.0
    assert progress_at(0.6, **kw).travel_mm == 0.0
    assert progress_at(1.0, **kw).travel_mm == 0.0
    assert progress_at(1.25, **kw).travel_mm == pytest.approx(1.0)
    assert progress_at(1.25, **kw).share == pytest.approx(0.25)
    assert progress_at(2.0, **kw).travel_mm == pytest.approx(4.0)
    assert progress_at(2.3, **kw).travel_mm == pytest.approx(4.0)
    assert progress_at(2.3, **kw).share == 1.0


def test_req_rn_053_force_only_share_of_time() -> None:
    """Without a movement there is no travel; progress is the share of simulation time."""
    p = progress_at(1.5, step2_start_time=1.0, total_time=2.0, total_travel_mm=0.0)
    assert p.travel_mm is None
    assert p.share == pytest.approx(0.75)
    assert progress_at(None, step2_start_time=1.0, total_time=2.0, total_travel_mm=0.0).share == 0.0
