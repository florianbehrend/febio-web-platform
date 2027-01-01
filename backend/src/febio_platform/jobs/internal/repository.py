"""Job persistence and status transitions (data-model.md, research R5).

Every transition is one conditional ``UPDATE ... WHERE status = <expected>``, so status only
moves forward (REQ-BF-042) and a duplicated message cannot run a job twice (REQ-BF-041).
"""

import json
import uuid
from collections.abc import Mapping
from typing import Any

import structlog
from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from febio_platform.jobs.internal.models import Job

log = structlog.get_logger(__name__)

#: "Results and error messages are limited to 64 KiB each" (data-model.md).
MAX_PAYLOAD_BYTES = 64 * 1024


def create_queued(
    session: Session,
    job_type: str,
    params: Mapping[str, Any],
    max_runtime_seconds: int,
    request_id: str | None,
) -> Job:
    job = Job(
        id=uuid.uuid4(),
        job_type=job_type,
        status="queued",
        params=dict(params),
        max_runtime_seconds=max_runtime_seconds,
        request_id=request_id,
    )
    session.add(job)
    session.flush()
    session.refresh(job)
    log.info(
        "job_status_changed",
        job_id=str(job.id),
        job_type=job_type,
        from_status=None,
        to_status="queued",
        request_id=request_id,
    )
    return job


def delete_job(session: Session, job_id: uuid.UUID) -> None:
    session.execute(delete(Job).where(Job.id == job_id))


def get(session: Session, job_id: uuid.UUID) -> Job | None:
    return session.get(Job, job_id, populate_existing=True)


def list_running(session: Session) -> list[Job]:
    return list(session.scalars(select(Job).where(Job.status == "running")))


def _transition(
    session: Session, job_id: uuid.UUID, expected: str, values: Mapping[str, Any]
) -> bool:
    """Apply one conditional transition; log it if it happened (REQ-BF-072)."""
    row = session.execute(
        update(Job)
        .where(Job.id == job_id, Job.status == expected)
        .values(**values)
        .returning(Job.job_type, Job.request_id)
    ).first()
    if row is None:
        return False
    log.info(
        "job_status_changed",
        job_id=str(job_id),
        job_type=row.job_type,
        from_status=expected,
        to_status=values["status"],
        request_id=row.request_id,
        **({"error_code": values["error_code"]} if "error_code" in values else {}),
    )
    return True


def mark_running(session: Session, job_id: uuid.UUID, worker_id: str) -> bool:
    return _transition(
        session,
        job_id,
        "queued",
        {"status": "running", "started_at": func.now(), "worker_id": worker_id},
    )


def mark_succeeded(session: Session, job_id: uuid.UUID, result: Mapping[str, Any]) -> bool:
    """Store the result; raise if it is no JSON object that the database accepts.

    NaN and infinity are refused here because PostgreSQL's ``jsonb`` has no such values.
    """
    stored = dict(result)
    if len(json.dumps(stored, allow_nan=False).encode()) > MAX_PAYLOAD_BYTES:
        return mark_failed(session, job_id, "job_error", "result too large")
    return _transition(
        session,
        job_id,
        "running",
        {"status": "succeeded", "result": stored, "finished_at": func.now()},
    )


def mark_failed(
    session: Session,
    job_id: uuid.UUID,
    code: str,
    message: str,
    expected_status: str = "running",
) -> bool:
    # PostgreSQL text holds neither null characters nor lone surrogates (REQ-BF-034).
    storable = message.replace("\x00", "").encode(errors="backslashreplace")
    truncated = storable[:MAX_PAYLOAD_BYTES].decode(errors="ignore")
    return _transition(
        session,
        job_id,
        expected_status,
        {
            "status": "failed",
            "error_code": code,
            "error_message": truncated,
            "finished_at": func.now(),
        },
    )
