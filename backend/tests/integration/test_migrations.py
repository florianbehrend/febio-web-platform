"""Migrations apply, roll back, and block startup on failure (REQ-BF-021 to REQ-BF-023)."""

import shutil
from pathlib import Path

import pytest
from alembic import command
from sqlalchemy import inspect

from febio_platform.core.db import get_engine
from tests.conftest import BACKEND_DIR
from tests.integration.conftest import alembic_config

pytestmark = pytest.mark.integration

BROKEN_REVISION = '''"""broken on purpose"""
from alembic import op

revision = "9999"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("THIS IS NOT SQL")


def downgrade() -> None:
    pass
'''


def test_req_bf_021_022_upgrade_creates_job_table_and_round_trips(
    migrated_database: None,
) -> None:
    cfg = alembic_config()
    tables = {"job", "geometry", "geometry_body", "setup", "setup_part"}
    assert tables <= set(inspect(get_engine()).get_table_names())
    command.downgrade(cfg, "base")
    get_engine().dispose()
    assert not tables & set(inspect(get_engine()).get_table_names())
    command.upgrade(cfg, "head")
    get_engine().dispose()
    assert tables <= set(inspect(get_engine()).get_table_names())


def test_req_bf_023_failed_migration_logs_and_exits(
    migrated_database: None, tmp_path: Path, log_capture: list[dict[str, object]]
) -> None:
    scripts = tmp_path / "migrations"
    shutil.copytree(BACKEND_DIR / "migrations", scripts)
    (scripts / "versions" / "9999_broken.py").write_text(BROKEN_REVISION)
    cfg = alembic_config()
    cfg.set_main_option("script_location", str(scripts))

    with pytest.raises(SystemExit) as exc:
        command.upgrade(cfg, "head")
    assert exc.value.code != 0
    assert any(e.get("event") == "migration_failed" for e in log_capture)

    # The broken revision rolled back; the database is still usable at the last good revision.
    assert "job" in inspect(get_engine()).get_table_names()
