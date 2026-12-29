"""API-facing mesh state (REQ-ME-027, REQ-ME-051, REQ-ME-022)."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from febio_platform.jobs import JobErrorCode, JobStatus
from febio_platform.simulation_setup.internal.mesh_models import SetupMesh
from febio_platform.simulation_setup.internal.mesh_state import (
    INTERNAL_FAILURE_MESSAGE,
    TIMEOUT_MESSAGE,
    WORKER_LOST_MESSAGE,
    api_state,
    failure_message,
)


def _mesh(**kwargs: object) -> SetupMesh:
    defaults = {
        "id": uuid4(),
        "setup_id": uuid4(),
        "input_fingerprint": {"geometry_id": "x"},
        "failure_dismissed": False,
        "preview_available": False,
    }
    defaults.update(kwargs)
    return SetupMesh(**defaults)  # type: ignore[arg-type]


def test_req_me_027_failed_when_no_stored_mesh_and_undismissed_failure() -> None:
    mesh = _mesh(failure_detail="too thin", generated_at=None, total_elements=None)
    assert (
        api_state(
            mesh,
            current_fingerprint=mesh.input_fingerprint,
            job_status=JobStatus.FAILED.value,
            now=datetime.now(UTC),
            max_wait_seconds=1800,
            started_at=None,
        )
        == "failed"
    )


def test_req_me_051_out_of_date_when_fingerprint_differs() -> None:
    mesh = _mesh(
        generated_at=datetime.now(UTC),
        total_elements=10,
        input_fingerprint={"a": 1},
    )
    assert (
        api_state(
            mesh,
            current_fingerprint={"a": 2},
            job_status=JobStatus.SUCCEEDED.value,
            now=datetime.now(UTC),
            max_wait_seconds=1800,
            started_at=None,
        )
        == "out_of_date"
    )


def test_req_me_003_generating_while_job_running_within_wait() -> None:
    started = datetime.now(UTC) - timedelta(seconds=10)
    mesh = _mesh(pending_job_id=uuid4())
    assert (
        api_state(
            mesh,
            current_fingerprint=None,
            job_status=JobStatus.RUNNING.value,
            now=datetime.now(UTC),
            max_wait_seconds=1800,
            started_at=started,
        )
        == "generating"
    )


def test_req_me_022_past_wait_without_mesh_is_failed() -> None:
    """A stuck job past the wait limit fails with 'did not finish in time' (REQ-ME-022)."""
    started = datetime.now(UTC) - timedelta(seconds=2000)
    mesh = _mesh(
        pending_job_id=uuid4(), generated_at=None, total_elements=None, failure_detail=None
    )
    now = datetime.now(UTC)
    assert (
        api_state(
            mesh,
            current_fingerprint=None,
            job_status=JobStatus.RUNNING.value,
            now=now,
            max_wait_seconds=1800,
            started_at=started,
        )
        == "failed"
    )
    assert (
        failure_message(
            mesh,
            job_status=JobStatus.RUNNING.value,
            started_at=started,
            now=now,
            max_wait_seconds=1800,
        )
        == TIMEOUT_MESSAGE
    )


def test_req_me_022_timed_out_job_does_not_block_restart(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A stuck job past the wait limit must not block starting again (REQ-ME-022)."""
    from types import SimpleNamespace

    from febio_platform.simulation_setup.internal import mesh_service

    started = datetime.now(UTC) - timedelta(seconds=2000)
    job = SimpleNamespace(
        status=JobStatus.RUNNING,
        created_at=started,
    )
    monkeypatch.setattr(mesh_service.jobs, "get_job", lambda _jid: job)
    monkeypatch.setattr(
        mesh_service,
        "get_settings",
        lambda: SimpleNamespace(mesh_generation_max_wait_seconds=1800),
    )
    assert mesh_service._active_generation(uuid4(), max_wait_seconds=1800) is False


def test_req_me_022_past_wait_keeps_previous_mesh_ready() -> None:
    """Previous mesh stays visible; timeout is shown as a note (REQ-ME-022, REQ-ME-027)."""
    started = datetime.now(UTC) - timedelta(seconds=2000)
    mesh = _mesh(
        pending_job_id=uuid4(),
        generated_at=datetime.now(UTC) - timedelta(hours=1),
        total_elements=12,
        input_fingerprint={"a": 1},
        failure_detail=None,
    )
    now = datetime.now(UTC)
    assert (
        api_state(
            mesh,
            current_fingerprint={"a": 1},
            job_status=JobStatus.QUEUED.value,
            now=now,
            max_wait_seconds=1800,
            started_at=started,
        )
        == "ready"
    )
    assert (
        failure_message(
            mesh,
            job_status=JobStatus.QUEUED.value,
            started_at=started,
            now=now,
            max_wait_seconds=1800,
        )
        == TIMEOUT_MESSAGE
    )


@pytest.mark.parametrize(
    ("error_code", "message"),
    [
        (JobErrorCode.TIMEOUT, TIMEOUT_MESSAGE),
        (JobErrorCode.WORKER_LOST, WORKER_LOST_MESSAGE),
        (JobErrorCode.JOB_ERROR, INTERNAL_FAILURE_MESSAGE),
    ],
)
def test_req_me_022_setup_response_shows_the_reason_that_is_stored_later(
    error_code: JobErrorCode, message: str
) -> None:
    """The setup response and the mesh response give the same reason for a dead job."""
    now = datetime.now(UTC)
    shown = failure_message(
        _mesh(pending_job_id=uuid4(), failure_detail=None),
        job_status=JobStatus.FAILED.value,
        job_error_code=error_code,
        started_at=now,
        now=now,
        max_wait_seconds=1800,
    )
    assert shown == message
