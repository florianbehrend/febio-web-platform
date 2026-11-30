"""Jobs service: submit, get and health probes (contracts/jobs-module.md)."""

import uuid
from collections.abc import Mapping
from typing import Any

import structlog
from pydantic import BaseModel

from febio_platform.core.db import session_scope
from febio_platform.core.health import ComponentStatus
from febio_platform.jobs.internal import repository as repo
from febio_platform.jobs.internal.celery_app import celery_app
from febio_platform.jobs.internal.errors import JobNotFound, QueueUnavailable
from febio_platform.jobs.internal.models import Job
from febio_platform.jobs.internal.registry import get_job_type
from febio_platform.jobs.internal.tasks import run
from febio_platform.jobs.schemas import JobError, JobErrorCode, JobStatus, JobView

log = structlog.get_logger(__name__)

#: Hard limit = soft limit + this; the soft limit lets the job record a timeout itself.
HARD_LIMIT_EXTRA_SECONDS = 30


def to_view(job: Job) -> JobView:
    error = None
    if job.error_code is not None:
        error = JobError(code=JobErrorCode(job.error_code), message=job.error_message or "")
    return JobView(
        job_id=job.id,
        job_type=job.job_type,
        status=JobStatus(job.status),
        params=job.params,
        result=job.result,
        error=error,
        created_at=job.created_at,
        started_at=job.started_at,
        finished_at=job.finished_at,
    )


def _current_request_id() -> str | None:
    value = structlog.contextvars.get_contextvars().get("request_id")
    return value if isinstance(value, str) else None


def submit_job(job_type: str, params: Mapping[str, Any] | BaseModel) -> JobView:
    """Create a queued job and publish it; never runs it (REQ-BF-030, REQ-BF-031).

    The row is committed before publishing so a fast worker always finds it. If publishing
    fails, the row is deleted and :class:`QueueUnavailable` is raised (REQ-BF-037).
    """
    jt = get_job_type(job_type)
    validated = jt.params_model.model_validate(
        params.model_dump() if isinstance(params, BaseModel) else params
    )
    with session_scope() as s:
        job = repo.create_queued(
            s,
            jt.name,
            validated.model_dump(mode="json"),
            jt.max_runtime_seconds,
            request_id=_current_request_id(),
        )
    try:
        run.apply_async(
            args=[str(job.id)],
            soft_time_limit=jt.max_runtime_seconds,
            time_limit=jt.max_runtime_seconds + HARD_LIMIT_EXTRA_SECONDS,
            retry=False,
        )
    except Exception as exc:
        with session_scope() as s:
            repo.delete_job(s, job.id)
        log.warning("job_submit_failed", job_type=jt.name, reason=type(exc).__name__)
        raise QueueUnavailable("the job queue is unreachable") from exc
    return to_view(job)


def get_job(job_id: uuid.UUID) -> JobView:
    """Return the job or raise :class:`JobNotFound` (REQ-BF-035, REQ-BF-036)."""
    with session_scope() as s:
        job = repo.get(s, job_id)
        if job is None:
            raise JobNotFound(str(job_id))
        return to_view(job)


def check_queue(timeout_s: float) -> ComponentStatus:
    """Health probe: open a broker connection (REQ-BF-010)."""
    try:
        with celery_app.connection_for_write(connect_timeout=timeout_s) as conn:
            conn.ensure_connection(max_retries=0, timeout=timeout_s)
        return ComponentStatus(status="ok")
    except Exception as exc:
        return ComponentStatus(status="unavailable", detail=type(exc).__name__)


def check_workers(timeout_s: float) -> ComponentStatus:
    """Health probe: is at least one worker answering a ping (REQ-BF-014, informational).

    Celery's ping waits its whole timeout for replies unless ``limit`` is reached, so it
    stops at the first reply and uses most, not all, of the health timeout. ``workers`` is
    therefore 0 or 1, not the total number of workers.
    """
    try:
        replies = celery_app.control.ping(timeout=timeout_s * 0.8, limit=1) or []
    except Exception as exc:
        return ComponentStatus(status="unavailable", detail=type(exc).__name__, workers=0)
    if replies:
        return ComponentStatus(status="ok", workers=len(replies))
    return ComponentStatus(status="unavailable", detail="no worker answered", workers=0)
