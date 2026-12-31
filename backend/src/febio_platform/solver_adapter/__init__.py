"""Solver adapter: the only module allowed to call a solver (constitution Principle V).

Interface contract: ``specs/001-backend-foundation/contracts/solver-adapter.md``, amended by
spec 008 (``specs/008-febio-solver-runtime/contracts/solver-adapter.md``) and spec 010
(``write_model``, ``SolverResult.max_penetration_mm``). A caller describes a model with the
solver-neutral :class:`ModelDescription` (``schemas.py``) and the adapter writes it in its own
format, so only this package knows the solver's file formats (spec 010 research R2). The configured
adapter runs FEBio (REQ-SR-016); the stub is only for tests that construct it. Only code in
this package may start processes (Ruff ``banned-api``, REQ-BF-053). Operations are
synchronous and are called from worker job handlers, never from HTTP request handlers
(REQ-BF-030).

A job handler uses :meth:`SolverAdapter.wait`, or :meth:`SolverAdapter.started` around its
own polling loop; both stop the run when the handler leaves for any reason (REQ-SR-031).
"""

from collections.abc import Callable, Mapping, Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

from febio_platform.core.config import Settings
from febio_platform.solver_adapter.schemas import (
    ContactDescription,
    DeformablePart,
    ElementBlock,
    ElementType,
    Fixation,
    Force,
    GroundedSprings,
    LoadCurve,
    Material,
    ModelDescription,
    NodalDisplacement,
    OutputRequests,
    RigidMotion,
    RigidPart,
    SolverSettings,
    Step,
    Surface,
    SymmetryPlane,
    Vec3,
    WrittenModel,
)


class SolverError(Exception):
    """Base error for solver failures."""


class SolverRunError(SolverError):
    """A run that stalled, timed out or was killed; keeps its exit code and stderr tail.

    Base of :class:`SolverStalled`, :class:`SolverKilled` and :class:`SolverTimedOut`
    (REQ-SR-078).
    """

    def __init__(self, message: str, *, exit_code: int | None, error_output: str) -> None:
        super().__init__(message)
        self.exit_code = exit_code
        self.error_output = error_output


class SolverNotAvailable(SolverError):
    """The solver binary is missing, cannot be started, or is not the pinned version."""


class SolverStalled(SolverRunError):
    """No time step converged for the stall timeout; the run was stopped (REQ-SR-034)."""

    job_error_code = "solver_stalled"

    def __init__(
        self,
        stalled_seconds: float,
        sim_time: float | None,
        *,
        exit_code: int | None = None,
        error_output: str = "",
    ) -> None:
        at = "before the first step" if sim_time is None else f"at simulation time {sim_time:g}"
        super().__init__(
            f"the solver stopped making progress: no time step converged for "
            f"{stalled_seconds:g} s ({at}); the run was stopped",
            exit_code=exit_code,
            error_output=error_output,
        )
        self.stalled_seconds = stalled_seconds
        self.sim_time = sim_time


class SolverKilled(SolverRunError):
    """The solver was killed from outside the adapter (REQ-SR-024)."""

    job_error_code = "solver_killed"

    def __init__(
        self, sim_time: float | None, *, exit_code: int | None = None, error_output: str = ""
    ) -> None:
        super().__init__(
            "the solver was killed from outside, most likely because the run needed more "
            "memory than the solver worker's limit",
            exit_code=exit_code,
            error_output=error_output,
        )
        self.sim_time = sim_time


class SolverTimedOut(SolverRunError):
    """The run reached its maximum run time (REQ-SR-030)."""

    job_error_code = "timeout"

    def __init__(
        self,
        limit_seconds: float,
        sim_time: float | None,
        *,
        exit_code: int | None = None,
        error_output: str = "",
    ) -> None:
        super().__init__(
            f"the run exceeded its maximum run time of {limit_seconds:g} s",
            exit_code=exit_code,
            error_output=error_output,
        )
        self.limit_seconds = limit_seconds
        self.sim_time = sim_time


class StopReason(StrEnum):
    """Why a run was stopped before it ended by itself."""

    TIME_LIMIT = "time_limit"
    STALL = "stall"
    KILLED = "killed"
    CANCELLED = "cancelled"
    ABORTED = "aborted"


@dataclass(frozen=True)
class SolverInput:
    """What to solve: a prepared model directory and solver options.

    ``input_file`` and ``total_time`` are filled by ``prepare``. Options: ``threads``,
    ``stall_timeout_seconds``, ``max_runtime_seconds``.
    """

    model_dir: Path
    options: Mapping[str, Any] = field(default_factory=dict)
    input_file: Path | None = None
    total_time: float = 0.0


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
    """Outcome of a finished run.

    ``succeeded`` holds only after normal termination with exit code 0 and no stop
    (REQ-SR-013). ``exit_code`` and ``error_output`` (the last lines of the solver's
    stderr) explain a run that ended before it wrote a log (REQ-SR-078).
    """

    succeeded: bool
    output_files: Sequence[Path]
    log_excerpt: str
    sim_time: float | None = None
    stop_reason: StopReason | None = None
    solver_version: str | None = None
    exit_code: int | None = None
    error_output: str = ""
    #: Largest penetration of a deformable part into a rigid part (mm, positive), where the
    #: model asked for the contact gap (spec 010 research R9).
    max_penetration_mm: float | None = None
    #: Converged time steps (spec 010 REQ-RN-062); ``None`` where the solver does not say.
    time_steps: int | None = None


OnPoll = Callable[[SolverProgress], None]


@runtime_checkable
class SolverAdapter(Protocol):
    """Interface every solver implementation satisfies."""

    def write_model(self, model: ModelDescription, model_dir: Path) -> WrittenModel:
        """Write the solver input for ``model`` into ``model_dir`` (spec 010 research R2).

        Writes the same bytes for equal descriptions (REQ-RN-011) and returns the names of
        the output files a reader needs (REQ-RN-066). Raise ``SolverError`` if the
        description cannot be written for this solver.
        """
        ...

    def prepare(self, model_dir: Path, options: Mapping[str, Any]) -> SolverInput:
        """Validate the model directory and options. Raise ``SolverError`` if invalid."""
        ...

    def run(self, solver_input: SolverInput) -> SolverRun:
        """Start the run and return at once (REQ-SR-076)."""
        ...

    def progress(self, run: SolverRun) -> SolverProgress:
        """Return the latest progress; raises ``SolverStalled`` after a stall (REQ-SR-034)."""
        ...

    def wait(
        self, run: SolverRun, *, on_poll: OnPoll | None = None, poll_seconds: float = 1.0
    ) -> SolverResult:
        """Block until the run ends; stop it if left by an exception (REQ-SR-031)."""
        ...

    def started(self, solver_input: SolverInput) -> AbstractContextManager[SolverRun]:
        """Run on entry; stop the run on exit if it is still active (REQ-SR-031)."""
        ...

    def stop(self, run: SolverRun, reason: StopReason) -> None:
        """End the run and every process it started; idempotent (REQ-SR-030 to 033)."""
        ...

    def collect_results(self, run: SolverRun) -> SolverResult:
        """Return the outcome. Raise ``SolverError`` if the run is not finished."""
        ...


from febio_platform.solver_adapter.internal.febio import (  # noqa: E402
    FebioSolverAdapter,
    check_solver,
    smoke_model_path,
)
from febio_platform.solver_adapter.internal.processes import describe_exit  # noqa: E402
from febio_platform.solver_adapter.internal.stub import StubSolverAdapter  # noqa: E402


def get_solver_adapter(settings: Settings) -> SolverAdapter:
    """Return the configured adapter: FEBio, always (REQ-SR-016)."""
    return FebioSolverAdapter(settings)


__all__ = [
    "ContactDescription",
    "DeformablePart",
    "ElementBlock",
    "ElementType",
    "FebioSolverAdapter",
    "Fixation",
    "Force",
    "GroundedSprings",
    "LoadCurve",
    "Material",
    "ModelDescription",
    "NodalDisplacement",
    "OutputRequests",
    "RigidMotion",
    "RigidPart",
    "SolverSettings",
    "Step",
    "Surface",
    "SymmetryPlane",
    "Vec3",
    "WrittenModel",
    "OnPoll",
    "SolverAdapter",
    "SolverError",
    "SolverInput",
    "SolverKilled",
    "SolverNotAvailable",
    "SolverProgress",
    "SolverResult",
    "SolverRun",
    "SolverRunError",
    "SolverStalled",
    "SolverTimedOut",
    "StopReason",
    "StubSolverAdapter",
    "check_solver",
    "describe_exit",
    "get_solver_adapter",
    "smoke_model_path",
]
