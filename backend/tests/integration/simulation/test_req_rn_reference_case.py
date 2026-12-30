"""US2: the reference case solved in FEBio, within 5 % of the reference (spec 010, T035).

The provided O-ring assembly (skipped where it is not available locally, Workflow rule 8) is
entered through the API, meshed by spec 009, and one attempt is run by the
``simulation_attempt`` job with the real solver adapter and geometry measurements. The peak
mounting force is read here from the moving part's rigid body reaction × ``force_scale``;
the platform does not interpret the output (REQ-RN-061).

Needs PostgreSQL, Valkey, Netgen and FEBio (``solver_helpers``). It runs in this process
until the start service and its API (#105) exist; skipped without FEBio.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient

from febio_platform.simulation import DEFAULT_SETTINGS
from febio_platform.simulation.internal import repository as repo
from febio_platform.simulation.internal.state import RunState
from tests.conftest import reference_model_for_module
from tests.integration.simulation import solver_helpers as sh

pytestmark = [pytest.mark.integration, pytest.mark.solver]

netgen = pytest.importorskip("netgen")
MODEL = reference_model_for_module("oring_assembly.step")

#: Spec "Reference Case": peak mounting force by friction (N), within 5 %.
REFERENCE_PEAK_N = {0.01: 3.893, 0.05: 5.177}
TOLERANCE = 0.05


@pytest.fixture(autouse=True)
def _needs_febio(monkeypatch: pytest.MonkeyPatch) -> None:
    sh.require_febio(monkeypatch)


@pytest.mark.parametrize("friction", [0.01, 0.05])
def test_req_rn_065_reference_case_within_5_percent(
    api: TestClient,
    run_jobs: Callable[[], list[uuid.UUID]],
    friction: float,
) -> None:
    """REQ-RN-065, REQ-RN-061, REQ-RN-063: the reference case finishes the full 4.0 mm with
    normal termination, its peak force is within 5 % of the reference, the penetration is
    recorded and the run is validated."""
    setup_id, _parts = sh.enter_provided_model(api, run_jobs, MODEL, friction)
    run_id = sh.start_run(setup_id, DEFAULT_SETTINGS)
    run_jobs()

    record = repo.read_run(run_id)
    assert record is not None
    [attempt] = record.attempts
    assert attempt.outcome == "normal", attempt.reason
    assert record.state is RunState.FINISHED
    assert attempt.travel_reached_mm == pytest.approx(4.0)
    assert attempt.max_penetration_mm is not None
    assert attempt.force_scale is not None
    assert record.validated, [m.code for m in record.marks]

    peak = sh.peak_force_n(run_id, 1, attempt.force_scale)
    assert peak == pytest.approx(REFERENCE_PEAK_N[friction], rel=TOLERANCE)
