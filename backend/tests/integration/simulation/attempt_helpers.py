"""A run of the synthetic sector case and a scripted solver, for the attempt job tests.

The run's files are written as the start service (#105) will write them: ``snapshot.json``,
the mesh copy and its ``MeshInfo``. The geometry measurements come from
``tests/unit/simulation/cases.py``, so no CAD file is read; the solver is a script of
simulation times, so no FEBio is needed.
"""

from __future__ import annotations

import json
import uuid
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from febio_platform import simulation
from febio_platform.core.db import session_scope
from febio_platform.simulation import DEFAULT_SETTINGS, RunSettings
from febio_platform.simulation.internal import attempt_job, storage
from febio_platform.simulation.internal import repository as repo
from febio_platform.solver_adapter import (
    ModelDescription,
    OnPoll,
    SolverInput,
    SolverProgress,
    SolverResult,
    SolverRun,
    StopReason,
    StubSolverAdapter,
    WrittenModel,
)
from tests.conftest import make_settings
from tests.integration.reference_helpers import ok
from tests.unit.simulation import cases

#: Lines of the scripted solver log; more than the 100 an attempt keeps (REQ-SR-014).
LOG_LINES = 150
PENETRATION_MM = 0.0037


class ScriptedAdapter(StubSolverAdapter):
    """Reports the given shares of the simulation time, one per poll, then ends.

    ``during(i)`` runs after the handler has seen the ``i``-th progress; ``error`` is raised
    at the end instead of returning a result (a stall, a kill or the time limit). What the
    solver wrote so far is what ``collect_results`` returns after ``wait`` was left.
    """

    def __init__(
        self,
        shares: tuple[float, ...] = (0.25, 0.5, 0.75, 1.0),
        *,
        succeeded: bool = True,
        error: Exception | None = None,
        during: Callable[[int], None] | None = None,
    ) -> None:
        self.shares = shares
        self.succeeded = succeeded
        self.error = error
        self.during = during
        self.total_time = 0.0
        self.options: Mapping[str, Any] = {}
        self.poll_seconds: float | None = None
        self.stops: list[StopReason] = []
        self.models: list[ModelDescription] = []
        self.written: SolverResult | None = None
        self.hide_sim_time = False
        self.skip_polls = False

    def write_model(self, model: ModelDescription, model_dir: Path) -> WrittenModel:
        written = super().write_model(model, model_dir)
        self.models.append(model)
        self.total_time = model.total_time
        return written

    def prepare(self, model_dir: Path, options: Mapping[str, Any]) -> SolverInput:
        self.options = dict(options)
        return SolverInput(
            model_dir=model_dir,
            options=self.options,
            input_file=model_dir / "model.json",
            total_time=self.total_time,
        )

    def stop(self, run: SolverRun, reason: StopReason) -> None:
        self.stops.append(reason)

    def wait(
        self, run: SolverRun, *, on_poll: OnPoll | None = None, poll_seconds: float = 1.0
    ) -> SolverResult:
        self.poll_seconds = poll_seconds
        sim_time: float | None = None
        steps = 0
        shares = () if self.skip_polls else self.shares
        for i, share in enumerate(shares):
            if self.stops:
                break
            steps += 1
            sim_time = share * self.total_time
            self.written = self._write(run, sim_time, steps)
            if on_poll is not None:
                on_poll(SolverProgress(fraction=share, sim_time=sim_time, message=""))
            if self.during is not None:
                self.during(i)
        if self.error is not None:
            raise self.error
        result = self._write(run, sim_time, steps)
        if self.hide_sim_time:
            return SolverResult(
                succeeded=result.succeeded,
                output_files=result.output_files,
                log_excerpt=result.log_excerpt,
                sim_time=None,
                stop_reason=result.stop_reason,
                max_penetration_mm=result.max_penetration_mm,
                time_steps=result.time_steps,
            )
        return result

    def collect_results(self, run: SolverRun) -> SolverResult:
        result = self.written if self.written is not None else super().collect_results(run)
        if self.hide_sim_time:
            return SolverResult(
                succeeded=result.succeeded,
                output_files=result.output_files,
                log_excerpt=result.log_excerpt,
                sim_time=None,
                stop_reason=result.stop_reason,
                max_penetration_mm=result.max_penetration_mm,
                time_steps=result.time_steps,
            )
        return result

    def _write(self, run: SolverRun, sim_time: float | None, steps: int) -> SolverResult:
        outputs = []
        for name, size in (("model.xplt", 300), ("rigid_force.txt", 120), ("gap_seal.txt", 80)):
            path = run.work_dir / name
            path.write_bytes(b"x" * size)
            outputs.append(path)
        return SolverResult(
            succeeded=self.succeeded and not self.stops,
            output_files=tuple(outputs),
            log_excerpt="\n".join(f"log line {n}" for n in range(LOG_LINES)),
            sim_time=sim_time,
            stop_reason=self.stops[0] if self.stops else None,
            max_penetration_mm=PENETRATION_MM,
            time_steps=steps,
        )


def write_mesh_part(directory: Path) -> None:
    """The seal's mesh in spec 009's file format (``simulation_setup.load_mesh_part``)."""
    mesh = cases.seal_mesh()
    data = {"nodes": [list(p) for p in mesh.nodes], "elements": dict(mesh.elements)}
    (directory / f"{cases.SEAL}.mesh.json").write_text(json.dumps(data), encoding="utf-8")


def create_setup(api: TestClient) -> uuid.UUID:
    return uuid.UUID(ok(api.post("/api/v1/setups", json={"name": "run test"}), 201)["setup_id"])


def create_run(setup_id: uuid.UUID, settings: RunSettings = DEFAULT_SETTINGS) -> uuid.UUID:
    """A run of the synthetic case with its files on disk and attempt 1 submitted."""
    simulation.register_job_types(make_settings(), solver_queue="solver")
    snapshot = cases.snapshot().model_copy(update={"setup_id": setup_id})
    info = cases.mesh_info()
    with session_scope() as s:
        run = repo.create_run(
            s,
            setup_id=setup_id,
            started_by=uuid.uuid4(),
            fingerprint="f" * 64,
            snapshot_fingerprint="s" * 64,
            model_kind="sector",
            sector_angle_deg=info.sector_angle_deg,
            has_tetrahedra=False,
            settings=settings,
        )
        run_id = run.id
    storage.mesh_dir(run_id).mkdir(parents=True)
    write_mesh_part(storage.mesh_dir(run_id))
    storage.save_inputs(run_id, snapshot, info)
    attempt_job.submit_attempt(run_id, kind="first", settings=settings)
    return run_id


@contextmanager
def scripted(
    monkeypatch: pytest.MonkeyPatch, adapter: ScriptedAdapter
) -> Iterator[ScriptedAdapter]:
    """The attempt job uses ``adapter`` and the synthetic case's measurements."""
    monkeypatch.setattr(attempt_job, "make_adapter", lambda _settings: adapter)
    monkeypatch.setattr(attempt_job, "measure", lambda _snapshot, _info: cases.measurements())
    yield adapter


@contextmanager
def scripted_attempts(
    monkeypatch: pytest.MonkeyPatch, *adapters: ScriptedAdapter
) -> Iterator[tuple[ScriptedAdapter, ...]]:
    """Attempt 1 uses the first adapter, attempt 2 the second, and so on."""
    remaining = iter(adapters)
    monkeypatch.setattr(attempt_job, "make_adapter", lambda _settings: next(remaining))
    monkeypatch.setattr(attempt_job, "measure", lambda _snapshot, _info: cases.measurements())
    yield adapters
