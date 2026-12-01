"""Exceptions of the jobs module (re-exported publicly)."""


class JobNotFound(LookupError):
    """No job with this ID exists."""


class QueueUnavailable(RuntimeError):
    """The job could not be queued because the broker is unreachable (REQ-BF-037)."""


class JobHandlerError(Exception):
    """Raised by handlers to fail a job with a readable message."""
