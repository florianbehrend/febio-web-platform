"""Application settings read from environment variables (REQ-BF-062, research R12).

The full list of variables is documented in
``specs/001-backend-foundation/contracts/configuration-and-logs.md``.
"""

import sys
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal, Self
from urllib.parse import urlsplit

from pydantic import (
    PositiveFloat,
    PositiveInt,
    SecretStr,
    ValidationError,
    field_validator,
    model_validator,
)
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Validated configuration. Secret values are ``SecretStr`` and never printed."""

    model_config = SettingsConfigDict(extra="ignore", case_sensitive=False)

    database_url: SecretStr
    broker_url: SecretStr
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    log_format: Literal["json", "console"] = "json"
    #: Off by default; it requires sign-in like every endpoint. Local development and CI
    #: enable it in ``.env.example`` (REQ-BF-045).
    dummy_jobs_enabled: bool = False
    job_default_max_runtime_seconds: PositiveInt = 600
    #: Upper bound for any job type's max runtime. The broker's redelivery timeout is
    #: derived from it, so a running job is never redelivered (REQ-BF-047, ADR-002).
    job_max_runtime_limit_seconds: PositiveInt = 21600
    job_reconcile_interval_seconds: PositiveInt = 30
    worker_concurrency: PositiveInt = 2
    health_check_timeout_seconds: PositiveFloat = 1.0
    db_connect_retry_seconds: PositiveInt = 30
    #: Directory for uploaded geometry files and previews; shared by api and worker
    #: (spec 003, research R6).
    storage_dir: Path = Path("/data")
    #: Largest accepted geometry file (REQ-SI-013).
    max_upload_bytes: PositiveInt = 52_428_800
    geometry_import_max_runtime_seconds: PositiveInt = 300
    #: Longest time from upload to a finished import, queueing included (REQ-SI-029).
    geometry_import_max_wait_seconds: PositiveInt = 600
    #: Mesh generation (spec 009, research R10, REQ-ME-067).
    mesh_sector_angle_deg: float = 3.0
    mesh_generation_max_runtime_seconds: PositiveInt = 1200
    mesh_generation_max_wait_seconds: PositiveInt = 1800
    mesh_element_limit: PositiveInt = 3000
    mesh_quality_threshold: float = 0.3
    mesh_view_surface_element_limit: PositiveInt = 250_000
    #: Sessions and sign-in (spec 004). None of these is secret (REQ-AU-070).
    session_idle_timeout_seconds: PositiveInt = 28800
    session_max_lifetime_seconds: PositiveInt = 604800
    #: ``false`` only for plain-HTTP local development and CI (REQ-AU-025).
    session_cookie_secure: bool = True
    sign_in_max_failures_per_name: PositiveInt = 5
    sign_in_max_failures_per_address: PositiveInt = 20
    sign_in_failure_window_seconds: PositiveInt = 900
    #: Days a password set by an administrator signs in (spec 013, REQ-AD-023).
    temporary_password_valid_days: PositiveInt = 7
    #: Solver runs (spec 008). OpenMP threads per run (REQ-SR-018).
    solver_threads: PositiveInt = 2
    #: Stop a run when no time step has converged for this long (REQ-SR-034).
    solver_stall_timeout_seconds: PositiveFloat = 600
    #: The solver binary on PATH; tests point it at a fake solver (spec 008 research R2).
    solver_executable: str = "febio4"
    #: Runs of a setup (spec 010, REQ-RN-038, REQ-RN-059): time limit per attempt, by model.
    simulation_sector_max_runtime_seconds: PositiveInt = 3600
    simulation_full3d_max_runtime_seconds: PositiveInt = 21600
    #: The check before a start (spec 010 research R4).
    simulation_check_max_runtime_seconds: PositiveInt = 120
    #: Full 3D runs are offered only where the operator switches them on (REQ-RN-016).
    simulation_full3d_enabled: bool = False

    @field_validator("database_url")
    @classmethod
    def _check_database_url(cls, value: SecretStr) -> SecretStr:
        """Reject empty or non-PostgreSQL URLs at startup (REQ-BF-063). Never echo the value."""
        _check_url(
            value, schemes=("postgresql",), example="postgresql+psycopg://user:pw@db:5432/db"
        )
        return value

    @field_validator("broker_url")
    @classmethod
    def _check_broker_url(cls, value: SecretStr) -> SecretStr:
        """Reject empty or non-Redis-protocol URLs at startup (REQ-BF-063)."""
        _check_url(value, schemes=("redis", "rediss"), example="redis://broker:6379/0")
        return value

    @model_validator(mode="after")
    def _check_runtime_limits(self) -> Self:
        if self.job_default_max_runtime_seconds > self.job_max_runtime_limit_seconds:
            raise ValueError(
                "JOB_DEFAULT_MAX_RUNTIME_SECONDS must not exceed JOB_MAX_RUNTIME_LIMIT_SECONDS"
            )
        if self.geometry_import_max_runtime_seconds > self.job_max_runtime_limit_seconds:
            raise ValueError(
                "GEOMETRY_IMPORT_MAX_RUNTIME_SECONDS must not exceed JOB_MAX_RUNTIME_LIMIT_SECONDS"
            )
        if self.geometry_import_max_wait_seconds <= self.geometry_import_max_runtime_seconds:
            raise ValueError(
                "GEOMETRY_IMPORT_MAX_WAIT_SECONDS must be greater than "
                "GEOMETRY_IMPORT_MAX_RUNTIME_SECONDS"
            )
        if not (0.0 < self.mesh_sector_angle_deg <= 10.0):
            raise ValueError("MESH_SECTOR_ANGLE_DEG must be in (0, 10]")
        if self.mesh_generation_max_runtime_seconds > self.job_max_runtime_limit_seconds:
            raise ValueError(
                "MESH_GENERATION_MAX_RUNTIME_SECONDS must not exceed JOB_MAX_RUNTIME_LIMIT_SECONDS"
            )
        if self.mesh_generation_max_wait_seconds <= self.mesh_generation_max_runtime_seconds:
            raise ValueError(
                "MESH_GENERATION_MAX_WAIT_SECONDS must be greater than "
                "MESH_GENERATION_MAX_RUNTIME_SECONDS"
            )
        if not (0.0 < self.mesh_quality_threshold <= 1.0):
            raise ValueError("MESH_QUALITY_THRESHOLD must be in (0, 1]")
        if self.temporary_password_valid_days > 90:
            raise ValueError("TEMPORARY_PASSWORD_VALID_DAYS must be between 1 and 90")
        if self.session_max_lifetime_seconds < self.session_idle_timeout_seconds:
            raise ValueError(
                "SESSION_MAX_LIFETIME_SECONDS must not be smaller than SESSION_IDLE_TIMEOUT_SECONDS"
            )
        return self

    def simulation_runtime_limit(self, *, full3d: bool) -> int:
        """Time limit of one attempt, capped by the job ceiling (REQ-RN-038, research R12)."""
        limit = (
            self.simulation_full3d_max_runtime_seconds
            if full3d
            else self.simulation_sector_max_runtime_seconds
        )
        return min(limit, self.job_max_runtime_limit_seconds)

    @property
    def simulation_check_runtime_limit(self) -> int:
        """Time limit of the check before a start, capped by the job ceiling (research R4)."""
        return min(self.simulation_check_max_runtime_seconds, self.job_max_runtime_limit_seconds)

    def safe_dump(self) -> dict[str, Any]:
        """Return all settings with secret values masked (REQ-BF-073)."""
        return self.model_dump(mode="json")


def _check_url(value: SecretStr, schemes: tuple[str, ...], example: str) -> None:
    raw = value.get_secret_value().strip()
    if not raw:
        raise ValueError("must not be empty")
    parts = urlsplit(raw)
    scheme = parts.scheme.split("+", 1)[0]
    if scheme not in schemes or not parts.hostname:
        raise ValueError(f"must be a URL like {example}")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the process-wide settings, read once from the environment."""
    return Settings()  # values come from the environment


def load_settings_or_exit() -> Settings:
    """Load settings; on error print each bad variable to stderr and exit (REQ-BF-063).

    Only variable names and reasons are printed, never the given values.
    """
    try:
        return get_settings()
    except ValidationError as exc:
        lines = [
            f"Configuration error: {_variable_name(err['loc'])} ({err['msg']})"
            for err in exc.errors(include_input=False, include_url=False)
        ]
        sys.stderr.write("\n".join(lines) + "\n")
        sys.exit(2)


def _variable_name(loc: tuple[int | str, ...]) -> str:
    """Environment variable name for an error location; whole-model errors have none."""
    return ".".join(str(p) for p in loc).upper() or "SETTINGS"
