"""US2: one attempt solved in the solver worker, with its outputs kept (spec 010, T034).

The job runs in this process through the jobs module (``run_jobs``), with a scripted solver
and the synthetic sector case (``attempt_helpers``).
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

import pytest
from celery.exceptions import SoftTimeLimitExceeded
from fastapi.testclient import TestClient
from sqlalchemy import text, update

from febio_platform import jobs
from febio_platform.core.db import session_scope
from febio_platform.simulation import (
    DEFAULT_SETTINGS,
    SHARP_CORNER_SETTINGS,
    BuiltModel,
    ModelRefused,
    build_model,
)
from febio_platform.simulation.internal import attempt_job
from febio_platform.simulation.internal import repository as repo
from febio_platform.simulation.internal.models import SimulationRun
from febio_platform.simulation.internal.state import RunState, reason_text
from febio_platform.solver_adapter import (
    SolverError,
    SolverKilled,
    SolverStalled,
    SolverTimedOut,
    StopReason,
)
from tests.integration.simulation import attempt_helpers as h
from tests.unit.simulation import cases

pytestmark = pytest.mark.integration

RunJobs = Callable[[], list[uuid.UUID]]


def _built() -> BuiltModel:
    return build_model(
        cases.snapshot(),
        cases.mesh_info(),
        {cases.SEAL: cases.seal_mesh()},
        cases.measurements(),
        DEFAULT_SETTINGS,
    )


def _record(run_id: uuid.UUID) -> repo.RunRecord:
    record = repo.read_run(run_id)
    assert record is not None
    return record


def test_req_rn_032_outputs_kept(
    api: TestClient,
    run_jobs: RunJobs,
    storage_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """REQ-RN-032: output files, log excerpt, travel, run time and metadata stay with the run."""
    run_id = h.create_run(h.create_setup(api))
    with h.scripted(monkeypatch, h.ScriptedAdapter()) as adapter:
        run_jobs()

    record = _record(run_id)
    assert record.state is RunState.FINISHED
    [attempt] = record.attempts
    assert attempt.outcome == "normal"
    assert attempt.reason is None
    output = storage_dir / "runs" / str(run_id) / "attempt-1" / "output"
    assert sorted(p.name for p in output.iterdir()) == [
        "gap_seal.txt",
        "model.xplt",
        "rigid_force.txt",
    ]
    assert (storage_dir / "runs" / str(run_id) / "attempt-1" / "model" / "model.json").is_file()
    excerpt = (attempt.log_excerpt or "").splitlines()
    assert len(excerpt) == 100
    assert excerpt[-1] == f"log line {h.LOG_LINES - 1}"
    assert attempt.travel_reached_mm == pytest.approx(4.0)
    assert attempt.total_travel_mm == pytest.approx(4.0)
    assert attempt.sim_time_reached == pytest.approx(adapter.total_time)
    assert attempt.run_time_s is not None and attempt.run_time_s >= 0
    assert attempt.started_at is not None and attempt.ended_at is not None
    assert attempt.force_scale == pytest.approx(120.0)
    assert attempt.max_penetration_mm == pytest.approx(h.PENETRATION_MM)
    assert attempt.automatic_changes == []
    assert record.run.ended_at is not None
    assert adapter.options["threads"] == 2
    assert record.validated


def test_req_rn_038_solver_limit_leaves_time_to_keep_output(
    api: TestClient, run_jobs: RunJobs, monkeypatch: pytest.MonkeyPatch
) -> None:
    """REQ-RN-038: the solver gets the job's limit less the time used and the margin, so the
    adapter's own limit ends the solve before the job's."""
    h.create_run(h.create_setup(api))
    with h.scripted(monkeypatch, h.ScriptedAdapter()) as adapter:
        run_jobs()

    limit = 3600 - attempt_job.FINISH_MARGIN_SECONDS
    assert limit - 5 <= adapter.options["max_runtime_seconds"] <= limit


def test_req_rn_038_job_time_limit_keeps_output_and_ends_run(
    api: TestClient,
    run_jobs: RunJobs,
    storage_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """REQ-RN-038, REQ-RN-032: should the job's own limit fire during the solve, what the
    solver wrote is kept, the run ends, and the attempt reads as ``timeout``."""
    run_id = h.create_run(h.create_setup(api))

    def soft_limit(i: int) -> None:
        if i == 2:
            raise SoftTimeLimitExceeded()

    with h.scripted(monkeypatch, h.ScriptedAdapter(during=soft_limit)):
        [job_id] = run_jobs()

    view = jobs.get_job(job_id)
    assert view.error is not None and view.error.code.value == "timeout"
    record = _record(run_id)
    [attempt] = record.attempts
    assert attempt.outcome == "timeout"
    assert attempt.reason == reason_text("timeout")
    assert record.state is RunState.INCOMPLETE
    assert attempt.travel_reached_mm is not None and attempt.travel_reached_mm > 0
    output = storage_dir / "runs" / str(run_id) / "attempt-1" / "output"
    assert sorted(p.name for p in output.iterdir())
    assert record.run.ended_at is not None


def test_req_rn_039_platform_error_during_solve(
    api: TestClient,
    run_jobs: RunJobs,
    storage_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """REQ-RN-039: another error during the solve is its own outcome, not "could not be
    prepared": the output is kept, the run ends incomplete, settings can be changed and no
    retry follows."""
    run_id = h.create_run(h.create_setup(api))

    def disk_full(i: int) -> None:
        if i == 2:
            raise OSError("disk full")

    with h.scripted_attempts(monkeypatch, h.ScriptedAdapter(during=disk_full)):
        [job_id] = run_jobs()
        assert run_jobs() == []

    assert jobs.get_job(job_id).status is jobs.JobStatus.FAILED
    record = _record(run_id)
    [attempt] = record.attempts
    assert attempt.outcome == "platform_error"
    assert attempt.reason == reason_text("platform_error", "disk full")
    assert attempt.travel_reached_mm is not None and attempt.travel_reached_mm > 0
    assert record.state is RunState.INCOMPLETE
    assert record.can_change_settings
    output = storage_dir / "runs" / str(run_id) / "attempt-1" / "output"
    assert sorted(p.name for p in output.iterdir())
    assert record.run.ended_at is not None


def test_req_rn_039_keep_outputs_failure_still_ends_run(
    api: TestClient,
    run_jobs: RunJobs,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """REQ-RN-032, REQ-RN-039: if keeping the solver's output fails after a normal solve, the
    attempt is ``platform_error`` and the run ends, not "the input could not be prepared"."""
    run_id = h.create_run(h.create_setup(api))

    def disk_full(*_args: object) -> None:
        raise OSError("disk full")

    with h.scripted(monkeypatch, h.ScriptedAdapter()):
        monkeypatch.setattr(attempt_job.storage, "keep_outputs", disk_full)
        [job_id] = run_jobs()

    assert jobs.get_job(job_id).status is jobs.JobStatus.FAILED
    record = _record(run_id)
    [attempt] = record.attempts
    assert attempt.outcome == "platform_error"
    assert attempt.reason == reason_text("platform_error", "disk full")
    assert record.run.ended_at is not None
    assert record.state is RunState.INCOMPLETE


def test_req_rn_039_unrecorded_job_error_is_platform_error(
    api: TestClient, run_jobs: RunJobs
) -> None:
    """REQ-RN-039: a job that failed without a recorded outcome is ``platform_error``, not
    ``prepare_failed``, and the run ends."""
    run_id = h.create_run(h.create_setup(api))
    with session_scope() as s:
        [attempt] = repo.list_attempts(s, run_id)
        s.execute(
            text(
                "UPDATE job SET status = 'failed', error_code = 'job_error', "
                "error_message = 'database unavailable', finished_at = now() WHERE id = :id"
            ),
            {"id": attempt.job_id},
        )
    record = _record(run_id)
    [attempt] = record.attempts
    assert attempt.outcome == "platform_error"
    assert attempt.reason == reason_text("platform_error")
    assert "database unavailable" not in (attempt.reason or "")
    assert record.run.ended_at is not None
    assert record.can_change_settings


def test_req_rn_038_job_timeout_without_handler_ends_run(
    api: TestClient,
) -> None:
    """REQ-RN-038: a hard time limit that kills the job before the handler records anything
    still ends the run when it is read."""
    run_id = h.create_run(h.create_setup(api))
    with session_scope() as s:
        [attempt] = repo.list_attempts(s, run_id)
        s.execute(
            text(
                "UPDATE job SET status = 'failed', error_code = 'timeout', "
                "error_message = 'job exceeded its maximum run time', finished_at = now() "
                "WHERE id = :id"
            ),
            {"id": attempt.job_id},
        )
        s.execute(
            text(
                "UPDATE simulation_attempt SET travel_reached_mm = 2.0, sim_time_reached = 1.5 "
                "WHERE id = :id"
            ),
            {"id": attempt.id},
        )
    record = _record(run_id)
    assert record.attempts[0].outcome == "timeout"
    assert record.state is RunState.INCOMPLETE
    assert record.run.ended_at is not None


def test_attempt_is_stored_with_the_submitted_job_id(api: TestClient) -> None:
    """The attempt's job id is the id the jobs module knows, written before the job runs."""
    run_id = h.create_run(h.create_setup(api))
    [attempt] = _record(run_id).attempts
    assert jobs.get_job(attempt.job_id).job_id == attempt.job_id


def test_req_sr_037_stall_keeps_its_code_when_finish_fails(
    api: TestClient, run_jobs: RunJobs, monkeypatch: pytest.MonkeyPatch
) -> None:
    """REQ-SR-037: if recording the stall fails, the job still fails as ``solver_stalled``."""
    run_id = h.create_run(h.create_setup(api), SHARP_CORNER_SETTINGS)

    def disk_full(*_args: object) -> None:
        raise OSError("disk full")

    with h.scripted(monkeypatch, h.ScriptedAdapter((0.25, 0.5), error=SolverStalled(600, 1.2))):
        monkeypatch.setattr(attempt_job.storage, "keep_outputs", disk_full)
        [job_id] = run_jobs()

    view = jobs.get_job(job_id)
    assert view.error is not None and view.error.code.value == "solver_stalled"
    assert _record(run_id).attempts[0].outcome == "solver_stalled"


def test_req_rn_035_queued_attempt_of_a_deleted_run_removes_files(
    api: TestClient,
    run_jobs: RunJobs,
    storage_dir: Path,
) -> None:
    """REQ-RN-035: a job that starts after the run was deleted removes the run's files."""
    run_id = h.create_run(h.create_setup(api))
    with session_scope() as s:
        run = repo.get_run(s, run_id)
        assert run is not None
        s.delete(run)
    assert (storage_dir / "runs" / str(run_id)).is_dir()
    run_jobs()
    assert not (storage_dir / "runs" / str(run_id)).exists()


def test_req_rn_047_force_only_incomplete_mark_names_the_share(api: TestClient) -> None:
    """REQ-RN-047: without travel, the incomplete mark names the share of simulation time."""
    run_id = h.create_run(h.create_setup(api))
    with session_scope() as s:
        [attempt] = repo.list_attempts(s, run_id)
        s.execute(
            text(
                "UPDATE simulation_attempt SET total_travel_mm = NULL, travel_reached_mm = NULL, "
                "sim_time_reached = 0.4, total_time_s = 1.0 WHERE id = :id"
            ),
            {"id": attempt.id},
        )
        s.execute(
            text(
                "UPDATE job SET status = 'failed', error_code = 'timeout', "
                "error_message = 'job exceeded its maximum run time', finished_at = now() "
                "WHERE id = :id"
            ),
            {"id": attempt.job_id},
        )
    record = _record(run_id)
    assert record.state is RunState.INCOMPLETE
    [mark] = [m for m in record.marks if m.code == "incomplete"]
    assert "40% of simulation time" in mark.text
    assert "part of simulation time" not in mark.text


def test_req_rn_031_success_without_sim_time_is_normal(
    api: TestClient, run_jobs: RunJobs, monkeypatch: pytest.MonkeyPatch
) -> None:
    """REQ-RN-031: a normal end before the first poll, with no simulation time reported,
    still counts as the full travel."""
    run_id = h.create_run(h.create_setup(api))
    adapter = h.ScriptedAdapter()
    adapter.hide_sim_time = True
    adapter.skip_polls = True
    with h.scripted(monkeypatch, adapter):
        run_jobs()
    record = _record(run_id)
    assert record.attempts[0].outcome == "normal"
    assert record.state is RunState.FINISHED


def test_req_rn_039_platform_error_before_solve(
    api: TestClient, run_jobs: RunJobs, monkeypatch: pytest.MonkeyPatch
) -> None:
    """REQ-RN-039: an error of the platform while the input is written fails the run with
    ``platform_error``; the run ends."""
    run_id = h.create_run(h.create_setup(api))
    adapter = h.ScriptedAdapter()

    def no_space(*_args: object) -> None:
        raise OSError("no space left on device")

    with h.scripted(monkeypatch, adapter):
        monkeypatch.setattr(adapter, "write_model", no_space)
        run_jobs()

    record = _record(run_id)
    [attempt] = record.attempts
    assert attempt.outcome == "platform_error"
    assert attempt.reason == reason_text("platform_error", "no space left on device")
    assert record.state is RunState.FAILED
    assert record.run.ended_at is not None


def test_req_rn_062_model_size_and_file_size_recorded(
    api: TestClient,
    run_jobs: RunJobs,
    storage_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """REQ-RN-062: model size, time steps and the total size of the attempt's files."""
    run_id = h.create_run(h.create_setup(api))
    with h.scripted(monkeypatch, h.ScriptedAdapter()):
        run_jobs()

    [attempt] = _record(run_id).attempts
    built = _built()
    assert (attempt.nodes, attempt.elements, attempt.contact_pairs) == (
        built.nodes,
        built.elements,
        built.contact_pairs,
    )
    assert attempt.time_steps == 4
    attempt_dir = storage_dir / "runs" / str(run_id) / "attempt-1"
    on_disk = sum(p.stat().st_size for p in attempt_dir.rglob("*") if p.is_file())
    assert attempt.files_bytes == on_disk
    assert attempt.files_bytes is not None and attempt.files_bytes > 500


def test_req_rn_053_progress_recorded_every_5_s(
    api: TestClient, run_jobs: RunJobs, monkeypatch: pytest.MonkeyPatch
) -> None:
    """REQ-RN-053: every poll (5 s) records the travel reached, 0 during step 1."""
    run_id = h.create_run(h.create_setup(api))
    seen: list[float | None] = []

    def during(_i: int) -> None:
        [attempt] = _record(run_id).attempts
        seen.append(attempt.travel_reached_mm)

    shares = (0.1, 0.5, 0.75, 1.0)
    with h.scripted(monkeypatch, h.ScriptedAdapter(shares, during=during)) as adapter:
        run_jobs()

    assert adapter.poll_seconds == 5.0
    built = _built()
    expected = [built.travel_at(share * built.model.total_time) for share in shares]
    assert seen == pytest.approx(expected)
    assert seen[0] == 0.0  # still in step 1 (fitting and seating)


def test_req_rn_034_cancel_stops_solver(
    api: TestClient, run_jobs: RunJobs, monkeypatch: pytest.MonkeyPatch
) -> None:
    """REQ-RN-034: a cancel during the run stops the solver at the next poll."""
    run_id = h.create_run(h.create_setup(api))

    def during(i: int) -> None:
        if i == 1:
            with session_scope() as s:
                s.execute(
                    update(SimulationRun)
                    .where(SimulationRun.id == run_id)
                    .values(cancel_requested_at=datetime.now(UTC))
                )

    with h.scripted(monkeypatch, h.ScriptedAdapter(during=during)) as adapter:
        [job_id] = run_jobs()

    assert adapter.stops == [StopReason.CANCELLED]
    record = _record(run_id)
    assert record.state is RunState.CANCELLED
    [attempt] = record.attempts
    assert attempt.outcome == "cancelled"
    assert jobs.get_job(job_id).status is jobs.JobStatus.SUCCEEDED


def test_req_rn_035_setup_deleted_stops_solver(
    api: TestClient,
    run_jobs: RunJobs,
    storage_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """REQ-RN-035: deleting the setup during a run stops the solver; its files go too."""
    setup_id = h.create_setup(api)
    run_id = h.create_run(setup_id)

    def during(i: int) -> None:
        if i == 1:
            assert api.delete(f"/api/v1/setups/{setup_id}").status_code == 204

    with h.scripted(monkeypatch, h.ScriptedAdapter(during=during)) as adapter:
        [job_id] = run_jobs()

    assert adapter.stops == [StopReason.ABORTED]
    assert repo.read_run(run_id) is None
    assert not (storage_dir / "runs" / str(run_id)).exists()
    assert jobs.get_job(job_id).status is jobs.JobStatus.SUCCEEDED


@pytest.mark.parametrize(
    ("failure", "detail"),
    [
        ("measure", "The setup has no geometry."),
        ("adapter", "model directory is not valid"),
    ],
)
def test_req_rn_001_prepare_failed(
    api: TestClient,
    run_jobs: RunJobs,
    monkeypatch: pytest.MonkeyPatch,
    failure: str,
    detail: str,
) -> None:
    """REQ-RN-001, REQ-RN-031: an input that cannot be prepared fails the run, with why."""
    run_id = h.create_run(h.create_setup(api))
    adapter = h.ScriptedAdapter()
    with h.scripted(monkeypatch, adapter):
        if failure == "measure":

            def refuse(*_args: object) -> None:
                raise ModelRefused("no_geometry", detail)

            monkeypatch.setattr(h.attempt_job, "measure", refuse)
        else:

            def broken(*_args: object) -> None:
                raise SolverError(detail)

            monkeypatch.setattr(adapter, "prepare", broken)
        run_jobs()

    record = _record(run_id)
    assert record.state is RunState.FAILED
    [attempt] = record.attempts
    assert attempt.outcome == "prepare_failed"
    assert attempt.reason == reason_text("prepare_failed", detail)
    assert not record.can_change_settings
    assert record.run.ended_at is not None


def test_req_rn_031_normal_termination_short_of_the_travel(
    api: TestClient, run_jobs: RunJobs, monkeypatch: pytest.MonkeyPatch
) -> None:
    """REQ-RN-031, edge case: a normal termination before the full travel ended early.
    Sharp-corner settings, so no retry follows (``test_retry.py``)."""
    run_id = h.create_run(h.create_setup(api), SHARP_CORNER_SETTINGS)
    with h.scripted(monkeypatch, h.ScriptedAdapter((0.25, 0.5, 0.8))):
        run_jobs()

    record = _record(run_id)
    [attempt] = record.attempts
    assert attempt.outcome == "ended_early"
    assert attempt.reason == reason_text("ended_early")
    assert 0 < (attempt.travel_reached_mm or 0) < 4.0
    assert record.state is RunState.INCOMPLETE
    [mark] = [m for m in record.marks if m.code == "incomplete"]
    assert "not a peak mounting force" in mark.text
    assert not record.validated
    assert record.can_change_settings


@pytest.mark.parametrize(
    ("error", "code"),
    [
        (SolverStalled(600, 1.2), "solver_stalled"),
        (SolverKilled(1.2), "solver_killed"),
        (SolverTimedOut(3600, 1.2), "timeout"),
    ],
)
def test_req_rn_047_solver_stopped_by_the_runtime(
    api: TestClient,
    run_jobs: RunJobs,
    storage_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
    error: Exception,
    code: str,
) -> None:
    """REQ-RN-047, REQ-SR-037: a stall, a kill or the time limit is recorded with its code,
    and the job fails with that code. Sharp-corner settings, so no retry follows."""
    run_id = h.create_run(h.create_setup(api), SHARP_CORNER_SETTINGS)
    with h.scripted(monkeypatch, h.ScriptedAdapter((0.25, 0.6), error=error)):
        [job_id] = run_jobs()

    view = jobs.get_job(job_id)
    assert view.status is jobs.JobStatus.FAILED
    assert view.error is not None and view.error.code.value == code
    record = _record(run_id)
    [attempt] = record.attempts
    assert attempt.outcome == code
    assert attempt.reason == reason_text(code)
    assert attempt.travel_reached_mm is not None and attempt.travel_reached_mm > 0
    assert record.state is RunState.INCOMPLETE
    # REQ-RN-032: what the solver wrote before it was stopped stays with the run
    output = storage_dir / "runs" / str(run_id) / "attempt-1" / "output"
    assert sorted(p.name for p in output.iterdir())
    assert record.run.ended_at is not None


def test_req_rn_058_attempt_log_events(
    api: TestClient,
    run_jobs: RunJobs,
    monkeypatch: pytest.MonkeyPatch,
    log_capture: list[dict[str, object]],
) -> None:
    """REQ-RN-058: ``run_attempt_started`` and ``run_attempt_ended`` with the fields of
    contracts/configuration-and-logs.md, and no geometry, mesh or input content."""
    run_id = h.create_run(h.create_setup(api))
    with h.scripted(monkeypatch, h.ScriptedAdapter()):
        run_jobs()

    events = {e["event"]: e for e in log_capture if str(e["event"]).startswith("run_attempt")}
    started, ended = events["run_attempt_started"], events["run_attempt_ended"]
    assert started["run_id"] == str(run_id)
    assert started["attempt"] == 1
    assert started["settings"] == DEFAULT_SETTINGS.model_dump(mode="json")
    for key in (
        "run_id",
        "setup_id",
        "attempt",
        "model_kind",
        "outcome",
        "travel_reached_mm",
        "run_time_s",
        "time_steps",
        "nodes",
        "elements",
        "contact_pairs",
        "max_penetration_mm",
        "files_bytes",
        "reason",
    ):
        assert key in ended, key
    assert ended["outcome"] == "normal"
    for event in (started, ended):
        for key, value in event.items():
            if key == "settings":
                continue
            assert value is None or isinstance(value, str | int | float | bool), key
            assert not isinstance(value, str) or len(value) < 200, key
