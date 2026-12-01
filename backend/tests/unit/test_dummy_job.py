"""US2 dummy job parameters and handler (REQ-BF-038, REQ-BF-039)."""

import pytest
from pydantic import ValidationError

from febio_platform.jobs import JobHandlerError
from febio_platform.jobs.internal.dummy import register_dummy_job_type, run_dummy
from febio_platform.jobs.internal.registry import clear_registry, get_job_type
from febio_platform.jobs.schemas import DummyJobParams


def test_req_bf_038_defaults() -> None:
    params = DummyJobParams()
    assert params.duration_seconds == 5
    assert params.should_fail is False


@pytest.mark.parametrize("value", [-1, 61, 60.5])
def test_req_bf_038_rejects_out_of_range_duration(value: float) -> None:
    with pytest.raises(ValidationError):
        DummyJobParams(duration_seconds=value)


def test_req_bf_038_rejects_unknown_fields() -> None:
    with pytest.raises(ValidationError):
        DummyJobParams.model_validate({"duration_seconds": 1, "colour": "red"})


def test_req_bf_038_returns_fixed_result_after_waiting() -> None:
    slept: list[float] = []
    result = run_dummy(DummyJobParams(duration_seconds=2.5), sleep=slept.append)
    assert slept == [2.5]
    assert result == {"message": "dummy job completed", "duration_seconds": 2.5}


def test_req_bf_039_fails_on_request_with_fixed_message() -> None:
    with pytest.raises(JobHandlerError, match="^dummy job failed on request$"):
        run_dummy(DummyJobParams(duration_seconds=0, should_fail=True), sleep=lambda _s: None)


def test_req_bf_038_dummy_type_is_registered_with_max_runtime_120() -> None:
    clear_registry()
    register_dummy_job_type()
    register_dummy_job_type()  # idempotent: create_app may be called many times
    job_type = get_job_type("dummy")
    assert job_type.max_runtime_seconds == 120
    assert job_type.params_model is DummyJobParams
