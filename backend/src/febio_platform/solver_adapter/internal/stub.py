"""Fixed-result solver for tests that construct it (REQ-BF-055, REQ-SR-016).

Performs no computation.
"""

import dataclasses
import json
import uuid
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from febio_platform.solver_adapter import (
    ModelDescription,
    OnPoll,
    SolverError,
    SolverInput,
    SolverProgress,
    SolverResult,
    SolverRun,
    StopReason,
    WrittenModel,
)

#: The file ``write_model`` writes: the description as canonical JSON (spec 010, T009).
STUB_MODEL_FILE = "model.json"


class StubSolverAdapter:
    """Implements ``SolverAdapter`` with the fixed behaviour in contracts/solver-adapter.md."""

    def write_model(self, model: ModelDescription, model_dir: Path) -> WrittenModel:
        """Write ``model.json`` so that tests can inspect what a handler built; each requested
        reaction force goes to ``rigid_<part_id>.json``, which tests write themselves."""
        model_dir.mkdir(parents=True, exist_ok=True)
        text = json.dumps(dataclasses.asdict(model), sort_keys=True, separators=(",", ":"))
        (model_dir / STUB_MODEL_FILE).write_text(text + "\n", encoding="utf-8")
        reactions = model.outputs.rigid_reaction_forces
        return WrittenModel(reaction_files={p: f"rigid_{p}.json" for p in reactions})

    def prepare(self, model_dir: Path, options: Mapping[str, Any]) -> SolverInput:
        if not model_dir.is_dir():
            raise SolverError(f"model directory does not exist: {model_dir}")
        return SolverInput(model_dir=model_dir, options=dict(options))

    def run(self, solver_input: SolverInput) -> SolverRun:
        return SolverRun(run_id=f"stub-{uuid.uuid4()}", work_dir=solver_input.model_dir)

    def progress(self, run: SolverRun) -> SolverProgress:
        return SolverProgress(fraction=1.0, sim_time=None, message="stub complete")

    def wait(
        self, run: SolverRun, *, on_poll: OnPoll | None = None, poll_seconds: float = 1.0
    ) -> SolverResult:
        if on_poll is not None:
            on_poll(self.progress(run))
        return self.collect_results(run)

    @contextmanager
    def started(self, solver_input: SolverInput) -> Iterator[SolverRun]:
        yield self.run(solver_input)

    def stop(self, run: SolverRun, reason: StopReason) -> None:
        return None

    def collect_results(self, run: SolverRun) -> SolverResult:
        return SolverResult(
            succeeded=True, output_files=(), log_excerpt="stub solver: no computation performed"
        )
