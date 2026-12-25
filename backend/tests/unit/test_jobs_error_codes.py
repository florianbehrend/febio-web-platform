"""Spec 008: job error codes set by handlers (REQ-SR-037, research R9)."""

from collections.abc import Iterator, Mapping

import pytest
from pydantic import BaseModel

from febio_platform.jobs import JobErrorCode, JobHandlerError, register_job_type, submit_job
from febio_platform.jobs.internal.registry import clear_registry
from febio_platform.jobs.internal.tasks import run_job
from tests.unit.jobs_fakes import FakeJobs


class NoParams(BaseModel):
    pass


class CarriesCode(Exception):
    """Like the solver adapter's exceptions: a ``job_error_code`` attribute."""

    def __init__(self, message: str, code: str) -> None:
        super().__init__(message)
        self.job_error_code = code


raised: list[Exception] = []


def failing(_params: NoParams) -> Mapping[str, object]:
    raise raised[0]


@pytest.fixture(autouse=True)
def _types() -> Iterator[None]:
    clear_registry()
    raised.clear()
    register_job_type("failing", NoParams, failing, max_runtime_seconds=60)
    yield
    clear_registry()


def _fail_with(fake_jobs: FakeJobs, exc: Exception) -> tuple[str, str]:
    raised.append(exc)
    view = submit_job("failing", {})
    run_job(str(view.job_id), worker_id="solver@test")
    return fake_jobs.failures[view.job_id]


def test_req_sr_037_handler_error_code_recorded(fake_jobs: FakeJobs) -> None:
    error = JobHandlerError("no step converged for 600 s", code=JobErrorCode.SOLVER_STALLED)
    assert _fail_with(fake_jobs, error) == ("solver_stalled", "no step converged for 600 s")


def test_req_sr_037_handler_error_default_code(fake_jobs: FakeJobs) -> None:
    assert _fail_with(fake_jobs, JobHandlerError("bad input")) == ("job_error", "bad input")


def test_req_sr_037_exception_with_documented_attribute(fake_jobs: FakeJobs) -> None:
    error = CarriesCode("the solver was killed", "solver_killed")
    assert _fail_with(fake_jobs, error) == ("solver_killed", "the solver was killed")


def test_req_sr_037_timeout_attribute_recorded(fake_jobs: FakeJobs) -> None:
    error = CarriesCode("time limit reached", "timeout")
    assert _fail_with(fake_jobs, error)[0] == "timeout"


@pytest.mark.parametrize("code", ["not_a_code", "worker_lost"])
def test_req_sr_037_undocumented_attribute_is_job_error(fake_jobs: FakeJobs, code: str) -> None:
    assert _fail_with(fake_jobs, CarriesCode("odd", code))[0] == "job_error"


def test_req_sr_037_worker_lost_not_allowed_from_handler() -> None:
    with pytest.raises(ValueError, match="worker_lost"):
        JobHandlerError("gone", code=JobErrorCode.WORKER_LOST)


def test_req_sr_037_new_codes_exist() -> None:
    assert JobErrorCode.SOLVER_STALLED == "solver_stalled"
    assert JobErrorCode.SOLVER_KILLED == "solver_killed"
