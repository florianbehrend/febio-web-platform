"""A job whose outcome cannot be saved becomes ``failed`` at once (REQ-BF-034).

Without this it stayed ``running`` until the reconciler reported a false ``timeout``. The
runner is called directly (as a worker would), against the real database.
"""

import uuid
from collections.abc import Callable, Iterator, Mapping
from typing import Any

import pytest
from celery.exceptions import SoftTimeLimitExceeded
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from febio_platform.core import config, db
from febio_platform.core.db import session_scope
from febio_platform.jobs import JobErrorCode, JobHandlerError, register_job_type
from febio_platform.jobs.internal import repository as repo
from febio_platform.jobs.internal import tasks
from febio_platform.jobs.internal.models import Job
from febio_platform.jobs.internal.registry import clear_registry

pytestmark = [pytest.mark.integration, pytest.mark.usefixtures("clean_db")]


class NoParams(BaseModel):
    pass


class Unprintable(Exception):
    def __str__(self) -> str:
        raise ValueError("no text")


@pytest.fixture(autouse=True)
def _types() -> Iterator[None]:
    clear_registry()
    yield
    clear_registry()


def _start(handler: Callable[[NoParams], Any]) -> uuid.UUID:
    register_job_type("outcome", NoParams, handler, max_runtime_seconds=60)
    with session_scope() as s:
        return repo.create_queued(s, "outcome", {}, 60, request_id=None).id


def _get(job_id: uuid.UUID) -> Job:
    with session_scope() as s:
        job = repo.get(s, job_id)
        assert job is not None
        return job


def _run(handler: Callable[[NoParams], Any]) -> Job:
    job_id = _start(handler)
    tasks.run_job(str(job_id), worker_id="w1@test")
    return _get(job_id)


def _run_raising(exc: Exception) -> Job:
    def handler(_params: NoParams) -> Mapping[str, object]:
        raise exc

    return _run(handler)


@pytest.mark.parametrize(
    ("result", "reason"),
    [
        ({"force": float("nan")}, "not JSON compliant"),
        ({"id": uuid.uuid4()}, "UUID is not JSON serializable"),
        ({"text": "a\x00b"}, "unsupported Unicode escape sequence"),  # refused by PostgreSQL
        (None, "NoneType"),
    ],
    ids=["nan", "uuid", "null_character", "no_mapping"],
)
def test_req_bf_034_result_that_cannot_be_saved_fails_job(result: Any, reason: str) -> None:
    job = _run(lambda _params: result)
    assert (job.status, job.error_code) == ("failed", "job_error")
    assert job.finished_at is not None
    assert job.result is None
    assert job.error_message is not None
    assert job.error_message.startswith("the job's outcome could not be saved: ")
    assert reason in job.error_message
    assert "UPDATE job" not in job.error_message  # readable: no SQL statement


@pytest.mark.parametrize(
    ("exc", "code", "message"),
    [
        (RuntimeError("solver said \x00 oops"), "job_error", "solver said  oops"),
        (
            JobHandlerError("stalled\x00 at step 3", code=JobErrorCode.SOLVER_STALLED),
            "solver_stalled",
            "stalled at step 3",
        ),
        (RuntimeError("bad byte \udcff"), "job_error", "bad byte \\udcff"),
        (RuntimeError("\x00"), "job_error", "RuntimeError"),
        (Unprintable(), "job_error", "Unprintable"),
    ],
    ids=["null_character", "own_code", "lone_surrogate", "only_null_character", "unprintable"],
)
def test_req_bf_034_error_text_that_cannot_be_saved_is_cleaned(
    exc: Exception, code: str, message: str
) -> None:
    job = _run_raising(exc)
    assert (job.status, job.error_code, job.error_message) == ("failed", code, message)
    assert job.finished_at is not None


def test_req_bf_034_time_limit_while_saving_is_a_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    def interrupted(*_args: object) -> bool:
        raise SoftTimeLimitExceeded()

    monkeypatch.setattr(repo, "mark_succeeded", interrupted)
    job = _run(lambda _params: {"ok": True})
    assert (job.status, job.error_code) == ("failed", "timeout")


def test_req_bf_034_unreachable_database_leaves_job_to_reconciler(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def forget_engine() -> None:
        config.get_settings.cache_clear()
        db.get_engine.cache_clear()
        db.get_sessionmaker.cache_clear()

    with monkeypatch.context() as broken:

        def handler(_params: NoParams) -> Mapping[str, object]:
            broken.setenv("DATABASE_URL", "postgresql+psycopg://febio:x@127.0.0.1:1/febio")
            forget_engine()
            return {"ok": True}

        job_id = _start(handler)
        with pytest.raises(OperationalError):
            tasks.run_job(str(job_id), worker_id="w1@test")
    forget_engine()
    assert _get(job_id).status == "running"


def test_req_bf_034_connection_lost_while_saving_leaves_job_to_reconciler(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The next connection would work, but a good result must not become ``job_error``."""

    def lose_connection(session: Session, *_args: object) -> bool:
        session.execute(text("SELECT pg_terminate_backend(pg_backend_pid())"))
        return True

    monkeypatch.setattr(repo, "mark_succeeded", lose_connection)
    job_id = _start(lambda _params: {"ok": True})
    with pytest.raises(OperationalError):
        tasks.run_job(str(job_id), worker_id="w1@test")
    assert _get(job_id).status == "running"
