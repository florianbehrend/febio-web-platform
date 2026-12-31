"""The ``simulation_attempt`` job: one solve of a run's input in the solver worker (spec 010).

contracts/module-interfaces.md "Job types": the run's snapshot and mesh copy → model
description → solver input in ``attempt-N/model/`` → solve, recording the travel every 5 s →
outputs kept in ``attempt-N/output/`` → outcome and metadata recorded → the retry with the
sharp-corner settings submitted if due (REQ-RN-040). A stall, a kill or the time limit is
recorded and then raised again, so the job fails with its code (REQ-SR-037); any other
error is recorded as ``platform_error`` with what the solver wrote, and raised again
(REQ-RN-039). The handler never changes the job's status.
"""

import time
import uuid
from typing import Any

import structlog
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from febio_platform import jobs
from febio_platform.core.config import Settings, get_settings
from febio_platform.core.db import session_scope
from febio_platform.simulation.internal import repository as repo
from febio_platform.simulation.internal import storage
from febio_platform.simulation.internal.measure import measure_geometry
from febio_platform.simulation.internal.model_builder import BuiltModel, build_model
from febio_platform.simulation.internal.models import SimulationAttempt
from febio_platform.simulation.internal.progress import Progress, progress_at
from febio_platform.simulation.internal.roles import ModelRefused
from febio_platform.simulation.internal.settings import DEFAULT_SETTINGS, SHARP_CORNER_SETTINGS
from febio_platform.simulation.internal.state import attempt_outcome, reason_text
from febio_platform.simulation.schemas import RunSettings, SettingsOrigin
from febio_platform.solver_adapter import (
    SolverAdapter,
    SolverError,
    SolverKilled,
    SolverProgress,
    SolverResult,
    SolverRun,
    SolverStalled,
    SolverTimedOut,
    StopReason,
    get_solver_adapter,
)

log = structlog.get_logger(__name__)

SIMULATION_ATTEMPT_JOB_TYPE = "simulation_attempt"
#: How often the handler records progress and checks for a cancel (REQ-RN-053).
POLL_SECONDS = 5.0
#: Lines of the solver log kept with an attempt (REQ-SR-014).
LOG_EXCERPT_LINES = 100
#: Time left after the solver's own limit to stop it, keep its output and end the run before
#: the job's limit fires (REQ-RN-038): a poll, the adapter's stop and moving the files.
FINISH_MARGIN_SECONDS = 60
#: Endings of a default attempt that lead to the retry (REQ-RN-040).
RETRY_OUTCOMES = ("ended_early", "solver_stalled")
#: Attempt fields logged with ``run_attempt_ended`` (contracts/configuration-and-logs.md).
_ENDED_METADATA = ("nodes", "elements", "contact_pairs", "time_steps", "max_penetration_mm")

#: The measurements come from the CAD kernel; tests replace them with the synthetic case.
measure = measure_geometry


class SimulationAttemptParams(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: uuid.UUID
    attempt: int


def make_adapter(settings: Settings) -> SolverAdapter:
    return get_solver_adapter(settings)


def submit_attempt(
    run_id: uuid.UUID,
    *,
    kind: str,
    settings: RunSettings,
    repeat_of: uuid.UUID | None = None,
) -> int:
    """Add the run's next attempt and submit its job; return the attempt's number."""
    with session_scope() as s:
        run = repo.lock_run(s, run_id)
        if run is None:
            raise LookupError(f"run {run_id} does not exist")
        full3d = run.model_kind == "full3d"
        job_id = uuid.uuid4()
        attempt = repo.create_attempt(
            s, run_id, kind=kind, settings=settings, job_id=job_id, repeat_of=repeat_of
        )
        attempt_id, number = attempt.id, attempt.number
    try:
        jobs.submit_job(
            SIMULATION_ATTEMPT_JOB_TYPE,
            SimulationAttemptParams(run_id=run_id, attempt=number),
            max_runtime_seconds=get_settings().simulation_runtime_limit(full3d=full3d),
            job_id=job_id,
        )
    except Exception:
        with session_scope() as s:
            orphan = s.get(SimulationAttempt, attempt_id)
            if orphan is not None:
                s.delete(orphan)
        raise
    return number


def _options(settings: Settings, *, full3d: bool, used_seconds: float) -> dict[str, Any]:
    """The solver's limit is what is left of the job's, less the margin (REQ-RN-038)."""
    limit = jobs.current_job_max_runtime() or settings.simulation_runtime_limit(full3d=full3d)
    return {
        "threads": settings.solver_threads,
        "stall_timeout_seconds": settings.solver_stall_timeout_seconds,
        "max_runtime_seconds": max(1, int(limit - used_seconds - FINISH_MARGIN_SECONDS)),
    }


def _excerpt(text: str) -> str:
    return "\n".join(text.splitlines()[-LOG_EXCERPT_LINES:])


class _Attempt:
    """One attempt being solved: what was built and the progress seen so far."""

    def __init__(self, params: SimulationAttemptParams, attempt_id: uuid.UUID) -> None:
        self.run_id = params.run_id
        self.number = params.attempt
        self.attempt_id = attempt_id
        self.setup_id: uuid.UUID | None = None
        self.model_kind = ""
        self.built: BuiltModel | None = None
        self.progress = Progress(travel_mm=None, share=0.0)
        self.sim_time: float | None = None
        self.stop: StopReason | None = None
        self.settings = DEFAULT_SETTINGS
        self.solver_run: SolverRun | None = None
        self.solve_started: float | None = None
        self.ended = False
        #: True once keeping the output was tried, so a second ``finish`` does not move again.
        self.outputs_tried = False

    def progress_at(self, sim_time: float | None) -> Progress:
        if self.built is None:
            return Progress(travel_mm=None, share=0.0)
        return progress_at(
            sim_time,
            step2_start_time=self.built.step2_start_time,
            total_time=self.built.model.total_time,
            total_travel_mm=self.built.total_travel_mm,
        )

    def on_poll(self, adapter: SolverAdapter, run: SolverRun, report: SolverProgress) -> None:
        """Record the travel reached; stop the solver if the run was cancelled or deleted."""
        if report.sim_time is not None:
            self.sim_time = report.sim_time
        self.progress = self.progress_at(self.sim_time)
        with session_scope() as s:
            activity = repo.record_progress(
                s,
                self.attempt_id,
                travel_reached_mm=self.progress.travel_mm,
                sim_time_reached=self.sim_time,
            )
        if activity is not repo.RunActivity.ACTIVE and self.stop is None:
            self.stop = (
                StopReason.CANCELLED
                if activity is repo.RunActivity.CANCELLED
                else StopReason.ABORTED
            )
            adapter.stop(run, self.stop)

    def finish(
        self,
        outcome: str,
        *,
        reason: str | None = None,
        result: SolverResult | None = None,
        run_time_s: float | None = None,
    ) -> dict[str, Any]:
        """Keep the outputs, record the outcome and end the run; log ``run_attempt_ended``.

        ``ended`` is set only after the outcome is stored, so an error while keeping the
        output is still recorded by ``fail`` (REQ-RN-039).
        """
        output_dir = storage.output_dir(self.run_id, self.number)
        if result is not None and not self.outputs_tried:
            self.outputs_tried = True
            storage.keep_outputs(result.output_files, output_dir)
        size = storage.files_bytes(storage.attempt_dir(self.run_id, self.number))
        fields: dict[str, Any] = {
            "reason": reason,
            "travel_reached_mm": self.progress.travel_mm,
            "sim_time_reached": self.sim_time,
            "run_time_s": run_time_s,
            "files_bytes": size,
        }
        if result is not None:
            fields |= {
                "log_excerpt": _excerpt(result.log_excerpt),
                "time_steps": result.time_steps,
                "max_penetration_mm": result.max_penetration_mm,
            }
        with session_scope() as s:
            recorded = repo.record_outcome(s, self.attempt_id, outcome=outcome, **fields)
            attempt = s.get(SimulationAttempt, self.attempt_id)
            retry_due = recorded and self._retry_due(s, outcome)
            if recorded and not retry_due:
                repo.end_run(s, self.run_id)
            meta = {key: getattr(attempt, key, None) for key in _ENDED_METADATA}
        self.ended = True
        if not recorded:
            return self.discard()
        log.info(
            "run_attempt_ended",
            run_id=str(self.run_id),
            setup_id=str(self.setup_id) if self.setup_id else None,
            attempt=self.number,
            model_kind=self.model_kind,
            outcome=outcome,
            travel_reached_mm=self.progress.travel_mm,
            run_time_s=run_time_s,
            files_bytes=size,
            reason=reason,
            **meta,
        )
        if retry_due:
            self.submit_retry(reason)
        return {"outcome": outcome, "travel_reached_mm": self.progress.travel_mm}

    def fail(self, adapter: SolverAdapter, exc: BaseException) -> None:
        """REQ-RN-039: keep what the solver wrote and record ``platform_error``; the job's
        own code, such as its time limit, wins when the run is read (research R7)."""
        result: SolverResult | None = None
        if self.solver_run is not None and not self.outputs_tried:
            try:
                result = adapter.collect_results(self.solver_run)
            except Exception:
                result = None
        run_time_s = None
        if self.solve_started is not None:
            run_time_s = time.monotonic() - self.solve_started
        detail = str(exc) or type(exc).__name__
        self.finish(
            "platform_error",
            reason=reason_text("platform_error", detail),
            result=result,
            run_time_s=run_time_s,
        )

    def _retry_due(self, s: Session, outcome: str) -> bool:
        """REQ-RN-040: an early end or a stall with default settings, retried only once."""
        if outcome not in RETRY_OUTCOMES or self.settings.origin is not SettingsOrigin.DEFAULT:
            return False
        return all(a.kind != "retry" for a in repo.list_attempts(s, self.run_id))

    def submit_retry(self, reason: str | None) -> None:
        """Attempt ``retry`` with the sharp-corner settings; if it cannot be submitted, the
        run ends with this attempt."""
        try:
            number = submit_attempt(self.run_id, kind="retry", settings=SHARP_CORNER_SETTINGS)
        except Exception:
            log.exception("run_retry_not_submitted", run_id=str(self.run_id))
            with session_scope() as s:
                repo.end_run(s, self.run_id)
            return
        log.info(
            "run_retry_submitted",
            setup_id=str(self.setup_id) if self.setup_id else None,
            run_id=str(self.run_id),
            attempt=number,
            model_kind=self.model_kind,
            settings_origin=SHARP_CORNER_SETTINGS.origin.value,
            travel_reached_mm=self.progress.travel_mm,
            reason=reason,
        )

    def discard(self) -> dict[str, Any]:
        """The setup, and with it the run, was deleted: its files go too (REQ-RN-035)."""
        storage.remove_run_files(self.run_id)
        log.info("run_attempt_discarded", run_id=str(self.run_id), attempt=self.number)
        return {"discarded": "run_deleted"}


def run_simulation_attempt(params: SimulationAttemptParams) -> dict[str, Any]:
    """Handler of ``simulation_attempt`` (T041)."""
    settings = get_settings()
    begun = time.monotonic()
    with session_scope() as s:
        attempt_row = repo.get_attempt(s, params.run_id, params.attempt)
        run_row = repo.get_run(s, params.run_id)
        if attempt_row is None or run_row is None:
            # The setup delete removes the rows; the files may still be here (REQ-RN-035).
            storage.remove_run_files(params.run_id)
            return {"discarded": "run_deleted"}
        attempt = _Attempt(params, attempt_row.id)
        attempt.setup_id = run_row.setup_id
        attempt.model_kind = run_row.model_kind
        cancelled = run_row.cancel_requested_at is not None
        run_settings = RunSettings.model_validate(attempt_row.settings)
        attempt.settings = run_settings
    if cancelled:
        return attempt.finish("cancelled", reason=reason_text("cancelled"))
    log.info(
        "run_attempt_started",
        run_id=str(params.run_id),
        attempt=params.attempt,
        settings=run_settings.model_dump(mode="json"),
    )

    adapter = make_adapter(settings)
    try:
        return _prepare_and_solve(attempt, adapter, settings, begun)
    except Exception as exc:
        if not attempt.ended:
            try:
                attempt.fail(adapter, exc)
            except Exception:
                log.exception(
                    "run_attempt_not_recorded", run_id=str(params.run_id), attempt=params.attempt
                )
        raise


def _prepare_and_solve(
    attempt: _Attempt, adapter: SolverAdapter, settings: Settings, begun: float
) -> dict[str, Any]:
    run_settings = attempt.settings
    model_dir = storage.model_dir(attempt.run_id, attempt.number)
    try:
        snapshot, info, parts = storage.load_inputs(attempt.run_id)
        built = build_model(snapshot, info, parts, measure(snapshot, info), run_settings)
        attempt.built = built
        attempt.progress = attempt.progress_at(None)
        written = adapter.write_model(built.model, model_dir)
        options = _options(
            settings,
            full3d=attempt.model_kind == "full3d",
            used_seconds=time.monotonic() - begun,
        )
        solver_input = adapter.prepare(model_dir, options)
    except ModelRefused as exc:
        return attempt.finish("prepare_failed", reason=reason_text("prepare_failed", exc.reason))
    except SolverError as exc:
        return attempt.finish("prepare_failed", reason=reason_text("prepare_failed", str(exc)))

    with session_scope() as s:
        row = s.get(SimulationAttempt, attempt.attempt_id)
        if row is None:
            return attempt.discard()
        repo.record_started(
            row,
            nodes=built.nodes,
            elements=built.elements,
            contact_pairs=built.contact_pairs,
            force_scale=built.force_scale,
            total_travel_mm=built.total_travel_mm if built.total_travel_mm > 0 else None,
            step2_start_time=built.step2_start_time,
            total_time_s=built.model.total_time,
            reaction_files=written.reaction_files,
            automatic_changes=list(built.automatic_changes),
        )
        marked = repo.get_run(s, attempt.run_id)
        if marked is not None:
            repo.add_marks(marked, built.marks)

    started = attempt.solve_started = time.monotonic()
    run = attempt.solver_run = adapter.run(solver_input)
    try:
        result = adapter.wait(
            run,
            on_poll=lambda report: attempt.on_poll(adapter, run, report),
            poll_seconds=POLL_SECONDS,
        )
    except (SolverStalled, SolverKilled, SolverTimedOut) as exc:
        if exc.sim_time is not None and attempt.sim_time is None:
            attempt.sim_time = exc.sim_time
            attempt.progress = attempt.progress_at(exc.sim_time)
        code = exc.job_error_code
        try:
            ended: SolverResult | None = adapter.collect_results(run)
        except SolverError:
            ended = None
        try:
            attempt.finish(
                code,
                reason=reason_text(code),
                result=ended,
                run_time_s=time.monotonic() - started,
            )
        except Exception:
            log.exception(
                "run_attempt_not_recorded", run_id=str(attempt.run_id), attempt=attempt.number
            )
            # Keeping the output failed; record the solver's code anyway so a due retry
            # is still submitted (REQ-RN-040). The original exception is re-raised below.
            try:
                attempt.finish(
                    code,
                    reason=reason_text(code),
                    result=None,
                    run_time_s=time.monotonic() - started,
                )
            except Exception:
                log.exception(
                    "run_attempt_not_recorded",
                    run_id=str(attempt.run_id),
                    attempt=attempt.number,
                )
        raise
    run_time_s = time.monotonic() - started

    if attempt.stop is StopReason.ABORTED:
        return attempt.discard()
    if result.sim_time is not None:
        attempt.sim_time = result.sim_time
    elif result.succeeded and attempt.built is not None and attempt.sim_time is None:
        # Finished before the first poll, and the solver reported no time (REQ-RN-031).
        attempt.sim_time = attempt.built.model.total_time
    attempt.progress = attempt.progress_at(attempt.sim_time)
    if attempt.stop is StopReason.CANCELLED:
        outcome = "cancelled"
    else:
        outcome = attempt_outcome(succeeded=result.succeeded, share=attempt.progress.share)
    reason = None if outcome == "normal" else reason_text(outcome)
    return attempt.finish(outcome, reason=reason, result=result, run_time_s=run_time_s)


def register_attempt_job_type(settings: Settings, *, queue: str) -> None:
    """``simulation_attempt`` on ``queue``; its ceiling is the full 3D limit (REQ-RN-038), and
    each attempt is submitted with the limit of its run's model."""
    if not jobs.is_job_type_registered(SIMULATION_ATTEMPT_JOB_TYPE):
        jobs.register_job_type(
            SIMULATION_ATTEMPT_JOB_TYPE,
            SimulationAttemptParams,
            run_simulation_attempt,
            max_runtime_seconds=settings.simulation_runtime_limit(full3d=True),
            queue=queue,
            settings=settings,
        )
