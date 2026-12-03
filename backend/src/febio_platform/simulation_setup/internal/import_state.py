"""What the user sees of a pending upload (data-model.md, "State transitions"; research R5).

Derived on every read from the geometry row, the import job and the clock, so a job that
never starts or a worker that stops cannot leave a setup in "processing" for ever
(REQ-SI-029).
"""

from datetime import datetime

from febio_platform.geometry import GENERIC_IMPORT_ERROR, GeometryStatus, GeometryView
from febio_platform.jobs import JobErrorCode, JobStatus, JobView
from febio_platform.simulation_setup.schemas import ImportStatus

#: One wording for every failure the designer cannot act on; the text lives in geometry.
GENERIC_MESSAGE = GENERIC_IMPORT_ERROR
TIMEOUT_MESSAGE = "Processing did not finish in time. Upload the file again."
WORKER_LOST_MESSAGE = "Processing stopped unexpectedly. Upload the file again."
JOB_TIMEOUT_MESSAGE = (
    "Processing took too long and was stopped. Upload the file again or simplify the model."
)


def _job_failure_message(job: JobView) -> str:
    code = job.error.code if job.error is not None else None
    if code is JobErrorCode.TIMEOUT:
        return JOB_TIMEOUT_MESSAGE
    if code is JobErrorCode.WORKER_LOST:
        return WORKER_LOST_MESSAGE
    return GENERIC_MESSAGE


def import_state(
    geometry: GeometryView, job: JobView | None, now: datetime, max_wait_seconds: int
) -> tuple[ImportStatus, str | None]:
    """Import state and, when failed, the reason. The four rules apply in this order."""
    if geometry.status is GeometryStatus.FAILED:
        return ImportStatus.FAILED, geometry.error_message or GENERIC_MESSAGE
    if job is not None and job.status is JobStatus.FAILED:
        return ImportStatus.FAILED, _job_failure_message(job)
    if (now - geometry.uploaded_at).total_seconds() > max_wait_seconds:
        return ImportStatus.FAILED, TIMEOUT_MESSAGE
    return ImportStatus.PROCESSING, None
