"""Exceptions of the jobs module (re-exported publicly)."""

from febio_platform.jobs.schemas import JobErrorCode


class JobNotFound(LookupError):
    """No job with this ID exists."""


class QueueUnavailable(RuntimeError):
    """The job could not be queued because the broker is unreachable (REQ-BF-037)."""


class JobHandlerError(Exception):
    """Raised by handlers to fail a job with a readable message and a documented code.

    ``worker_lost`` is set only by the jobs module itself, never by a handler (REQ-SR-037).
    """

    def __init__(self, message: str, *, code: JobErrorCode = JobErrorCode.JOB_ERROR) -> None:
        if code is JobErrorCode.WORKER_LOST:
            raise ValueError("a handler cannot fail its job with worker_lost")
        super().__init__(message)
        self.code = code
