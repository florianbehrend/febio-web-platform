"""US2: the reference case solved in FEBio, within 5 % of the reference (spec 010, T035).

The provided O-ring assembly (skipped where it is not available locally, Workflow rule 8) is
entered through the API, meshed by spec 009, and one attempt is run by the
``simulation_attempt`` job with the real solver adapter and geometry measurements. The peak
mounting force is read here from the moving part's rigid body reaction × ``force_scale``;
the platform does not interpret the output (REQ-RN-061).

Needs PostgreSQL, Valkey, Netgen and FEBio: run it in the backend image, which has FEBio
(ADR-015), against the test database. It runs in this process until the start service and
its API (#105) exist; skipped without FEBio.
"""

from __future__ import annotations

import math
import os
import shutil
import uuid
from collections.abc import Callable
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from febio_platform import simulation
from febio_platform.core import config
from febio_platform.core.db import session_scope
from febio_platform.simulation import DEFAULT_SETTINGS
from febio_platform.simulation.internal import attempt_job, storage
from febio_platform.simulation.internal import repository as repo
from febio_platform.simulation.internal.state import RunState
from febio_platform.simulation_setup import copy_mesh, snapshot_setup
from tests.conftest import make_settings, reference_model
from tests.integration.reference_helpers import enter_reference_case, ok
from tests.integration.test_simulation_input import YEOH

pytestmark = [pytest.mark.integration, pytest.mark.solver]

netgen = pytest.importorskip("netgen")

#: Spec "Reference Case": peak mounting force by friction (N), within 5 %.
REFERENCE_PEAK_N = {0.01: 3.893, 0.05: 5.177}
TOLERANCE = 0.05
#: Fixed, so the run time and the result do not depend on the machine (spec "Reference Case").
SOLVER_THREADS = "2"


@pytest.fixture(autouse=True)
def _needs_febio(monkeypatch: pytest.MonkeyPatch) -> None:
    if shutil.which(config.get_settings().solver_executable) is None:
        if os.environ.get("SOLVER_TESTS_REQUIRED"):
            pytest.fail("FEBio is not on PATH in the solver image")
        pytest.skip("FEBio is not installed here; run in the backend image")
    monkeypatch.setenv("SOLVER_THREADS", SOLVER_THREADS)
    config.get_settings.cache_clear()


def _start_run(setup_id: uuid.UUID) -> uuid.UUID:
    """A run of the setup as the start service (#105) will create it, attempt 1 submitted."""
    simulation.register_job_types(make_settings(), solver_queue="solver")
    snapshot = snapshot_setup(setup_id)
    with session_scope() as s:
        run = repo.create_run(
            s,
            setup_id=setup_id,
            started_by=uuid.uuid4(),
            fingerprint="r" * 64,
            snapshot_fingerprint="r" * 64,
            model_kind="sector",
            sector_angle_deg=None,
            has_tetrahedra=False,
            settings=DEFAULT_SETTINGS,
        )
        run_id = run.id
    info = copy_mesh(setup_id, storage.mesh_dir(run_id))
    with session_scope() as s:
        row = repo.get_run(s, run_id)
        assert row is not None
        row.sector_angle_deg = info.sector_angle_deg
    storage.save_inputs(run_id, snapshot, info)
    attempt_job.submit_attempt(run_id, kind="first", settings=DEFAULT_SETTINGS)
    return run_id


def _peak_reaction_n(rigid_file: Path, direction: tuple[float, float, float]) -> float:
    """Largest reaction along the movement in FEBio's ``rigid_body_data`` log (Fx;Fy;Fz)."""
    length = math.hypot(*direction)
    unit = tuple(c / length for c in direction)
    peak = 0.0
    for line in rigid_file.read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith("*"):
            continue
        force = [float(v) for v in line.split()[1:4]]
        peak = max(peak, abs(sum(f * u for f, u in zip(force, unit, strict=True))))
    return peak


@pytest.mark.parametrize("friction", [0.01, 0.05])
def test_req_rn_065_reference_case_within_5_percent(
    api: TestClient,
    run_jobs: Callable[[], list[uuid.UUID]],
    storage_dir: Path,
    friction: float,
) -> None:
    """REQ-RN-065, REQ-RN-061, REQ-RN-063: the reference case finishes the full 4.0 mm with
    normal termination, its peak force is within 5 % of the reference, the penetration is
    recorded and the run is validated."""
    path = reference_model("oring_assembly.step")
    setup_id, parts = enter_reference_case(
        api, lambda _name: path, run_jobs, friction=friction, name="provided reference"
    )
    material = ok(api.post("/api/v1/materials", json=YEOH), 201)
    ok(
        api.put(
            f"/api/v1/setups/{setup_id}/parts/{parts['O-Ring']}/material",
            json={"material_id": material["material_id"]},
        )
    )
    ok(api.post(f"/api/v1/setups/{setup_id}/mesh"), 202)
    run_jobs()

    run_id = _start_run(uuid.UUID(setup_id))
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

    rigid_file = storage.output_dir(run_id, 1) / "rigid_Housing.txt"
    peak = _peak_reaction_n(rigid_file, (0.0, -4.0, 0.0)) * attempt.force_scale
    assert peak == pytest.approx(REFERENCE_PEAK_N[friction], rel=TOLERANCE)
