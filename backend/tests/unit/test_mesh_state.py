"""API-facing mesh state (REQ-ME-027, REQ-ME-051)."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

from febio_platform.jobs import JobStatus
from febio_platform.simulation_setup.internal.mesh_models import SetupMesh
from febio_platform.simulation_setup.internal.mesh_state import api_state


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
    mesh = _mesh(job_id=uuid4())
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
