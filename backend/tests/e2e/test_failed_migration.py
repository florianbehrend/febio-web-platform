"""A failing migration stops a deployment and leaves the running version alone.

Spec 005, REQ-DP-032, REQ-DP-033, research R5. Exercises the migration step of
``deploy/scripts/deploy.sh`` (``docker compose run --rm --no-deps migrate`` with the new image,
before ``up``). Destructive (rebuilds the migrate image with a temporary failing revision);
runs only with ``E2E_DESTRUCTIVE=1``, against the base stack.
"""

import os
import subprocess

import httpx
import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory

from tests.conftest import BACKEND_DIR, REPO_ROOT
from tests.e2e.conftest import BASE_URL

pytestmark = [
    pytest.mark.e2e,
    pytest.mark.skipif(
        os.environ.get("E2E_DESTRUCTIVE") != "1", reason="destructive; set E2E_DESTRUCTIVE=1"
    ),
]

FAILING_REVISION = BACKEND_DIR / "migrations" / "versions" / "e2e_failing_revision.py"


def _compose(*args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["docker", "compose", *args],
        cwd=REPO_ROOT,
        check=check,
        capture_output=True,
        text=True,
        timeout=900,
    )


def _container_id(service: str) -> str:
    return _compose("ps", "-q", service).stdout.strip()


def test_req_dp_033_failed_migration_fails_the_deployment_and_keeps_the_old_api() -> None:
    head = ScriptDirectory.from_config(Config(str(BACKEND_DIR / "alembic.ini"))).get_current_head()
    api_before = _container_id("api")
    assert httpx.get(f"{BASE_URL}/api/v1/health", timeout=10).status_code == 200

    FAILING_REVISION.write_text(
        '"""Temporary revision written by test_failed_migration.py; must fail."""\n\n'
        'revision = "e2e_failing_revision"\n'
        f"down_revision = {head!r}\n"
        "branch_labels = None\n"
        "depends_on = None\n\n\n"
        "def upgrade() -> None:\n"
        '    raise RuntimeError("deliberately failing migration (REQ-DP-033)")\n\n\n'
        "def downgrade() -> None:\n"
        "    pass\n"
    )
    try:
        _compose("build", "migrate")
        migration = _compose("run", "--rm", "--no-deps", "migrate", check=False)
        assert migration.returncode != 0, migration.stdout + migration.stderr
        assert _container_id("api") == api_before
        assert httpx.get(f"{BASE_URL}/api/v1/health", timeout=10).status_code == 200
    finally:
        FAILING_REVISION.unlink(missing_ok=True)
        restored = _compose("up", "-d", "--build", "--wait", check=False)
        assert restored.returncode == 0, restored.stdout + restored.stderr
