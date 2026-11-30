"""US2 generic job types (REQ-BF-043)."""

from collections.abc import Iterator, Mapping

import pytest
from pydantic import BaseModel

from febio_platform.jobs import UnknownJobType, register_job_type
from febio_platform.jobs.internal.registry import clear_registry, get_job_type
from febio_platform.jobs.internal.tasks import execute_handler


class EchoParams(BaseModel):
    text: str = "hi"


def echo(params: EchoParams) -> Mapping[str, object]:
    return {"echo": params.text}


@pytest.fixture(autouse=True)
def _empty_registry() -> Iterator[None]:
    clear_registry()
    yield
    clear_registry()


def test_req_bf_043_register_and_look_up() -> None:
    register_job_type("echo", EchoParams, echo, max_runtime_seconds=30)
    job_type = get_job_type("echo")
    assert job_type.name == "echo"
    assert job_type.max_runtime_seconds == 30


def test_req_bf_043_duplicate_name_is_rejected() -> None:
    register_job_type("echo", EchoParams, echo, max_runtime_seconds=30)
    with pytest.raises(ValueError, match="already registered"):
        register_job_type("echo", EchoParams, echo, max_runtime_seconds=30)


def test_req_bf_043_unknown_type_raises() -> None:
    with pytest.raises(UnknownJobType):
        get_job_type("nope")


def test_req_bf_043_new_type_runs_through_generic_executor() -> None:
    register_job_type("echo", EchoParams, echo, max_runtime_seconds=30)
    assert execute_handler(get_job_type("echo"), {"text": "abc"}) == {"echo": "abc"}


def test_req_bf_043_default_max_runtime_comes_from_settings() -> None:
    register_job_type("echo", EchoParams, echo)
    assert get_job_type("echo").max_runtime_seconds == 600
