"""E2E load: 20 concurrent jobs, health stays fast (SC-004)."""

import time
from concurrent.futures import ThreadPoolExecutor

import httpx
import pytest

from tests.e2e.test_stack_smoke import BASE_URL

pytestmark = pytest.mark.e2e


def _submit(_i: int) -> str:
    response = httpx.post(f"{BASE_URL}/api/v1/jobs/dummy", json={"duration_seconds": 2}, timeout=10)
    assert response.status_code == 202
    job_id: str = response.json()["job_id"]
    return job_id


def test_sc_004_twenty_concurrent_jobs() -> None:
    with ThreadPoolExecutor(max_workers=20) as pool:
        job_ids = list(pool.map(_submit, range(20)))

    start = time.monotonic()
    health = httpx.get(f"{BASE_URL}/api/v1/health", timeout=5)
    assert time.monotonic() - start < 1.0
    assert health.status_code == 200

    deadline = time.monotonic() + 120
    pending = set(job_ids)
    while pending and time.monotonic() < deadline:
        for job_id in list(pending):
            body = httpx.get(f"{BASE_URL}/api/v1/jobs/{job_id}", timeout=5).json()
            assert body["status"] != "failed", body
            if body["status"] == "succeeded":
                pending.discard(job_id)
        time.sleep(1)
    assert not pending, f"{len(pending)} jobs did not finish"
