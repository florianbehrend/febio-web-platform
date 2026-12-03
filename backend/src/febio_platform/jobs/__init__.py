"""Jobs: long-running work executed by workers, never inside an HTTP request.

Public interface: see ``specs/001-backend-foundation/contracts/jobs-module.md``. Add a new
kind of work with :func:`register_job_type`; do not use Celery directly. Celery is an internal
detail; only the composition root uses ``celery_app``.
"""

from febio_platform.jobs.internal.celery_app import celery_app, configure_celery
from febio_platform.jobs.internal.dummy import register_dummy_job_type
from febio_platform.jobs.internal.errors import JobHandlerError, JobNotFound, QueueUnavailable
from febio_platform.jobs.internal.registry import UnknownJobType, register_job_type
from febio_platform.jobs.internal.registry import is_registered as is_job_type_registered
from febio_platform.jobs.internal.service import check_queue, check_workers, get_job, submit_job
from febio_platform.jobs.internal.tasks import fail_jobs_of_restarted_worker
from febio_platform.jobs.router import dummy_router, router
from febio_platform.jobs.schemas import JobErrorCode, JobStatus, JobView

__all__ = [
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
    "dummy_router",
    "fail_jobs_of_restarted_worker",
    "get_job",
    "is_job_type_registered",
    "register_dummy_job_type",
    "register_job_type",
    "router",
    "submit_job",
]
