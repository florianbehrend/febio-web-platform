"""Job type registry (REQ-BF-043, research R8).

Later features add work by registering a job type; queueing, status tracking, logging and
failure handling stay in the jobs module.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel

from febio_platform.core.config import get_settings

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


_registry: dict[str, JobType] = {}


def register_job_type(
    name: str,
    params_model: type[BaseModel],
    handler: Handler,
    max_runtime_seconds: int | None = None,
) -> JobType:
    """Register a job type. ``handler(params)`` runs in a worker and returns a JSON mapping."""
    if name in _registry:
        raise ValueError(f"job type {name!r} is already registered")
    settings = get_settings()
    runtime = max_runtime_seconds or settings.job_default_max_runtime_seconds
    if runtime <= 0:
        raise ValueError("max_runtime_seconds must be positive")
    if runtime > settings.job_max_runtime_limit_seconds:
        # Longer jobs could be redelivered by the broker while still running (REQ-BF-047).
        raise ValueError(
            f"max_runtime_seconds {runtime} exceeds JOB_MAX_RUNTIME_LIMIT_SECONDS "
            f"({settings.job_max_runtime_limit_seconds}); raise the limit if this is intended"
        )
    job_type = JobType(name, params_model, handler, runtime)
    _registry[name] = job_type
    return job_type


def get_job_type(name: str) -> JobType:
    """Return the job type or raise :class:`UnknownJobType`."""
    try:
        return _registry[name]
    except KeyError:
        raise UnknownJobType(name) from None


def is_registered(name: str) -> bool:
    return name in _registry


def clear_registry() -> None:
    """Remove all job types (tests only)."""
    _registry.clear()
