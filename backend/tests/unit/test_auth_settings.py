"""Session and sign-in settings from environment variables (REQ-AU-025, REQ-AU-027, REQ-AU-043,
REQ-AU-070)."""

import pytest
from pydantic import SecretStr

from febio_platform.core.config import Settings, load_settings_or_exit

AUTH_FIELDS = (
    "session_idle_timeout_seconds",
    "session_max_lifetime_seconds",
    "session_cookie_secure",
    "sign_in_max_failures_per_name",
    "sign_in_max_failures_per_address",
    "sign_in_failure_window_seconds",
)


def test_req_au_027_session_settings_default_8h_idle_and_7d_lifetime() -> None:
    settings = Settings()  # type: ignore[call-arg]
    assert settings.session_idle_timeout_seconds == 28800
    assert settings.session_max_lifetime_seconds == 604800


def test_req_au_027_session_settings_read_from_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("SESSION_IDLE_TIMEOUT_SECONDS", "60")
    monkeypatch.setenv("SESSION_MAX_LIFETIME_SECONDS", "120")
    monkeypatch.setenv("SESSION_COOKIE_SECURE", "false")
    settings = Settings()  # type: ignore[call-arg]
    assert settings.session_idle_timeout_seconds == 60
    assert settings.session_max_lifetime_seconds == 120
    assert settings.session_cookie_secure is False


def test_req_au_027_max_lifetime_below_idle_timeout_exits_naming_variable(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("SESSION_IDLE_TIMEOUT_SECONDS", "3600")
    monkeypatch.setenv("SESSION_MAX_LIFETIME_SECONDS", "60")
    with pytest.raises(SystemExit) as exc:
        load_settings_or_exit()
    assert exc.value.code == 2
    assert "SESSION_MAX_LIFETIME_SECONDS" in capsys.readouterr().err


@pytest.mark.parametrize(
    "variable",
    [
        "SESSION_IDLE_TIMEOUT_SECONDS",
        "SIGN_IN_MAX_FAILURES_PER_NAME",
        "SIGN_IN_MAX_FAILURES_PER_ADDRESS",
        "SIGN_IN_FAILURE_WINDOW_SECONDS",
    ],
)
def test_req_au_043_non_positive_values_exit_naming_variable(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], variable: str
) -> None:
    monkeypatch.setenv(variable, "0")
    with pytest.raises(SystemExit):
        load_settings_or_exit()
    assert variable in capsys.readouterr().err


def test_req_au_043_rate_limit_settings_default_5_20_900() -> None:
    settings = Settings()  # type: ignore[call-arg]
    assert settings.sign_in_max_failures_per_name == 5
    assert settings.sign_in_max_failures_per_address == 20
    assert settings.sign_in_failure_window_seconds == 900


def test_req_au_025_session_cookie_secure_defaults_to_true() -> None:
    assert Settings().session_cookie_secure is True  # type: ignore[call-arg]


def test_req_au_070_auth_settings_add_no_secret_fields() -> None:
    settings = Settings(
        database_url=SecretStr("postgresql+psycopg://u:p@localhost/db"),
        broker_url=SecretStr("redis://localhost:6379/0"),
    )
    dumped = settings.safe_dump()
    for field in AUTH_FIELDS:
        assert not isinstance(getattr(settings, field), SecretStr), field
        assert dumped[field] == getattr(settings, field), field
