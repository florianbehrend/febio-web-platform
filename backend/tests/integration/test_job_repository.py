"""US2 job table and status transitions (REQ-BF-041, REQ-BF-042, data-model constraints)."""

import uuid

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from febio_platform.core.db import get_engine, session_scope
from febio_platform.jobs.internal import repository as repo
from febio_platform.jobs.internal.repository import MAX_PAYLOAD_BYTES

pytestmark = [pytest.mark.integration, pytest.mark.usefixtures("clean_db")]


def _new_job() -> uuid.UUID:
    with session_scope() as s:
        job = repo.create_queued(s, "dummy", {"duration_seconds": 1}, 120, request_id="r1")
        return job.id


def test_req_bf_042_happy_path_sets_timestamps() -> None:
    job_id = _new_job()
    with session_scope() as s:
        assert repo.mark_running(s, job_id, "w1@host")
    with session_scope() as s:
        assert repo.mark_succeeded(s, job_id, {"ok": True})
    with session_scope() as s:
        job = repo.get(s, job_id)
        assert job is not None
        assert job.status == "succeeded"
        assert job.started_at is not None
        assert job.finished_at is not None
        assert job.worker_id == "w1@host"
        assert job.request_id == "r1"


def test_req_bf_042_wrong_state_transitions_change_nothing() -> None:
    job_id = _new_job()
    with session_scope() as s:
        assert not repo.mark_succeeded(s, job_id, {"x": 1})  # still queued
        assert repo.mark_running(s, job_id, "w1")
        assert not repo.mark_running(s, job_id, "w2")  # already running (REQ-BF-041)
        assert repo.mark_failed(s, job_id, "job_error", "boom")
    with session_scope() as s:
        # final states never change
        assert not repo.mark_succeeded(s, job_id, {"x": 1})
        assert not repo.mark_failed(s, job_id, "timeout", "late")
        job = repo.get(s, job_id)
        assert job is not None
        assert job.status == "failed"
        assert job.error_code == "job_error"


@pytest.mark.parametrize(
    "sql",
    [
        "UPDATE job SET status = 'succeeded', finished_at = now() WHERE id = :id",
        "UPDATE job SET status = 'failed', finished_at = now() WHERE id = :id",
        "UPDATE job SET status = 'paused' WHERE id = :id",
        "UPDATE job SET error_code = 'oops' WHERE id = :id",
        "UPDATE job SET max_runtime_seconds = 0 WHERE id = :id",
    ],
)
def test_data_model_constraints_are_enforced_by_database(sql: str) -> None:
    job_id = _new_job()
    with pytest.raises(IntegrityError), get_engine().begin() as conn:
        conn.execute(text(sql), {"id": job_id})


def test_oversize_result_fails_job_and_long_message_is_truncated() -> None:
    job_id = _new_job()
    with session_scope() as s:
        repo.mark_running(s, job_id, "w1")
        assert repo.mark_succeeded(s, job_id, {"blob": "x" * (MAX_PAYLOAD_BYTES + 1)})
    with session_scope() as s:
        job = repo.get(s, job_id)
        assert job is not None
        assert job.status == "failed"
        assert job.error_code == "job_error"
        assert job.error_message == "result too large"

    other = _new_job()
    with session_scope() as s:
        repo.mark_running(s, other, "w1")
        repo.mark_failed(s, other, "job_error", "e" * (MAX_PAYLOAD_BYTES * 2))
    with session_scope() as s:
        job = repo.get(s, other)
        assert job is not None
        assert job.error_message is not None
        assert len(job.error_message.encode()) <= MAX_PAYLOAD_BYTES
