"""In-memory stand-ins for the job repository and Celery publishing (unit tests only).

They let ``submit_job`` and ``run_job`` run without a database or broker.
"""

import uuid
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

import pytest

from febio_platform.jobs.internal import repository as repo
from febio_platform.jobs.internal import service, tasks
from febio_platform.jobs.internal.models import Job


@dataclass
class FakeJobs:
    """Records rows written and messages published."""

    rows: dict[uuid.UUID, Job] = field(default_factory=dict)
    published: list[dict[str, Any]] = field(default_factory=list)
    failures: dict[uuid.UUID, tuple[str, str]] = field(default_factory=dict)
    results: dict[uuid.UUID, Mapping[str, Any]] = field(default_factory=dict)

    def add(
        self,
        job_type: str,
        max_runtime_seconds: int,
        params: Mapping[str, Any],
        job_id: uuid.UUID | None = None,
    ) -> Job:
        job = Job(
            id=job_id or uuid.uuid4(),
            job_type=job_type,
            status="queued",
            params=dict(params),
            max_runtime_seconds=max_runtime_seconds,
            request_id=None,
            created_at=datetime.now(UTC),
        )
        self.rows[job.id] = job
        return job


@contextmanager
def _no_session() -> Iterator[None]:
    yield None


@pytest.fixture
def fake_jobs(monkeypatch: pytest.MonkeyPatch) -> FakeJobs:
    fake = FakeJobs()

    def create_queued(
        _s: object,
        job_type: str,
        params: Mapping[str, Any],
        max_runtime_seconds: int,
        request_id: str | None,
        job_id: uuid.UUID | None = None,
    ) -> Job:
        return fake.add(job_type, max_runtime_seconds, params, job_id=job_id)

    def mark_running(_s: object, job_id: uuid.UUID, _worker: str) -> bool:
        job = fake.rows[job_id]
        if job.status != "queued":
            return False
        job.status = "running"
        return True

    def mark_failed(_s: object, job_id: uuid.UUID, code: str, message: str) -> int:
        fake.rows[job_id].status = "failed"
        fake.failures[job_id] = (code, message)
        return 1

    def mark_succeeded(_s: object, job_id: uuid.UUID, result: Mapping[str, Any]) -> None:
        fake.rows[job_id].status = "succeeded"
        fake.results[job_id] = result

    def apply_async(**kwargs: Any) -> None:
        fake.published.append(kwargs)

    for module in (service, tasks):
        monkeypatch.setattr(module, "session_scope", _no_session)
    monkeypatch.setattr(repo, "create_queued", create_queued)
    monkeypatch.setattr(repo, "get", lambda _s, job_id: fake.rows.get(job_id))
    monkeypatch.setattr(repo, "mark_running", mark_running)
    monkeypatch.setattr(repo, "mark_failed", mark_failed)
    monkeypatch.setattr(repo, "mark_succeeded", mark_succeeded)
    monkeypatch.setattr(repo, "delete_job", lambda _s, job_id: fake.rows.pop(job_id, None))
    monkeypatch.setattr(service.run, "apply_async", apply_async)
    return fake
