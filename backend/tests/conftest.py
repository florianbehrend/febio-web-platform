"""Shared test fixtures (T019).

Unit, contract and architecture tests need no external services. Integration tests
(``-m integration``) use ``DATABASE_URL`` and ``BROKER_URL`` from the environment; see
``tests/integration/conftest.py``.
"""

import os
from collections.abc import Iterator
from pathlib import Path

import pytest
import structlog
from fastapi.testclient import TestClient

from febio_platform.app.main import create_app
from febio_platform.core import config, db
from febio_platform.core.config import Settings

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
    """API client without running the lifespan (no database wait)."""
    return TestClient(create_app(settings), raise_server_exceptions=False)


@pytest.fixture
def log_capture() -> Iterator[list[dict[str, object]]]:
    """Capture structlog entries as dicts."""
    with structlog.testing.capture_logs() as entries:
        yield entries


#: The models Freudenberg provided, if a developer has copied them here (not committed).
REFERENCE_MODELS_DIR = BACKEND_DIR / "tests" / "fixtures" / "geometry" / "reference"


@pytest.fixture(scope="session")
def geometry_fixtures(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Directory with the generated CAD test files (spec 003, research R17)."""
    from tests.fixtures.geometry.generate import generate

    return generate(tmp_path_factory.mktemp("geometry-fixtures"))


def reference_model(name: str) -> Path:
    """Path of a provided model; skips the test when the file is not available locally."""
    path = REFERENCE_MODELS_DIR / name
    if not path.is_file():
        pytest.skip(f"provided model {name} is not available (tests/fixtures/geometry/README.md)")
    return path
