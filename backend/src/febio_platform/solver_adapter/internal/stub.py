"""Fixed-result solver for tests (REQ-BF-055). Performs no computation."""

import uuid
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from febio_platform.solver_adapter import (
    SolverError,
    SolverInput,
    SolverProgress,
    SolverResult,
    SolverRun,
)


class StubSolverAdapter:
    """Implements ``SolverAdapter`` with the fixed behaviour in contracts/solver-adapter.md."""

    def prepare(self, model_dir: Path, options: Mapping[str, Any]) -> SolverInput:
        if not model_dir.is_dir():
            raise SolverError(f"model directory does not exist: {model_dir}")
        return SolverInput(model_dir=model_dir, options=dict(options))

    def run(self, solver_input: SolverInput) -> SolverRun:
        return SolverRun(run_id=f"stub-{uuid.uuid4()}", work_dir=solver_input.model_dir)

    def progress(self, run: SolverRun) -> SolverProgress:
        return SolverProgress(fraction=1.0, sim_time=None, message="stub complete")

    def collect_results(self, run: SolverRun) -> SolverResult:
        return SolverResult(
            succeeded=True, output_files=(), log_excerpt="stub solver: no computation performed"
        )
