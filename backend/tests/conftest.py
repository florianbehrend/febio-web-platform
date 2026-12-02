"""Shared test fixtures (T019).

Unit, contract and architecture tests need no external services. Integration tests
(``-m integration``) use ``DATABASE_URL`` and ``BROKER_URL`` from the environment; see
``tests/integration/conftest.py``.
"""

import os
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest
import structlog
from fastapi import Request
from fastapi.testclient import TestClient

from febio_platform import identity
from febio_platform.app.main import create_app
from febio_platform.core import config, db
from febio_platform.core.config import Settings
from febio_platform.identity import CurrentAccount

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_DIR.parent

#: Placeholder values for tests that never connect. The password is checked for leaks.
TEST_DB_PASSWORD = "test-secret-pw-42"
DEFAULT_TEST_DATABASE_URL = f"postgresql+psycopg://febio:{TEST_DB_PASSWORD}@127.0.0.1:1/febio"
DEFAULT_TEST_BROKER_URL = "redis://127.0.0.1:1/0"


def make_settings(**overrides: object) -> Settings:
    """Settings for tests; uses real service URLs from the environment when present."""
    values: dict[str, object] = {
        "database_url": os.environ.get("DATABASE_URL", DEFAULT_TEST_DATABASE_URL),
        "broker_url": os.environ.get("BROKER_URL", DEFAULT_TEST_BROKER_URL),
        "log_format": "json",
        # Off by default in Settings; local development and CI turn it on (REQ-BF-045).
        "dummy_jobs_enabled": True,
        # As in .env.example: the test client talks plain HTTP (REQ-AU-025).
        "session_cookie_secure": False,
    }
    values.update(overrides)
    return Settings(**values)  # type: ignore[arg-type]


@pytest.fixture(autouse=True)
def _reset_caches(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Each test starts with fresh settings, engine and job registry."""
    monkeypatch.setenv("DATABASE_URL", os.environ.get("DATABASE_URL", DEFAULT_TEST_DATABASE_URL))
    monkeypatch.setenv("BROKER_URL", os.environ.get("BROKER_URL", DEFAULT_TEST_BROKER_URL))
    config.get_settings.cache_clear()
    db.get_engine.cache_clear()
    db.get_sessionmaker.cache_clear()
    structlog.contextvars.clear_contextvars()
    yield
    structlog.contextvars.clear_contextvars()
    config.get_settings.cache_clear()
    db.get_engine.cache_clear()
    db.get_sessionmaker.cache_clear()


@pytest.fixture
def settings() -> Settings:
    return make_settings()


@pytest.fixture
def client(settings: Settings) -> TestClient:
    """API client without running the lifespan (no database wait) and without a session."""
    return TestClient(create_app(settings), raise_server_exceptions=False)


#: The account that ``authenticated_client`` acts as; no database row exists for it.
TEST_ACCOUNT = CurrentAccount(
    account_id=uuid.UUID(int=1),
    sign_in_name="test@example.com",
    display_name="Test User",
    session_id=uuid.UUID(int=2),
)


@pytest.fixture
def authenticated_client(settings: Settings) -> TestClient:
    """API client whose requests count as signed in, without a database (research R11)."""
    app = create_app(settings)

    def signed_in(request: Request) -> CurrentAccount:
        request.state.account = TEST_ACCOUNT
        return TEST_ACCOUNT

    app.dependency_overrides[identity.require_session] = signed_in
    return TestClient(app, raise_server_exceptions=False)


@pytest.fixture
def log_capture() -> Iterator[list[dict[str, object]]]:
    """Capture structlog entries as dicts."""
    with structlog.testing.capture_logs() as entries:
        yield entries
