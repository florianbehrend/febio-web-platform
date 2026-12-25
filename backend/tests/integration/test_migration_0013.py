"""Migration 0013: solver error codes on jobs (spec 008, REQ-SR-037)."""

import pytest
from alembic import command
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from febio_platform.core.db import get_engine
from tests.integration.conftest import alembic_config

pytestmark = pytest.mark.integration

INSERT = (
    "INSERT INTO job (id, job_type, status, error_code, max_runtime_seconds, finished_at) "
    "VALUES (gen_random_uuid(), 'm0013', 'failed', :code, 60, now())"
)


def _codes() -> list[str]:
    with get_engine().begin() as conn:
        rows = conn.execute(
            text("SELECT error_code FROM job WHERE job_type = 'm0013' ORDER BY error_code")
        )
        return [row[0] for row in rows]


def test_migration_0013(migrated_database: None) -> None:
    """REQ-SR-037: the new codes are stored; the downgrade maps them to job_error."""
    cfg = alembic_config()
    try:
        with get_engine().begin() as conn:
            for code in ("solver_stalled", "solver_killed", "timeout"):
                conn.execute(text(INSERT), {"code": code})
        assert _codes() == ["solver_killed", "solver_stalled", "timeout"]

        command.downgrade(cfg, "0012")
        get_engine().dispose()
        assert _codes() == ["job_error", "job_error", "timeout"]
        with pytest.raises(IntegrityError), get_engine().begin() as conn:
            conn.execute(text(INSERT), {"code": "solver_killed"})
    finally:
        command.upgrade(cfg, "head")
        get_engine().dispose()
        with get_engine().begin() as conn:
            conn.execute(text("DELETE FROM job WHERE job_type = 'm0013'"))
