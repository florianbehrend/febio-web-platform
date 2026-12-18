"""Mesh surface-edge preview (REQ-ME-040, REQ-ME-044)."""

from __future__ import annotations

import time
import uuid
from collections.abc import Callable
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tests.integration.geometry_helpers import get_setup
from tests.integration.reference_helpers import enter_reference_case, ok

pytestmark = pytest.mark.integration

pytest.importorskip("netgen")


def _ready_mesh(api: TestClient, setup_id: str, run_jobs: Callable[[], list[uuid.UUID]]) -> dict:
    ok(api.post(f"/api/v1/setups/{setup_id}/mesh"), 202)
    run_jobs()
    for _ in range(40):
        mesh = get_setup(api, setup_id).get("mesh")
        if mesh and mesh["state"] == "ready":
            return mesh
        time.sleep(0.05)
        run_jobs()
    mesh = get_setup(api, setup_id).get("mesh")
    assert mesh and mesh["state"] == "ready", mesh
    return mesh


def test_req_me_040_044_preview_gltf_when_under_limit(
    api: TestClient,
    fixture_file: Callable[[str], Path],
    run_jobs: Callable[[], list[uuid.UUID]],
) -> None:
    setup_id, _ = enter_reference_case(api, fixture_file, run_jobs)
    mesh = _ready_mesh(api, setup_id, run_jobs)
    assert mesh["preview_available"] is True
    response = api.get(f"/api/v1/setups/{setup_id}/mesh/preview")
    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("model/gltf-binary")
    assert len(response.content) > 0


def test_req_me_044_preview_404_when_over_view_limit(
    api: TestClient,
    fixture_file: Callable[[str], Path],
    run_jobs: Callable[[], list[uuid.UUID]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from febio_platform.core.config import get_settings

    monkeypatch.setenv("MESH_VIEW_SURFACE_ELEMENT_LIMIT", "1")
    get_settings.cache_clear()
    try:
        setup_id, _ = enter_reference_case(api, fixture_file, run_jobs)
        mesh = _ready_mesh(api, setup_id, run_jobs)
        assert mesh["preview_available"] is False
        response = api.get(f"/api/v1/setups/{setup_id}/mesh/preview")
        assert response.status_code == 404, response.text
    finally:
        monkeypatch.delenv("MESH_VIEW_SURFACE_ELEMENT_LIMIT", raising=False)
        get_settings.cache_clear()
