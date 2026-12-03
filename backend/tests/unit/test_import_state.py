"""US1 import state shown to the user (REQ-SI-016, REQ-SI-029; data-model.md state table)."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest

from febio_platform.geometry import GeometryFormat, GeometryStatus, GeometryView
from febio_platform.jobs import JobErrorCode, JobStatus, JobView
from febio_platform.jobs.schemas import JobError
from febio_platform.simulation_setup.internal.import_state import (
    GENERIC_MESSAGE,
    JOB_TIMEOUT_MESSAGE,
    TIMEOUT_MESSAGE,
    WORKER_LOST_MESSAGE,
    import_state,
)
from febio_platform.simulation_setup.schemas import ImportStatus

UPLOADED = datetime(2026, 12, 3, 10, 0, tzinfo=UTC)
MAX_WAIT = 600


def _geometry(status: GeometryStatus, error_message: str | None = None) -> GeometryView:
    return GeometryView(
        id=uuid.uuid4(),
        original_filename="seal.step",
        format=GeometryFormat.STEP,
        size_bytes=10,
        sha256="0" * 64,
        status=status,
        error_message=error_message,
        job_id=uuid.uuid4(),
        uploaded_at=UPLOADED,
        processed_at=None,
        bodies=[],
    )


def _job(status: JobStatus, code: JobErrorCode | None = None) -> JobView:
    return JobView(
        job_id=uuid.uuid4(),
        job_type="geometry_import",
        status=status,
        params={},
        error=None if code is None else JobError(code=code, message="internal detail"),
        created_at=UPLOADED,
    )


def _after(seconds: float) -> datetime:
    return UPLOADED + timedelta(seconds=seconds)


def test_req_si_016_rule_1_failed_geometry_shows_its_reason() -> None:
    geometry = _geometry(GeometryStatus.FAILED, "The file contains no solid parts.")
    # Rule 1 comes first, whatever the job and the clock say.
    for job in (None, _job(JobStatus.FAILED, JobErrorCode.JOB_ERROR), _job(JobStatus.RUNNING)):
        assert import_state(geometry, job, _after(5000), MAX_WAIT) == (
            ImportStatus.FAILED,
            "The file contains no solid parts.",
        )
    assert import_state(_geometry(GeometryStatus.FAILED), None, _after(1), MAX_WAIT) == (
        ImportStatus.FAILED,
        GENERIC_MESSAGE,
    )


@pytest.mark.parametrize("status", [GeometryStatus.PROCESSING, GeometryStatus.READY])
@pytest.mark.parametrize(
    ("code", "message"),
    [
        (JobErrorCode.WORKER_LOST, WORKER_LOST_MESSAGE),
        (JobErrorCode.TIMEOUT, JOB_TIMEOUT_MESSAGE),
        (JobErrorCode.JOB_ERROR, GENERIC_MESSAGE),
    ],
)
def test_req_si_016_rule_2_failed_job_fails_the_import(
    status: GeometryStatus, code: JobErrorCode, message: str
) -> None:
    result = import_state(_geometry(status), _job(JobStatus.FAILED, code), _after(1), MAX_WAIT)
    assert result == (ImportStatus.FAILED, message)
    assert "internal detail" not in message  # the job's own text is not shown


@pytest.mark.parametrize("status", [GeometryStatus.PROCESSING, GeometryStatus.READY])
@pytest.mark.parametrize(
    "job", [None, _job(JobStatus.QUEUED), _job(JobStatus.RUNNING), _job(JobStatus.SUCCEEDED)]
)
def test_req_si_029_rule_3_time_limit(status: GeometryStatus, job: JobView | None) -> None:
    geometry = _geometry(status)
    assert import_state(geometry, job, _after(MAX_WAIT), MAX_WAIT) == (
        ImportStatus.PROCESSING,
        None,
    )
    assert import_state(geometry, job, _after(MAX_WAIT + 0.5), MAX_WAIT) == (
        ImportStatus.FAILED,
        TIMEOUT_MESSAGE,
    )


def test_req_si_029_rule_4_otherwise_processing() -> None:
    assert import_state(_geometry(GeometryStatus.PROCESSING), None, _after(0), MAX_WAIT) == (
        ImportStatus.PROCESSING,
        None,
    )
