"""US4: the second example model finishes on the automatic retry (spec 010, T045; SC-004).

The project partner's second example model has a housing whose chamfer ends in a sharp edge
0.130 mm inside the seal's path (#117). With default settings the first attempt stops; the
retry with the sharp-corner settings finishes. The model is git-ignored (Workflow rule 8):
skipped where it is absent, and without FEBio (``solver_helpers``). There are no reference
values for it, so the forces are recorded (``record_property``), not compared.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient

from febio_platform.simulation import DEFAULT_SETTINGS, SHARP_CORNER_SETTINGS
from febio_platform.simulation.internal import repository as repo
from febio_platform.simulation.internal.state import RunState
from tests.conftest import reference_model_for_module
from tests.integration.simulation import solver_helpers as sh

pytestmark = [pytest.mark.integration, pytest.mark.solver]

netgen = pytest.importorskip("netgen")
MODEL = reference_model_for_module("circular_model.stp")


@pytest.fixture(autouse=True)
def _needs_febio(monkeypatch: pytest.MonkeyPatch) -> None:
    sh.require_febio(monkeypatch)


@pytest.mark.parametrize("friction", [0.01, 0.05])
def test_req_rn_040_second_model_retry_finishes(
    api: TestClient,
    run_jobs: Callable[[], list[uuid.UUID]],
    record_property: Callable[[str, object], None],
    friction: float,
) -> None:
    """REQ-RN-040 to REQ-RN-042, SC-004 (retry path): attempt 1 with default settings ends
    early, the retry with the sharp-corner settings finishes, the run is marked "settings
    changed, not validated" and the largest penetration is recorded."""
    setup_id, _parts = sh.enter_provided_model(api, run_jobs, MODEL, friction)
    run_id = sh.start_run(setup_id, DEFAULT_SETTINGS)
    run_jobs()  # attempt 1
    run_jobs()  # the retry

    record = repo.read_run(run_id)
    assert record is not None
    first, retry = record.attempts
    assert first.outcome in ("ended_early", "solver_stalled"), first.outcome
    assert retry.kind == "retry"
    assert retry.settings == SHARP_CORNER_SETTINGS.model_dump(mode="json")
    assert retry.outcome == "normal", retry.reason
    assert retry.travel_reached_mm == pytest.approx(4.0)
    assert record.state is RunState.FINISHED
    assert "settings_changed" in [m.code for m in record.marks]
    assert not record.validated
    assert retry.max_penetration_mm is not None
    assert retry.force_scale is not None

    # for "Reference results" in tasks.md: forces only, no geometry (Workflow rule 8)
    record_property("friction", friction)
    record_property("first_outcome", first.outcome)
    record_property("first_travel_mm", first.travel_reached_mm)
    record_property("retry_peak_force_n", round(sh.peak_force_n(run_id, 2, retry.force_scale), 3))
    record_property("retry_max_penetration_mm", retry.max_penetration_mm)
    record_property("retry_run_time_s", retry.run_time_s)
