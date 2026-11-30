"""US6 configuration from environment variables (REQ-BF-062, REQ-BF-063)."""

import pytest

from febio_platform.core.config import Settings, load_settings_or_exit
from tests.conftest import TEST_DB_PASSWORD


def test_req_bf_062_environment_overrides_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("WORKER_CONCURRENCY", "4")
    monkeypatch.setenv("DUMMY_JOBS_ENABLED", "false")
    monkeypatch.setenv("LOG_LEVEL", "DEBUG")
    settings = Settings()  # type: ignore[call-arg]
    assert settings.worker_concurrency == 4
    assert settings.dummy_jobs_enabled is False
    assert settings.log_level == "DEBUG"


def test_req_bf_062_defaults() -> None:
    settings = Settings()  # type: ignore[call-arg]
    assert settings.dummy_jobs_enabled is True
    assert settings.job_default_max_runtime_seconds == 600
    assert settings.health_check_timeout_seconds == 1.0


def test_req_bf_063_missing_variable_exits_naming_it(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("DATABASE_URL")
    with pytest.raises(SystemExit) as exc:
        load_settings_or_exit()
    assert exc.value.code != 0
    err = capsys.readouterr().err
    assert "DATABASE_URL" in err
    assert "Traceback" not in err


def test_req_bf_063_invalid_value_names_variable_without_echoing_secrets(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("LOG_LEVEL", "LOUD")
    monkeypatch.setenv("WORKER_CONCURRENCY", "-3")
    with pytest.raises(SystemExit):
        load_settings_or_exit()
    err = capsys.readouterr().err
    assert "LOG_LEVEL" in err
    assert "WORKER_CONCURRENCY" in err
    assert TEST_DB_PASSWORD not in err
