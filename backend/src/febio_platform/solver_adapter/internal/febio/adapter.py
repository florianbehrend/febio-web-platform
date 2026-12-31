"""FEBio implementation of ``SolverAdapter`` (spec 008 research R2 to R6, R10).

``run`` starts FEBio and returns at once. ``wait`` follows the log, applies the stall
timeout and stops the run if it is left by any exception; ``started`` gives the same
guarantee to callers with their own polling loop. How a run ended is decided in a fixed
order (research R6): a stop the adapter sent itself, then the wrapper's return codes.
"""

import os
import shutil
import subprocess
import threading
import time
import uuid
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import structlog

from febio_platform.core.config import Settings
from febio_platform.solver_adapter import (
    ModelDescription,
    OnPoll,
    SolverError,
    SolverInput,
    SolverKilled,
    SolverNotAvailable,
    SolverProgress,
    SolverResult,
    SolverRun,
    SolverRunError,
    SolverStalled,
    SolverTimedOut,
    StopReason,
    WrittenModel,
)
from febio_platform.solver_adapter.internal import febio_log, processes
from febio_platform.solver_adapter.internal.febio import output, writer

log = structlog.get_logger(__name__)

#: Written by the image build from ``ARG FEBIO_VERSION`` (research R1).
VERSION_FILE = Path("/opt/febio/VERSION")

#: ``outcome`` of ``solver_run_finished`` for a run that was stopped (research R13).
_OUTCOMES = {
    StopReason.STALL: "stalled",
    StopReason.KILLED: "killed",
    StopReason.TIME_LIMIT: "timed_out",
    StopReason.ABORTED: "aborted",
    StopReason.CANCELLED: "cancelled",
}

#: Variables of the worker's environment that reach the solver (REQ-SR-077). Everything else,
#: such as ``DATABASE_URL``, ``BROKER_URL`` and the session secrets, stays behind.
#: ``LD_LIBRARY_PATH`` and the OpenMP variables are set by the adapter itself.
SOLVER_ENVIRONMENT: tuple[str, ...] = ("PATH", "HOME", "LANG", "LC_ALL", "TZ", "TMPDIR")
#: The solver's stderr, in the run directory; not an output file (REQ-SR-078).
STDERR_FILE = "solver-stderr.txt"

_OPTIONS = frozenset({"threads", "stall_timeout_seconds", "max_runtime_seconds"})

#: Limits of the startup check on the smoke model.
CHECK_MAX_RUNTIME_SECONDS = 60
CHECK_STALL_TIMEOUT_SECONDS = 30.0


def smoke_model_path() -> Path:
    """The packaged smoke model (REQ-SR-062, REQ-SR-063)."""
    return Path(__file__).parent / "data" / "smoke.feb"


def pinned_version(version_file: Path = VERSION_FILE) -> str | None:
    """The FEBio version pinned in the image, or ``None`` outside the image."""
    try:
        return version_file.read_text().strip() or None
    except OSError:
        return None


@dataclass
class _Run:
    """Process state of one run, kept by the adapter and keyed by ``run_id``."""

    run: SolverRun
    solver_input: SolverInput
    process: subprocess.Popen[bytes]
    reader: febio_log.LogReader
    stall_timeout: float
    max_runtime: int
    wrapper_limit: int
    started_at: float
    last_step_at: float
    ended_at: float | None = None
    stop_reason: StopReason | None = None
    finished_logged: bool = False
    lock: threading.Lock = field(default_factory=threading.Lock)

    @property
    def ended(self) -> bool:
        if self.ended_at is None and self.process.poll() is not None:
            self.ended_at = time.monotonic()
            # The wrapper ended by itself; end anything it left in its group (REQ-SR-033).
            processes.kill_group(self.process.pid)
        return self.ended_at is not None


def _int_option(options: Mapping[str, Any], key: str, default: int) -> int:
    value = options.get(key, default)
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise SolverError(f"option {key} must be a whole number of at least 1, got {value!r}")
    return value


def _positive_option(options: Mapping[str, Any], key: str, default: float) -> float:
    value = options.get(key, default)
    if isinstance(value, bool) or not isinstance(value, int | float) or not value > 0:
        raise SolverError(f"option {key} must be a number greater than 0, got {value!r}")
    return float(value)


class FebioSolverAdapter:
    """Runs FEBio 4 as a child process of the solver worker's pool process."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._runs: dict[str, _Run] = {}

    # -- write_model ---------------------------------------------------------------------

    def write_model(self, model: ModelDescription, model_dir: Path) -> WrittenModel:
        """Write ``model.feb`` for ``model`` (spec 010 research R2); ``prepare`` finds it.

        Returns the reaction force file names FEBio will write (REQ-RN-066).
        """
        data, reaction_files = writer.write_feb(model)
        model_dir.mkdir(parents=True, exist_ok=True)
        (model_dir / writer.INPUT_FILE).write_bytes(data)
        return WrittenModel(reaction_files=reaction_files)

    # -- prepare -------------------------------------------------------------------------

    def prepare(self, model_dir: Path, options: Mapping[str, Any]) -> SolverInput:
        """Validate the directory and the options; start nothing (REQ-SR-010, REQ-SR-043)."""
        if not model_dir.is_dir():
            raise SolverError(f"model directory does not exist: {model_dir}")
        inputs = sorted(p for p in model_dir.glob("*.feb") if p.is_file())
        if len(inputs) != 1:
            found = "no" if not inputs else str(len(inputs))
            raise SolverError(f"model directory must contain exactly one .feb file, found {found}")
        unknown = set(options) - _OPTIONS
        if unknown:
            raise SolverError(f"unknown solver options: {', '.join(sorted(unknown))}")
        s = self._settings
        resolved = {
            "threads": _int_option(options, "threads", s.solver_threads),
            "stall_timeout_seconds": _positive_option(
                options, "stall_timeout_seconds", s.solver_stall_timeout_seconds
            ),
            "max_runtime_seconds": _int_option(
                options, "max_runtime_seconds", s.job_max_runtime_limit_seconds
            ),
        }
        try:
            total = febio_log.total_time(inputs[0])
        except febio_log.InputError as exc:
            raise SolverError(str(exc)) from exc
        return SolverInput(
            model_dir=model_dir, options=resolved, input_file=inputs[0], total_time=total
        )

    # -- run -----------------------------------------------------------------------------

    def run(self, solver_input: SolverInput) -> SolverRun:
        """Start FEBio and return at once (REQ-SR-011, REQ-SR-017, REQ-SR-018, REQ-SR-076)."""
        if solver_input.input_file is None:
            raise SolverError("the solver input was not prepared")
        options = solver_input.options
        threads = int(options["threads"])
        max_runtime = int(options["max_runtime_seconds"])
        executable = self._settings.solver_executable
        processes.sweep_leftovers(executable)
        env = {name: os.environ[name] for name in SOLVER_ENVIRONMENT if name in os.environ}
        env |= {"OMP_NUM_THREADS": str(threads), "OMP_WAIT_POLICY": "passive"}
        wrapper_limit = max_runtime + processes.WRAPPER_EXTRA_SECONDS
        try:
            process = processes.start(
                executable,
                solver_input.input_file.name,
                solver_input.model_dir,
                limit_seconds=wrapper_limit,
                env=env,
                stderr_file=solver_input.model_dir / STDERR_FILE,
            )
        except processes.StartError as exc:
            raise SolverNotAvailable(str(exc)) from exc
        now = time.monotonic()
        run = SolverRun(run_id=uuid.uuid4().hex, work_dir=solver_input.model_dir)
        log_file = solver_input.input_file.with_suffix(".log")
        self._runs[run.run_id] = _Run(
            run=run,
            solver_input=solver_input,
            process=process,
            reader=febio_log.LogReader(log_file),
            stall_timeout=float(options["stall_timeout_seconds"]),
            max_runtime=max_runtime,
            wrapper_limit=wrapper_limit,
            started_at=now,
            last_step_at=now,
        )
        log.info(
            "solver_run_started",
            run_id=run.run_id,
            solver_version=pinned_version(),
            threads=threads,
            stall_timeout_seconds=float(options["stall_timeout_seconds"]),
            max_runtime_seconds=max_runtime,
        )
        return run

    def _get(self, run: SolverRun) -> _Run:
        try:
            return self._runs[run.run_id]
        except KeyError:
            raise SolverError(f"unknown run {run.run_id}") from None

    # -- progress, wait, started -----------------------------------------------------------

    def progress(self, run: SolverRun) -> SolverProgress:
        """Simulation time reached and latest message; applies the stall timeout (REQ-SR-034)."""
        r = self._get(run)
        # A poll that stopped at its read limit has not seen the end of the log: a step may
        # have converged in the unread part, so that time is not a stall (REQ-SR-034).
        if r.reader.poll() or r.reader.behind:
            r.last_step_at = time.monotonic()
        if r.stop_reason is not StopReason.STALL and (
            not r.ended and time.monotonic() - r.last_step_at >= r.stall_timeout
        ):
            self.stop(run, StopReason.STALL)
        if r.stop_reason is StopReason.STALL:
            raise SolverStalled(
                r.stall_timeout,
                r.reader.state.sim_time,
                exit_code=r.process.returncode,
                error_output=self._error_output(r),
            )
        return self._snapshot(r)

    def _snapshot(self, r: _Run) -> SolverProgress:
        state = r.reader.state
        total = r.solver_input.total_time
        fraction = 0.0
        if state.sim_time is not None and total > 0:
            fraction = min(max(state.sim_time / total, 0.0), 1.0)
        return SolverProgress(
            fraction=fraction, sim_time=state.sim_time, message=state.last_message or "started"
        )

    def wait(
        self, run: SolverRun, *, on_poll: OnPoll | None = None, poll_seconds: float = 1.0
    ) -> SolverResult:
        """Block until the run ends (REQ-SR-031, REQ-SR-034, REQ-SR-035).

        Raises ``SolverStalled``, ``SolverKilled`` or ``SolverTimedOut``; otherwise returns
        the result, successful or not. If left by any exception, the run is stopped first.
        """
        r = self._get(run)
        try:
            while True:
                snapshot = self.progress(run)
                if r.ended:
                    break
                if on_poll is not None:
                    on_poll(snapshot)
                    if r.ended:
                        break
                try:
                    r.process.wait(timeout=poll_seconds)
                except subprocess.TimeoutExpired:
                    pass
            result = self.collect_results(run)
        except BaseException:
            if r.ended:
                self._log_finished(r)
            else:
                self.stop(run, StopReason.ABORTED)
            raise
        code, output = result.exit_code, result.error_output
        if result.stop_reason is StopReason.STALL:
            raise SolverStalled(
                r.stall_timeout, result.sim_time, exit_code=code, error_output=output
            )
        if result.stop_reason is StopReason.TIME_LIMIT:
            raise SolverTimedOut(
                r.max_runtime, result.sim_time, exit_code=code, error_output=output
            )
        if result.stop_reason is StopReason.KILLED:
            raise SolverKilled(result.sim_time, exit_code=code, error_output=output)
        return result

    @contextmanager
    def started(self, solver_input: SolverInput) -> Iterator[SolverRun]:
        """``run`` on entry; on exit by any path, stop the run if still active."""
        run = self.run(solver_input)
        try:
            yield run
        finally:
            r = self._get(run)
            if r.ended:
                self._log_finished(r)
            else:
                self.stop(run, StopReason.ABORTED)

    # -- stop ----------------------------------------------------------------------------

    def stop(self, run: SolverRun, reason: StopReason) -> None:
        """``SIGTERM`` to the process group, ``SIGKILL`` after 10 s; idempotent."""
        r = self._get(run)
        with r.lock:
            if r.ended:
                return
            if r.stop_reason is None:
                r.stop_reason = reason
            processes.stop_group(r.process, processes.STOP_GRACE_SECONDS)
            r.ended_at = time.monotonic()
        self._log_finished(r)

    # -- results -------------------------------------------------------------------------

    def _classify(self, r: _Run) -> StopReason | None:
        """How the run ended (research R6)."""
        if r.stop_reason is not None:
            return r.stop_reason
        code = r.process.returncode
        if code == processes.RC_TIME_LIMIT:
            return StopReason.TIME_LIMIT
        if code in processes.RC_KILLED:
            assert r.ended_at is not None  # noqa: S101  (only called once ended)
            if r.ended_at - r.started_at >= r.wrapper_limit:
                return StopReason.TIME_LIMIT
            return StopReason.KILLED
        return None

    @staticmethod
    def _error_output(r: _Run) -> str:
        """The last lines of the run's stderr, limited in size (REQ-SR-078)."""
        return febio_log.error_excerpt(r.run.work_dir / STDERR_FILE)

    @staticmethod
    def _outputs(r: _Run) -> list[Path]:
        own = {r.solver_input.input_file, r.run.work_dir / STDERR_FILE}
        return sorted(p for p in r.run.work_dir.iterdir() if p.is_file() and p not in own)

    def _log_finished(self, r: _Run) -> None:
        """Log ``solver_run_finished`` once per run, however it ended (REQ-SR-072, R13)."""
        if r.finished_logged or r.ended_at is None:
            return
        r.finished_logged = True
        r.reader.finish()
        state = r.reader.state
        stop_reason = self._classify(r)
        if stop_reason is None:
            ok = r.process.returncode == 0 and state.normal_termination
            outcome = "succeeded" if ok else "failed"
        else:
            outcome = _OUTCOMES[stop_reason]
        # The run directory may be removed right after; keep why it failed (REQ-SR-078).
        error_output = None if outcome == "succeeded" else self._error_output(r) or None
        try:
            output_bytes = sum(p.stat().st_size for p in self._outputs(r))
        except OSError:
            output_bytes = None
        log.info(
            "solver_run_finished",
            run_id=r.run.run_id,
            outcome=outcome,
            stop_reason=None if stop_reason is None else stop_reason.value,
            exit_code=r.process.returncode,
            exit=processes.describe_exit(r.process.returncode),  # signal by name (REQ-SR-078)
            run_seconds=round(r.ended_at - r.started_at, 3),
            sim_time=state.sim_time,
            output_bytes=output_bytes,
            error_output=error_output,
        )

    def collect_results(self, run: SolverRun) -> SolverResult:
        """Outcome, output files and a log excerpt (REQ-SR-013 to REQ-SR-015)."""
        r = self._get(run)
        if not r.ended:
            raise SolverError("the run has not ended yet")
        r.reader.finish()
        state = r.reader.state
        stop_reason = self._classify(r)
        succeeded = stop_reason is None and r.process.returncode == 0 and state.normal_termination
        outputs = self._outputs(r)
        result = SolverResult(
            succeeded=succeeded,
            output_files=tuple(outputs),
            log_excerpt=febio_log.excerpt(r.reader.path),
            sim_time=state.sim_time,
            stop_reason=stop_reason,
            solver_version=state.version,
            exit_code=r.process.returncode,
            error_output=self._error_output(r),
            max_penetration_mm=output.max_penetration_mm(
                p for p in outputs if p.name.startswith(writer.GAP_FILE_PREFIX)
            ),
            time_steps=state.converged_steps,
        )
        self._log_finished(r)
        return result


def _check_reason(message: str, exit_code: int | None, error_output: str | None) -> str:
    """The startup check's reason with how the solver exited and its last stderr line."""
    reason = f"{message} ({processes.describe_exit(exit_code)})"
    if error_output:
        reason += f": {error_output.splitlines()[-1].strip()}"
    return reason


def check_solver(settings: Settings, *, version_file: Path = VERSION_FILE) -> str:
    """Run the packaged smoke model once; return FEBio's version (REQ-SR-054).

    Raises :class:`SolverNotAvailable` if FEBio does not start, does not end normally, or
    reports another version than the one pinned in the image.
    """
    started = time.monotonic()
    error_output: str | None = None
    check_dir = settings.storage_dir / "runs" / f"check-{uuid.uuid4().hex}"
    try:
        check_dir.mkdir(parents=True)
        shutil.copyfile(smoke_model_path(), check_dir / "smoke.feb")
        adapter = FebioSolverAdapter(settings)
        solver_input = adapter.prepare(
            check_dir,
            {
                "threads": 1,
                "max_runtime_seconds": CHECK_MAX_RUNTIME_SECONDS,
                "stall_timeout_seconds": CHECK_STALL_TIMEOUT_SECONDS,
            },
        )
        result = adapter.wait(adapter.run(solver_input), poll_seconds=0.2)
        if not result.succeeded:
            error_output = result.error_output or None
            raise SolverNotAvailable(
                _check_reason(
                    "the solver did not end the smoke model normally",
                    result.exit_code,
                    error_output,
                )
            )
        pinned = pinned_version(version_file)
        if pinned is None:
            raise SolverNotAvailable(f"the pinned solver version is missing ({version_file})")
        if result.solver_version != pinned:
            raise SolverNotAvailable(
                f"the solver reports version {result.solver_version}, expected {pinned}"
            )
    except SolverError as exc:
        reason = str(exc)
        if isinstance(exc, SolverRunError):  # stalled, timed out or killed (REQ-SR-078)
            error_output = exc.error_output or None
            reason = _check_reason(reason, exc.exit_code, error_output)
        log.error("solver_check_failed", reason=reason, error_output=error_output)
        if isinstance(exc, SolverNotAvailable):
            raise
        raise SolverNotAvailable(reason) from exc
    except OSError as exc:
        log.error("solver_check_failed", reason=type(exc).__name__, error_output=None)
        raise SolverNotAvailable(f"the solver check could not run: {exc}") from exc
    finally:
        shutil.rmtree(check_dir, ignore_errors=True)
    log.info(
        "solver_check_ok",
        solver_version=result.solver_version,
        seconds=round(time.monotonic() - started, 3),
    )
    return pinned
