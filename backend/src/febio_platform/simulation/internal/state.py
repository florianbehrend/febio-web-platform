"""The run state, derived from the attempts and their jobs, never stored (research R7).

See spec 010 data-model.md "Derived run state" and "Validation rules".
"""

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

from febio_platform.simulation.schemas import Mark

#: A normal termination counts as reaching the full travel from this share of the time on.
FULL_SHARE = 1.0 - 1e-6

#: Job error codes the system sets; they win over what the handler recorded (research R7).
SYSTEM_CODES = ("solver_stalled", "solver_killed", "worker_lost", "timeout")

_REASONS = {
    "ended_early": "the solver ended before the full travel",
    "solver_stalled": "the solver stopped making progress",
    "timeout": "time limit reached",
    "solver_killed": "the solver was stopped by the system, for example for lack of memory",
    "worker_lost": (
        "the solver worker was stopped, for example by an update of the platform; "
        "you can start the run again"
    ),
    "prepare_failed": "the input could not be prepared",
    "platform_error": "an error in the platform stopped the attempt",
    "cancelled": "cancelled by the user",
}


class RunState(StrEnum):
    """REQ-RN-031."""

    WAITING = "waiting"
    RUNNING = "running"
    RETRYING = "retrying"
    FINISHED = "finished"
    INCOMPLETE = "incomplete"
    FAILED = "failed"
    CANCELLED = "cancelled"


ENDED_STATES = (RunState.FINISHED, RunState.INCOMPLETE, RunState.FAILED, RunState.CANCELLED)


@dataclass(frozen=True)
class AttemptFacts:
    """What the state of a run depends on, per attempt."""

    number: int
    kind: str
    outcome: str | None
    job_status: str
    job_error_code: str | None
    travel_reached_mm: float | None
    sim_time_reached: float | None
    repeat_of_number: int | None = None


def attempt_outcome(*, succeeded: bool, share: float | None) -> str:
    """``normal`` only for a normal termination at the full travel (REQ-RN-031, edge case)."""
    if succeeded and share is not None and share >= FULL_SHARE:
        return "normal"
    return "ended_early"


def effective_outcome(attempt: AttemptFacts) -> str | None:
    """The job's code where the system set one, else what the handler recorded."""
    if attempt.job_status == "failed":
        if attempt.job_error_code in SYSTEM_CODES:
            return attempt.job_error_code
        return attempt.outcome or "platform_error"
    if attempt.job_status in ("queued", "running"):
        return None
    return attempt.outcome


def reason_text(code: str, detail: str | None = None) -> str:
    """The reason in plain words (REQ-RN-047); ``detail`` says what could not be prepared."""
    text = _REASONS.get(code, code.replace("_", " "))
    return f"{text}: {detail}" if detail else text


def _converged(attempt: AttemptFacts) -> bool:
    return (attempt.travel_reached_mm or 0.0) > 0 or (attempt.sim_time_reached or 0.0) > 0


def derive_state(attempts: Sequence[AttemptFacts], *, cancel_requested: bool) -> RunState:
    """REQ-RN-031; ``attempts`` in the order of their numbers."""
    if cancel_requested:
        # a solve that ended normally before the stop took effect stays finished (REQ-RN-034)
        if attempts and effective_outcome(attempts[-1]) == "normal":
            return RunState.FINISHED
        return RunState.CANCELLED
    if not attempts:
        return RunState.WAITING
    by_number = {a.number: a for a in attempts}
    last = attempts[-1]
    kind = last.kind
    if kind == "repeat" and last.repeat_of_number in by_number:
        kind = by_number[last.repeat_of_number].kind
    outcome = effective_outcome(last)
    # a lost attempt waits for its repeat (REQ-RN-048); a lost repeat ends the run
    waiting_for_repeat = outcome == "worker_lost" and last.kind != "repeat"
    if outcome is None or waiting_for_repeat:
        if kind == "retry":
            return RunState.RETRYING
        if last.kind == "first" and last.job_status == "queued":
            return RunState.WAITING
        return RunState.RUNNING
    if outcome == "normal":
        return RunState.FINISHED
    if outcome != "prepare_failed" and any(_converged(a) for a in attempts):
        return RunState.INCOMPLETE
    return RunState.FAILED


def incomplete_mark(
    travel_mm: float | None, reason_code: str, *, share: float | None = None
) -> Mark:
    """REQ-RN-047: incomplete, up to which travel, why; the highest force is not a peak."""
    if travel_mm is not None:
        reached = f"{round(travel_mm, 3):g} mm of travel"
    elif share is not None:
        reached = f"{share:.0%} of simulation time"
    else:
        reached = "part of simulation time"
    return Mark(
        code="incomplete",
        text=(
            f"incomplete: reached {reached}; {reason_text(reason_code)}. "
            "Its highest force is not a peak mounting force."
        ),
    )


def is_validated(
    state: RunState,
    *,
    model_kind: str,
    settings_origin: str,
    mark_codes: Sequence[str],
    automatic_changes: Sequence[object],
) -> bool:
    """REQ-RN-065: a finished sector run with default settings, no change and no mark."""
    return (
        state is RunState.FINISHED
        and model_kind == "sector"
        and settings_origin == "default"
        and not mark_codes
        and not automatic_changes
    )


def can_change_settings(state: RunState, last_outcome: str | None) -> bool:
    """REQ-RN-043, REQ-RN-046: from an incomplete or failed run, unless it could not be
    prepared (data-model.md "Validation rules")."""
    return state in (RunState.INCOMPLETE, RunState.FAILED) and last_outcome != "prepare_failed"
