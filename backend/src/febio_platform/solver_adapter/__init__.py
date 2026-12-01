"""Solver adapter: the only module allowed to call a solver (constitution Principle V).

Interface contract: ``specs/001-backend-foundation/contracts/solver-adapter.md``.
This feature defines the interface and a stub (REQ-BF-054, REQ-BF-055); the FEBio
implementation is a later feature. Only code in this package may start processes
(Ruff ``banned-api``, REQ-BF-053). Operations are synchronous and are called from worker job
handlers, never from HTTP request handlers (REQ-BF-030).
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol, runtime_checkable


class SolverError(Exception):
    """Base error for solver failures."""


@dataclass(frozen=True)
class SolverInput:
    """What to solve: a prepared model directory and solver options."""

    model_dir: Path
    options: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class SolverRun:
    """Handle for a started run."""

    run_id: str
    work_dir: Path


@dataclass(frozen=True)
class SolverProgress:
    """Progress snapshot: ``fraction`` is between 0 and 1."""

    fraction: float
    sim_time: float | None
    message: str


@dataclass(frozen=True)
class SolverResult:
    """Outcome of a finished run."""

    succeeded: bool
    output_files: Sequence[Path]
    log_excerpt: str


@runtime_checkable
class SolverAdapter(Protocol):
    """Interface every solver implementation satisfies."""

    def prepare(self, model_dir: Path, options: Mapping[str, Any]) -> SolverInput:
        """Validate the model directory and options. Raise ``SolverError`` if invalid."""
        ...

    def run(self, solver_input: SolverInput) -> SolverRun:
        """Start the run and return a handle."""
        ...

    def progress(self, run: SolverRun) -> SolverProgress:
        """Return the latest progress."""
        ...

    def collect_results(self, run: SolverRun) -> SolverResult:
        """Return the outcome. Raise ``SolverError`` if the run is not finished."""
        ...


from febio_platform.solver_adapter.internal.stub import StubSolverAdapter  # noqa: E402


def get_solver_adapter() -> SolverAdapter:
    """Return the configured adapter (the stub in this feature)."""
    return StubSolverAdapter()


__all__ = [
    "SolverAdapter",
    "SolverError",
    "SolverInput",
    "SolverProgress",
    "SolverResult",
    "SolverRun",
    "StubSolverAdapter",
    "get_solver_adapter",
]
