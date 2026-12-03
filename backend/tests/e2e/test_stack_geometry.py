"""E2E: upload a geometry through the running stack; a real worker imports it.

REQ-SI-014, REQ-SI-015, REQ-SI-024, SC-002. Proves what the in-process tests cannot: the CAD
kernel loads in the image, and the API and the worker share the storage volume.
"""

import os
import time
from pathlib import Path
from typing import Any

import httpx
import pytest

pytestmark = pytest.mark.e2e

BASE_URL = os.environ.get("E2E_BASE_URL", "http://localhost:8000")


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
    geometry_fixtures: Path, filename: str
) -> None:
    with httpx.Client(base_url=BASE_URL, timeout=30) as client:
        setup_id = client.post("/api/v1/setups", json={"name": f"e2e {filename}"}).json()[
            "setup_id"
        ]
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
            assert setup["readiness"]["ready"] is True

            preview = client.get(setup["geometry"]["preview_url"])
            assert preview.status_code == 200
            assert preview.headers["content-type"] == "model/gltf-binary"
            assert preview.content[:4] == b"glTF"
        finally:
            assert client.delete(f"/api/v1/setups/{setup_id}").status_code == 204


def test_req_si_016_unreadable_content_fails_with_a_reason(geometry_fixtures: Path) -> None:
    """Passes the signature check, then fails in the worker: the reason reaches the setup."""
    broken = (geometry_fixtures / "assembly.step").read_bytes()[:2000]
    with httpx.Client(base_url=BASE_URL, timeout=30) as client:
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
