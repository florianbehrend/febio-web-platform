"""Jobs: long-running work executed by workers, never inside an HTTP request.

Public interface: see ``specs/001-backend-foundation/contracts/jobs-module.md``. Add a new
kind of work with :func:`register_job_type`; do not use Celery directly. Celery is an internal
detail; only the composition root uses ``celery_app``.

Spec 008 adds a worker queue per job type (``register_job_type(queue=)``), a per-run
maximum run time (``submit_job(max_runtime_seconds=)``, :func:`current_job_max_runtime`),
error codes set by handlers (``JobHandlerError(code=)``) and worker facts per worker service
(:func:`declare_worker_queue`, :func:`set_worker_facts`, :func:`check_workers`).
"""

from febio_platform.jobs.internal.celery_app import celery_app, configure_celery
from febio_platform.jobs.internal.control import (
    DEFAULT_QUEUE,
    check_workers,
    declare_worker_queue,
    set_worker_facts,
)
from febio_platform.jobs.internal.dummy import register_dummy_job_type
from febio_platform.jobs.internal.errors import JobHandlerError, JobNotFound, QueueUnavailable
from febio_platform.jobs.internal.registry import UnknownJobType, register_job_type
from febio_platform.jobs.internal.registry import is_registered as is_job_type_registered
from febio_platform.jobs.internal.service import check_queue, get_job, submit_job
from febio_platform.jobs.internal.tasks import (
    current_job_max_runtime,
    fail_jobs_of_restarted_worker,
)
from febio_platform.jobs.router import dummy_router, router
from febio_platform.jobs.schemas import JobErrorCode, JobStatus, JobView

__all__ = [
    "DEFAULT_QUEUE",
    "JobErrorCode",
    "JobHandlerError",
    "JobNotFound",
    "JobStatus",
    "JobView",
    "QueueUnavailable",
    "UnknownJobType",
    "celery_app",
    "check_queue",
    "check_workers",
    "configure_celery",
    "current_job_max_runtime",
    "declare_worker_queue",
    "dummy_router",
    "fail_jobs_of_restarted_worker",
    "get_job",
    "is_job_type_registered",
    "register_dummy_job_type",
    "register_job_type",
    "router",
    "set_worker_facts",
    "submit_job",
]
