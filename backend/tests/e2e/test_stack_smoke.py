"""E2E smoke test against the running Docker Compose stack (REQ-BF-060, SC-001, SC-003)."""

import os
import time
from typing import Any

import httpx
import pytest

pytestmark = pytest.mark.e2e

BASE_URL = os.environ.get("E2E_BASE_URL", "http://localhost:8000")


def wait_for(predicate_url: str, check: Any, timeout_s: float) -> dict[str, Any]:
    deadline = time.monotonic() + timeout_s
    last: dict[str, Any] = {}
    while time.monotonic() < deadline:
        try:
            response = httpx.get(f"{BASE_URL}{predicate_url}", timeout=5)
            last = {"status_code": response.status_code, "body": response.json()}
            if check(response):
                return last
        except httpx.HTTPError as exc:
            last = {"error": repr(exc)}
        time.sleep(1)
    raise AssertionError(f"condition not met within {timeout_s}s; last={last}")


def test_req_bf_060_stack_becomes_healthy() -> None:
    wait_for(
        "/api/v1/health",
        lambda r: (
            r.status_code == 200
            and all(c["status"] == "ok" for c in r.json()["components"].values())
        ),
        timeout_s=120,
    )


def _submit(payload: dict[str, Any]) -> str:
    response = httpx.post(f"{BASE_URL}/api/v1/jobs/dummy", json=payload, timeout=5)
    assert response.status_code == 202, response.text
    job_id: str = response.json()["job_id"]
    return job_id


def test_sc_003_dummy_job_succeeds_within_10s() -> None:
    job_id = _submit({"duration_seconds": 2})
    last = wait_for(
        f"/api/v1/jobs/{job_id}",
        lambda r: r.json()["status"] in {"succeeded", "failed"},
        timeout_s=10,
    )
    assert last["body"]["status"] == "succeeded"
    assert last["body"]["result"]["message"] == "dummy job completed"


def test_req_bf_034_dummy_job_fails_on_request() -> None:
    job_id = _submit({"duration_seconds": 0, "should_fail": True})
    last = wait_for(
        f"/api/v1/jobs/{job_id}",
        lambda r: r.json()["status"] in {"succeeded", "failed"},
        timeout_s=10,
    )
    assert last["body"]["status"] == "failed"
    assert last["body"]["error"]["code"] == "job_error"
