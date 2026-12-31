"""US1 setups through the API (REQ-SI-001 to REQ-SI-004, REQ-SI-009)."""

import time
import uuid
from collections.abc import Callable
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from febio_platform.geometry.internal.models import Geometry, GeometryBody
from febio_platform.simulation_setup.internal.models import Setup, SetupPart
from tests.integration.geometry_helpers import (
    count,
    create_setup,
    get_setup,
    job_status,
    stored_folders,
    upload,
)

pytestmark = pytest.mark.integration

PROBLEM = "application/problem+json"


def test_req_si_001_create_returns_an_empty_setup(api: TestClient) -> None:
    response = api.post("/api/v1/setups", json={"name": "  O-ring seal  "})
    assert response.status_code == 201
    body = response.json()
    assert body["name"] == "O-ring seal"
    assert body["geometry"] is None and body["geometry_import"] is None
    assert body["parts"] == [] and body["contacts"] == []
    assert body["readiness"]["ready"] is False
    assert [f["code"] for f in body["readiness"]["findings"]] == ["geometry_missing"]
    assert body["readiness"]["findings"][0]["step"] == "geometry"
    assert get_setup(api, body["setup_id"]) == body


def test_req_si_002_list_shows_newest_change_first(api: TestClient) -> None:
    first = create_setup(api, "First")
    time.sleep(0.02)
    second = create_setup(api, "Second")
    listed = api.get("/api/v1/setups").json()
    assert [row["setup_id"] for row in listed] == [second, first]
    assert listed[0] == {
        "setup_id": second,
        "name": "Second",
        "ready": False,
        "part_count": 0,
        "geometry_filename": None,
        "created_at": listed[0]["created_at"],
        "updated_at": listed[0]["updated_at"],
        # Spec 011 (REQ-GR-050).
        "version": 1,
        "last_changed_by": "Anna Example",
        "last_changed_at": listed[0]["last_changed_at"],
        # Spec 006 (REQ-OW-013, REQ-OW-014): the creator owns the setup.
        "owner_display_name": "Anna Example",
        "owner_is_active": True,  # REQ-AD-036
        "owned_by_me": True,
        "may_change": True,
        "may_delete": True,
        "may_share": True,
        "shared_with": [],  # REQ-GR-060
    }

    time.sleep(0.02)
    renamed = api.patch(f"/api/v1/setups/{first}", json={"name": "First, renamed"})
    assert renamed.status_code == 200
    assert renamed.json()["name"] == "First, renamed"
    assert renamed.json()["updated_at"] > renamed.json()["created_at"]
    assert [row["setup_id"] for row in api.get("/api/v1/setups").json()] == [first, second]


def test_req_si_002_delete_removes_the_setup(api: TestClient) -> None:
    setup_id = create_setup(api)
    assert api.delete(f"/api/v1/setups/{setup_id}").status_code == 204
    assert api.get(f"/api/v1/setups/{setup_id}").status_code == 404
    assert api.get("/api/v1/setups").json() == []


@pytest.mark.parametrize("name", ["", "   ", "x" * 101])
def test_req_si_003_invalid_names_are_refused_at_the_field(api: TestClient, name: str) -> None:
    setup_id = create_setup(api)
    for response in (
        api.post("/api/v1/setups", json={"name": name}),
        api.patch(f"/api/v1/setups/{setup_id}", json={"name": name}),
    ):
        assert response.status_code == 422
        assert response.headers["content-type"].startswith(PROBLEM)
        assert [error["field"] for error in response.json()["errors"]] == ["body.name"]
    assert get_setup(api, setup_id)["name"] == "O-ring seal"


def test_req_si_003_name_of_100_characters_and_unknown_fields(api: TestClient) -> None:
    assert api.post("/api/v1/setups", json={"name": "x" * 100}).status_code == 201
    assert api.post("/api/v1/setups", json={"name": "ok", "owner": "me"}).status_code == 422
    assert api.post("/api/v1/setups", json={}).status_code == 422


def test_req_si_002_unknown_setup_is_a_404_problem(api: TestClient) -> None:
    unknown = uuid.uuid4()
    for response in (
        api.get(f"/api/v1/setups/{unknown}"),
        api.patch(f"/api/v1/setups/{unknown}", json={"name": "x"}),
        api.delete(f"/api/v1/setups/{unknown}"),
    ):
        assert response.status_code == 404
        assert response.headers["content-type"].startswith(PROBLEM)
        assert str(unknown) in response.json()["detail"]
    assert api.get("/api/v1/setups/not-a-uuid").status_code == 422


def test_req_si_004_delete_removes_parts_geometry_and_files(
    api: TestClient,
    storage_dir: Path,
    fixture_file: Callable[[str], Path],
    run_jobs: Callable[[], list[uuid.UUID]],
) -> None:
    setup_id = create_setup(api)
    assert upload(api, setup_id, fixture_file("assembly.step")).status_code == 202
    run_jobs()
    assert count(SetupPart) == 3 and count(Geometry) == 1 and count(GeometryBody) == 3
    assert len(stored_folders(storage_dir)) == 1

    assert api.delete(f"/api/v1/setups/{setup_id}").status_code == 204
    assert count(Setup) == count(SetupPart) == count(Geometry) == count(GeometryBody) == 0
    assert stored_folders(storage_dir) == []


def test_req_si_009_delete_during_import_leaves_nothing_behind(
    api: TestClient,
    storage_dir: Path,
    fixture_file: Callable[[str], Path],
    run_jobs: Callable[[], list[uuid.UUID]],
    log_capture: list[dict[str, object]],
) -> None:
    setup_id = create_setup(api)
    assert upload(api, setup_id, fixture_file("assembly.step")).status_code == 202

    started = time.monotonic()
    assert api.delete(f"/api/v1/setups/{setup_id}").status_code == 204
    assert time.monotonic() - started < 2.0  # does not wait for the import
    assert count(Geometry) == 0
    assert stored_folders(storage_dir) == []

    (job_id,) = run_jobs()  # the import that was still queued now runs
    assert job_status(job_id) == "succeeded"
    assert count(Geometry) == count(SetupPart) == 0
    assert stored_folders(storage_dir) == []
    discarded = [e for e in log_capture if e.get("event") == "geometry_import_discarded"]
    assert [e["reason"] for e in discarded] == ["geometry_deleted"]
