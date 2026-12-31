"""E2E: upload a geometry through the running stack; a real worker imports it.

REQ-SI-005, REQ-SI-013 to REQ-SI-015, REQ-SI-024, SC-002, SC-003, SC-006. Proves what the
in-process tests cannot: the CAD kernel loads in the image, the API and the worker share
the storage volume, uploads pass the frontend proxy, and everything survives a restart.
"""

import os
import subprocess
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import httpx
import pytest

from tests.conftest import REPO_ROOT
from tests.e2e.conftest import StackClient

pytestmark = pytest.mark.e2e


def _wait_for_import(client: httpx.Client, setup_id: str, timeout_s: float) -> dict[str, Any]:
    deadline = time.monotonic() + timeout_s
    setup: dict[str, Any] = {}
    while time.monotonic() < deadline:
        setup = client.get(f"/api/v1/setups/{setup_id}").json()
        pending = setup["geometry_import"]
        if pending is None or pending["status"] == "failed":
            return setup
        time.sleep(1)
    raise AssertionError(f"import did not finish within {timeout_s}s; last={setup}")


@pytest.mark.parametrize("filename", ["assembly.step", "assembly.iges"])
def test_req_si_015_uploaded_file_becomes_parts_and_a_preview(
    geometry_fixtures: Path, filename: str, e2e_client: httpx.Client
) -> None:
    client = e2e_client
    setup_id = client.post("/api/v1/setups", json={"name": f"e2e {filename}"}).json()["setup_id"]
    try:
        with (geometry_fixtures / filename).open("rb") as handle:
            response = client.post(
                f"/api/v1/setups/{setup_id}/geometry", files={"file": (filename, handle)}
            )
        assert response.status_code == 202, response.text
        assert response.json()["geometry_import"]["status"] == "processing"

        setup = _wait_for_import(client, setup_id, timeout_s=60)
        assert setup["geometry_import"] is None, setup["geometry_import"]
        assert len(setup["parts"]) == 3
        # Materials and loads are still missing (REQ-SI-081); the geometry itself is there.
        assert setup["readiness"]["ready"] is False
        assert "geometry_missing" not in [f["code"] for f in setup["readiness"]["findings"]]

        preview = client.get(setup["geometry"]["preview_url"])
        assert preview.status_code == 200
        assert preview.headers["content-type"] == "model/gltf-binary"
        assert preview.content[:4] == b"glTF"
    finally:
        assert client.delete(f"/api/v1/setups/{setup_id}").status_code == 204


def test_req_si_016_unreadable_content_fails_with_a_reason(
    geometry_fixtures: Path, e2e_client: httpx.Client
) -> None:
    """Passes the signature check, then fails in the worker: the reason reaches the setup."""
    broken = (geometry_fixtures / "assembly.step").read_bytes()[:2000]
    client = e2e_client
    setup_id = client.post("/api/v1/setups", json={"name": "e2e broken"}).json()["setup_id"]
    try:
        response = client.post(
            f"/api/v1/setups/{setup_id}/geometry", files={"file": ("broken.step", broken)}
        )
        assert response.status_code == 202, response.text
        setup = _wait_for_import(client, setup_id, timeout_s=60)
        assert setup["geometry_import"]["status"] == "failed"
        assert setup["geometry_import"]["error_message"]
        assert setup["geometry"] is None and setup["parts"] == []
    finally:
        assert client.delete(f"/api/v1/setups/{setup_id}").status_code == 204


#: Where the browser reaches the stack. The staging variant publishes only Caddy
#: (`E2E_CADDY_URL`), which forwards to the frontend proxy; locally the proxy is on port 4200.
FRONTEND_URL = os.environ.get("E2E_FRONTEND_URL") or os.environ.get(
    "E2E_CADDY_URL", "http://localhost:4200"
)


@pytest.fixture
def proxy_client(e2e_account: tuple[str, str]) -> Iterator[httpx.Client]:
    """A signed-in client that reaches the API as the browser does: through the frontend proxy."""
    sign_in_name, password = e2e_account
    with StackClient(base_url=FRONTEND_URL, timeout=30) as client:
        response = client.post(
            "/api/v1/auth/session", json={"sign_in_name": sign_in_name, "password": password}
        )
        assert response.status_code == 200, response.text
        yield client


def _wait_until_healthy(client: httpx.Client, timeout_s: float = 120) -> None:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        try:
            if client.get("/api/v1/health").status_code == 200:
                return
        except httpx.HTTPError:
            pass
        time.sleep(1)
    raise AssertionError(f"stack not healthy through the proxy within {timeout_s}s")


def test_req_si_005_sc_006_a_setup_and_its_preview_survive_a_restart(
    geometry_fixtures: Path, proxy_client: httpx.Client
) -> None:
    """Through the proxy: upload, three parts within 60 s (SC-003), then restart everything."""
    client = proxy_client
    setup_id = client.post("/api/v1/setups", json={"name": "e2e restart"}).json()["setup_id"]
    try:
        with (geometry_fixtures / "assembly.step").open("rb") as handle:
            response = client.post(
                f"/api/v1/setups/{setup_id}/geometry", files={"file": ("assembly.step", handle)}
            )
        assert response.status_code == 202, response.text
        before = _wait_for_import(client, setup_id, timeout_s=60)
        assert before["geometry_import"] is None, before["geometry_import"]
        assert len(before["parts"]) == 3
        ring = before["parts"][2]
        renamed = client.patch(
            f"/api/v1/setups/{setup_id}/parts/{ring['part_id']}",
            json={"name": "O-Ring", "max_mesh_size_mm": 0.1},
        )
        assert renamed.status_code == 200, renamed.text
        preview = client.get(before["geometry"]["preview_url"])
        assert preview.status_code == 200 and preview.content[:4] == b"glTF"

        subprocess.run(
            ["docker", "compose", "restart"], cwd=REPO_ROOT, check=True, capture_output=True
        )
        _wait_until_healthy(client)

        after = client.get(f"/api/v1/setups/{setup_id}")
        assert after.status_code == 200, after.text  # the session survived too (REQ-AU-020)
        body = after.json()
        assert body["geometry"] == before["geometry"]
        assert [p["part_id"] for p in body["parts"]] == [p["part_id"] for p in before["parts"]]
        assert (body["parts"][2]["name"], body["parts"][2]["max_mesh_size_mm"]) == ("O-Ring", 0.1)
        again = client.get(body["geometry"]["preview_url"])
        assert again.status_code == 200 and again.content == preview.content
    finally:
        assert client.delete(f"/api/v1/setups/{setup_id}").status_code == 204


def test_req_si_013_a_file_above_the_limit_gets_the_readable_answer_through_the_proxy(
    proxy_client: httpx.Client,
) -> None:
    """51 MB of zeros: the API's own 413 reaches the browser, not an error page of the proxy."""
    client = proxy_client
    setup_id = client.post("/api/v1/setups", json={"name": "e2e too large"}).json()["setup_id"]
    try:
        response = client.post(
            f"/api/v1/setups/{setup_id}/geometry",
            files={"file": ("big.step", bytes(51 * 1024 * 1024))},
            timeout=120,
        )
        assert response.status_code == 413, response.text[:200]
        assert response.headers["content-type"].startswith("application/problem+json")
        assert "larger than the limit of 50 MB" in response.json()["detail"]
        setup = client.get(f"/api/v1/setups/{setup_id}").json()
        assert setup["geometry"] is None and setup["geometry_import"] is None
    finally:
        assert client.delete(f"/api/v1/setups/{setup_id}").status_code == 204
