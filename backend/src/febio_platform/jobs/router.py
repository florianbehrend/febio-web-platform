"""HTTP endpoints of the jobs module (contracts/openapi.yaml).

``router`` is always included. ``dummy_router`` is included only while
``DUMMY_JOBS_ENABLED`` is true (REQ-BF-045, REQ-BF-046).
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Body, Response

from febio_platform.core.errors import ProblemError, problem_responses
from febio_platform.jobs.internal.errors import JobNotFound, QueueUnavailable
from febio_platform.jobs.internal.service import get_job, submit_job
from febio_platform.jobs.schemas import DummyJobParams, JobView

router = APIRouter(prefix="/api/v1/jobs", tags=["jobs"])
dummy_router = APIRouter(prefix="/api/v1/jobs", tags=["jobs"])


# The ``uuid`` path convertor makes non-UUID paths (such as /dummy when the dummy endpoint is
# disabled) a plain 404 instead of matching this route.
@router.get(
    "/{job_id:uuid}",
    operation_id="getJob",
    summary="Get a job's status, timestamps and result or error",
    response_model=JobView,
    responses=problem_responses(404),
)
def read_job(job_id: UUID) -> JobView:
    try:
        return get_job(job_id)
    except JobNotFound:
        raise ProblemError(404, "Not Found", f"Job {job_id} does not exist.") from None


@dummy_router.post(
    "/dummy",
    operation_id="submitDummyJob",
    summary="Submit a dummy job (development and CI only)",
    description=(
        "Queues a job that waits `duration_seconds` and returns a fixed result. The response "
        "is returned without waiting for the job to run. Only available while "
        "DUMMY_JOBS_ENABLED is true."
    ),
    status_code=202,
    response_model=JobView,
    responses={
        202: {
            "description": "Job accepted and queued.",
            "headers": {
                "Location": {
                    "description": "URL of the job resource.",
                    "schema": {"type": "string"},
                }
            },
        },
        **problem_responses(422, 503),
    },
)
def submit_dummy_job(
    response: Response, params: Annotated[DummyJobParams | None, Body()] = None
) -> JobView:
    try:
        job = submit_job("dummy", params or DummyJobParams())
    except QueueUnavailable:
        raise ProblemError(
            503, "Service Unavailable", "The job queue is unreachable. Try again later."
        ) from None
    response.headers["Location"] = f"/api/v1/jobs/{job.job_id}"
    return job
