"""Fixtures for integration tests: real PostgreSQL and Valkey from DATABASE_URL / BROKER_URL."""

import os
import uuid
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import inspect, select, text

from febio_platform.app.main import create_app
from febio_platform.core import config
from febio_platform.core.db import get_engine, session_scope
from febio_platform.jobs.internal.models import Job
from febio_platform.jobs.internal.tasks import run_job
from tests.conftest import BACKEND_DIR, make_settings

pytestmark = pytest.mark.integration

#: Tables emptied after each test, children first. Tables of later migrations are skipped
#: until they exist.
TABLES = (
    "contact",
    "force",
    "prescribed_movement",
    "fixation",
    "setup_part",
    "setup",
    "geometry_body",
    "geometry",
    "job",
)


def _require_services() -> None:
    if "DATABASE_URL" not in os.environ or "BROKER_URL" not in os.environ:
        pytest.fail("integration tests need DATABASE_URL and BROKER_URL (see quickstart.md §10)")


def alembic_config() -> Config:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    cfg.attributes["skip_logging_setup"] = True
    return cfg


@pytest.fixture(scope="session")
def migrated_database() -> None:
    """Apply all migrations once per test session."""
    _require_services()
    command.upgrade(alembic_config(), "head")


@pytest.fixture
def clean_db(migrated_database: None) -> Iterator[None]:
    """Empty all tables after each test; predefined materials stay."""
    yield
    existing = set(inspect(get_engine()).get_table_names())
    tables = [table for table in TABLES if table in existing]
    with get_engine().begin() as conn:
        if tables:
            conn.execute(text(f"TRUNCATE TABLE {', '.join(tables)} CASCADE"))
        if "material" in existing:
            conn.execute(text("DELETE FROM material WHERE predefined = false"))


@pytest.fixture
def storage_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """An empty storage directory for this test (``STORAGE_DIR``)."""
    directory = tmp_path / "storage"
    directory.mkdir()
    monkeypatch.setenv("STORAGE_DIR", str(directory))
    config.get_settings.cache_clear()
    return directory


@pytest.fixture
def fixture_file(geometry_fixtures: Path) -> Callable[[str], Path]:
    """Path of a generated CAD test file (tests/fixtures/geometry/README.md)."""

    def path(name: str) -> Path:
        return geometry_fixtures / name

    return path


@pytest.fixture
def api(storage_dir: Path, clean_db: None) -> TestClient:
    """API client on the real database with an empty storage directory."""
    return TestClient(create_app(make_settings()), raise_server_exceptions=False)


@pytest.fixture
def run_jobs(api: TestClient) -> Callable[[], list[uuid.UUID]]:
    """Run every queued job in this process, as a worker would; returns their IDs."""

    def run() -> list[uuid.UUID]:
        with session_scope() as s:
            queued = list(
                s.scalars(select(Job.id).where(Job.status == "queued").order_by(Job.created_at))
            )
        for job_id in queued:
            run_job(str(job_id), worker_id="test-worker")
        return queued

    return run
