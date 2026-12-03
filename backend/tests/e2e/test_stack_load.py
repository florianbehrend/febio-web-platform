"""E2E load: 20 concurrent jobs, health stays fast (SC-004).

Job calls use ``e2e_client``, which has signed in (REQ-AU-010).
"""

import time
from concurrent.futures import ThreadPoolExecutor

import httpx
import pytest

from tests.e2e.conftest import BASE_URL

pytestmark = pytest.mark.e2e


def test_sc_004_twenty_concurrent_jobs(e2e_client: httpx.Client) -> None:
    def submit(_i: int) -> str:
        response = e2e_client.post("/api/v1/jobs/dummy", json={"duration_seconds": 2})
        assert response.status_code == 202
        job_id: str = response.json()["job_id"]
        return job_id

    with ThreadPoolExecutor(max_workers=20) as pool:
        job_ids = list(pool.map(submit, range(20)))

    start = time.monotonic()
    health = httpx.get(f"{BASE_URL}/api/v1/health", timeout=5)
    assert time.monotonic() - start < 1.0
    assert health.status_code == 200

    deadline = time.monotonic() + 120
    pending = set(job_ids)
    while pending and time.monotonic() < deadline:
        for job_id in list(pending):
            body = e2e_client.get(f"/api/v1/jobs/{job_id}").json()
            assert body["status"] != "failed", body
            if body["status"] == "succeeded":
                pending.discard(job_id)
        time.sleep(1)
    assert not pending, f"{len(pending)} jobs did not finish"
