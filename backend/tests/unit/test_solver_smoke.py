"""Spec 008: smoke job, its CLI and the solver worker's startup check.

REQ-SR-054, REQ-SR-060 to REQ-SR-062 (research R10, R11). Tests that start the fake solver
need Linux with GNU ``timeout``.
"""

from pathlib import Path

import pytest

from febio_platform.app import solver_smoke
from febio_platform.core.config import Settings
from febio_platform.jobs import JobErrorCode, JobHandlerError, JobStatus
from febio_platform.jobs.schemas import JobError, JobView
from febio_platform.solver_adapter import (
    SolverInput,
    SolverNotAvailable,
    SolverResult,
    SolverRun,
    check_solver,
)
from febio_platform.solver_adapter.internal import febio_log
from febio_platform.solver_adapter.internal.febio import adapter as febio
from tests.unit.conftest import needs_linux

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "febio"


@pytest.fixture
def version_file(tmp_path: Path) -> Path:
    path = tmp_path / "VERSION"
    path.write_text("4.13.0\n")
    return path


# -- startup check (REQ-SR-054) -----------------------------------------------------------


@needs_linux
def test_req_sr_054_check_solver_returns_pinned_version(
    fake_solver_settings: Settings, version_file: Path
) -> None:
    assert check_solver(fake_solver_settings, version_file=version_file) == "4.13.0"
    assert list((fake_solver_settings.storage_dir / "runs").iterdir()) == []


@needs_linux
def test_req_sr_054_check_solver_requires_pinned_version(
    fake_solver_settings: Settings, version_file: Path, log_capture: list[dict[str, object]]
) -> None:
    version_file.write_text("4.12.0\n")
    with pytest.raises(SolverNotAvailable, match="reports version 4.13.0, expected 4.12.0"):
        check_solver(fake_solver_settings, version_file=version_file)
    assert [e["event"] for e in log_capture if e["event"] == "solver_check_failed"]


@needs_linux
def test_req_sr_054_check_solver_without_version_file(
    fake_solver_settings: Settings, tmp_path: Path
) -> None:
    with pytest.raises(SolverNotAvailable, match="pinned solver version is missing"):
        check_solver(fake_solver_settings, version_file=tmp_path / "none")


@needs_linux
def test_req_sr_054_check_solver_needs_normal_termination(
    fake_solver_settings: Settings, version_file: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FAKE_FEBIO_MODE", "error")
    with pytest.raises(SolverNotAvailable, match="did not end the smoke model normally"):
        check_solver(fake_solver_settings, version_file=version_file)


@needs_linux
def test_req_sr_078_check_solver_reports_exit_code_and_error_output(
    fake_solver_settings: Settings,
    version_file: Path,
    monkeypatch: pytest.MonkeyPatch,
    log_capture: list[dict[str, object]],
) -> None:
    """Review of #145: a solver that cannot start must say why in the check's reason."""
    monkeypatch.setenv("FAKE_FEBIO_MODE", "no_start")
    with pytest.raises(SolverNotAvailable, match=r"exit code 127.*libfecore\.so"):
        check_solver(fake_solver_settings, version_file=version_file)
    [event] = [e for e in log_capture if e["event"] == "solver_check_failed"]
    assert "exit code 127" in str(event["reason"])
    assert str(event["error_output"]).endswith("libfecore.so")


@needs_linux
def test_req_sr_078_check_solver_reports_error_output_of_stalled_solver(
    fake_solver_settings: Settings,
    version_file: Path,
    monkeypatch: pytest.MonkeyPatch,
    log_capture: list[dict[str, object]],
) -> None:
    """Review of #146: a stalled, timed-out or killed check lost exit code and stderr."""
    monkeypatch.setenv("FAKE_FEBIO_MODE", "stall")
    monkeypatch.setattr(febio, "CHECK_STALL_TIMEOUT_SECONDS", 0.5)
    with pytest.raises(
        SolverNotAvailable,
        match=r"stopped making progress.*by signal \d+ \(SIG(TERM|KILL)\).*stuck after step 1",
    ):
        check_solver(fake_solver_settings, version_file=version_file)
    [event] = [e for e in log_capture if e["event"] == "solver_check_failed"]
    assert "stuck after step 1" in str(event["reason"])
    assert event["error_output"] == "fake: stuck after step 1"


def test_req_sr_054_check_solver_without_binary(
    fake_solver_settings: Settings, version_file: Path
) -> None:
    settings = fake_solver_settings.model_copy(update={"solver_executable": "no-such-febio"})
    with pytest.raises(SolverNotAvailable):
        check_solver(settings, version_file=version_file)


# -- smoke job (REQ-SR-062) ----------------------------------------------------------------


def test_req_sr_062_reaction_force_from_last_block() -> None:
    force = solver_smoke.read_reaction_force(FIXTURES / "cube_rz.txt")
    assert force == pytest.approx(0.02481, rel=0.005)


def test_req_sr_062_more_time_steps_keep_total_time(tmp_path: Path) -> None:
    path = tmp_path / "smoke.feb"
    solver_smoke.write_smoke_model(path, time_steps=400)
    assert febio_log.total_time(path) == pytest.approx(1.0)
    assert "<time_steps>400</time_steps>" in path.read_text()


@needs_linux
def test_req_sr_062_handler_returns_force_and_removes_run_dir(
    fake_solver_settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(solver_smoke, "get_settings", lambda: fake_solver_settings)
    result = solver_smoke.run_solver_smoke(solver_smoke.SolverSmokeParams())
    assert result["reaction_force_n"] == pytest.approx(0.02481)
    assert result["expected_n"] == 0.02481
    assert result["deviation"] < 0.001
    assert result["solver_version"] == "4.13.0"
    assert list((fake_solver_settings.storage_dir / "runs").iterdir()) == []


@needs_linux
def test_req_sr_061_handler_fails_when_solver_ends_abnormally(
    fake_solver_settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(solver_smoke, "get_settings", lambda: fake_solver_settings)
    monkeypatch.setenv("FAKE_FEBIO_MODE", "error")
    with pytest.raises(JobHandlerError, match="did not end normally"):
        solver_smoke.run_solver_smoke(solver_smoke.SolverSmokeParams())


@needs_linux
def test_req_sr_078_handler_names_exit_code_and_stderr(
    fake_solver_settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(solver_smoke, "get_settings", lambda: fake_solver_settings)
    monkeypatch.setenv("FAKE_FEBIO_MODE", "no_start")
    with pytest.raises(JobHandlerError, match=r"exit code 127.*libfecore\.so"):
        solver_smoke.run_solver_smoke(solver_smoke.SolverSmokeParams())


class _SignalledAdapter:
    """An adapter whose run a signal ended (review of #156)."""

    def prepare(self, model_dir: Path, options: object) -> SolverInput:
        return SolverInput(model_dir=model_dir)

    def run(self, solver_input: SolverInput) -> SolverRun:
        return SolverRun(run_id="r", work_dir=solver_input.model_dir)

    def wait(self, run: SolverRun) -> SolverResult:
        return SolverResult(False, [], "", exit_code=-15, error_output="fake: terminated")


def test_req_sr_078_smoke_job_names_signal(
    fake_solver_settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(solver_smoke, "get_settings", lambda: fake_solver_settings)
    monkeypatch.setattr(solver_smoke, "get_solver_adapter", lambda settings: _SignalledAdapter())
    with pytest.raises(JobHandlerError, match=r"ended by signal 15 \(SIGTERM\).*fake: terminated"):
        solver_smoke.run_solver_smoke(solver_smoke.SolverSmokeParams())


def test_req_sr_062_params_bounded() -> None:
    with pytest.raises(ValueError):
        solver_smoke.SolverSmokeParams(time_steps=0)
    with pytest.raises(ValueError):
        solver_smoke.SolverSmokeParams(time_steps=1_000_001)


def test_req_sr_032_smoke_allows_a_run_longer_than_the_stop_grace_period() -> None:
    """100,000 steps took only 12 s on a CI runner, less than the 30 s grace period."""
    assert solver_smoke.SolverSmokeParams(time_steps=1_000_000).time_steps == 1_000_000


# -- CLI verdict (REQ-SR-061) --------------------------------------------------------------


def _view(status: JobStatus, **fields: object) -> JobView:
    import uuid
    from datetime import UTC, datetime

    return JobView(
        job_id=uuid.uuid4(),
        job_type="solver_smoke",
        status=status,
        params={},
        created_at=datetime.now(UTC),
        **fields,  # type: ignore[arg-type]
    )


def test_req_sr_062_cli_accepts_force_within_tolerance() -> None:
    view = _view(JobStatus.SUCCEEDED, result={"reaction_force_n": 0.0248, "deviation": 0.0004})
    assert solver_smoke.verdict(view) == (0, "ok")


@pytest.mark.parametrize(
    ("view", "reason"),
    [
        (
            _view(JobStatus.SUCCEEDED, result={"reaction_force_n": 0.0246, "deviation": 0.0085}),
            "deviates 0.85 % from 0.02481 N (more than 0.5 %)",
        ),
        (
            _view(
                JobStatus.FAILED,
                error=JobError(code=JobErrorCode.JOB_ERROR, message="the solver did not end"),
            ),
            "job failed (job_error): the solver did not end",
        ),
        (_view(JobStatus.RUNNING), "job still running after 120 s"),
    ],
)
def test_req_sr_061_smoke_cli_names_reason(view: JobView, reason: str) -> None:
    code, message = solver_smoke.verdict(view, waited_seconds=120)
    assert code == 1
    assert message == reason
