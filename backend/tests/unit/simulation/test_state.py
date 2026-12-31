"""The derived run state (spec 010 data-model.md "Derived run state", research R7)."""

from __future__ import annotations

import pytest

from febio_platform.simulation.internal.state import (
    AttemptFacts,
    RunState,
    attempt_outcome,
    can_change_settings,
    derive_state,
    effective_outcome,
    incomplete_mark,
    is_validated,
    reason_text,
)


def _attempt(
    number: int = 1,
    kind: str = "first",
    *,
    outcome: str | None = None,
    job_status: str = "succeeded",
    job_error_code: str | None = None,
    travel: float | None = None,
    sim_time: float | None = None,
    repeat_of: int | None = None,
) -> AttemptFacts:
    return AttemptFacts(
        number=number,
        kind=kind,
        outcome=outcome,
        job_status=job_status,
        job_error_code=job_error_code,
        travel_reached_mm=travel,
        sim_time_reached=sim_time,
        repeat_of_number=repeat_of,
    )


@pytest.mark.parametrize(
    ("attempts", "cancel", "state"),
    [
        # one case per row of data-model.md "Derived run state"
        ([_attempt(job_status="running")], True, RunState.CANCELLED),
        ([_attempt(job_status="queued")], False, RunState.WAITING),
        ([_attempt(job_status="running")], False, RunState.RUNNING),
        (
            [
                _attempt(outcome="ended_early", travel=1.7, sim_time=1.4),
                _attempt(2, "retry", job_status="queued"),
            ],
            False,
            RunState.RETRYING,
        ),
        (
            [
                _attempt(outcome="ended_early", travel=1.7, sim_time=1.4),
                _attempt(2, "retry", job_status="running"),
            ],
            False,
            RunState.RETRYING,
        ),
        ([_attempt(outcome="normal", travel=4.0, sim_time=2.0)], False, RunState.FINISHED),
        (
            [
                _attempt(outcome="ended_early", travel=1.7, sim_time=1.4),
                _attempt(2, "retry", outcome="normal", travel=4.0, sim_time=2.0),
            ],
            False,
            RunState.FINISHED,
        ),
        ([_attempt(outcome="ended_early", travel=1.7, sim_time=1.4)], False, RunState.INCOMPLETE),
        # converged in step 1 only: travel 0, but a step converged
        ([_attempt(outcome="ended_early", travel=0.0, sim_time=0.5)], False, RunState.INCOMPLETE),
        (
            [
                _attempt(outcome="ended_early", travel=1.7, sim_time=1.4),
                _attempt(2, "retry", outcome="ended_early", travel=0.0, sim_time=None),
            ],
            False,
            RunState.INCOMPLETE,
        ),
        ([_attempt(outcome="ended_early", travel=None, sim_time=None)], False, RunState.FAILED),
        ([_attempt(outcome="prepare_failed")], False, RunState.FAILED),
        # the job failed before the solver started, without an outcome recorded
        (
            [_attempt(job_status="failed", job_error_code="job_error")],
            False,
            RunState.FAILED,
        ),
    ],
)
def test_req_rn_031_derived_state(
    attempts: list[AttemptFacts], cancel: bool, state: RunState
) -> None:
    """REQ-RN-031: one case per row of data-model.md "Derived run state"."""
    assert derive_state(attempts, cancel_requested=cancel) is state


def test_req_rn_034_cancel_after_normal_end_is_finished() -> None:
    """REQ-RN-034: a cancel that arrives after the last poll of a solve that then ends
    normally leaves the run finished; any other last attempt makes it cancelled."""
    normal = _attempt(outcome="normal", travel=4.0, sim_time=2.0)
    assert derive_state([normal], cancel_requested=True) is RunState.FINISHED
    early = _attempt(outcome="ended_early", travel=1.7, sim_time=1.4)
    assert derive_state([normal, early], cancel_requested=True) is RunState.CANCELLED
    assert derive_state([early, normal], cancel_requested=True) is RunState.FINISHED


@pytest.mark.parametrize(
    ("travel", "sim_time", "state"),
    [(2.0, 1.5, RunState.INCOMPLETE), (None, None, RunState.FAILED)],
)
def test_req_rn_039_platform_error(
    travel: float | None, sim_time: float | None, state: RunState
) -> None:
    """REQ-RN-039: an error of the platform is its own outcome; settings can be changed."""
    attempt = _attempt(
        outcome="platform_error",
        job_status="failed",
        job_error_code="job_error",
        travel=travel,
        sim_time=sim_time,
    )
    assert effective_outcome(attempt) == "platform_error"
    assert derive_state([attempt], cancel_requested=False) is state
    assert can_change_settings(state, "platform_error")
    assert reason_text("platform_error", "disk full") == (
        "an error in the platform stopped the attempt: disk full"
    )


def test_req_rn_031_normal_termination_before_full_travel_is_a_failure() -> None:
    """REQ-RN-031, edge case: normal termination short of the full travel ended early."""
    assert attempt_outcome(succeeded=True, share=1.0) == "normal"
    assert attempt_outcome(succeeded=True, share=0.6) == "ended_early"
    assert attempt_outcome(succeeded=False, share=1.0) == "ended_early"


@pytest.mark.parametrize(("repeated_kind", "state"), [("first", "running"), ("retry", "retrying")])
def test_req_rn_031_repeat_keeps_the_state_of_the_attempt_it_repeats(
    repeated_kind: str, state: str
) -> None:
    """Research R7: a repeat after ``worker_lost`` is running or retrying, as its original."""
    lost = _attempt(
        2 if repeated_kind == "retry" else 1,
        repeated_kind,
        job_status="failed",
        job_error_code="worker_lost",
    )
    earlier = [_attempt(outcome="ended_early", travel=1.0, sim_time=1.2)]
    before = earlier if repeated_kind == "retry" else []
    for job_status in ("queued", "running"):
        repeat = _attempt(lost.number + 1, "repeat", job_status=job_status, repeat_of=lost.number)
        assert derive_state([*before, lost, repeat], cancel_requested=False) == state


def test_req_rn_048_lost_attempt_waits_for_its_repeat() -> None:
    """REQ-RN-048: a lost attempt without a repeat yet is still active, not ended."""
    lost = _attempt(job_status="failed", job_error_code="worker_lost", travel=1.0, sim_time=1.2)
    assert derive_state([lost], cancel_requested=False) is RunState.RUNNING
    repeat = _attempt(2, "repeat", job_status="failed", job_error_code="worker_lost", repeat_of=1)
    assert derive_state([lost, repeat], cancel_requested=False) is RunState.INCOMPLETE


def test_req_rn_031_time_limit_is_outcome_timeout() -> None:
    """Data-model.md: a time-limited attempt keeps ``outcome = timeout``, never ended_early."""
    timed_out = _attempt(job_status="failed", job_error_code="timeout", travel=2.0, sim_time=1.5)
    assert effective_outcome(timed_out) == "timeout"
    assert reason_text("timeout") == "time limit reached"
    assert derive_state([timed_out], cancel_requested=False) is RunState.INCOMPLETE


@pytest.mark.parametrize(
    ("job_status", "code", "recorded", "outcome"),
    [
        ("queued", None, None, None),
        ("running", None, None, None),
        ("succeeded", None, "normal", "normal"),
        ("failed", "solver_stalled", "solver_stalled", "solver_stalled"),
        ("failed", "solver_stalled", None, "solver_stalled"),
        ("failed", "solver_killed", None, "solver_killed"),
        ("failed", "worker_lost", None, "worker_lost"),
        ("failed", "timeout", None, "timeout"),
        ("failed", "job_error", None, "platform_error"),
        ("failed", "job_error", "prepare_failed", "prepare_failed"),
        # a code the system set wins over what the handler recorded before it was stopped
        ("failed", "timeout", "ended_early", "timeout"),
    ],
)
def test_req_rn_047_effective_outcome(
    job_status: str, code: str | None, recorded: str | None, outcome: str | None
) -> None:
    """REQ-RN-047, research R7: the job's code where the system set one, else the record."""
    attempt = _attempt(outcome=recorded, job_status=job_status, job_error_code=code)
    assert effective_outcome(attempt) == outcome


def test_req_rn_047_reasons_in_plain_words() -> None:
    """REQ-RN-047: every reason code has plain words; REQ-RN-048 names the next step."""
    for code in (
        "ended_early",
        "solver_stalled",
        "timeout",
        "solver_killed",
        "worker_lost",
        "prepare_failed",
        "cancelled",
    ):
        text = reason_text(code)
        assert text and "_" not in text
    assert "start the run again" in reason_text("worker_lost")
    assert reason_text("prepare_failed", "no geometry").endswith("no geometry")


def test_req_rn_047_incomplete_mark() -> None:
    """REQ-RN-047: incomplete, up to which travel, why; the highest force is not a peak."""
    mark = incomplete_mark(1.7, "ended_early")
    assert mark.code == "incomplete"
    assert "1.7 mm" in mark.text
    assert reason_text("ended_early") in mark.text
    assert "not a peak mounting force" in mark.text
    assert "of simulation time" in incomplete_mark(None, "timeout").text


@pytest.mark.parametrize(
    ("state", "kind", "origin", "marks", "changes", "validated"),
    [
        (RunState.FINISHED, "sector", "default", (), (), True),
        (RunState.FINISHED, "full3d", "default", ("full3d",), (), False),
        (RunState.FINISHED, "sector", "sharp_corner", ("settings_changed",), ("x",), False),
        (RunState.FINISHED, "sector", "user", ("settings_changed_by_user",), (), False),
        (RunState.FINISHED, "sector", "default", ("deformable_contact",), (), False),
        (RunState.FINISHED, "sector", "default", (), ("corners rounded",), False),
        (RunState.INCOMPLETE, "sector", "default", (), (), False),
    ],
)
def test_req_rn_065_validated(
    state: RunState,
    kind: str,
    origin: str,
    marks: tuple[str, ...],
    changes: tuple[str, ...],
    validated: bool,
) -> None:
    """REQ-RN-065: validated only for a finished sector run with default settings, no change
    and no mark."""
    assert (
        is_validated(
            state,
            model_kind=kind,
            settings_origin=origin,
            mark_codes=marks,
            automatic_changes=changes,
        )
        is validated
    )


@pytest.mark.parametrize(
    ("state", "last_outcome", "allowed"),
    [
        (RunState.INCOMPLETE, "ended_early", True),
        (RunState.FAILED, "ended_early", True),
        (RunState.FAILED, "timeout", True),
        (RunState.FAILED, "prepare_failed", False),
        (RunState.FINISHED, "normal", False),
        (RunState.RUNNING, None, False),
        (RunState.CANCELLED, "cancelled", False),
    ],
)
def test_req_rn_043_can_change_settings(
    state: RunState, last_outcome: str | None, allowed: bool
) -> None:
    """REQ-RN-043, REQ-RN-046, data-model.md "Validation rules"."""
    assert can_change_settings(state, last_outcome) is allowed
