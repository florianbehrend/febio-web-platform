"""US4 solver adapter interface and stub (REQ-BF-054, REQ-BF-055)."""

from pathlib import Path

import pytest

from febio_platform.solver_adapter import (
    FebioSolverAdapter,
    SolverAdapter,
    SolverError,
    SolverInput,
    StopReason,
    StubSolverAdapter,
    get_solver_adapter,
)
from tests.conftest import make_settings


def test_req_bf_054_stub_satisfies_protocol() -> None:
    assert isinstance(StubSolverAdapter(), SolverAdapter)


def test_req_bf_055_stub_returns_documented_values(tmp_path: Path) -> None:
    adapter = StubSolverAdapter()
    solver_input = adapter.prepare(tmp_path, {"steps": 10})
    assert isinstance(solver_input, SolverInput)
    assert solver_input.model_dir == tmp_path

    run = adapter.run(solver_input)
    assert run.run_id.startswith("stub-")

    progress = adapter.progress(run)
    assert progress.fraction == 1.0
    assert progress.message == "stub complete"

    result = adapter.collect_results(run)
    assert result.succeeded is True
    assert list(result.output_files) == []
    assert result.log_excerpt == "stub solver: no computation performed"


def test_req_bf_054_prepare_rejects_missing_directory(tmp_path: Path) -> None:
    with pytest.raises(SolverError):
        StubSolverAdapter().prepare(tmp_path / "missing", {})


def test_req_sr_016_configured_adapter_is_febio() -> None:
    """Spec 008 replaces the stub as the configured adapter; tests construct the stub."""
    adapter = get_solver_adapter(make_settings())
    assert isinstance(adapter, FebioSolverAdapter)
    assert isinstance(adapter, SolverAdapter)


def test_req_sr_076_protocol_has_wait_and_stop() -> None:
    for name in ("prepare", "run", "progress", "wait", "started", "stop", "collect_results"):
        assert callable(getattr(SolverAdapter, name))
    assert {r.value for r in StopReason} == {
        "time_limit",
        "stall",
        "killed",
        "cancelled",
        "aborted",
    }


def test_req_sr_076_stub_wait_and_stop(tmp_path: Path) -> None:
    adapter = StubSolverAdapter()
    run = adapter.run(adapter.prepare(tmp_path, {}))
    adapter.stop(run, StopReason.CANCELLED)
    assert adapter.wait(run) == adapter.collect_results(run)
    with adapter.started(adapter.prepare(tmp_path, {})) as started:
        assert started.run_id.startswith("stub-")
