"""Mesh stays in step with setup inputs (REQ-ME-050…058)."""

from __future__ import annotations

import time
import uuid
from collections.abc import Callable
from functools import partial
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from febio_platform import identity
from febio_platform.simulation_setup.internal import mesh_service
from tests.integration.conftest import TEST_SIGN_IN_NAME
from tests.integration.geometry_helpers import get_setup, upload
from tests.integration.reference_helpers import enter_reference_case, ok
from tests.integration.test_concurrent_changes import at_the_same_moment

pytestmark = pytest.mark.integration

pytest.importorskip("netgen")


def _mesh_ready(api: TestClient, setup_id: str, run_jobs: Callable[[], list[uuid.UUID]]) -> dict:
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


@pytest.fixture
def meshed(
    api: TestClient,
    fixture_file: Callable[[str], Path],
    run_jobs: Callable[[], list[uuid.UUID]],
) -> tuple[str, dict[str, str]]:
    setup_id, parts = enter_reference_case(api, fixture_file, run_jobs)
    _mesh_ready(api, setup_id, run_jobs)
    return setup_id, parts


def test_req_me_051_mesh_size_change_marks_out_of_date(
    api: TestClient, meshed: tuple[str, dict[str, str]]
) -> None:
    setup_id, parts = meshed
    ok(
        api.patch(
            f"/api/v1/setups/{setup_id}/parts/{parts['O-Ring']}",
            json={"max_mesh_size_mm": 0.2},
        )
    )
    mesh = get_setup(api, setup_id)["mesh"]
    assert mesh["state"] == "out_of_date"
    assert "maximum mesh size of O-Ring (0.1 mm to 0.2 mm)" in mesh["out_of_date_reason"]


def test_req_me_052_friction_or_rename_keeps_ready(
    api: TestClient, meshed: tuple[str, dict[str, str]]
) -> None:
    setup_id, parts = meshed
    setup = get_setup(api, setup_id)
    contact_id = setup["contacts"][0]["contact_id"]
    ok(
        api.patch(
            f"/api/v1/setups/{setup_id}/contacts/{contact_id}",
            json={"friction_coefficient": 0.2},
        )
    )
    ok(
        api.patch(
            f"/api/v1/setups/{setup_id}/parts/{parts['O-Ring']}",
            json={"name": "Seal ring"},
        )
    )
    assert get_setup(api, setup_id)["mesh"]["state"] == "ready"


def test_req_me_050_sideways_load_change_marks_out_of_date(
    api: TestClient, meshed: tuple[str, dict[str, str]]
) -> None:
    setup_id, parts = meshed
    ok(api.delete(f"/api/v1/setups/{setup_id}/parts/{parts['Housing']}/movement"))
    ok(
        api.put(
            f"/api/v1/setups/{setup_id}/parts/{parts['Housing']}/force",
            json={"fx_n": 10.0, "fy_n": 0.0, "fz_n": 0.0},
        )
    )
    mesh = get_setup(api, setup_id)["mesh"]
    assert mesh["state"] == "out_of_date"
    assert "direction of a movement or force" in mesh["out_of_date_reason"]


def test_req_me_052_load_direction_within_1_degree_keeps_ready(
    api: TestClient, meshed: tuple[str, dict[str, str]]
) -> None:
    setup_id, parts = meshed
    ok(api.delete(f"/api/v1/setups/{setup_id}/parts/{parts['Housing']}/movement"))
    ok(
        api.put(
            f"/api/v1/setups/{setup_id}/parts/{parts['Housing']}/movement",
            json={"dx_mm": 0.001, "dy_mm": -4.0, "dz_mm": 0.0},
        )
    )
    assert get_setup(api, setup_id)["mesh"]["state"] == "ready"


def test_req_me_053_new_geometry_ready_deletes_mesh(
    api: TestClient,
    meshed: tuple[str, dict[str, str]],
    fixture_file: Callable[[str], Path],
    run_jobs: Callable[[], list[uuid.UUID]],
) -> None:
    setup_id, _ = meshed
    assert upload(api, setup_id, fixture_file("assembly.step"), replace=True).status_code == 202
    run_jobs()
    assert get_setup(api, setup_id).get("mesh") is None


def test_req_me_055_060_owner_deletes_mesh(
    api: TestClient, meshed: tuple[str, dict[str, str]]
) -> None:
    setup_id, _ = meshed
    assert api.delete(f"/api/v1/setups/{setup_id}/mesh").status_code == 204
    assert get_setup(api, setup_id).get("mesh") is None


def test_req_me_056_duplicate_has_no_mesh(
    api: TestClient, meshed: tuple[str, dict[str, str]]
) -> None:
    setup_id, _ = meshed
    copy = ok(api.post(f"/api/v1/setups/{setup_id}/duplicate", json={}), 201)
    assert get_setup(api, copy["setup_id"]).get("mesh") is None


def _wait_mesh_finished(
    api: TestClient, setup_id: str, run_jobs: Callable[[], list[uuid.UUID]]
) -> dict:
    run_jobs()
    for _ in range(80):
        mesh = get_setup(api, setup_id).get("mesh")
        if mesh and mesh["state"] in {"ready", "out_of_date", "failed"}:
            return mesh
        time.sleep(0.05)
        run_jobs()
    mesh = get_setup(api, setup_id).get("mesh")
    assert mesh and mesh["state"] in {"ready", "out_of_date", "failed"}, mesh
    return mesh


def _oring_mesh_part(mesh: dict, oring_id: str) -> dict:
    [part] = [row for row in mesh["parts"] if row["part_id"] == oring_id]
    return part


def test_req_me_057_input_change_during_generate_finishes_out_of_date(
    api: TestClient,
    fixture_file: Callable[[str], Path],
    run_jobs: Callable[[], list[uuid.UUID]],
) -> None:
    setup_id, parts = enter_reference_case(api, fixture_file, run_jobs)
    oring_id = parts["O-Ring"]
    ok(api.post(f"/api/v1/setups/{setup_id}/mesh"), 202)
    ok(
        api.patch(
            f"/api/v1/setups/{setup_id}/parts/{oring_id}",
            json={"max_mesh_size_mm": 0.06},
        )
    )
    mesh = _wait_mesh_finished(api, setup_id, run_jobs)
    assert mesh["state"] == "out_of_date"
    started = _oring_mesh_part(mesh, oring_id)
    assert started["max_mesh_size_mm"] == 0.1
    started_elements = started["element_count"]

    ok(
        api.patch(
            f"/api/v1/setups/{setup_id}/parts/{oring_id}",
            json={"max_mesh_size_mm": 0.1},
        )
    )
    restored = get_setup(api, setup_id)["mesh"]
    assert restored["state"] == "ready"
    assert _oring_mesh_part(restored, oring_id)["element_count"] == started_elements

    ok(api.post(f"/api/v1/setups/{setup_id}/mesh"), 202)
    regenerated = _wait_mesh_finished(api, setup_id, run_jobs)
    assert regenerated["state"] == "ready"
    assert _oring_mesh_part(regenerated, oring_id)["max_mesh_size_mm"] == 0.1
    assert _oring_mesh_part(regenerated, oring_id)["element_count"] == started_elements


def test_req_me_057_sideways_load_during_generate_finishes_out_of_date(
    api: TestClient,
    fixture_file: Callable[[str], Path],
    run_jobs: Callable[[], list[uuid.UUID]],
) -> None:
    """The job uses the loads accepted at the start; it does not refuse the later ones."""
    setup_id, parts = enter_reference_case(api, fixture_file, run_jobs)
    ok(api.post(f"/api/v1/setups/{setup_id}/mesh"), 202)
    ok(
        api.put(
            f"/api/v1/setups/{setup_id}/parts/{parts['Housing']}/movement",
            json={"dx_mm": 4.0, "dy_mm": 0.0, "dz_mm": 0.0},
        )
    )
    mesh = _wait_mesh_finished(api, setup_id, run_jobs)
    assert mesh["state"] == "out_of_date", mesh
    assert mesh["failure_detail"] is None
    assert mesh["total_elements"]
    assert "direction of a movement or force" in mesh["out_of_date_reason"]


def test_req_me_025_delete_while_generating_conflict(
    api: TestClient,
    fixture_file: Callable[[str], Path],
    run_jobs: Callable[[], list[uuid.UUID]],
) -> None:
    setup_id, _ = enter_reference_case(api, fixture_file, run_jobs)
    ok(api.post(f"/api/v1/setups/{setup_id}/mesh"), 202)
    response = api.delete(f"/api/v1/setups/{setup_id}/mesh")
    assert response.status_code == 409, response.text


def test_req_me_054_setup_deleted_after_meshing_leaves_no_mesh(
    api: TestClient, meshed: tuple[str, dict[str, str]], storage_dir: Path
) -> None:
    setup_id, _ = meshed
    assert list(storage_dir.rglob("*.mesh.json"))
    assert api.delete(f"/api/v1/setups/{setup_id}").status_code == 204
    assert api.get(f"/api/v1/setups/{setup_id}/mesh").status_code == 404
    assert not [path for path in (storage_dir / "setups").rglob("*") if path.is_file()]


def test_req_me_054_setup_deleted_during_generation_keeps_no_part_of_the_mesh(
    api: TestClient,
    fixture_file: Callable[[str], Path],
    run_jobs: Callable[[], list[uuid.UUID]],
    storage_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The setup is deleted while its parts are being meshed, before the result is stored."""
    from febio_platform.simulation_setup.internal import mesh_job

    setup_id, _ = enter_reference_case(api, fixture_file, run_jobs)
    ok(api.post(f"/api/v1/setups/{setup_id}/mesh"), 202)
    real = mesh_job.mesh_section_to_hex8
    deleted: list[int] = []

    def delete_then_mesh(*args: object) -> object:
        if not deleted:
            deleted.append(api.delete(f"/api/v1/setups/{setup_id}").status_code)
        return real(*args)  # type: ignore[arg-type]

    monkeypatch.setattr(mesh_job, "mesh_section_to_hex8", delete_then_mesh)
    run_jobs()
    assert deleted == [204]
    assert not [path for path in (storage_dir / "setups").rglob("*") if path.is_file()]


def test_req_me_058_simultaneous_starts_create_one_generation(
    api: TestClient,
    fixture_file: Callable[[str], Path],
    run_jobs: Callable[[], list[uuid.UUID]],
) -> None:
    """The second of two simultaneous starts waits for the first and is refused (REQ-ME-026)."""
    setup_id, _ = enter_reference_case(api, fixture_file, run_jobs)
    actor = identity.find_account(TEST_SIGN_IN_NAME).account_id
    start = partial(mesh_service.start_mesh_generation, uuid.UUID(setup_id), actor=actor)
    results = at_the_same_moment(start, start)
    refused = [r for r in results if isinstance(r, Exception)]
    assert len(refused) == 1, results
    response = api.post(f"/api/v1/setups/{setup_id}/mesh")
    assert response.status_code == 409
    assert response.headers["content-type"].startswith("application/problem+json")
    assert response.json()["detail"]
    assert len(run_jobs()) == 1
    assert get_setup(api, setup_id)["mesh"]["state"] == "ready"
