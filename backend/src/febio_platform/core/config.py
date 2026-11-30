"""Application settings read from environment variables (REQ-BF-062, research R12).

The full list of variables is documented in
``specs/001-backend-foundation/contracts/configuration-and-logs.md``.
"""

import sys
from functools import lru_cache
from typing import Any, Literal

from pydantic import PositiveFloat, PositiveInt, SecretStr, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Validated configuration. Secret values are ``SecretStr`` and never printed."""

    model_config = SettingsConfigDict(extra="ignore", case_sensitive=False)

    database_url: SecretStr
    broker_url: SecretStr
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    log_format: Literal["json", "console"] = "json"
    dummy_jobs_enabled: bool = True
    job_default_max_runtime_seconds: PositiveInt = 600
    job_reconcile_interval_seconds: PositiveInt = 30
    worker_concurrency: PositiveInt = 2
    health_check_timeout_seconds: PositiveFloat = 1.0
    db_connect_retry_seconds: PositiveInt = 30

    def safe_dump(self) -> dict[str, Any]:
        """Return all settings with secret values masked (REQ-BF-073)."""
        return self.model_dump(mode="json")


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
            f"Configuration error: {'.'.join(str(p) for p in err['loc']).upper()} ({err['msg']})"
            for err in exc.errors(include_input=False, include_url=False)
        ]
        sys.stderr.write("\n".join(lines) + "\n")
        sys.exit(2)
