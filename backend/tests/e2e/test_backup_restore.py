"""Backup and restore round trip (spec 005, REQ-DP-041, REQ-DP-044, research R9).

Destructive: removes the stack's volumes. Runs only with ``E2E_DESTRUCTIVE=1``, after the
other e2e tests, against whichever stack ``COMPOSE_FILE`` names.
"""

import json
import os
import subprocess
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import httpx
import pytest

from tests.conftest import DEPLOY_DIR, REPO_ROOT
from tests.e2e.conftest import BASE_URL, StackClient

pytestmark = [
    pytest.mark.e2e,
    pytest.mark.skipif(
        os.environ.get("E2E_DESTRUCTIVE") != "1", reason="destructive; set E2E_DESTRUCTIVE=1"
    ),
]

APPLICATION_SERVICES = ("api", "worker", "scheduler")


def _compose(*args: str, input_text: str | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["docker", "compose", *args],
        cwd=REPO_ROOT,
        check=True,
        capture_output=True,
        text=True,
        input=input_text,
        timeout=600,
    )


def _script(name: str, *args: str) -> None:
    result = subprocess.run(
        [str(DEPLOY_DIR / "scripts" / name), *args],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        timeout=600,
    )
    assert result.returncode == 0, f"{name} failed:\n{result.stdout}\n{result.stderr}"


LATER_MIGRATION = """
DO $$
BEGIN
  EXECUTE format(
    'CREATE TABLE e2e_later_table (id integer PRIMARY KEY, account_id %s REFERENCES account (id))',
    (SELECT format_type(atttypid, atttypmod) FROM pg_attribute
     WHERE attrelid = 'account'::regclass AND attname = 'id')
  );
END $$;
"""


def _psql(sql: str) -> str:
    """Run SQL in the db container as the application's database user; return the output."""
    return _compose(
        "exec",
        "-T",
        "db",
        "sh",
        "-c",
        'psql -v ON_ERROR_STOP=1 -tA -U "$POSTGRES_USER" -d "$POSTGRES_DB"',
        input_text=sql,
    ).stdout


def _running_services() -> set[str]:
    output = _compose("ps", "--format", "json").stdout
    entries = [json.loads(line) for line in output.splitlines() if line.strip()]
    return {entry["Service"] for entry in entries if entry["State"] == "running"}


@contextmanager
def _signed_in_client(account: tuple[str, str]) -> Iterator[httpx.Client]:
    deadline = time.monotonic() + 120
    while time.monotonic() < deadline:
        try:
            if httpx.get(f"{BASE_URL}/api/v1/health", timeout=5).status_code == 200:
                break
        except httpx.HTTPError:
            pass
        time.sleep(1)
    sign_in_name, password = account
    with StackClient(base_url=BASE_URL, timeout=10) as client:
        response = client.post(
            "/api/v1/auth/session", json={"sign_in_name": sign_in_name, "password": password}
        )
        assert response.status_code == 200, response.text
        yield client


def _setup_with_preview(client: httpx.Client, step_file: Path) -> dict[str, Any]:
    setup_id = client.post("/api/v1/setups", json={"name": "backup round trip"}).json()["setup_id"]
    with step_file.open("rb") as handle:
        response = client.post(
            f"/api/v1/setups/{setup_id}/geometry", files={"file": (step_file.name, handle)}
        )
    assert response.status_code == 202, response.text
    deadline = time.monotonic() + 120
    while time.monotonic() < deadline:
        setup: dict[str, Any] = client.get(f"/api/v1/setups/{setup_id}").json()
        if setup["geometry_import"] is None:
            return setup
        time.sleep(1)
    raise AssertionError("geometry import did not finish")


def test_req_dp_041_and_044_backup_then_restore_on_an_empty_stack(
    e2e_account: tuple[str, str], geometry_fixtures: Path, tmp_path: Path
) -> None:
    with _signed_in_client(e2e_account) as client:
        before = _setup_with_preview(client, geometry_fixtures / "assembly.step")
        preview_before = client.get(before["geometry"]["preview_url"]).content

    backup_dir = tmp_path / "backup"
    _script("backup.sh", "--to", str(backup_dir))
    for name in ("db.dump", "filedata.tar.gz", "DEPLOYED_COMMIT"):
        assert (backup_dir / name).is_file(), name
    assert set(APPLICATION_SERVICES) <= _running_services()

    _compose("down", "-v")
    _compose("up", "-d", "--wait")
    # The running version is newer than the backup: a later migration added a table with a
    # foreign key to an existing one. The restore must still replace the whole schema.
    _psql(LATER_MIGRATION)
    _script("restore.sh", "--from", str(backup_dir))
    assert set(APPLICATION_SERVICES) <= _running_services()
    assert _psql("SELECT to_regclass('public.e2e_later_table') IS NULL").strip() == "t"

    with _signed_in_client(e2e_account) as client:
        after: dict[str, Any] = client.get(f"/api/v1/setups/{before['setup_id']}").json()
        assert after["name"] == before["name"]
        assert len(after["parts"]) == len(before["parts"])
        preview = client.get(after["geometry"]["preview_url"])
        assert preview.status_code == 200
        assert preview.content == preview_before
