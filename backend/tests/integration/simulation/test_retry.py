"""US4: one automatic retry with the sharp-corner settings (spec 010, T043).

Each attempt gets its own scripted solver (``attempt_helpers.scripted_attempts``); jobs run in
this process, one ``run_jobs()`` per attempt.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text, update

from febio_platform.core.db import session_scope
from febio_platform.simulation import SHARP_CORNER_SETTINGS, ModelRefused
from febio_platform.simulation.internal import repository as repo
from febio_platform.simulation.internal.models import SimulationRun
from febio_platform.simulation.internal.state import RunState, incomplete_mark, reason_text
from febio_platform.solver_adapter import SolverKilled, SolverStalled, SolverTimedOut
from tests.integration.simulation import attempt_helpers as h

pytestmark = pytest.mark.integration

RunJobs = Callable[[], list[uuid.UUID]]

#: REQ-RN-042: the four automatic changes of the sharp-corner settings, named in one text.
SHARP_CORNER_CHANGES = [
    "corners rounded by 0.1 mm, finer rigid profiles, two-pass contact, softer contact"
]
ENDS_EARLY = (0.25, 0.5, 0.6)


def _record(run_id: uuid.UUID) -> repo.RunRecord:
    record = repo.read_run(run_id)
    assert record is not None
    return record


def _cancel(run_id: uuid.UUID) -> None:
    with session_scope() as s:
        s.execute(
            update(SimulationRun)
            .where(SimulationRun.id == run_id)
            .values(cancel_requested_at=datetime.now(UTC))
        )


def test_req_rn_040_retry_after_ended_early(
    api: TestClient, run_jobs: RunJobs, monkeypatch: pytest.MonkeyPatch
) -> None:
    """REQ-RN-040: an attempt with default settings that ends early is solved once more with
    the sharp-corner settings; the run is "retrying" meanwhile, then "finished"."""
    run_id = h.create_run(h.create_setup(api))
    with h.scripted_attempts(monkeypatch, h.ScriptedAdapter(ENDS_EARLY), h.ScriptedAdapter()):
        run_jobs()
        record = _record(run_id)
        assert record.state is RunState.RETRYING
        first, retry = record.attempts
        assert first.outcome == "ended_early"
        assert (retry.kind, retry.outcome) == ("retry", None)
        assert retry.settings == SHARP_CORNER_SETTINGS.model_dump(mode="json")
        run_jobs()

    record = _record(run_id)
    assert record.state is RunState.FINISHED
    assert [a.outcome for a in record.attempts] == ["ended_early", "normal"]
    assert not record.validated


def test_req_rn_040_retry_after_stall(
    api: TestClient, run_jobs: RunJobs, monkeypatch: pytest.MonkeyPatch
) -> None:
    """REQ-RN-040, REQ-SR-037: a stall fails the job with its code and is still retried."""
    run_id = h.create_run(h.create_setup(api))
    stall = h.ScriptedAdapter((0.25, 0.5), error=SolverStalled(600, 1.2))
    with h.scripted_attempts(monkeypatch, stall, h.ScriptedAdapter()):
        run_jobs()
        record = _record(run_id)
        assert record.state is RunState.RETRYING
        assert [a.kind for a in record.attempts] == ["first", "retry"]
        assert record.attempts[0].outcome == "solver_stalled"
        run_jobs()

    assert _record(run_id).state is RunState.FINISHED


def _fail_as_worker_lost(run_id: uuid.UUID) -> None:
    """What the jobs module records when the worker dies under a running job (REQ-SR-036)."""
    with session_scope() as s:
        [attempt] = repo.list_attempts(s, run_id)
        s.execute(
            text(
                "UPDATE job SET status = 'failed', error_code = 'worker_lost', "
                "error_message = 'worker stopped', finished_at = now() WHERE id = :id"
            ),
            {"id": attempt.job_id},
        )


@pytest.mark.parametrize(
    "ending", ["timeout", "solver_killed", "cancelled", "worker_lost", "prepare_failed"]
)
def test_req_rn_040_no_retry_after_timeout_killed_cancelled_worker_lost_prepare_failed(
    api: TestClient, run_jobs: RunJobs, monkeypatch: pytest.MonkeyPatch, ending: str
) -> None:
    """REQ-RN-040: these endings never lead to the retry."""
    run_id = h.create_run(h.create_setup(api))
    if ending == "worker_lost":
        _fail_as_worker_lost(run_id)
        assert run_jobs() == []
        record = _record(run_id)
        assert [a.kind for a in record.attempts] == ["first"]
        assert record.state is RunState.RUNNING  # waits for its repeat (REQ-RN-048)
        return

    adapter = {
        "timeout": h.ScriptedAdapter((0.25, 0.5), error=SolverTimedOut(3600, 1.2)),
        "solver_killed": h.ScriptedAdapter((0.25, 0.5), error=SolverKilled(1.2)),
        "cancelled": h.ScriptedAdapter(
            ENDS_EARLY, during=lambda i: _cancel(run_id) if i == 1 else None
        ),
        "prepare_failed": h.ScriptedAdapter(),
    }[ending]
    with h.scripted_attempts(monkeypatch, adapter):
        if ending == "prepare_failed":

            def refuse(*_args: object) -> None:
                raise ModelRefused("no_geometry", "The setup has no geometry.")

            monkeypatch.setattr(h.attempt_job, "measure", refuse)
        run_jobs()
        assert run_jobs() == []

    record = _record(run_id)
    [attempt] = record.attempts
    assert attempt.outcome == ending


def test_req_rn_040_no_retry_when_first_used_sharp_corner_settings(
    api: TestClient, run_jobs: RunJobs, monkeypatch: pytest.MonkeyPatch
) -> None:
    """REQ-RN-040, edge case: a first attempt that already used the sharp-corner settings is
    not retried; the choices of REQ-RN-043 are offered at once."""
    run_id = h.create_run(h.create_setup(api), SHARP_CORNER_SETTINGS)
    with h.scripted_attempts(monkeypatch, h.ScriptedAdapter(ENDS_EARLY)):
        run_jobs()
        assert run_jobs() == []

    record = _record(run_id)
    assert [a.kind for a in record.attempts] == ["first"]
    assert record.state is RunState.INCOMPLETE
    assert record.can_change_settings


def test_req_rn_042_retry_marks_and_changes(
    api: TestClient, run_jobs: RunJobs, monkeypatch: pytest.MonkeyPatch
) -> None:
    """REQ-RN-042: the retry names all four changes, is marked "settings changed, not
    validated" and records the largest penetration."""
    run_id = h.create_run(h.create_setup(api))
    with h.scripted_attempts(monkeypatch, h.ScriptedAdapter(ENDS_EARLY), h.ScriptedAdapter()):
        run_jobs()
        run_jobs()

    record = _record(run_id)
    first, retry = record.attempts
    assert first.automatic_changes == []
    assert retry.automatic_changes == SHARP_CORNER_CHANGES
    assert retry.max_penetration_mm == pytest.approx(h.PENETRATION_MM)
    [mark] = [m for m in record.marks if m.code == "settings_changed"]
    assert mark.text == "settings changed, not validated"
    assert record.state is RunState.FINISHED
    assert not record.validated


def test_req_rn_043_incomplete_after_failed_retry(
    api: TestClient, run_jobs: RunJobs, monkeypatch: pytest.MonkeyPatch
) -> None:
    """REQ-RN-043: a retry that ends early too leaves the run incomplete, with travel, reason
    and log excerpt, and offers to change settings; there is no third attempt."""
    run_id = h.create_run(h.create_setup(api))
    with h.scripted_attempts(
        monkeypatch, h.ScriptedAdapter(ENDS_EARLY), h.ScriptedAdapter((0.25, 0.7))
    ):
        run_jobs()
        run_jobs()
        assert run_jobs() == []

    record = _record(run_id)
    assert record.state is RunState.INCOMPLETE
    _, retry = record.attempts
    assert retry.outcome == "ended_early"
    assert retry.reason == reason_text("ended_early")
    assert retry.travel_reached_mm is not None and 0 < retry.travel_reached_mm < 4.0
    assert retry.log_excerpt
    assert record.can_change_settings
    assert record.run.ended_at is not None


@pytest.mark.parametrize(
    ("error", "code"),
    [
        (SolverStalled(600, 1.2), "solver_stalled"),
        (SolverKilled(1.2), "solver_killed"),
        (SolverTimedOut(3600, 1.2), "timeout"),
    ],
)
def test_req_rn_047_incomplete_reason_codes(
    api: TestClient,
    run_jobs: RunJobs,
    monkeypatch: pytest.MonkeyPatch,
    error: Exception,
    code: str,
) -> None:
    """REQ-RN-047: the incomplete run names the retry's reason in plain words."""
    run_id = h.create_run(h.create_setup(api))
    with h.scripted_attempts(
        monkeypatch, h.ScriptedAdapter(ENDS_EARLY), h.ScriptedAdapter((0.25, 0.5), error=error)
    ):
        run_jobs()
        run_jobs()
        assert run_jobs() == []

    record = _record(run_id)
    assert record.state is RunState.INCOMPLETE
    assert record.attempts[-1].outcome == code
    [mark] = [m for m in record.marks if m.code == "incomplete"]
    assert reason_text(code) in mark.text


def test_req_rn_047_incomplete_mark_describes_last_attempt(
    api: TestClient, run_jobs: RunJobs, monkeypatch: pytest.MonkeyPatch
) -> None:
    """REQ-RN-047: the mark names the travel and the reason of the last attempt, whose
    settings and output the run shows, even where an earlier attempt got further."""
    run_id = h.create_run(h.create_setup(api))
    with h.scripted_attempts(
        monkeypatch, h.ScriptedAdapter((0.25, 0.5, 0.8)), h.ScriptedAdapter((0.25, 0.65))
    ):
        run_jobs()
        run_jobs()

    record = _record(run_id)
    first, retry = record.attempts
    assert retry.travel_reached_mm is not None and first.travel_reached_mm is not None
    assert 0 < retry.travel_reached_mm < first.travel_reached_mm
    [mark] = [m for m in record.marks if m.code == "incomplete"]
    assert mark == incomplete_mark(retry.travel_reached_mm, "ended_early")


def test_cancel_during_retry_is_cancelled(
    api: TestClient, run_jobs: RunJobs, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Edge case: a cancel during the retry stops it; the run is cancelled, no third attempt."""
    run_id = h.create_run(h.create_setup(api))
    retry = h.ScriptedAdapter(during=lambda i: _cancel(run_id) if i == 1 else None)
    with h.scripted_attempts(monkeypatch, h.ScriptedAdapter(ENDS_EARLY), retry):
        run_jobs()
        run_jobs()
        assert run_jobs() == []

    record = _record(run_id)
    assert record.state is RunState.CANCELLED
    assert [a.outcome for a in record.attempts] == ["ended_early", "cancelled"]


def test_req_rn_058_retry_submitted_logged(
    api: TestClient,
    run_jobs: RunJobs,
    monkeypatch: pytest.MonkeyPatch,
    log_capture: list[dict[str, object]],
) -> None:
    """REQ-RN-058: ``run_retry_submitted`` with its fields (contracts/configuration-and-logs.md)."""
    setup_id = h.create_setup(api)
    run_id = h.create_run(setup_id)
    with h.scripted_attempts(monkeypatch, h.ScriptedAdapter(ENDS_EARLY)):
        run_jobs()

    [event] = [e for e in log_capture if e["event"] == "run_retry_submitted"]
    assert event["setup_id"] == str(setup_id)
    assert event["run_id"] == str(run_id)
    assert event["attempt"] == 2
    assert event["model_kind"] == "sector"
    assert event["settings_origin"] == "sharp_corner"
    assert isinstance(event["travel_reached_mm"], float) and event["travel_reached_mm"] > 0
    assert event["reason"] == reason_text("ended_early")
