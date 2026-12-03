"""A failing migration stops a deployment and leaves the running version alone.

Spec 005, REQ-DP-032, REQ-DP-033, research R5. Destructive (rebuilds the backend image with a
temporary failing revision); runs only with ``E2E_DESTRUCTIVE=1``, against the base stack.
"""

import json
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


def _migrate_exit_code() -> int:
    output = _compose("ps", "-a", "--format", "json", "migrate").stdout
    entries = [json.loads(line) for line in output.splitlines() if line.strip()]
    return int(entries[0]["ExitCode"])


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
        deployment = _compose("up", "-d", "--build", "--wait", check=False)
        assert deployment.returncode != 0, deployment.stdout + deployment.stderr
        assert _migrate_exit_code() != 0
        assert _container_id("api") == api_before
        assert httpx.get(f"{BASE_URL}/api/v1/health", timeout=10).status_code == 200
    finally:
        FAILING_REVISION.unlink(missing_ok=True)
        restored = _compose("up", "-d", "--build", "--wait", check=False)
        assert restored.returncode == 0, restored.stdout + restored.stderr
