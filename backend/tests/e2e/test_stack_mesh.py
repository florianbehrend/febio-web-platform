"""E2E: mesh generation in the built image (T049, REQ-ME-009, #101)."""

from __future__ import annotations

import subprocess
import time
from pathlib import Path
from typing import Any

import httpx
import pytest

from febio_platform.materials import RUBBER_50_SHORE_A_ID, STEEL_ID
from tests.conftest import REPO_ROOT
from tests.e2e.test_stack_geometry import _wait_for_import

pytestmark = pytest.mark.e2e

FIXED = {"x": True, "y": True, "z": True}
MOUNTING = {"dx_mm": 0, "dy_mm": -4.0, "dz_mm": 0}
MESH_SIZES = {"Housing": 0.4, "Seating": 1.0, "O-Ring": 0.1}


def test_t049_netgen_and_cad_kernel_import_in_the_worker() -> None:
    """T049 / #101: Netgen and the CAD kernel load in one worker process of the image."""
    result = subprocess.run(
        [
            "docker",
            "compose",
            "exec",
            "-T",
            "worker",
            "python",
            "-c",
            "from OCP.gp import gp_Pnt; import netgen; print(gp_Pnt(), netgen.__name__)",
        ],
        cwd=REPO_ROOT,
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr or result.stdout
    assert "netgen" in result.stdout


def _wait_analysis(client: httpx.Client, setup_id: str, timeout_s: float) -> dict[str, Any]:
    deadline = time.monotonic() + timeout_s
    setup: dict[str, Any] = {}
    while time.monotonic() < deadline:
        setup = client.get(f"/api/v1/setups/{setup_id}").json()
        analysis = setup.get("geometry_analysis") or {}
        if analysis.get("state") in {"ready", "failed"}:
            return setup
        time.sleep(1)
    raise AssertionError(f"analysis did not finish within {timeout_s}s; last={setup}")


def _wait_mesh(client: httpx.Client, setup_id: str, timeout_s: float) -> dict[str, Any]:
    deadline = time.monotonic() + timeout_s
    setup: dict[str, Any] = {}
    while time.monotonic() < deadline:
        setup = client.get(f"/api/v1/setups/{setup_id}").json()
        mesh = setup.get("mesh") or {}
        if mesh.get("state") in {"ready", "failed"}:
            return setup
        time.sleep(1)
    raise AssertionError(f"mesh did not finish within {timeout_s}s; last={setup}")


def test_req_me_009_reference_mesh_ready_in_the_built_image(
    geometry_fixtures: Path, e2e_client: httpx.Client
) -> None:
    client = e2e_client
    setup_id = client.post("/api/v1/setups", json={"name": "e2e mesh"}).json()["setup_id"]
    try:
        with (geometry_fixtures / "assembly.step").open("rb") as handle:
            response = client.post(
                f"/api/v1/setups/{setup_id}/geometry", files={"file": ("assembly.step", handle)}
            )
        assert response.status_code == 202, response.text
        setup = _wait_for_import(client, setup_id, timeout_s=60)
        assert setup["geometry_import"] is None, setup["geometry_import"]
        setup = _wait_analysis(client, setup_id, timeout_s=60)
        assert setup["geometry_analysis"]["state"] == "ready", setup["geometry_analysis"]

        parts = setup["parts"]
        housing = max(parts, key=lambda p: p["dimensions_mm"]["x"])
        [seating] = [p for p in parts if abs(p["dimensions_mm"]["x"] - 17.29) < 0.01]
        [ring] = [p for p in parts if abs(p["dimensions_mm"]["y"] - 1.5) < 0.01]
        named = {
            "Housing": housing["part_id"],
            "Seating": seating["part_id"],
            "O-Ring": ring["part_id"],
        }
        base = f"/api/v1/setups/{setup_id}"
        for name, part_id in named.items():
            assert client.patch(f"{base}/parts/{part_id}", json={"name": name}).status_code == 200
        for name, material_id in {
            "Housing": STEEL_ID,
            "Seating": STEEL_ID,
            "O-Ring": RUBBER_50_SHORE_A_ID,
        }.items():
            assert (
                client.put(
                    f"{base}/parts/{named[name]}/material", json={"material_id": str(material_id)}
                ).status_code
                == 200
            )
        assert (
            client.put(f"{base}/parts/{named['Seating']}/fixation", json=FIXED).status_code == 200
        )
        assert (
            client.put(f"{base}/parts/{named['Housing']}/movement", json=MOUNTING).status_code
            == 200
        )
        for other in ("Housing", "Seating"):
            created = client.post(
                f"{base}/contacts",
                json={
                    "part_a_id": named["O-Ring"],
                    "part_b_id": named[other],
                    "friction_coefficient": 0.05,
                },
            )
            assert created.status_code == 201, created.text
        for name, size in MESH_SIZES.items():
            assert (
                client.patch(
                    f"{base}/parts/{named[name]}", json={"max_mesh_size_mm": size}
                ).status_code
                == 200
            )
        started = client.post(f"{base}/mesh")
        assert started.status_code == 202, started.text
        setup = _wait_mesh(client, setup_id, timeout_s=120)
        assert setup["mesh"]["state"] == "ready", setup["mesh"]
        assert setup["mesh"]["kind"] == "sector"
        assert setup["mesh"]["total_elements"]
    finally:
        assert client.delete(f"/api/v1/setups/{setup_id}").status_code == 204
