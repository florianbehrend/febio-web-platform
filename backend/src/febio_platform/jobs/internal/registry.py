"""Job type registry (REQ-BF-043, research R8).

Later features add work by registering a job type; queueing, status tracking, logging and
failure handling stay in the jobs module.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel

from febio_platform.core.config import Settings, get_settings
from febio_platform.jobs.internal.control import DEFAULT_QUEUE, declare_worker_queue

Handler = Callable[[Any], Mapping[str, Any]]


class UnknownJobType(LookupError):
    """No job type with this name is registered."""


@dataclass(frozen=True)
class JobType:
    """A registered kind of job."""

    name: str
    params_model: type[BaseModel]
    handler: Handler
    max_runtime_seconds: int
    #: Worker queue its jobs run on (REQ-SR-025).
    queue: str = DEFAULT_QUEUE


_registry: dict[str, JobType] = {}


def register_job_type(
    name: str,
    params_model: type[BaseModel],
    handler: Handler,
    max_runtime_seconds: int | None = None,
    *,
    queue: str = DEFAULT_QUEUE,
    settings: Settings | None = None,
) -> JobType:
    """Register a job type. ``handler(params)`` runs in a worker and returns a JSON mapping.

    ``settings`` gives the runtime limits; without it the process-wide settings are read from
    the environment. The composition root passes its own, so building the app (for example
    to export the OpenAPI description) needs no environment. ``queue`` names the worker
    queue its jobs run on; a queue other than the default needs a worker that consumes it
    (REQ-SR-025, REQ-BF-043).
    """
    if name in _registry:
        raise ValueError(f"job type {name!r} is already registered")
    settings = settings or get_settings()
    runtime = max_runtime_seconds or settings.job_default_max_runtime_seconds
    if runtime <= 0:
        raise ValueError("max_runtime_seconds must be positive")
    if runtime > settings.job_max_runtime_limit_seconds:
        # Longer jobs could be redelivered by the broker while still running (REQ-BF-047).
        raise ValueError(
            f"max_runtime_seconds {runtime} exceeds JOB_MAX_RUNTIME_LIMIT_SECONDS "
            f"({settings.job_max_runtime_limit_seconds}); raise the limit if this is intended"
        )
    declare_worker_queue(queue)  # raises ValueError for an empty name
    job_type = JobType(name, params_model, handler, runtime, queue)
    _registry[name] = job_type
    return job_type


def get_job_type(name: str) -> JobType:
    """Return the job type or raise :class:`UnknownJobType`."""
    try:
        return _registry[name]
    except KeyError:
        raise UnknownJobType(name) from None


def is_registered(name: str) -> bool:
    """True if a job type with this name is registered; lets an owning module register once."""
    return name in _registry


def clear_registry() -> None:
    """Remove all job types (tests only)."""
    _registry.clear()
