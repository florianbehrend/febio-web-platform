"""US2 job lifecycle through the API with a real broker and worker (REQ-BF-030 to REQ-BF-037)."""

import time
import uuid
from collections.abc import Iterator
from typing import Any

import pytest
from celery.contrib.testing.worker import start_worker
from fastapi.testclient import TestClient
from kombu.exceptions import OperationalError
from sqlalchemy import func, select

from febio_platform.app.main import create_app
from febio_platform.core.db import session_scope
from febio_platform.jobs import celery_app
from febio_platform.jobs.internal import dummy, service
from febio_platform.jobs.internal.models import Job
from tests.conftest import make_settings

pytestmark = [pytest.mark.integration, pytest.mark.usefixtures("clean_db")]


@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app(make_settings()))


@pytest.fixture
def worker(client: TestClient) -> Iterator[None]:
    """An in-process Celery worker connected to the real broker."""
    with start_worker(celery_app, pool="solo", perform_ping_check=False, shutdown_timeout=10):
        yield


def _poll(client: TestClient, job_id: str, until: set[str], timeout_s: float) -> dict[str, Any]:
    deadline = time.monotonic() + timeout_s
    seen: list[str] = []
    while time.monotonic() < deadline:
        body: dict[str, Any] = client.get(f"/api/v1/jobs/{job_id}").json()
        if not seen or seen[-1] != body["status"]:
            seen.append(body["status"])
        if body["status"] in until:
            body["_seen"] = seen
            return body
        time.sleep(0.1)
    raise AssertionError(f"job {job_id} did not reach {until}; seen {seen}")


def _queued_count() -> int:
    with session_scope() as s:
        return s.scalar(select(func.count()).select_from(Job).where(Job.status == "queued")) or 0


def test_req_bf_030_031_submit_returns_queued_without_running(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[object] = []
    monkeypatch.setattr(dummy, "time_sleep", lambda s: calls.append(s))
    start = time.monotonic()
    response = client.post("/api/v1/jobs/dummy", json={"duration_seconds": 1})
    assert time.monotonic() - start < 1.0
    assert response.status_code == 202
    body = response.json()
    assert body["status"] == "queued"
    assert response.headers["Location"] == f"/api/v1/jobs/{body['job_id']}"
    time.sleep(0.5)
    assert calls == []  # no worker running: the request never executed the job
    assert client.get(f"/api/v1/jobs/{body['job_id']}").json()["status"] == "queued"


def test_req_bf_032_033_035_job_runs_to_success(client: TestClient, worker: None) -> None:
    job_id = client.post("/api/v1/jobs/dummy", json={"duration_seconds": 1}).json()["job_id"]
    body = _poll(client, job_id, {"succeeded", "failed"}, timeout_s=15)
    assert body["status"] == "succeeded"
    assert "running" in body["_seen"]
    assert body["result"] == {"message": "dummy job completed", "duration_seconds": 1.0}
    assert body["started_at"] and body["finished_at"] and body["created_at"]
    assert body.get("error") is None


def test_req_bf_034_failing_job_reports_error(client: TestClient, worker: None) -> None:
    job_id = client.post(
        "/api/v1/jobs/dummy", json={"duration_seconds": 0, "should_fail": True}
    ).json()["job_id"]
    body = _poll(client, job_id, {"succeeded", "failed"}, timeout_s=15)
    assert body["status"] == "failed"
    assert body["error"] == {"code": "job_error", "message": "dummy job failed on request"}
    assert body.get("result") is None


def test_req_bf_036_unknown_job_is_404(client: TestClient) -> None:
    response = client.get(f"/api/v1/jobs/{uuid.uuid4()}")
    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/problem+json")


def test_req_bf_037_queue_down_returns_503_and_leaves_no_row(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The publish fails as it does when the broker is unreachable. Re-pointing the
    # process-wide Celery app at a dead broker is unreliable inside one test process; the
    # real broker outage is covered end to end in tests/e2e/test_stack_resilience.py.
    def unreachable(*_args: object, **_kwargs: object) -> None:
        raise OperationalError("broker unreachable")

    monkeypatch.setattr(service.run, "apply_async", unreachable)
    before = _queued_count()
    response = client.post("/api/v1/jobs/dummy", json={})
    assert response.status_code == 503
    assert response.headers["content-type"].startswith("application/problem+json")
    assert _queued_count() == before
