"""Database access for runs and their attempts (spec 010 data-model.md).

Functions take an open session; callers own the transaction (``core.db.session_scope``).
"""

import uuid
from collections.abc import Sequence
from datetime import UTC, datetime
from enum import StrEnum

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from febio_platform.simulation.internal.models import SimulationAttempt, SimulationRun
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


def set_attempt_job(s: Session, attempt_id: uuid.UUID, job_id: uuid.UUID) -> None:
    attempt = s.get(SimulationAttempt, attempt_id)
    if attempt is not None:
        attempt.job_id = job_id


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
