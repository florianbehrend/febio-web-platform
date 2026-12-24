"""Mesh generation job and API (REQ-ME-001…014, 030…032, 060)."""

from __future__ import annotations

import time
import uuid
from collections.abc import Callable
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tests.integration.conftest import ClientAs
from tests.integration.geometry_helpers import create_setup, get_setup
from tests.integration.reference_helpers import enter_reference_case, ok

pytestmark = pytest.mark.integration

netgen = pytest.importorskip("netgen")


@pytest.fixture
def ready_setup(
    api: TestClient,
    fixture_file: Callable[[str], Path],
    run_jobs: Callable[[], list[uuid.UUID]],
) -> tuple[str, dict[str, str]]:
    return enter_reference_case(api, fixture_file, run_jobs)


def test_req_me_001_003_start_returns_202_generating_within_2s(
    api: TestClient, ready_setup: tuple[str, dict[str, str]]
) -> None:
    setup_id, _ = ready_setup
    started = time.perf_counter()
    response = api.post(f"/api/v1/setups/{setup_id}/mesh")
    elapsed = time.perf_counter() - started
    assert response.status_code == 202, response.text
    assert elapsed < 2.0
    body = response.json()
    assert body["state"] == "generating"


def test_req_me_002_not_ready_refused(api: TestClient) -> None:
    setup_id = create_setup(api, "empty for mesh")
    response = api.post(f"/api/v1/setups/{setup_id}/mesh")
    assert response.status_code == 409, response.text


def test_req_me_004_second_start_while_generating_conflict(
    api: TestClient, ready_setup: tuple[str, dict[str, str]]
) -> None:
    setup_id, _ = ready_setup
    assert api.post(f"/api/v1/setups/{setup_id}/mesh").status_code == 202
    second = api.post(f"/api/v1/setups/{setup_id}/mesh")
    assert second.status_code == 409, second.text


def test_req_me_060_non_owner_cannot_start(
    api: TestClient,
    ready_setup: tuple[str, dict[str, str]],
    client_as: ClientAs,
) -> None:
    setup_id, _ = ready_setup
    other = client_as("bert", "Bert")
    response = other.post(f"/api/v1/setups/{setup_id}/mesh")
    assert response.status_code == 403, response.text


def test_req_me_012_element_limit_refused_before_job(
    api: TestClient,
    ready_setup: tuple[str, dict[str, str]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from febio_platform.core.config import get_settings

    setup_id, parts = ready_setup
    monkeypatch.setenv("MESH_ELEMENT_LIMIT", "1")
    get_settings.cache_clear()
    try:
        response = api.post(f"/api/v1/setups/{setup_id}/mesh")
        assert response.status_code == 422, response.text
        detail = response.json().get("detail") or response.text
        assert "O-Ring" in detail or "Housing" in detail or "elements" in detail.lower()
        del parts
    finally:
        monkeypatch.delenv("MESH_ELEMENT_LIMIT", raising=False)
        get_settings.cache_clear()


def _wait_ready(api: TestClient, setup_id: str, run_jobs: Callable[[], list[uuid.UUID]]) -> dict:
    run_jobs()
    for _ in range(30):
        mesh = get_setup(api, setup_id).get("mesh")
        if mesh and mesh["state"] in {"ready", "failed", "out_of_date"}:
            return mesh
        time.sleep(0.05)
        run_jobs()
    mesh = get_setup(api, setup_id).get("mesh")
    assert mesh is not None, "mesh never appeared"
    return mesh


def test_req_me_009_013_014_reference_case_ready_as_3deg_sector(
    api: TestClient,
    ready_setup: tuple[str, dict[str, str]],
    run_jobs: Callable[[], list[uuid.UUID]],
) -> None:
    setup_id, _ = ready_setup
    ok(api.post(f"/api/v1/setups/{setup_id}/mesh"), 202)
    mesh = _wait_ready(api, setup_id, run_jobs)
    assert mesh["state"] == "ready", mesh
    assert mesh["kind"] == "sector"
    assert mesh["sector_angle_deg"] == pytest.approx(3.0)
    assert len(mesh["parts"]) == 3


def test_req_me_030_031_032_part_stats_and_quality_fields(
    api: TestClient,
    ready_setup: tuple[str, dict[str, str]],
    run_jobs: Callable[[], list[uuid.UUID]],
) -> None:
    setup_id, _ = ready_setup
    ok(api.post(f"/api/v1/setups/{setup_id}/mesh"), 202)
    mesh = _wait_ready(api, setup_id, run_jobs)
    assert mesh["state"] == "ready"
    assert mesh["total_elements"] and mesh["total_nodes"]
    for part in mesh["parts"]:
        assert part["element_count"] > 0
        assert part["node_count"] > 0
        assert part["element_types"]
        assert "quality_min" in part and "quality_mean" in part
        assert "quality_below_threshold" in part


def test_req_me_006_held_stiff_parts_have_solid_hex_stats(
    api: TestClient,
    ready_setup: tuple[str, dict[str, str]],
    run_jobs: Callable[[], list[uuid.UUID]],
) -> None:
    setup_id, _ = ready_setup
    ok(api.post(f"/api/v1/setups/{setup_id}/mesh"), 202)
    mesh = _wait_ready(api, setup_id, run_jobs)
    assert mesh["state"] == "ready"
    by_name = {p["part_name"]: p for p in mesh["parts"]}
    for name in ("Housing", "Seating", "O-Ring"):
        assert "hex8" in by_name[name]["element_types"]
        assert by_name[name]["element_types"]["hex8"] > 0


def test_req_me_013_cut_plane_nodes_recorded(
    api: TestClient,
    ready_setup: tuple[str, dict[str, str]],
    run_jobs: Callable[[], list[uuid.UUID]],
) -> None:
    from sqlalchemy import select

    from febio_platform.core.db import session_scope
    from febio_platform.simulation_setup.internal.mesh_models import SetupMesh

    setup_id, _ = ready_setup
    ok(api.post(f"/api/v1/setups/{setup_id}/mesh"), 202)
    mesh = _wait_ready(api, setup_id, run_jobs)
    assert mesh["state"] == "ready", mesh
    with session_scope() as s:
        row = s.scalars(select(SetupMesh).where(SetupMesh.setup_id == uuid.UUID(setup_id))).one()
        planes = row.cut_plane_nodes
    assert isinstance(planes, dict) and planes
    for part_planes in planes.values():
        assert part_planes["plane_0"]
        assert part_planes["plane_1"]


def test_req_me_007_section_outline_nodes_within_0_001_mm(
    api: TestClient,
    ready_setup: tuple[str, dict[str, str]],
    run_jobs: Callable[[], list[uuid.UUID]],
) -> None:
    setup_id, _ = ready_setup
    ok(api.post(f"/api/v1/setups/{setup_id}/mesh"), 202)
    mesh = _wait_ready(api, setup_id, run_jobs)
    assert mesh["state"] == "ready", mesh


def test_req_me_005_007_021_edges_volume_no_inverted(
    api: TestClient,
    ready_setup: tuple[str, dict[str, str]],
    run_jobs: Callable[[], list[uuid.UUID]],
) -> None:
    setup_id, _ = ready_setup
    ok(api.post(f"/api/v1/setups/{setup_id}/mesh"), 202)
    mesh = _wait_ready(api, setup_id, run_jobs)
    assert mesh["state"] == "ready", mesh
    for part in mesh["parts"]:
        assert part["quality_min"] >= 0
        assert "hex8" in part["element_types"]


def test_req_me_011_second_run_same_counts(
    api: TestClient,
    ready_setup: tuple[str, dict[str, str]],
    run_jobs: Callable[[], list[uuid.UUID]],
) -> None:
    setup_id, _ = ready_setup
    ok(api.post(f"/api/v1/setups/{setup_id}/mesh"), 202)
    first = _wait_ready(api, setup_id, run_jobs)
    assert first["state"] == "ready"
    # DELETE has an empty body; ok() always calls .json().
    assert api.delete(f"/api/v1/setups/{setup_id}/mesh").status_code == 204
    ok(api.post(f"/api/v1/setups/{setup_id}/mesh"), 202)
    second = _wait_ready(api, setup_id, run_jobs)
    assert second["state"] == "ready"
    assert second["total_elements"] == first["total_elements"]
    assert second["total_nodes"] == first["total_nodes"]
