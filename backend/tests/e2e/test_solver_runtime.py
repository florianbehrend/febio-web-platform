"""E2E: FEBio in the solver worker of the Compose stack (spec 008, research R14).

REQ-SR-001, 003, 022, 027, 030, 032, 033, 036, 051, 054, 060 to 062. Long runs are the smoke
model with many time steps (``solver_smoke --time-steps``), so no other model is needed.
"""

import json
import subprocess
import time
from collections.abc import Callable
from typing import Any

import httpx
import pytest

from tests.conftest import REPO_ROOT
from tests.e2e.conftest import BASE_URL
from tests.e2e.test_stack_smoke import wait_for

pytestmark = pytest.mark.e2e

# Must run clearly longer than the solver worker's stop_grace_period (30 s), or the job succeeds
# before the worker is killed (REQ-SR-032). 100,000 steps took only 12 s on a CI runner.
LONG_STEPS = "1000000"


def compose(
    *args: str, check: bool = True, timeout: float = 180
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["docker", "compose", *args],
        cwd=REPO_ROOT,
        check=check,
        capture_output=True,
        text=True,
        timeout=timeout,
    )


def in_solver_worker(script: str) -> str:
    return compose("exec", "-T", "solver-worker", "sh", "-c", script).stdout.strip()


def smoke(*args: str, check: bool = False) -> subprocess.CompletedProcess[str]:
    return compose(
        "exec", "-T", "api", "python", "-m", "febio_platform.app.solver_smoke", *args, check=check
    )


def submit_long_run(max_runtime: int) -> str:
    out = smoke("--time-steps", LONG_STEPS, "--max-runtime", str(max_runtime), "--no-wait")
    assert out.returncode == 0, out.stderr
    job_id: str = json.loads(out.stdout)["job_id"]
    return job_id


def solver_pids() -> list[str]:
    """PIDs of FEBio processes in the solver worker (no ps in the slim image)."""
    out = in_solver_worker(
        'for p in /proc/[0-9]*; do [ "$(cat $p/comm 2>/dev/null)" = febio4 ] '
        '&& echo "${p#/proc/}"; done; true'
    )
    return out.split()


def until(condition: Callable[[], bool], timeout_s: float, message: str) -> None:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if condition():
            return
        time.sleep(0.5)
    raise AssertionError(message)


def health() -> dict[str, Any]:
    body: dict[str, Any] = httpx.get(f"{BASE_URL}/api/v1/health", timeout=5).json()
    return body


def solver_worker_ok() -> None:
    until(
        lambda: health()["components"].get("solver_worker", {}).get("status") == "ok",
        180,
        "solver worker not available",
    )


def job(client: httpx.Client, job_id: str) -> dict[str, Any]:
    body: dict[str, Any] = client.get(f"/api/v1/jobs/{job_id}").json()
    return body


def wait_job(
    client: httpx.Client, job_id: str, statuses: set[str], timeout_s: float
) -> dict[str, Any]:
    last = wait_for(
        f"/api/v1/jobs/{job_id}", lambda r: r.json()["status"] in statuses, timeout_s, client
    )
    body: dict[str, Any] = last["body"]
    return body


def test_req_sr_001_solver_available_in_solver_worker() -> None:
    solver_worker_ok()
    assert in_solver_worker("command -v febio4") == "/opt/febio/bin/febio4"
    assert in_solver_worker("cat /opt/febio/VERSION") == "4.13.0"


def test_req_sr_003_licence_files_in_image() -> None:
    out = in_solver_worker(
        "head -c 200 /opt/febio/LICENSE >/dev/null && "
        "test -s /usr/share/doc/libgomp1/copyright && "
        "test -s /usr/share/doc/zlib1g/copyright && echo present"
    )
    assert out == "present"


def test_req_sr_027_solver_not_root() -> None:
    assert in_solver_worker("id -u") != "0"


def test_req_sr_054_health_shows_version() -> None:
    solver_worker_ok()
    component = health()["components"]["solver_worker"]
    assert component == {"status": "ok", "workers": 1, "version": "4.13.0"}


def test_req_sr_062_smoke_model_reaction_force() -> None:
    """The CI smoke check (REQ-SR-060 to REQ-SR-062)."""
    solver_worker_ok()
    out = smoke(check=False)
    assert out.returncode == 0, out.stderr
    result = json.loads(out.stdout)["result"]
    assert result["reaction_force_n"] == pytest.approx(0.02481, rel=0.005)
    assert result["expected_n"] == 0.02481
    assert result["deviation"] <= 0.005
    assert result["solver_version"] == "4.13.0"


def test_req_sr_022_dummy_job_runs_during_solver_job(e2e_client: httpx.Client) -> None:
    solver_worker_ok()
    solver_job = submit_long_run(max_runtime=30)
    wait_job(e2e_client, solver_job, {"running"}, 30)
    dummy = e2e_client.post("/api/v1/jobs/dummy", json={"duration_seconds": 0}).json()["job_id"]
    wait_job(e2e_client, dummy, {"succeeded"}, 20)
    assert job(e2e_client, solver_job)["status"] == "running"
    wait_job(e2e_client, solver_job, {"failed", "succeeded"}, 90)


def test_req_sr_030_time_limit_leaves_no_process(e2e_client: httpx.Client) -> None:
    solver_worker_ok()
    solver_job = submit_long_run(max_runtime=10)
    wait_job(e2e_client, solver_job, {"running"}, 30)
    until(lambda: bool(solver_pids()), 20, "FEBio did not start")
    ended = wait_job(e2e_client, solver_job, {"failed", "succeeded"}, 90)
    assert ended["status"] == "failed"
    assert ended["error"]["code"] == "timeout"
    until(lambda: not solver_pids(), 60, "FEBio still runs after the time limit")  # REQ-SR-033


def test_req_sr_036_killed_pool_process_leaves_no_solver(e2e_client: httpx.Client) -> None:
    solver_worker_ok()
    solver_job = submit_long_run(max_runtime=60)
    wait_job(e2e_client, solver_job, {"running"}, 30)
    until(lambda: bool(solver_pids()), 20, "FEBio did not start")
    # The pool process is the parent of the timeout wrapper, whose child is FEBio. It must be
    # single-threaded, or preexec_fn would be unsafe (plan Risks; review of #145).
    threads = in_solver_worker(
        'for p in /proc/[0-9]*; do if [ "$(cat $p/comm 2>/dev/null)" = timeout ]; then '
        "ls /proc/$(awk '{print $4}' $p/stat)/task | wc -l; fi; done"
    )
    assert threads.split() == ["1"]
    in_solver_worker(
        'for p in /proc/[0-9]*; do if [ "$(cat $p/comm 2>/dev/null)" = timeout ]; then '
        "kill -9 $(awk '{print $4}' $p/stat); fi; done; true"
    )
    until(lambda: not solver_pids(), 60, "FEBio outlived its pool process")
    out = smoke(check=False)  # the next job runs in a fresh pool process, alone
    assert out.returncode == 0, out.stderr


def test_req_sr_032_stopping_solver_worker_ends_solver(e2e_client: httpx.Client) -> None:
    solver_worker_ok()
    solver_job = submit_long_run(max_runtime=300)
    wait_job(e2e_client, solver_job, {"running"}, 30)
    until(lambda: bool(solver_pids()), 20, "FEBio did not start")
    compose("stop", "solver-worker", timeout=120)
    compose("start", "solver-worker")
    solver_worker_ok()
    assert not solver_pids()
    ended = wait_job(e2e_client, solver_job, {"failed"}, 60)
    assert ended["error"]["code"] == "worker_lost"


def test_req_sr_051_health_200_with_solver_worker_stopped() -> None:
    solver_worker_ok()
    compose("stop", "solver-worker", timeout=120)
    try:
        response = httpx.get(f"{BASE_URL}/api/v1/health", timeout=5)
        assert response.status_code == 200
        body = response.json()
        assert body["status"] == "ok"
        assert body["components"]["solver_worker"]["status"] == "unavailable"
    finally:
        compose("start", "solver-worker")
        solver_worker_ok()
