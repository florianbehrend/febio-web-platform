"""US5 job status logs correlated by request and job ID (REQ-BF-072, SC-007)."""

import time
from collections.abc import Iterator

import pytest
from celery.contrib.testing.worker import start_worker
from fastapi.testclient import TestClient

from febio_platform.app.main import create_app
from febio_platform.jobs import celery_app
from tests.conftest import make_settings

pytestmark = [pytest.mark.integration, pytest.mark.usefixtures("clean_db")]


@pytest.fixture
def client() -> Iterator[TestClient]:
    client = TestClient(create_app(make_settings()))
    with start_worker(celery_app, pool="solo", perform_ping_check=False, shutdown_timeout=10):
        yield client


def test_req_bf_072_one_entry_per_transition_with_request_id(
    client: TestClient, log_capture: list[dict[str, object]]
) -> None:
    response = client.post(
        "/api/v1/jobs/dummy", json={"duration_seconds": 0}, headers={"X-Request-ID": "test-req-1"}
    )
    job_id = response.json()["job_id"]
    deadline = time.monotonic() + 15
    while client.get(f"/api/v1/jobs/{job_id}").json()["status"] != "succeeded":
        assert time.monotonic() < deadline, "job did not finish"
        time.sleep(0.1)

    changes = [
        e
        for e in log_capture
        if e.get("event") == "job_status_changed" and e.get("job_id") == job_id
    ]
    assert [(e["from_status"], e["to_status"]) for e in changes] == [
        (None, "queued"),
        ("queued", "running"),
        ("running", "succeeded"),
    ]
    for e in changes:
        assert e["job_type"] == "dummy"
        assert e["request_id"] == "test-req-1"
