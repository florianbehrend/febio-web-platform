"""E2E resilience with the Compose CLI (REQ-BF-024, REQ-BF-037, REQ-BF-044, SC-005)."""

import subprocess
import time
from typing import Any

import httpx
import pytest

from tests.conftest import REPO_ROOT
from tests.e2e.test_stack_smoke import BASE_URL, wait_for

pytestmark = pytest.mark.e2e


def compose(*args: str) -> None:
    subprocess.run(["docker", "compose", *args], cwd=REPO_ROOT, check=True, capture_output=True)


def _healthy() -> None:
    wait_for("/api/v1/health", lambda r: r.status_code == 200, timeout_s=120)


def _job(job_id: str) -> dict[str, Any]:
    body: dict[str, Any] = httpx.get(f"{BASE_URL}/api/v1/jobs/{job_id}", timeout=5).json()
    return body


def test_req_bf_024_sc_005_job_survives_restart() -> None:
    _healthy()
    job_id = httpx.post(
        f"{BASE_URL}/api/v1/jobs/dummy", json={"duration_seconds": 0}, timeout=5
    ).json()["job_id"]
    # Earlier e2e tests may leave a backlog (the load test queues 20 jobs), so allow for it.
    wait_for(f"/api/v1/jobs/{job_id}", lambda r: r.json()["status"] == "succeeded", 90)
    compose("restart", "api", "worker")
    _healthy()
    assert _job(job_id)["status"] == "succeeded"


def test_req_bf_044_killed_worker_marks_job_worker_lost() -> None:
    _healthy()
    job_id = httpx.post(
        f"{BASE_URL}/api/v1/jobs/dummy", json={"duration_seconds": 60}, timeout=5
    ).json()["job_id"]
    wait_for(f"/api/v1/jobs/{job_id}", lambda r: r.json()["status"] == "running", 15)
    compose("kill", "worker")
    compose("start", "worker")
    last = wait_for(f"/api/v1/jobs/{job_id}", lambda r: r.json()["status"] == "failed", 60)
    assert last["body"]["error"]["code"] == "worker_lost"
    time.sleep(5)
    assert _job(job_id)["status"] == "failed"  # never re-run


def test_req_bf_037_queue_down_rejects_submission() -> None:
    _healthy()
    compose("stop", "broker")
    try:
        response = httpx.post(f"{BASE_URL}/api/v1/jobs/dummy", json={}, timeout=10)
        assert response.status_code == 503
        assert response.headers["content-type"].startswith("application/problem+json")
    finally:
        compose("start", "broker")
        _healthy()
