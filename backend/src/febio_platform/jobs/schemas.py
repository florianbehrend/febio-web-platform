"""Public schemas of the jobs module (contracts/openapi.yaml, data-model.md)."""

from datetime import datetime
from enum import StrEnum
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class JobStatus(StrEnum):
    """Job lifecycle states; status only moves forward (REQ-BF-042)."""

    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class JobErrorCode(StrEnum):
    """Why a job failed. The solver codes come from spec 008 (REQ-SR-037)."""

    JOB_ERROR = "job_error"
    TIMEOUT = "timeout"
    WORKER_LOST = "worker_lost"
    SOLVER_STALLED = "solver_stalled"
    SOLVER_KILLED = "solver_killed"


class JobError(BaseModel):
    """Error of a failed job."""

    code: JobErrorCode
    message: str = Field(examples=["dummy job failed on request"])


class JobView(BaseModel):
    """Read-only representation of a job, as returned by the API."""

    job_id: UUID
    job_type: str = Field(examples=["dummy"])
    status: JobStatus
    params: dict[str, Any] = Field(description="Validated input parameters of the job type.")
    result: dict[str, Any] | None = Field(
        default=None, description="Present only when status is succeeded."
    )
    error: JobError | None = Field(default=None, description="Present only when status is failed.")
    created_at: datetime
    started_at: datetime | None = None
    finished_at: datetime | None = None


class DummyJobParams(BaseModel):
    """Parameters of the dummy job (REQ-BF-038, REQ-BF-039)."""

    model_config = ConfigDict(extra="forbid")

    duration_seconds: float = Field(
        default=5,
        ge=0,
        le=60,
        description="How long the dummy job waits before returning (REQ-BF-038).",
    )
    should_fail: bool = Field(
        default=False,
        description="If true, the job fails with a fixed error message (REQ-BF-039).",
    )
