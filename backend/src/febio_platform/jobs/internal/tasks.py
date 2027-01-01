"""Celery tasks: the generic job runner and the reconciler (research R7, R8).

``run_job`` and ``reconcile_jobs`` hold the logic and are plain functions so they can be
tested without a worker. The Celery tasks are thin wrappers.
"""

import uuid
from collections.abc import Callable, Mapping
from contextvars import ContextVar
from datetime import UTC, datetime, timedelta
from typing import Any

import structlog
from celery import Task
from celery.exceptions import SoftTimeLimitExceeded
from sqlalchemy.exc import DBAPIError, InterfaceError, OperationalError
from sqlalchemy.orm import Session

from febio_platform.core.db import session_scope
from febio_platform.jobs.internal import repository as repo
from febio_platform.jobs.internal.celery_app import celery_app
from febio_platform.jobs.internal.errors import JobHandlerError
from febio_platform.jobs.internal.registry import JobType, get_job_type
from febio_platform.jobs.schemas import JobErrorCode

log = structlog.get_logger(__name__)

#: Extra time after max_runtime before the reconciler declares a running job overdue.
OVERDUE_GRACE_SECONDS = 60

_current_max_runtime: ContextVar[int | None] = ContextVar("current_max_runtime", default=None)

#: Codes a handler may set; ``worker_lost`` belongs to the jobs module (REQ-SR-037).
_HANDLER_CODES = frozenset(JobErrorCode) - {JobErrorCode.WORKER_LOST}


def current_job_max_runtime() -> int | None:
    """Inside a running handler: the job's maximum run time in seconds; elsewhere ``None``."""
    return _current_max_runtime.get()


def error_code_of(exc: BaseException) -> str:
    """The code a failed handler's exception records (research R9).

    :class:`JobHandlerError` carries ``code``; other exceptions may carry a
    ``job_error_code`` attribute (the solver adapter's do). Anything undocumented, and
    ``worker_lost``, becomes ``job_error``.
    """
    if isinstance(exc, JobHandlerError):
        return exc.code.value
    code = getattr(exc, "job_error_code", None)
    if isinstance(code, str) and code in _HANDLER_CODES:
        return code
    return JobErrorCode.JOB_ERROR.value


def error_message_of(exc: BaseException) -> str:
    """The exception's text, or its type name if it has no text that can be stored."""
    try:
        text = str(exc)
    except Exception:
        text = ""
    return text if text.strip("\x00") else type(exc).__name__


#: SQLSTATE classes that mean the connection is gone: connection exception, and the server
#: shutting down or starting up.
_CONNECTION_LOST_STATES = ("08", "57P")


def _is_database_unreachable(exc: Exception) -> bool:
    """Whether the database could not be reached, as opposed to refusing the statement."""
    if not isinstance(exc, DBAPIError):
        return False
    if exc.connection_invalidated:
        return True
    state = getattr(exc.orig, "sqlstate", None)
    if state is None:  # the server sent no answer
        return isinstance(exc, (OperationalError, InterfaceError))
    return str(state).startswith(_CONNECTION_LOST_STATES)


def _save_outcome(
    job_id: uuid.UUID, max_runtime_seconds: int, save: Callable[[Session], bool]
) -> None:
    """Save a finished handler's outcome; if that fails, fail the job instead (REQ-BF-034).

    Otherwise the job would stay ``running`` until the reconciler reports a false timeout.
    Only when the database is unreachable is the job left to the reconciler: then nothing can
    be saved, and a good result must not be recorded as an error.
    """
    try:
        with session_scope() as s:
            save(s)
        return
    except SoftTimeLimitExceeded:
        code, message = "timeout", _timeout_message(max_runtime_seconds)
    except Exception as exc:
        if _is_database_unreachable(exc):
            raise
        log.exception("job_outcome_not_saved", job_id=str(job_id))
        # SQLAlchemy's own text holds the whole statement; the driver's first line says why.
        cause = exc.orig if isinstance(exc, DBAPIError) and exc.orig is not None else exc
        reason = error_message_of(cause).splitlines()[0]
        code, message = "job_error", f"the job's outcome could not be saved: {reason}"
    with session_scope() as s:
        repo.mark_failed(s, job_id, code, message)


def _timeout_message(max_runtime_seconds: int) -> str:
    return f"job exceeded its maximum run time of {max_runtime_seconds} s"


def execute_handler(job_type: JobType, params: Mapping[str, Any]) -> Mapping[str, Any]:
    """Validate stored params with the type's model and call its handler."""
    return job_type.handler(job_type.params_model.model_validate(params))


def run_job(job_id: str, worker_id: str) -> None:
    """Run one job at most once and record the outcome (REQ-BF-032 to REQ-BF-044)."""
    structlog.contextvars.bind_contextvars(job_id=job_id)
    try:
        _run_job(job_id, worker_id)
    finally:
        structlog.contextvars.unbind_contextvars("job_id", "job_type", "request_id")


def _run_job(job_id: str, worker_id: str) -> None:
    jid = uuid.UUID(job_id)
    with session_scope() as s:
        started = repo.mark_running(s, jid, worker_id)
        job = repo.get(s, jid)
    if job is None:
        log.warning("job_missing", job_id=job_id)
        return
    structlog.contextvars.bind_contextvars(job_type=job.job_type, request_id=job.request_id)
    if not started:
        if job.status == "running":
            # The message was redelivered: the worker that started this job is gone.
            # Not a retry (clarification Q1, REQ-BF-044).
            with session_scope() as s:
                repo.mark_failed(s, jid, "worker_lost", "worker lost")
        else:
            log.info("job_already_finished", job_id=job_id, status=job.status)
        return

    token = _current_max_runtime.set(job.max_runtime_seconds)
    try:
        result = execute_handler(get_job_type(job.job_type), job.params)
    except SoftTimeLimitExceeded:
        message = _timeout_message(job.max_runtime_seconds)
        _save_outcome(
            jid, job.max_runtime_seconds, lambda s: repo.mark_failed(s, jid, "timeout", message)
        )
    except Exception as exc:
        log.exception("job_handler_failed", job_id=job_id)
        code, message = error_code_of(exc), error_message_of(exc)
        _save_outcome(
            jid, job.max_runtime_seconds, lambda s: repo.mark_failed(s, jid, code, message)
        )
    else:
        _save_outcome(jid, job.max_runtime_seconds, lambda s: repo.mark_succeeded(s, jid, result))
    finally:
        _current_max_runtime.reset(token)


def reconcile_jobs(alive_workers: set[str] | None) -> None:
    """Fail running jobs whose worker is gone or that are overdue (REQ-BF-040, REQ-BF-044).

    ``alive_workers`` is ``None`` when the worker ping itself failed; then worker loss is
    not judged, to avoid failing every job during a broker hiccup.
    """
    now = datetime.now(UTC)
    with session_scope() as s:
        running = repo.list_running(s)
    for job in running:
        with session_scope() as s:
            if (
                alive_workers is not None
                and job.worker_id is not None
                and job.worker_id not in alive_workers
            ):
                repo.mark_failed(s, job.id, "worker_lost", "worker lost")
            elif job.started_at is not None and job.started_at < now - timedelta(
                seconds=job.max_runtime_seconds + OVERDUE_GRACE_SECONDS
            ):
                repo.mark_failed(
                    s,
                    job.id,
                    "timeout",
                    _timeout_message(job.max_runtime_seconds),
                )


def fail_jobs_of_restarted_worker(worker_id: str) -> int:
    """Fail jobs still ``running`` under this worker's name (REQ-BF-044).

    Called when a worker starts: a freshly started worker runs nothing yet, so any job
    recorded as running on it was lost when its previous instance stopped. Docker Compose
    restarts keep the hostname, so the reconciler's ping alone would not notice.
    """
    with session_scope() as s:
        lost = [job.id for job in repo.list_running(s) if job.worker_id == worker_id]
    count = 0
    for job_id in lost:
        with session_scope() as s:
            count += repo.mark_failed(s, job_id, "worker_lost", "worker lost")
    return count


@celery_app.task(name="jobs.run", bind=True)
def run(self: Task, job_id: str) -> None:
    run_job(job_id, worker_id=self.request.hostname or "unknown")


#: Timeouts of the reconciler's two pings. Longer than the health check's, since a missed
#: reply here fails jobs irreversibly.
FIRST_PING_TIMEOUT_SECONDS = 3.0
SECOND_PING_TIMEOUT_SECONDS = 5.0

Ping = Callable[[list[str] | None, float], list[dict[str, Any]]]


def find_alive_workers(ping: Ping, running_on: set[str]) -> set[str]:
    """Return the workers that answered, pinging missing ones a second time.

    A worker counts as lost only if it misses two pings in a row, so one slow reply under
    load or a brief broker hiccup does not fail healthy jobs.
    """
    alive = {name for reply in ping(None, FIRST_PING_TIMEOUT_SECONDS) for name in reply}
    missing = running_on - alive
    if missing:
        second = ping(sorted(missing), SECOND_PING_TIMEOUT_SECONDS)
        alive |= {name for reply in second for name in reply}
    return alive


def _celery_ping(destination: list[str] | None, timeout: float) -> list[dict[str, Any]]:
    replies: list[dict[str, Any]] = (
        celery_app.control.ping(destination=destination, timeout=timeout) or []
    )
    return replies


@celery_app.task(name="jobs.reconcile")
def reconcile() -> None:
    with session_scope() as s:
        running_on = {job.worker_id for job in repo.list_running(s) if job.worker_id}
    if not running_on:
        reconcile_jobs(None)  # no worker to judge; only overdue checks apply
        return
    try:
        alive: set[str] | None = find_alive_workers(_celery_ping, running_on)
    except Exception as exc:
        log.warning("reconcile_ping_failed", error=type(exc).__name__)
        alive = None
    reconcile_jobs(alive)
