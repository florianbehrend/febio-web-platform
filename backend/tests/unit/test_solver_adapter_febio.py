"""Spec 008: the FEBio adapter with a fake solver (research R14).

US1: REQ-SR-010 to REQ-SR-018, REQ-SR-072. US3: REQ-SR-024, REQ-SR-026, REQ-SR-030 to
REQ-SR-036, REQ-SR-043. Tests that start the fake need Linux with GNU ``timeout``.
"""

import multiprocessing
import os
import re
import shutil
import signal
import subprocess
import time
from collections.abc import Callable
from pathlib import Path

import pytest
from celery.exceptions import SoftTimeLimitExceeded

from febio_platform.core.config import Settings
from febio_platform.solver_adapter import (
    SolverError,
    SolverKilled,
    SolverNotAvailable,
    SolverProgress,
    SolverRunError,
    SolverStalled,
    SolverTimedOut,
    StopReason,
)
from febio_platform.solver_adapter.internal import febio_log, processes
from febio_platform.solver_adapter.internal.febio.adapter import FebioSolverAdapter
from tests.unit.conftest import FAKE_FEBIO, needs_linux

FAKE_NAME = FAKE_FEBIO.name


# -- helpers -----------------------------------------------------------------------------


def _alive(pid: int) -> bool:
    """True if the process exists and is not a zombie."""
    try:
        state = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0]
    except (FileNotFoundError, IndexError):
        return False
    return state != "Z"


def _fake_pids() -> list[int]:
    pids = []
    for entry in Path("/proc").iterdir():
        if entry.name.isdigit():
            try:
                if (entry / "comm").read_text().strip() == FAKE_NAME and _alive(int(entry.name)):
                    pids.append(int(entry.name))
            except OSError:
                continue
    return pids


def _wait_for(condition: Callable[[], bool], timeout: float = 10.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if condition():
            return True
        time.sleep(0.05)
    return condition()


def _fake_ready(directory: Path) -> bool:
    """The fake has renamed itself (it starts through ``env`` and ``python3``) and is running."""
    return _wait_for((directory / "env.txt").exists) and _wait_for(lambda: bool(_fake_pids()))


@pytest.fixture
def adapter(fake_solver_settings: Settings) -> FebioSolverAdapter:
    return FebioSolverAdapter(fake_solver_settings)


@pytest.fixture
def fast_stop(monkeypatch: pytest.MonkeyPatch) -> None:
    """Short grace and wrapper times so the kill paths take seconds, not minutes."""
    monkeypatch.setattr(processes, "STOP_GRACE_SECONDS", 0.5)
    monkeypatch.setattr(processes, "WRAPPER_EXTRA_SECONDS", 0)
    monkeypatch.setattr(processes, "WRAPPER_KILL_AFTER_SECONDS", 1)


# -- US1: prepare (no process started) ---------------------------------------------------


def test_req_sr_010_prepare_rejects_missing_none_or_two_inputs(
    adapter: FebioSolverAdapter, model_dir: Path, tmp_path: Path
) -> None:
    with pytest.raises(SolverError, match="does not exist"):
        adapter.prepare(tmp_path / "missing", {})
    empty = tmp_path / "empty"
    empty.mkdir()
    with pytest.raises(SolverError, match="exactly one .feb file, found no"):
        adapter.prepare(empty, {})
    (model_dir / "second.feb").write_text((model_dir / "model.feb").read_text())
    with pytest.raises(SolverError, match="exactly one .feb file, found 2"):
        adapter.prepare(model_dir, {})


def test_req_sr_010_prepare_fills_input_and_defaults(
    adapter: FebioSolverAdapter, model_dir: Path, fake_solver_settings: Settings
) -> None:
    solver_input = adapter.prepare(model_dir, {})
    assert solver_input.input_file == model_dir / "model.feb"
    assert solver_input.total_time == pytest.approx(1.0)
    assert solver_input.options == {
        "threads": fake_solver_settings.solver_threads,
        "stall_timeout_seconds": fake_solver_settings.solver_stall_timeout_seconds,
        "max_runtime_seconds": fake_solver_settings.job_max_runtime_limit_seconds,
    }


@pytest.mark.parametrize(
    "options",
    [
        {"threads": 0},
        {"threads": True},
        {"max_runtime_seconds": 0},
        {"stall_timeout_seconds": 0},
        {"stall_timeout_seconds": -1},
        {"stall_timeout_seconds": "60"},
        {"steps": 10},
    ],
)
def test_req_sr_043_invalid_options_rejected_without_starting(
    adapter: FebioSolverAdapter, model_dir: Path, options: dict[str, object]
) -> None:
    with pytest.raises(SolverError):
        adapter.prepare(model_dir, options)
    assert list(model_dir.iterdir()) == [model_dir / "model.feb"]


def test_req_sr_017_missing_binary_raises_not_available(
    model_dir: Path, fake_solver_settings: Settings
) -> None:
    settings = fake_solver_settings.model_copy(update={"solver_executable": "no-such-febio"})
    adapter = FebioSolverAdapter(settings)
    with pytest.raises(SolverNotAvailable, match="not installed"):
        adapter.run(adapter.prepare(model_dir, {}))


def test_req_sr_015_unknown_run_raises(adapter: FebioSolverAdapter, model_dir: Path) -> None:
    from febio_platform.solver_adapter import SolverRun

    with pytest.raises(SolverError, match="unknown run"):
        adapter.collect_results(SolverRun(run_id="nope", work_dir=model_dir))


# -- US1: running ------------------------------------------------------------------------


@needs_linux
def test_req_sr_011_run_starts_in_model_dir_with_threads(
    adapter: FebioSolverAdapter, model_dir: Path
) -> None:
    run = adapter.run(adapter.prepare(model_dir, {"threads": 3}))
    result = adapter.wait(run, poll_seconds=0.05)
    assert result.succeeded
    env = (model_dir / "env.txt").read_text()
    assert "OMP_NUM_THREADS=3" in env
    assert "OMP_WAIT_POLICY=passive" in env
    assert f"cwd={model_dir}" in env
    assert result.solver_version == "4.13.0"
    assert result.sim_time == pytest.approx(1.0)
    assert result.stop_reason is None
    assert {p.name for p in result.output_files} == {"model.log", "cube_rz.txt", "env.txt"}
    assert result.exit_code == 0
    assert result.error_output == ""


@needs_linux
def test_req_sr_077_solver_gets_only_the_environment_it_needs(
    adapter: FebioSolverAdapter, model_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review of #145: the solver got the worker's whole environment, secrets included."""
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://u:secret@db/x")
    monkeypatch.setenv("BROKER_URL", "redis://broker:6379/0")
    monkeypatch.setenv("SESSION_SECRET", "s3cret")
    monkeypatch.setenv("LANG", "C.UTF-8")
    adapter.wait(adapter.run(adapter.prepare(model_dir, {})), poll_seconds=0.05)
    env = (model_dir / "env.txt").read_text()
    names = set(
        next(line for line in env.splitlines() if line.startswith("names="))
        .split("=", 1)[1]
        .split(",")
    )
    assert {"DATABASE_URL", "BROKER_URL", "SESSION_SECRET"}.isdisjoint(names)
    assert {"PATH", "LANG", "OMP_NUM_THREADS", "OMP_WAIT_POLICY"} <= names
    allowed = {"PATH", "HOME", "LANG", "LC_ALL", "TZ", "TMPDIR", "LD_LIBRARY_PATH"}
    allowed |= {"OMP_NUM_THREADS", "OMP_WAIT_POLICY", "PWD", "LC_CTYPE", "_"}  # set by sh/env
    assert {n for n in names if not n.startswith("FAKE_FEBIO_")} <= allowed
    assert "LD_LIBRARY_PATH=None" in env  # the fake has no lib/ next to its directory


@needs_linux
def test_req_sr_077_library_path_is_the_solvers_own_lib(
    fake_solver_settings: Settings, model_dir: Path, tmp_path: Path
) -> None:
    """``LD_LIBRARY_PATH`` is ``<executable>/../lib``, set for the solver only (review of #145)."""
    prefix = tmp_path / "opt" / "febio"
    (prefix / "bin").mkdir(parents=True)
    (prefix / "lib").mkdir()
    shutil.copy2(FAKE_FEBIO, prefix / "bin" / FAKE_NAME)
    settings = fake_solver_settings.model_copy(
        update={"solver_executable": str(prefix / "bin" / FAKE_NAME)}
    )
    adapter = FebioSolverAdapter(settings)
    adapter.wait(adapter.run(adapter.prepare(model_dir, {})), poll_seconds=0.05)
    assert f"LD_LIBRARY_PATH={prefix / 'lib'}" in (model_dir / "env.txt").read_text()


@needs_linux
def test_req_sr_078_error_output_and_exit_code_when_solver_does_not_start(
    adapter: FebioSolverAdapter, model_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review of #145: stderr went to /dev/null, so a loader error left no trace."""
    monkeypatch.setenv("FAKE_FEBIO_MODE", "no_start")
    result = adapter.wait(adapter.run(adapter.prepare(model_dir, {})), poll_seconds=0.05)
    assert not result.succeeded
    assert result.exit_code == 127
    assert result.log_excerpt == ""
    lines = result.error_output.splitlines()
    assert len(lines) == 20
    assert lines[-1] == "febio4: error while loading shared libraries: libfecore.so"
    assert "solver-stderr.txt" not in {p.name for p in result.output_files}


@needs_linux
def test_req_sr_078_huge_stderr_line_is_limited_in_result_and_log(
    adapter: FebioSolverAdapter,
    model_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
    log_capture: list[dict[str, object]],
) -> None:
    """Review of #146: one line of any length went into the result and the log event."""
    monkeypatch.setenv("FAKE_FEBIO_MODE", "no_start")
    monkeypatch.setenv("FAKE_FEBIO_STDERR_CHARS", "1000000")
    result = adapter.wait(adapter.run(adapter.prepare(model_dir, {})), poll_seconds=0.05)
    assert result.error_output == "x" * 499 + "…"
    (event,) = _finished(log_capture)
    assert event["error_output"] == result.error_output


@needs_linux
def test_req_sr_076_run_returns_at_once(
    adapter: FebioSolverAdapter, model_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FAKE_FEBIO_STEP_SECONDS", "0.5")
    began = time.monotonic()
    run = adapter.run(adapter.prepare(model_dir, {}))
    assert time.monotonic() - began < 0.5
    with pytest.raises(SolverError, match="not ended"):
        adapter.collect_results(run)  # REQ-SR-015
    adapter.stop(run, StopReason.CANCELLED)


@needs_linux
def test_req_sr_012_progress_reports_sim_time(adapter: FebioSolverAdapter, model_dir: Path) -> None:
    seen: list[SolverProgress] = []
    run = adapter.run(adapter.prepare(model_dir, {}))
    adapter.wait(run, on_poll=seen.append, poll_seconds=0.01)
    final = adapter.progress(run)
    assert final.fraction == pytest.approx(1.0)
    assert final.sim_time == pytest.approx(1.0)
    assert "N O R M A L" in final.message
    assert all(0.0 <= p.fraction <= 1.0 for p in seen)


@needs_linux
@pytest.mark.parametrize("mode", ["error", "exit1", "no_status"])
def test_req_sr_013_success_needs_normal_termination_and_exit_0(
    adapter: FebioSolverAdapter, model_dir: Path, monkeypatch: pytest.MonkeyPatch, mode: str
) -> None:
    monkeypatch.setenv("FAKE_FEBIO_MODE", mode)
    result = adapter.wait(adapter.run(adapter.prepare(model_dir, {})), poll_seconds=0.05)
    assert not result.succeeded
    assert result.stop_reason is None


@needs_linux
def test_req_sr_014_log_excerpt_at_most_100_lines_with_final_status(
    adapter: FebioSolverAdapter, model_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FAKE_FEBIO_EXTRA_LINES", "500")
    monkeypatch.setenv("FAKE_FEBIO_MODE", "error")
    result = adapter.wait(adapter.run(adapter.prepare(model_dir, {})), poll_seconds=0.05)
    lines = result.log_excerpt.splitlines()
    assert len(lines) == 100
    assert lines[-1].strip() == "E R R O R   T E R M I N A T I O N"


@needs_linux
def test_req_sr_072_run_events_logged_without_contents(
    adapter: FebioSolverAdapter, model_dir: Path, log_capture: list[dict[str, object]]
) -> None:
    run = adapter.run(adapter.prepare(model_dir, {}))
    adapter.wait(run, poll_seconds=0.05)
    events = {e["event"]: e for e in log_capture if str(e["event"]).startswith("solver_run")}
    started = events["solver_run_started"]
    assert started["run_id"] == run.run_id
    assert started["threads"] == 2
    assert {"stall_timeout_seconds", "max_runtime_seconds"} <= set(started)
    finished = events["solver_run_finished"]
    assert finished["outcome"] == "succeeded"
    assert finished["stop_reason"] is None
    assert finished["exit"] == "exit code 0"
    assert {"run_seconds", "sim_time", "output_bytes"} <= set(finished)
    text = repr(log_capture)
    assert "converged at time" not in text
    assert "febio_spec" not in text


# -- US3: stopping -----------------------------------------------------------------------


@needs_linux
@pytest.mark.parametrize("mode", ["spawn_child", "ignore_term"])
def test_req_sr_030_soft_limit_stops_process_group(
    adapter: FebioSolverAdapter,
    model_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
    fast_stop: None,
    mode: str,
) -> None:
    """The soft time limit interrupts ``wait``; the run and its children end (REQ-SR-033)."""
    monkeypatch.setenv("FAKE_FEBIO_MODE", mode)
    run = adapter.run(adapter.prepare(model_dir, {"stall_timeout_seconds": 60}))
    assert _fake_ready(model_dir)
    if mode == "spawn_child":
        assert _wait_for((model_dir / "child.pid").exists)
    polls = 0

    def soft_limit(_progress: SolverProgress) -> None:
        nonlocal polls
        polls += 1
        if polls == 3:
            raise SoftTimeLimitExceeded()

    with pytest.raises(SoftTimeLimitExceeded):
        adapter.wait(run, on_poll=soft_limit, poll_seconds=0.05)
    assert _fake_pids() == []
    if mode == "spawn_child":
        assert not _alive(int((model_dir / "child.pid").read_text()))
    assert adapter.collect_results(run).stop_reason is StopReason.ABORTED


@needs_linux
@pytest.mark.parametrize("mode", ["stall", "ignore_term"])
def test_req_sr_030_wrapper_kill_after_limit_is_time_limit(
    adapter: FebioSolverAdapter,
    model_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
    fast_stop: None,
    mode: str,
) -> None:
    """The wrapper fires (124, or 137 after --kill-after): ``SolverTimedOut``."""
    monkeypatch.setenv("FAKE_FEBIO_MODE", mode)
    run = adapter.run(
        adapter.prepare(model_dir, {"max_runtime_seconds": 1, "stall_timeout_seconds": 60})
    )
    with pytest.raises(SolverTimedOut, match="maximum run time of 1 s") as caught:
        adapter.wait(run, poll_seconds=0.05)
    assert _fake_pids() == []
    assert caught.value.exit_code in {processes.RC_TIME_LIMIT, *processes.RC_KILLED}  # SR-078
    if mode == "stall":
        assert caught.value.error_output == "fake: stuck after step 1"


@needs_linux
def test_req_sr_024_external_sigkill_raises_solver_killed(
    adapter: FebioSolverAdapter, model_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FAKE_FEBIO_MODE", "stall")
    run = adapter.run(adapter.prepare(model_dir, {"stall_timeout_seconds": 60}))
    assert _fake_ready(model_dir)

    def oom_kill(_progress: SolverProgress) -> None:
        for pid in _fake_pids():
            os.kill(pid, signal.SIGKILL)

    with pytest.raises(SolverKilled, match="more memory") as caught:
        adapter.wait(run, on_poll=oom_kill, poll_seconds=0.05)
    assert caught.value.job_error_code == "solver_killed"
    assert caught.value.sim_time == pytest.approx(0.2)
    # REQ-SR-078: the exception keeps what a killed run left (review of #146).
    assert caught.value.exit_code in processes.RC_KILLED
    assert isinstance(caught.value, SolverRunError)  # public base (review of #146)
    assert caught.value.error_output == "fake: stuck after step 1"


@needs_linux
def test_req_sr_031_exception_in_wait_stops_run(
    adapter: FebioSolverAdapter, model_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FAKE_FEBIO_MODE", "stall")
    run = adapter.run(adapter.prepare(model_dir, {"stall_timeout_seconds": 60}))

    def broken(_progress: SolverProgress) -> None:
        raise RuntimeError("handler bug")

    with pytest.raises(RuntimeError, match="handler bug"):
        adapter.wait(run, on_poll=broken, poll_seconds=0.05)
    assert _fake_pids() == []
    assert adapter.collect_results(run).stop_reason is StopReason.ABORTED


@needs_linux
def test_req_sr_031_started_stops_run_on_exit(
    adapter: FebioSolverAdapter, model_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FAKE_FEBIO_MODE", "stall")
    solver_input = adapter.prepare(model_dir, {"stall_timeout_seconds": 60})
    with pytest.raises(KeyError), adapter.started(solver_input) as run:
        assert _fake_ready(model_dir)
        raise KeyError("own loop failed")
    assert _fake_pids() == []
    assert adapter.collect_results(run).stop_reason is StopReason.ABORTED


@needs_linux
def test_req_sr_030_cancel_from_on_poll_returns_result(
    adapter: FebioSolverAdapter, model_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FAKE_FEBIO_MODE", "stall")
    run = adapter.run(adapter.prepare(model_dir, {"stall_timeout_seconds": 60}))
    result = adapter.wait(
        run, on_poll=lambda _p: adapter.stop(run, StopReason.CANCELLED), poll_seconds=0.05
    )
    assert result.stop_reason is StopReason.CANCELLED
    assert not result.succeeded
    adapter.stop(run, StopReason.ABORTED)  # idempotent
    assert adapter.collect_results(run).stop_reason is StopReason.CANCELLED


@needs_linux
def test_req_sr_034_stall_stops_run_with_message(
    adapter: FebioSolverAdapter, model_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FAKE_FEBIO_MODE", "stall")
    run = adapter.run(adapter.prepare(model_dir, {"stall_timeout_seconds": 0.5}))
    with pytest.raises(SolverStalled, match=r"no time step converged for 0.5 s") as caught:
        adapter.wait(run, poll_seconds=0.05)
    assert caught.value.job_error_code == "solver_stalled"
    assert caught.value.error_output == "fake: stuck after step 1"  # REQ-SR-078
    assert caught.value.exit_code is not None
    assert _fake_pids() == []
    with pytest.raises(SolverStalled) as again:
        adapter.progress(run)  # own polling loops see the stall too
    assert again.value.error_output == "fake: stuck after step 1"


@needs_linux
def test_req_sr_034_unread_log_is_not_a_stall(
    adapter: FebioSolverAdapter, model_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review of #169: while a poll stops at its read limit, the adapter has not seen the
    whole log, so the stall timeout starts only when the reader has caught up."""
    monkeypatch.setattr(febio_log, "POLL_READ_BYTES", 4)
    monkeypatch.setenv("FAKE_FEBIO_MODE", "stall")
    run = adapter.run(adapter.prepare(model_dir, {"stall_timeout_seconds": 0.3}))
    started = time.monotonic()
    with pytest.raises(SolverStalled):
        adapter.wait(run, poll_seconds=0.02)
    elapsed = time.monotonic() - started
    log_bytes = next(model_dir.glob("*.log")).stat().st_size
    polls_to_read_it = log_bytes // 4
    assert polls_to_read_it * 0.02 > 0.6  # else this test shows nothing
    assert elapsed >= polls_to_read_it * 0.02 + 0.3
    assert _fake_pids() == []


@needs_linux
def test_req_sr_034_progress_applies_stall_timeout(
    adapter: FebioSolverAdapter, model_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FAKE_FEBIO_MODE", "stall")
    solver_input = adapter.prepare(model_dir, {"stall_timeout_seconds": 0.5})
    with adapter.started(solver_input) as run, pytest.raises(SolverStalled):
        while True:
            adapter.progress(run)
            time.sleep(0.05)
    assert _fake_pids() == []


@needs_linux
def test_req_sr_035_slow_progress_not_stopped(
    adapter: FebioSolverAdapter, model_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Steps 0.3 s apart with a 0.5 s stall timeout: slow, but never stalled."""
    monkeypatch.setenv("FAKE_FEBIO_STEP_SECONDS", "0.3")
    result = adapter.wait(
        adapter.run(adapter.prepare(model_dir, {"stall_timeout_seconds": 0.5})),
        poll_seconds=0.05,
    )
    assert result.succeeded


@needs_linux
def test_req_sr_043_per_run_stall_timeout(
    adapter: FebioSolverAdapter, model_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The run's own stall timeout (0.3 s) replaces the configured one (5 s)."""
    monkeypatch.setenv("FAKE_FEBIO_MODE", "stall")
    began = time.monotonic()
    with pytest.raises(SolverStalled):
        adapter.wait(
            adapter.run(adapter.prepare(model_dir, {"stall_timeout_seconds": 0.3})),
            poll_seconds=0.05,
        )
    assert time.monotonic() - began < 4


@needs_linux
def test_req_sr_026_solver_oom_score_adj_raised(
    adapter: FebioSolverAdapter, model_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FAKE_FEBIO_MODE", "stall")
    solver_input = adapter.prepare(model_dir, {"stall_timeout_seconds": 60})
    with adapter.started(solver_input):
        assert _fake_ready(model_dir)
        (pid,) = _fake_pids()
        assert Path(f"/proc/{pid}/oom_score_adj").read_text().strip() == "1000"


def _start_and_hang(settings: Settings, model_dir: Path) -> None:  # runs in a child process
    adapter = FebioSolverAdapter(settings)
    adapter.run(adapter.prepare(model_dir, {"stall_timeout_seconds": 60}))
    while True:
        time.sleep(1)


@needs_linux
def test_req_sr_036_parent_death_ends_solver(
    fake_solver_settings: Settings, model_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The pool process dies: the solver itself (not only ``timeout``) ends."""
    monkeypatch.setenv("FAKE_FEBIO_MODE", "stall")
    parent = multiprocessing.get_context("fork").Process(
        target=_start_and_hang, args=(fake_solver_settings, model_dir)
    )
    parent.start()
    assert _fake_ready(model_dir)
    (solver_pid,) = _fake_pids()
    os.kill(parent.pid or 0, signal.SIGKILL)
    parent.join()
    assert _wait_for(lambda: not _alive(solver_pid), timeout=10)


@needs_linux
def test_req_sr_036_leftover_swept_before_run(
    adapter: FebioSolverAdapter, model_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    leftover_dir = tmp_path / "old"
    leftover_dir.mkdir()
    (leftover_dir / "m.feb").write_text("")
    leftover = subprocess.Popen(
        [str(FAKE_FEBIO), "-i", "m.feb"],
        cwd=leftover_dir,
        env={**os.environ, "FAKE_FEBIO_MODE": "stall"},
    )
    assert _fake_ready(leftover_dir)
    assert leftover.pid in _fake_pids()
    result = adapter.wait(adapter.run(adapter.prepare(model_dir, {})), poll_seconds=0.05)
    assert leftover.wait(timeout=5) == -signal.SIGKILL
    assert result.succeeded


# -- REQ-SR-072: one end event however the run ends (review of #145) ----------------------


def _finished(log_capture: list[dict[str, object]]) -> list[dict[str, object]]:
    return [e for e in log_capture if e["event"] == "solver_run_finished"]


@needs_linux
def test_req_sr_072_finished_logged_after_stall_in_wait(
    adapter: FebioSolverAdapter,
    model_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
    log_capture: list[dict[str, object]],
) -> None:
    monkeypatch.setenv("FAKE_FEBIO_MODE", "stall")
    run = adapter.run(adapter.prepare(model_dir, {"stall_timeout_seconds": 0.5}))
    with pytest.raises(SolverStalled):
        adapter.wait(run, poll_seconds=0.05)
    (event,) = _finished(log_capture)
    assert (event["outcome"], event["stop_reason"]) == ("stalled", "stall")
    assert event["sim_time"] == pytest.approx(0.2)
    # REQ-SR-078: the stderr tail survives the run directory (review of #146).
    assert event["error_output"] == "fake: stuck after step 1"


@needs_linux
def test_req_sr_078_no_error_output_logged_for_successful_run(
    adapter: FebioSolverAdapter, model_dir: Path, log_capture: list[dict[str, object]]
) -> None:
    adapter.wait(adapter.run(adapter.prepare(model_dir, {})), poll_seconds=0.05)
    (event,) = _finished(log_capture)
    assert event["outcome"] == "succeeded"
    assert event["error_output"] is None


@needs_linux
def test_req_sr_072_finished_logged_after_stall_in_own_loop(
    adapter: FebioSolverAdapter,
    model_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
    log_capture: list[dict[str, object]],
) -> None:
    monkeypatch.setenv("FAKE_FEBIO_MODE", "stall")
    solver_input = adapter.prepare(model_dir, {"stall_timeout_seconds": 0.5})
    with adapter.started(solver_input) as run, pytest.raises(SolverStalled):
        while True:
            adapter.progress(run)
            time.sleep(0.05)
    (event,) = _finished(log_capture)
    assert event["outcome"] == "stalled"


@needs_linux
def test_req_sr_072_finished_logged_after_soft_time_limit(
    adapter: FebioSolverAdapter,
    model_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
    fast_stop: None,
    log_capture: list[dict[str, object]],
) -> None:
    monkeypatch.setenv("FAKE_FEBIO_MODE", "stall")
    run = adapter.run(adapter.prepare(model_dir, {"stall_timeout_seconds": 60}))

    def soft_limit(_progress: SolverProgress) -> None:
        raise SoftTimeLimitExceeded()

    with pytest.raises(SoftTimeLimitExceeded):
        adapter.wait(run, on_poll=soft_limit, poll_seconds=0.05)
    (event,) = _finished(log_capture)
    assert (event["outcome"], event["stop_reason"]) == ("aborted", "aborted")


@needs_linux
@pytest.mark.parametrize(
    ("mode", "options", "outcome"),
    [
        ("stall", {"max_runtime_seconds": 1, "stall_timeout_seconds": 60}, "timed_out"),
        ("error", {}, "failed"),
    ],
)
def test_req_sr_072_finished_outcomes(
    adapter: FebioSolverAdapter,
    model_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
    fast_stop: None,
    log_capture: list[dict[str, object]],
    mode: str,
    options: dict[str, object],
    outcome: str,
) -> None:
    monkeypatch.setenv("FAKE_FEBIO_MODE", mode)
    run = adapter.run(adapter.prepare(model_dir, options))
    try:
        adapter.wait(run, poll_seconds=0.05)
    except SolverTimedOut:
        pass
    adapter.collect_results(run)  # a second look logs nothing new
    (event,) = _finished(log_capture)
    assert event["outcome"] == outcome


@needs_linux
def test_req_sr_072_finished_logged_once_after_cancel(
    adapter: FebioSolverAdapter,
    model_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
    log_capture: list[dict[str, object]],
) -> None:
    monkeypatch.setenv("FAKE_FEBIO_MODE", "stall")
    run = adapter.run(adapter.prepare(model_dir, {"stall_timeout_seconds": 60}))
    assert _fake_ready(model_dir)
    adapter.stop(run, StopReason.CANCELLED)
    adapter.stop(run, StopReason.ABORTED)
    adapter.collect_results(run)
    (event,) = _finished(log_capture)
    assert (event["outcome"], event["stop_reason"]) == ("cancelled", "cancelled")
    # REQ-SR-078: the end event names the signal, not only the code (review of #156).
    # GNU timeout gives -15 (or -9), uutils 124 (or 137) for the same stop (research R6).
    assert event["exit_code"] in {-15, -9, processes.RC_TIME_LIMIT, *processes.RC_KILLED}
    assert re.search(r"ended by signal (15 \(SIGTERM\)|9 \(SIGKILL\))$", str(event["exit"]))


# -- plan Risks: preexec_fn only in a single-threaded process (review of #145) ------------


@needs_linux
def test_req_sr_036_single_threaded_start_uses_child_setup(
    adapter: FebioSolverAdapter, model_dir: Path, log_capture: list[dict[str, object]]
) -> None:
    import threading

    assert threading.active_count() == 1
    assert adapter.wait(adapter.run(adapter.prepare(model_dir, {})), poll_seconds=0.05).succeeded
    assert not [e for e in log_capture if e["event"] == "solver_start_without_child_setup"]


@needs_linux
def test_req_sr_036_threaded_start_falls_back_without_preexec(
    adapter: FebioSolverAdapter,
    model_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
    log_capture: list[dict[str, object]],
) -> None:
    import threading

    stop = threading.Event()
    helper = threading.Thread(target=stop.wait, daemon=True)
    helper.start()
    try:
        monkeypatch.setenv("FAKE_FEBIO_MODE", "stall")
        solver_input = adapter.prepare(model_dir, {"stall_timeout_seconds": 60})
        with adapter.started(solver_input):
            assert _fake_ready(model_dir)
            (pid,) = _fake_pids()
            # Without the child setup the solver inherits the test process's OOM score (0
            # locally, 500 on GitHub runners) instead of getting 1000.
            inherited = Path("/proc/self/oom_score_adj").read_text().strip()
            assert inherited != "1000"
            assert Path(f"/proc/{pid}/oom_score_adj").read_text().strip() == inherited
        assert _fake_pids() == []  # the process group is still stopped
    finally:
        stop.set()
        helper.join()
    warnings = [e for e in log_capture if e["event"] == "solver_start_without_child_setup"]
    assert warnings and warnings[0]["threads"] == 2


@needs_linux
def test_req_rn_063_result_holds_max_penetration(
    adapter: FebioSolverAdapter, model_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """REQ-RN-063 (spec 010 research R9): the largest contact gap the run wrote."""
    result = adapter.wait(adapter.run(adapter.prepare(model_dir, {})), poll_seconds=0.05)
    assert result.max_penetration_mm is None
    monkeypatch.setenv("FAKE_FEBIO_GAP", "0.0037")
    result = adapter.wait(adapter.run(adapter.prepare(model_dir, {})), poll_seconds=0.05)
    assert result.max_penetration_mm == pytest.approx(0.0037)


@pytest.mark.parametrize(
    ("code", "text"),
    [
        (0, "exit code 0"),
        (127, "exit code 127"),
        (-15, "ended by signal 15 (SIGTERM)"),
        (-9, "ended by signal 9 (SIGKILL)"),
        (124, "exit code 124, ended by signal 15 (SIGTERM)"),
        (137, "exit code 137, ended by signal 9 (SIGKILL)"),
        (-200, "ended by signal 200"),
        (None, "no exit code"),
    ],
)
def test_req_sr_078_exit_described_as_signal(code: int | None, text: str) -> None:
    """A signal is named, also behind the timeout wrapper's 124 and 137 (review of #156)."""
    assert processes.describe_exit(code) == text
