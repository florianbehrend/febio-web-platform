"""Spec 008: queue per job type and per-run maximum run time.

REQ-SR-025, REQ-SR-040, REQ-SR-041, REQ-SR-042 (contracts/jobs-module.md).
"""

from collections.abc import Iterator, Mapping

import pytest
from pydantic import BaseModel

from febio_platform.jobs import (
    DEFAULT_QUEUE,
    current_job_max_runtime,
    register_job_type,
    submit_job,
)
from febio_platform.jobs.internal.celery_app import HARD_LIMIT_EXTRA_SECONDS
from febio_platform.jobs.internal.registry import clear_registry, get_job_type
from febio_platform.jobs.internal.tasks import run_job
from tests.unit.jobs_fakes import FakeJobs


class NoParams(BaseModel):
    pass


seen_limits: list[int | None] = []


def report_limit(_params: NoParams) -> Mapping[str, object]:
    seen_limits.append(current_job_max_runtime())
    return {"ok": True}


@pytest.fixture(autouse=True)
def _types() -> Iterator[None]:
    clear_registry()
    seen_limits.clear()
    register_job_type("plain", NoParams, report_limit, max_runtime_seconds=600)
    register_job_type("solve", NoParams, report_limit, max_runtime_seconds=3600, queue="solver")
    yield
    clear_registry()


def test_req_sr_025_job_type_queue_used_on_submit(fake_jobs: FakeJobs) -> None:
    assert get_job_type("plain").queue == DEFAULT_QUEUE == "celery"
    assert get_job_type("solve").queue == "solver"
    submit_job("plain", {})
    submit_job("solve", {})
    assert [p["queue"] for p in fake_jobs.published] == ["celery", "solver"]


def test_req_sr_040_per_run_limit_used(fake_jobs: FakeJobs) -> None:
    view = submit_job("solve", {}, max_runtime_seconds=120)
    row = fake_jobs.rows[view.job_id]
    assert row.max_runtime_seconds == 120
    published = fake_jobs.published[0]
    assert published["soft_time_limit"] == 120
    assert published["time_limit"] == 120 + HARD_LIMIT_EXTRA_SECONDS


@pytest.mark.parametrize("limit", [0, -1, 3601])
def test_req_sr_041_rejected_without_row(fake_jobs: FakeJobs, limit: int) -> None:
    with pytest.raises(ValueError, match="1 to 3600"):
        submit_job("solve", {}, max_runtime_seconds=limit)
    assert fake_jobs.rows == {}
    assert fake_jobs.published == []


def test_req_sr_042_ceiling_default(fake_jobs: FakeJobs) -> None:
    view = submit_job("solve", {})
    assert fake_jobs.rows[view.job_id].max_runtime_seconds == 3600
    assert fake_jobs.published[0]["soft_time_limit"] == 3600


def test_req_sr_040_handler_sees_its_limit(fake_jobs: FakeJobs) -> None:
    assert current_job_max_runtime() is None
    view = submit_job("solve", {}, max_runtime_seconds=90)
    run_job(str(view.job_id), worker_id="solver@test")
    assert seen_limits == [90]
    assert current_job_max_runtime() is None


def test_req_sr_025_unknown_queue_name_rejected() -> None:
    with pytest.raises(ValueError, match="queue"):
        register_job_type("bad", NoParams, report_limit, queue="")
