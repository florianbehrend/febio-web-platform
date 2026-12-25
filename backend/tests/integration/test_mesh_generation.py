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


def _stored_meshes(api: TestClient, setup_id: str) -> list[tuple[str, float, dict, float]]:
    """Load stored part meshes independently of the API statistics (Principle II)."""
    from sqlalchemy import select

    from febio_platform.core.db import session_scope
    from febio_platform.geometry import get_geometry
    from febio_platform.simulation_setup.internal.mesh_models import SetupMesh, SetupMeshPart
    from febio_platform.simulation_setup.internal.mesh_storage import read_part_mesh

    setup = get_setup(api, setup_id)
    geometry_id = uuid.UUID(setup["geometry"]["geometry_id"])
    bodies = {body.id: body for body in get_geometry(geometry_id).bodies}
    parts = {uuid.UUID(part["part_id"]): part for part in setup["parts"]}
    with session_scope() as s:
        mesh_row = s.scalars(
            select(SetupMesh).where(SetupMesh.setup_id == uuid.UUID(setup_id))
        ).one()
        assert mesh_row.generation_id is not None
        stored: list[tuple[str, float, dict, float]] = []
        for row in s.scalars(
            select(SetupMeshPart).where(SetupMeshPart.setup_mesh_id == mesh_row.id)
        ):
            part = parts[row.setup_part_id]
            body = bodies[uuid.UUID(part["body_id"])]
            stored.append(
                (
                    part["name"],
                    row.max_mesh_size_mm,
                    read_part_mesh(uuid.UUID(setup_id), mesh_row.generation_id, row.setup_part_id),
                    body.volume_mm3,
                )
            )
        return stored


def test_req_me_007_section_outline_nodes_within_0_001_mm(
    api: TestClient,
    ready_setup: tuple[str, dict[str, str]],
    run_jobs: Callable[[], list[uuid.UUID]],
    tmp_path: Path,
) -> None:
    from sqlalchemy import select

    from febio_platform.core.db import session_scope
    from febio_platform.geometry import distances_to_section_outline, export_section_brep
    from febio_platform.simulation_setup.internal.mesh_job import (
        OUTLINE_TOLERANCE_MM,
        _outline_nodes,
    )
    from febio_platform.simulation_setup.internal.mesh_models import SetupMesh
    from febio_platform.simulation_setup.internal.mesh_storage import read_part_mesh

    setup_id, _ = ready_setup
    ok(api.post(f"/api/v1/setups/{setup_id}/mesh"), 202)
    mesh = _wait_ready(api, setup_id, run_jobs)
    assert mesh["state"] == "ready", mesh
    setup = get_setup(api, setup_id)
    geometry_id = uuid.UUID(setup["geometry"]["geometry_id"])
    with session_scope() as s:
        mesh_row = s.scalars(
            select(SetupMesh).where(SetupMesh.setup_id == uuid.UUID(setup_id))
        ).one()
        assert mesh_row.generation_id is not None and mesh_row.axis is not None
        axis_name = str(mesh_row.axis["name"])
        origin_raw = mesh_row.axis["origin"]
        origin = (float(origin_raw[0]), float(origin_raw[1]), float(origin_raw[2]))
        generation_id = mesh_row.generation_id
        part_bodies = [
            (uuid.UUID(part["part_id"]), uuid.UUID(part["body_id"])) for part in setup["parts"]
        ]
    for part_id, body_id in part_bodies:
        stored = read_part_mesh(uuid.UUID(setup_id), generation_id, part_id)
        outline = _outline_nodes(stored)
        assert outline
        section = tmp_path / f"{part_id}.brep"
        export_section_brep(geometry_id, body_id, axis_name, origin, section)
        distances = distances_to_section_outline(section, outline)
        assert distances
        assert max(distances) <= OUTLINE_TOLERANCE_MM


def test_req_me_005_007_021_edges_volume_no_inverted(
    api: TestClient,
    ready_setup: tuple[str, dict[str, str]],
    run_jobs: Callable[[], list[uuid.UUID]],
) -> None:
    from febio_platform.simulation_setup.internal.mesh_stats import (
        element_volumes,
        max_edge_ok,
        total_volume,
    )

    setup_id, _ = ready_setup
    ok(api.post(f"/api/v1/setups/{setup_id}/mesh"), 202)
    mesh = _wait_ready(api, setup_id, run_jobs)
    assert mesh["state"] == "ready", mesh
    stored = _stored_meshes(api, setup_id)
    assert stored
    angle = float(mesh["sector_angle_deg"])
    for _name, size, part_mesh, body_volume in stored:
        assert max_edge_ok(part_mesh, size, section_plane_only=True)
        volumes = element_volumes(part_mesh)
        assert volumes and all(volume > 0 for volume in volumes)
        expected = body_volume * (angle / 360.0)
        assert expected > 0
        assert abs(total_volume(part_mesh) - expected) / expected <= 0.01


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
