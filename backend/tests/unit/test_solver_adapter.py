"""US4 solver adapter interface and stub (REQ-BF-054, REQ-BF-055)."""

from pathlib import Path

import pytest

from febio_platform.solver_adapter import (
    SolverAdapter,
    SolverError,
    SolverInput,
    StubSolverAdapter,
    get_solver_adapter,
)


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


def test_req_bf_054_configured_adapter_is_the_stub() -> None:
    assert isinstance(get_solver_adapter(), StubSolverAdapter)
