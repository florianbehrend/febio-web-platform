"""Runs of a provided model solved in FEBio, in this process (spec 010, T035 and T045).

The provided models are git-ignored (Workflow rule 8); tests that use them are skipped where
they are absent, and where FEBio is not installed. Run them in the backend image, which has
FEBio (ADR-015), against the test database.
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
from febio_platform.simulation import RunSettings
from febio_platform.simulation.internal import attempt_job, storage
from febio_platform.simulation.internal import repository as repo
from febio_platform.simulation_setup import copy_mesh, snapshot_setup
from tests.conftest import make_settings
from tests.integration.reference_helpers import enter_reference_case, ok
from tests.integration.test_simulation_input import YEOH

#: Fixed, so the run time and the result do not depend on the machine (spec "Reference Case").
SOLVER_THREADS = "2"


def require_febio(monkeypatch: pytest.MonkeyPatch) -> None:
    """Skip without FEBio; fix the solver's thread count."""
    if shutil.which(config.get_settings().solver_executable) is None:
        if os.environ.get("SOLVER_TESTS_REQUIRED"):
            pytest.fail("FEBio is not on PATH in the solver image")
        pytest.skip("FEBio is not installed here; run in the backend image")
    monkeypatch.setenv("SOLVER_THREADS", SOLVER_THREADS)
    config.get_settings.cache_clear()


def enter_provided_model(
    api: TestClient,
    run_jobs: Callable[[], list[uuid.UUID]],
    path: Path,
    friction: float,
) -> tuple[uuid.UUID, dict[str, str]]:
    """The reference case's inputs on a provided model, with the Yeoh seal, meshed."""
    setup_id, parts = enter_reference_case(
        api, lambda _name: path, run_jobs, friction=friction, name=path.stem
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
    return uuid.UUID(setup_id), parts


def start_run(setup_id: uuid.UUID, settings: RunSettings) -> uuid.UUID:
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
            settings=settings,
        )
        run_id = run.id
    info = copy_mesh(setup_id, storage.mesh_dir(run_id))
    with session_scope() as s:
        row = repo.get_run(s, run_id)
        assert row is not None
        row.sector_angle_deg = info.sector_angle_deg
    storage.save_inputs(run_id, snapshot, info)
    attempt_job.submit_attempt(run_id, kind="first", settings=settings)
    return run_id


def peak_reaction_n(rigid_file: Path, direction: tuple[float, float, float]) -> float:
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


def peak_force_n(run_id: uuid.UUID, attempt: int, force_scale: float) -> float:
    """Peak mounting force of the whole seal: the housing's reaction × ``force_scale``."""
    rigid_file = storage.output_dir(run_id, attempt) / "rigid_Housing.txt"
    return peak_reaction_n(rigid_file, (0.0, -4.0, 0.0)) * force_scale
