"""Lost, failed and timed-out mesh jobs are recorded as failures (REQ-ME-022, REQ-ME-027)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import pytest

from febio_platform.jobs import JobErrorCode, JobStatus
from febio_platform.simulation_setup.internal.mesh_state import TIMEOUT_MESSAGE


def _job(
    *,
    status: JobStatus,
    created_at: datetime,
    error_code: JobErrorCode | None = None,
) -> SimpleNamespace:
    error = SimpleNamespace(code=error_code, message="x") if error_code is not None else None
    return SimpleNamespace(status=status, created_at=created_at, started_at=created_at, error=error)


def test_req_me_022_failed_job_without_previous_mesh_is_failed_with_reason(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from febio_platform.simulation_setup.internal import mesh_service

    setup_id = uuid.uuid4()
    job_id = uuid.uuid4()
    pending = uuid.uuid4()
    mesh = SimpleNamespace(
        pending_job_id=job_id,
        pending_generation_id=pending,
        pending_fingerprint={"kind": "sector"},
        generated_at=None,
        total_elements=None,
        failure_detail=None,
        failure_dismissed=False,
        updated_at=None,
    )
    recorded: dict[str, Any] = {}

    monkeypatch.setattr(mesh_service, "session_scope", lambda: _scope())
    monkeypatch.setattr(mesh_service.repo, "lock_setup", lambda _s, _id: SimpleNamespace())
    monkeypatch.setattr(mesh_service.mesh_repo, "get_by_setup", lambda *_a, **_k: mesh)
    monkeypatch.setattr(
        mesh_service.jobs,
        "get_job",
        lambda _jid: _job(
            status=JobStatus.FAILED,
            created_at=datetime.now(UTC),
            error_code=JobErrorCode.WORKER_LOST,
        ),
    )
    monkeypatch.setattr(
        mesh_service,
        "delete_generation_files",
        lambda _sid, gid: recorded.setdefault("deleted", gid),
    )

    mesh_service.reconcile_mesh_generation(setup_id)
    assert mesh.failure_detail
    assert "internal" not in mesh.failure_detail.lower()
    assert mesh.pending_job_id is None
    assert mesh.pending_generation_id is None
    assert recorded["deleted"] == pending


def test_req_me_022_failed_job_keeps_previous_mesh_and_shows_reason(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from febio_platform.simulation_setup.internal import mesh_service

    setup_id = uuid.uuid4()
    mesh = SimpleNamespace(
        pending_job_id=uuid.uuid4(),
        pending_generation_id=uuid.uuid4(),
        pending_fingerprint={"kind": "sector"},
        generated_at=datetime.now(UTC),
        total_elements=12,
        failure_detail=None,
        failure_dismissed=False,
        updated_at=None,
    )
    monkeypatch.setattr(mesh_service, "session_scope", lambda: _scope())
    monkeypatch.setattr(mesh_service.repo, "lock_setup", lambda _s, _id: SimpleNamespace())
    monkeypatch.setattr(mesh_service.mesh_repo, "get_by_setup", lambda *_a, **_k: mesh)
    monkeypatch.setattr(
        mesh_service.jobs,
        "get_job",
        lambda _jid: _job(
            status=JobStatus.FAILED,
            created_at=datetime.now(UTC),
            error_code=JobErrorCode.WORKER_LOST,
        ),
    )
    monkeypatch.setattr(mesh_service, "delete_generation_files", lambda *_a, **_k: None)

    mesh_service.reconcile_mesh_generation(setup_id)
    assert mesh.generated_at is not None
    assert mesh.total_elements == 12
    assert mesh.failure_detail
    assert mesh.pending_job_id is None


def test_req_me_022_queued_job_past_wait_is_stored_as_timeout(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from febio_platform.simulation_setup.internal import mesh_service

    setup_id = uuid.uuid4()
    started = datetime.now(UTC) - timedelta(seconds=2000)
    mesh = SimpleNamespace(
        pending_job_id=uuid.uuid4(),
        pending_generation_id=uuid.uuid4(),
        pending_fingerprint={"kind": "sector"},
        generated_at=None,
        total_elements=None,
        failure_detail=None,
        failure_dismissed=False,
        updated_at=None,
    )
    monkeypatch.setattr(mesh_service, "session_scope", lambda: _scope())
    monkeypatch.setattr(mesh_service.repo, "lock_setup", lambda _s, _id: SimpleNamespace())
    monkeypatch.setattr(mesh_service.mesh_repo, "get_by_setup", lambda *_a, **_k: mesh)
    monkeypatch.setattr(
        mesh_service.jobs,
        "get_job",
        lambda _jid: _job(status=JobStatus.QUEUED, created_at=started),
    )
    monkeypatch.setattr(mesh_service, "delete_generation_files", lambda *_a, **_k: None)
    monkeypatch.setattr(
        mesh_service,
        "get_settings",
        lambda: SimpleNamespace(mesh_generation_max_wait_seconds=1800),
    )

    mesh_service.reconcile_mesh_generation(setup_id)
    assert mesh.failure_detail == TIMEOUT_MESSAGE
    assert mesh.pending_job_id is None


def test_req_me_022_failed_job_after_wait_still_shows_timeout_or_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from febio_platform.simulation_setup.internal import mesh_service

    setup_id = uuid.uuid4()
    started = datetime.now(UTC) - timedelta(seconds=2000)
    mesh = SimpleNamespace(
        pending_job_id=uuid.uuid4(),
        pending_generation_id=uuid.uuid4(),
        pending_fingerprint={"kind": "sector"},
        generated_at=None,
        total_elements=None,
        failure_detail=None,
        failure_dismissed=False,
        updated_at=None,
    )
    monkeypatch.setattr(mesh_service, "session_scope", lambda: _scope())
    monkeypatch.setattr(mesh_service.repo, "lock_setup", lambda _s, _id: SimpleNamespace())
    monkeypatch.setattr(mesh_service.mesh_repo, "get_by_setup", lambda *_a, **_k: mesh)
    monkeypatch.setattr(
        mesh_service.jobs,
        "get_job",
        lambda _jid: _job(
            status=JobStatus.FAILED,
            created_at=started,
            error_code=JobErrorCode.TIMEOUT,
        ),
    )
    monkeypatch.setattr(mesh_service, "delete_generation_files", lambda *_a, **_k: None)

    mesh_service.reconcile_mesh_generation(setup_id)
    assert mesh.failure_detail == TIMEOUT_MESSAGE
    assert mesh.pending_job_id is None


def test_req_me_024_timeout_can_be_dismissed_after_reconcile(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from febio_platform.simulation_setup.internal import mesh_service

    setup_id = uuid.uuid4()
    actor = uuid.uuid4()
    mesh = SimpleNamespace(
        pending_job_id=None,
        pending_generation_id=None,
        failure_detail=TIMEOUT_MESSAGE,
        failure_dismissed=False,
    )
    monkeypatch.setattr(mesh_service, "session_scope", lambda: _scope())
    monkeypatch.setattr(
        mesh_service.repo, "lock_setup_for_change", lambda _s, _id, _actor: SimpleNamespace()
    )
    monkeypatch.setattr(mesh_service.mesh_repo, "get_by_setup", lambda *_a, **_k: mesh)
    monkeypatch.setattr(mesh_service.repo, "touch", lambda _setup: None)
    monkeypatch.setattr(mesh_service, "reconcile_mesh_generation", lambda _sid: None)
    monkeypatch.setattr(
        mesh_service,
        "get_settings",
        lambda: SimpleNamespace(mesh_generation_max_wait_seconds=1800),
    )

    mesh_service.dismiss_mesh_failure(setup_id, actor=actor)
    assert mesh.failure_dismissed is True
    assert mesh.failure_detail is None


def _scope() -> Any:
    from contextlib import contextmanager

    @contextmanager
    def fake() -> Any:
        yield MagicMock()

    return fake()
