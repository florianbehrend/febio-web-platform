"""Job type ``geometry_revolution_analysis`` (spec 009, REQ-ME-016).

Registered by ``simulation_setup``, like ``geometry_import``. ``geometry`` does not
import ``jobs``.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

import structlog
from pydantic import BaseModel, ConfigDict

from febio_platform import geometry, jobs
from febio_platform.core.config import Settings, get_settings
from febio_platform.jobs import JobNotFound, JobStatus, QueueUnavailable

log = structlog.get_logger(__name__)

ANALYSIS_JOB_TYPE = "geometry_revolution_analysis"
ANALYSIS_DID_NOT_FINISH = "The geometry analysis did not finish."


class RevolutionAnalysisParams(BaseModel):
    model_config = ConfigDict(extra="forbid")

    geometry_id: uuid.UUID


def run_revolution_analysis(params: RevolutionAnalysisParams) -> dict[str, Any]:
    structlog.contextvars.bind_contextvars(geometry_id=str(params.geometry_id))
    try:
        log.info(
            "geometry_revolution_analysis_started",
            geometry_id=str(params.geometry_id),
            job_id=structlog.contextvars.get_contextvars().get("job_id"),
        )
        try:
            geometry.analyse_revolution(params.geometry_id)
            stored = geometry.get_revolution_analysis(params.geometry_id)
        except geometry.GeometryNotFound:
            return {"discarded": "geometry_missing"}
        if stored.get("state") == "failed":
            detail = str(stored.get("failure_detail") or ANALYSIS_DID_NOT_FINISH)
            log.warning(
                "geometry_revolution_analysis_failed",
                geometry_id=str(params.geometry_id),
                job_id=structlog.contextvars.get_contextvars().get("job_id"),
                reason="analysis_failed",
            )
            raise jobs.JobHandlerError(detail)
        return {"geometry_id": str(params.geometry_id), "state": stored.get("state")}
    finally:
        structlog.contextvars.unbind_contextvars("geometry_id")


def analysis_job_is_active(
    job: object,
    *,
    now: datetime,
    max_runtime_seconds: int,
    max_wait_seconds: int = 600,
) -> bool:
    status = getattr(job, "status", None)
    if status is None:
        return False
    status_value = status.value if hasattr(status, "value") else str(status)
    if status_value == JobStatus.QUEUED.value:
        # Queue wait does not count toward the run-time limit, but a lost broker
        # message must not stay active forever (REQ-ME-016).
        created = getattr(job, "created_at", None)
        if created is None:
            return True
        age = (now - created.astimezone(UTC)).total_seconds()
        return bool(age <= max_wait_seconds)
    if status_value != JobStatus.RUNNING.value:
        return False
    started = getattr(job, "started_at", None)
    if started is None:
        return True
    age = (now - started.astimezone(UTC)).total_seconds()
    return bool(age <= max_runtime_seconds)


def analysis_job_is_dead(
    job: object | None,
    *,
    now: datetime,
    max_runtime_seconds: int,
    max_wait_seconds: int = 600,
) -> bool:
    """True when the stored job is gone, failed, or past its time limit (REQ-ME-016)."""
    if job is None:
        return True
    status = getattr(job, "status", None)
    if status is None:
        status_value = ""
    elif hasattr(status, "value"):
        status_value = str(status.value)
    else:
        status_value = str(status)
    if status_value == JobStatus.SUCCEEDED.value:
        return False
    if status_value == JobStatus.FAILED.value:
        return True
    return not analysis_job_is_active(
        job,
        now=now,
        max_runtime_seconds=max_runtime_seconds,
        max_wait_seconds=max_wait_seconds,
    )


def reconcile_geometry_analysis(geometry_id: uuid.UUID) -> dict[str, object]:
    """Record a dead analysis job as failed, then return the stored analysis state."""
    settings = get_settings()
    stored = geometry.get_revolution_analysis(geometry_id)
    if stored.get("state") == "ready":
        return stored
    job_id = stored.get("analysis_job_id")
    if isinstance(job_id, uuid.UUID) and stored.get("state") != "ready":
        try:
            job = jobs.get_job(job_id)
        except JobNotFound:
            job = None
        if analysis_job_is_dead(
            job,
            now=datetime.now(UTC),
            max_runtime_seconds=settings.geometry_import_max_runtime_seconds,
            max_wait_seconds=settings.geometry_import_max_wait_seconds,
        ):
            if stored.get("state") != "failed":
                geometry.record_analysis_failure(geometry_id, ANALYSIS_DID_NOT_FINISH)
                stored = geometry.get_revolution_analysis(geometry_id)
    return stored


def submit_revolution_analysis_if_needed(
    geometry_id: uuid.UUID, *, retry_if_failed: bool = False
) -> uuid.UUID | None:
    """Submit at most one analysis job. Returns the job id when one is active or newly queued.

    A failed analysis is retried only when ``retry_if_failed`` is true (mesh start,
    REQ-ME-016). Worker backfill fills missing analysis and does not restart a failed job.
    """
    stored = reconcile_geometry_analysis(geometry_id)
    if stored.get("state") == "ready":
        job_id = stored.get("analysis_job_id")
        return job_id if isinstance(job_id, uuid.UUID) else None
    if stored.get("state") == "failed" and not retry_if_failed:
        return None
    settings = get_settings()

    def job_is_active(job_id: uuid.UUID) -> bool:
        try:
            job = jobs.get_job(job_id)
        except JobNotFound:
            return False
        return analysis_job_is_active(
            job,
            now=datetime.now(UTC),
            max_runtime_seconds=settings.geometry_import_max_runtime_seconds,
            max_wait_seconds=settings.geometry_import_max_wait_seconds,
        )

    def submit() -> uuid.UUID:
        job = jobs.submit_job(ANALYSIS_JOB_TYPE, RevolutionAnalysisParams(geometry_id=geometry_id))
        return job.job_id

    try:
        return geometry.begin_revolution_analysis(
            geometry_id, job_is_active=job_is_active, submit_job=submit
        )
    except QueueUnavailable:
        log.info(
            "geometry_revolution_analysis_failed",
            geometry_id=str(geometry_id),
            reason="queue_unavailable",
        )
        return None


def submit_missing_revolution_analyses() -> int:
    """Worker start: fill ready geometries whose analysis is still missing (REQ-ME-016)."""
    count = 0
    for geometry_id in geometry.list_ready_geometries_missing_analysis():
        if submit_revolution_analysis_if_needed(geometry_id) is not None:
            count += 1
    return count


def register_analysis_job_type(settings: Settings | None = None) -> None:
    settings = settings or get_settings()
    if not jobs.is_job_type_registered(ANALYSIS_JOB_TYPE):
        jobs.register_job_type(
            ANALYSIS_JOB_TYPE,
            RevolutionAnalysisParams,
            run_revolution_analysis,
            max_runtime_seconds=settings.geometry_import_max_runtime_seconds,
            settings=settings,
        )
