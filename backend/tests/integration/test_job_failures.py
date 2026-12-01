"""US2 timeouts, duplicate delivery, worker loss and reconciler.

REQ-BF-040, REQ-BF-041, REQ-BF-044. The task functions are called directly (as a worker
would), so these tests need the database but no running worker.
"""

import uuid
from collections.abc import Iterator, Mapping
from datetime import UTC, datetime, timedelta

import pytest
from celery.exceptions import SoftTimeLimitExceeded
from pydantic import BaseModel
from sqlalchemy import update

from febio_platform.core.db import session_scope
from febio_platform.jobs import register_job_type
from febio_platform.jobs.internal import repository as repo
from febio_platform.jobs.internal import tasks
from febio_platform.jobs.internal.models import Job
from febio_platform.jobs.internal.registry import clear_registry

pytestmark = [pytest.mark.integration, pytest.mark.usefixtures("clean_db")]

calls: list[str] = []


class NoParams(BaseModel):
    pass


def counting(_params: NoParams) -> Mapping[str, object]:
    calls.append("run")
    return {"ok": True}


def too_slow(_params: NoParams) -> Mapping[str, object]:
    raise SoftTimeLimitExceeded()  # what Celery raises when the soft time limit expires


@pytest.fixture(autouse=True)
def _types() -> Iterator[None]:
    clear_registry()
    calls.clear()
    register_job_type("counting", NoParams, counting, max_runtime_seconds=60)
    register_job_type("too_slow", NoParams, too_slow, max_runtime_seconds=1)
    yield
    clear_registry()


def _job(job_type: str) -> uuid.UUID:
    with session_scope() as s:
        return repo.create_queued(s, job_type, {}, 60, request_id=None).id


def _get(job_id: uuid.UUID) -> Job:
    with session_scope() as s:
        job = repo.get(s, job_id)
        assert job is not None
        return job


def test_req_bf_040_soft_time_limit_marks_timeout() -> None:
    job_id = _job("too_slow")
    tasks.run_job(str(job_id), worker_id="w1@test")
    job = _get(job_id)
    assert job.status == "failed"
    assert job.error_code == "timeout"


def test_req_bf_041_044_redelivery_of_running_job_is_worker_lost() -> None:
    job_id = _job("counting")
    with session_scope() as s:
        repo.mark_running(s, job_id, "dead@host")  # first worker started it, then died
    tasks.run_job(str(job_id), worker_id="w2@test")  # broker redelivers the message
    job = _get(job_id)
    assert job.status == "failed"
    assert job.error_code == "worker_lost"
    assert calls == []  # not run again


def test_req_bf_041_redelivery_after_success_is_ignored() -> None:
    job_id = _job("counting")
    tasks.run_job(str(job_id), worker_id="w1@test")
    tasks.run_job(str(job_id), worker_id="w1@test")
    assert calls == ["run"]
    assert _get(job_id).status == "succeeded"


def test_req_bf_044_reconciler_marks_jobs_of_missing_workers() -> None:
    job_id = _job("counting")
    with session_scope() as s:
        repo.mark_running(s, job_id, "ghost@nowhere")
    tasks.reconcile_jobs(alive_workers=set())
    job = _get(job_id)
    assert job.status == "failed"
    assert job.error_code == "worker_lost"


def test_req_bf_040_reconciler_marks_overdue_jobs() -> None:
    job_id = _job("counting")
    with session_scope() as s:
        repo.mark_running(s, job_id, "alive@host")
        s.execute(
            update(Job)
            .where(Job.id == job_id)
            .values(started_at=datetime.now(UTC) - timedelta(seconds=60 + 61))
        )
    tasks.reconcile_jobs(alive_workers={"alive@host"})
    job = _get(job_id)
    assert job.status == "failed"
    assert job.error_code == "timeout"


def test_reconciler_leaves_healthy_jobs_alone() -> None:
    job_id = _job("counting")
    with session_scope() as s:
        repo.mark_running(s, job_id, "alive@host")
    tasks.reconcile_jobs(alive_workers={"alive@host"})
    assert _get(job_id).status == "running"


def test_req_bf_044_restarted_worker_fails_its_own_running_jobs() -> None:
    mine = _job("counting")
    other = _job("counting")
    with session_scope() as s:
        repo.mark_running(s, mine, "celery@worker-1")
        repo.mark_running(s, other, "celery@worker-2")
    assert tasks.fail_jobs_of_restarted_worker("celery@worker-1") == 1
    assert _get(mine).error_code == "worker_lost"
    assert _get(other).status == "running"
