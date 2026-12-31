"""Database access for runs and their attempts (spec 010 data-model.md).

Functions take an open session; callers own the transaction (``core.db.session_scope``).
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from febio_platform import jobs
from febio_platform.core.db import session_scope
from febio_platform.simulation.internal.models import SimulationAttempt, SimulationRun
from febio_platform.simulation.internal.state import (
    AttemptFacts,
    RunState,
    can_change_settings,
    derive_state,
    effective_outcome,
    incomplete_mark,
    is_validated,
    reason_text,
)
from febio_platform.simulation.internal.storage import storage_key
from febio_platform.simulation.schemas import Mark, RunSettings


class RunActivity(StrEnum):
    """What an attempt that is solving should do next (REQ-RN-034, REQ-RN-035)."""

    ACTIVE = "active"
    CANCELLED = "cancelled"
    GONE = "gone"


def _now() -> datetime:
    return datetime.now(UTC)


def create_run(
    s: Session,
    *,
    setup_id: uuid.UUID,
    started_by: uuid.UUID,
    fingerprint: str,
    snapshot_fingerprint: str,
    model_kind: str,
    sector_angle_deg: float | None,
    has_tetrahedra: bool,
    settings: RunSettings,
    marks: Sequence[Mark] = (),
    rerun_of: uuid.UUID | None = None,
) -> SimulationRun:
    run_id = uuid.uuid4()
    run = SimulationRun(
        id=run_id,
        setup_id=setup_id,
        started_by=started_by,
        started_at=_now(),
        fingerprint=fingerprint,
        snapshot_fingerprint=snapshot_fingerprint,
        model_kind=model_kind,
        sector_angle_deg=sector_angle_deg,
        has_tetrahedra=has_tetrahedra,
        settings_origin=settings.origin.value,
        settings=settings.model_dump(mode="json"),
        marks=[m.model_dump() for m in marks],
        rerun_of=rerun_of,
        storage_key=storage_key(run_id),
    )
    s.add(run)
    s.flush()
    return run


def get_run(s: Session, run_id: uuid.UUID) -> SimulationRun | None:
    return s.get(SimulationRun, run_id)


def lock_run(s: Session, run_id: uuid.UUID) -> SimulationRun | None:
    """The run row, locked until the end of the transaction."""
    return s.scalar(select(SimulationRun).where(SimulationRun.id == run_id).with_for_update())


def list_attempts(s: Session, run_id: uuid.UUID) -> list[SimulationAttempt]:
    return list(
        s.scalars(
            select(SimulationAttempt)
            .where(SimulationAttempt.run_id == run_id)
            .order_by(SimulationAttempt.number)
        )
    )


def get_attempt(s: Session, run_id: uuid.UUID, number: int) -> SimulationAttempt | None:
    return s.scalar(
        select(SimulationAttempt).where(
            SimulationAttempt.run_id == run_id, SimulationAttempt.number == number
        )
    )


def create_attempt(
    s: Session,
    run_id: uuid.UUID,
    *,
    kind: str,
    settings: RunSettings,
    job_id: uuid.UUID,
    repeat_of: uuid.UUID | None = None,
) -> SimulationAttempt:
    """The run's next attempt; lock the run first so two attempts never get one number."""
    last = s.scalar(
        select(func.max(SimulationAttempt.number)).where(SimulationAttempt.run_id == run_id)
    )
    attempt = SimulationAttempt(
        run_id=run_id,
        number=(last or 0) + 1,
        kind=kind,
        repeat_of=repeat_of,
        job_id=job_id,
        settings=settings.model_dump(mode="json"),
    )
    s.add(attempt)
    s.flush()
    return attempt


def record_started(attempt: SimulationAttempt, **metadata: object) -> None:
    """The attempt's model is built: its start and what it consists of (REQ-RN-062)."""
    attempt.started_at = _now()
    for key, value in metadata.items():
        setattr(attempt, key, value)


def record_progress(
    s: Session,
    attempt_id: uuid.UUID,
    *,
    travel_reached_mm: float | None,
    sim_time_reached: float | None,
) -> RunActivity:
    """Store the progress of a solving attempt and say whether it should go on."""
    attempt = s.get(SimulationAttempt, attempt_id)
    if attempt is None:
        return RunActivity.GONE
    run = s.get(SimulationRun, attempt.run_id)
    if run is None:
        return RunActivity.GONE
    attempt.travel_reached_mm = travel_reached_mm
    attempt.sim_time_reached = sim_time_reached
    if run.cancel_requested_at is not None:
        return RunActivity.CANCELLED
    return RunActivity.ACTIVE


def record_outcome(s: Session, attempt_id: uuid.UUID, *, outcome: str, **fields: object) -> bool:
    """Store how the attempt ended; ``False`` if it no longer exists (setup deleted)."""
    attempt = s.get(SimulationAttempt, attempt_id)
    if attempt is None:
        return False
    attempt.outcome = outcome
    attempt.ended_at = _now()
    for key, value in fields.items():
        setattr(attempt, key, value)
    return True


def add_marks(run: SimulationRun, marks: Sequence[Mark]) -> None:
    """Add marks the run does not have yet, keeping their order (REQ-RN-063)."""
    codes = {m["code"] for m in run.marks}
    new = [m.model_dump() for m in marks if m.code not in codes]
    if new:
        run.marks = [*run.marks, *new]


def end_run(s: Session, run_id: uuid.UUID) -> None:
    run = s.get(SimulationRun, run_id)
    if run is not None and run.ended_at is None:
        run.ended_at = _now()


@dataclass(frozen=True)
class RunRecord:
    """A run with its attempts, as read: the state and marks derived (research R7)."""

    run: SimulationRun
    attempts: list[SimulationAttempt]
    state: RunState
    marks: list[Mark]
    validated: bool
    can_change_settings: bool


def _facts(s: Session, attempts: Sequence[SimulationAttempt]) -> list[AttemptFacts]:
    """The facts of each attempt; a code the system set is copied into the attempt."""
    numbers = {a.id: a.number for a in attempts}
    facts = []
    for attempt in attempts:
        try:
            view = jobs.get_job(attempt.job_id)
            status, error, finished_at = view.status.value, view.error, view.finished_at
        except jobs.JobNotFound:
            # the attempt row is written just before its job is submitted
            status, error, finished_at = "queued", None, None
        fact = AttemptFacts(
            number=attempt.number,
            kind=attempt.kind,
            outcome=attempt.outcome,
            job_status=status,
            job_error_code=error.code.value if error else None,
            travel_reached_mm=attempt.travel_reached_mm,
            sim_time_reached=attempt.sim_time_reached,
            repeat_of_number=numbers.get(attempt.repeat_of) if attempt.repeat_of else None,
        )
        outcome = effective_outcome(fact)
        if outcome is not None and outcome != attempt.outcome:
            attempt.outcome = outcome
            attempt.reason = reason_text(outcome)
            attempt.ended_at = attempt.ended_at or finished_at or _now()
            s.flush()
        facts.append(fact)
    _end_run_if_final(s, attempts, facts)
    return facts


def _end_run_if_final(
    s: Session, attempts: Sequence[SimulationAttempt], facts: Sequence[AttemptFacts]
) -> None:
    """Set the run's end when the last attempt's outcome is final (research R7).

    A ``worker_lost`` attempt that is not itself a repeat waits for its repeat (REQ-RN-048).
    """
    if not facts:
        return
    last = facts[-1]
    outcome = effective_outcome(last)
    if outcome is None:
        return
    if outcome == "worker_lost" and last.kind != "repeat":
        return
    # ended_early or a stall of a default first attempt waits for the retry (REQ-RN-040)
    if (
        outcome in ("ended_early", "solver_stalled")
        and last.kind != "retry"
        and str(attempts[-1].settings.get("origin", "")) == "default"
        and all(a.kind != "retry" for a in attempts)
    ):
        return
    end_run(s, attempts[-1].run_id)


def read_run(run_id: uuid.UUID) -> RunRecord | None:
    """The run with its derived state, or ``None`` if it does not exist (any more)."""
    with session_scope() as s:
        run = s.get(SimulationRun, run_id)
        if run is None:
            return None
        attempts = list_attempts(s, run_id)
        facts = _facts(s, attempts)
        state = derive_state(facts, cancel_requested=run.cancel_requested_at is not None)
        marks = [Mark.model_validate(m) for m in run.marks]
        last = attempts[-1] if attempts else None
        if state is RunState.INCOMPLETE and last is not None and last.outcome:
            # the last attempt: the run shows its settings and output (REQ-RN-047)
            travel = last.travel_reached_mm if last.total_travel_mm is not None else None
            share = None
            if travel is None and last.sim_time_reached is not None and last.total_time_s:
                share = last.sim_time_reached / last.total_time_s
            marks = [m for m in marks if m.code != "incomplete"]
            marks.append(incomplete_mark(travel, last.outcome, share=share))
        origin = str(last.settings.get("origin", run.settings_origin)) if last else ""
        validated = is_validated(
            state,
            model_kind=run.model_kind,
            settings_origin=origin,
            mark_codes=[m.code for m in marks],
            automatic_changes=last.automatic_changes if last else [],
        )
        return RunRecord(
            run=run,
            attempts=attempts,
            state=state,
            marks=marks,
            validated=validated,
            can_change_settings=can_change_settings(state, last.outcome if last else None),
        )
