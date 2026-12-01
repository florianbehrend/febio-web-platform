"""Fixtures for integration tests: real PostgreSQL and Valkey from DATABASE_URL / BROKER_URL."""

import os
from collections.abc import Iterator

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import text

from febio_platform.core.db import get_engine
from tests.conftest import BACKEND_DIR

pytestmark = pytest.mark.integration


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
    """Empty all job rows after each test."""
    yield
    with get_engine().begin() as conn:
        conn.execute(text("TRUNCATE TABLE job"))
