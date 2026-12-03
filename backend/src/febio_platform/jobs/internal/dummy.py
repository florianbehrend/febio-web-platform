"""The dummy job type: waits, then returns a fixed result (REQ-BF-038, REQ-BF-039)."""

import time
from collections.abc import Callable
from typing import Any

from febio_platform.core.config import Settings
from febio_platform.jobs.internal.errors import JobHandlerError
from febio_platform.jobs.internal.registry import is_registered, register_job_type
from febio_platform.jobs.schemas import DummyJobParams

DUMMY_JOB_TYPE = "dummy"
DUMMY_MAX_RUNTIME_SECONDS = 120  # twice the maximum duration
DUMMY_RESULT_MESSAGE = "dummy job completed"
DUMMY_ERROR_MESSAGE = "dummy job failed on request"

#: Module attribute so tests can replace the sleep.
time_sleep: Callable[[float], None] = time.sleep


def run_dummy(
    params: DummyJobParams, sleep: Callable[[float], None] | None = None
) -> dict[str, Any]:
    """Wait ``duration_seconds``, then succeed or fail as requested."""
    (sleep or time_sleep)(params.duration_seconds)
    if params.should_fail:
        raise JobHandlerError(DUMMY_ERROR_MESSAGE)
    return {"message": DUMMY_RESULT_MESSAGE, "duration_seconds": params.duration_seconds}


def _handler(params: DummyJobParams) -> dict[str, Any]:
    return run_dummy(params)


def register_dummy_job_type(settings: Settings | None = None) -> None:
    """Register the dummy type once; safe to call repeatedly.

    ``settings`` is passed on to ``register_job_type``, so building the app needs no
    environment.
    """
    if not is_registered(DUMMY_JOB_TYPE):
        register_job_type(
            DUMMY_JOB_TYPE,
            DummyJobParams,
            _handler,
            max_runtime_seconds=DUMMY_MAX_RUNTIME_SECONDS,
            settings=settings,
        )
