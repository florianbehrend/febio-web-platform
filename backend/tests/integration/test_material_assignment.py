"""US2 assigning materials to parts (REQ-SI-038, REQ-SI-039, REQ-SI-045 to REQ-SI-049)."""

import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from febio_platform.materials import RUBBER_50_SHORE_A_ID, STEEL_ID
from tests.integration.geometry_helpers import create_setup, get_setup, upload

pytestmark = pytest.mark.integration

PROBLEM = "application/problem+json"
NBR: dict[str, Any] = {
    "name": "NBR 70",
    "model": "neo_hooke",
    "density_kg_m3": 1250,
    "parameters": {"c10_mpa": 0.92, "bulk_modulus_mpa": 183.0},
    "estimated_from_shore_a": 70,
}
STEEL_COPY = {
    "name": "Steel",
    "model": "linear_elastic",
    "density_kg_m3": 7850,
    "parameters": {"youngs_modulus_mpa": 210000, "poissons_ratio": 0.3},
    "estimated_from_shore_a": None,
    "source_material_id": str(STEEL_ID),
    "library_state": "current",
}


@pytest.fixture
def setup_id(
    api: TestClient, fixture_file: Callable[[str], Path], run_jobs: Callable[[], list[uuid.UUID]]
) -> str:
    created = create_setup(api)
    assert upload(api, created, fixture_file("assembly.step")).status_code == 202
    run_jobs()
    run_jobs()  # geometry_revolution_analysis submitted after take-over (REQ-ME-016)
    return created


def part_ids(api: TestClient, setup_id: str) -> list[str]:
    return [part["part_id"] for part in get_setup(api, setup_id)["parts"]]


def material_url(setup_id: str, part_id: str) -> str:
    return f"/api/v1/setups/{setup_id}/parts/{part_id}/material"


def assign(api: TestClient, setup_id: str, part_id: str, material_id: object) -> Any:
    return api.put(material_url(setup_id, part_id), json={"material_id": str(material_id)})


def materials_of(api: TestClient, setup_id: str) -> list[Any]:
    return [part["material"] for part in get_setup(api, setup_id)["parts"]]


def create_material(api: TestClient, body: dict[str, Any] = NBR) -> str:
    response = api.post("/api/v1/materials", json=body)
    assert response.status_code == 201, response.text
    material_id: str = response.json()["material_id"]
    return material_id


def test_req_si_047_parts_start_without_a_material(api: TestClient, setup_id: str) -> None:
    assert materials_of(api, setup_id) == [None, None, None]


def test_req_si_045_048_assigning_stores_a_copy_of_the_library_values(
    api: TestClient, setup_id: str
) -> None:
    before = get_setup(api, setup_id)
    first, second, third = (part["part_id"] for part in before["parts"])

    response = assign(api, setup_id, first, STEEL_ID)
    assert response.status_code == 200
    assert response.json() == {**before["parts"][0], "material": STEEL_COPY}

    nbr = create_material(api)
    assert assign(api, setup_id, second, STEEL_ID).status_code == 200
    assert assign(api, setup_id, third, nbr).status_code == 200

    after = get_setup(api, setup_id)
    assert [part["material"] for part in after["parts"]] == [
        STEEL_COPY,
        STEEL_COPY,
        {**NBR, "source_material_id": nbr, "library_state": "current"},
    ]
    assert after["updated_at"] > before["updated_at"]


def test_req_si_045_assigning_another_material_replaces_the_first(
    api: TestClient, setup_id: str
) -> None:
    part = part_ids(api, setup_id)[0]
    assign(api, setup_id, part, STEEL_ID)
    response = assign(api, setup_id, part, RUBBER_50_SHORE_A_ID)
    assert response.status_code == 200
    material = response.json()["material"]
    assert (material["name"], material["model"]) == ("Rubber 50 Shore A", "neo_hooke")
    assert material["estimated_from_shore_a"] == 50
    assert material["source_material_id"] == str(RUBBER_50_SHORE_A_ID)
    assert materials_of(api, setup_id) == [material, None, None]


def test_req_si_046_removing_the_material(api: TestClient, setup_id: str) -> None:
    part = part_ids(api, setup_id)[1]
    assign(api, setup_id, part, STEEL_ID)
    response = api.delete(material_url(setup_id, part))
    assert response.status_code == 200
    assert response.json()["material"] is None
    assert materials_of(api, setup_id) == [None, None, None]
    assert api.delete(material_url(setup_id, part)).status_code == 200  # nothing to remove is fine


def test_req_si_038_039_editing_the_library_material_leaves_the_copy(
    api: TestClient, setup_id: str
) -> None:
    part = part_ids(api, setup_id)[2]
    nbr = create_material(api)
    assign(api, setup_id, part, nbr)

    edited = {
        **NBR,
        "name": "NBR 70, new batch",
        "parameters": {"c10_mpa": 1.1, "bulk_modulus_mpa": 219},
    }
    assert api.put(f"/api/v1/materials/{nbr}", json=edited).status_code == 200

    assert materials_of(api, setup_id)[2] == {
        **NBR,
        "source_material_id": nbr,
        "library_state": "changed",
    }


def test_req_si_049_assigning_the_same_material_again_takes_the_current_values(
    api: TestClient, setup_id: str
) -> None:
    part = part_ids(api, setup_id)[2]
    nbr = create_material(api)
    assign(api, setup_id, part, nbr)
    edited = {**NBR, "parameters": {"c10_mpa": 1.1, "bulk_modulus_mpa": 219.0}}
    api.put(f"/api/v1/materials/{nbr}", json=edited)

    response = assign(api, setup_id, part, nbr)
    assert response.status_code == 200
    assert response.json()["material"] == {
        **edited,
        "source_material_id": nbr,
        "library_state": "current",
    }
    assert materials_of(api, setup_id)[2]["library_state"] == "current"


def test_req_si_038_039_deleting_the_library_material_leaves_the_copy(
    api: TestClient, setup_id: str
) -> None:
    first, _, third = part_ids(api, setup_id)
    nbr = create_material(api)
    assign(api, setup_id, first, STEEL_ID)
    assign(api, setup_id, third, nbr)
    assert api.delete(f"/api/v1/materials/{nbr}").status_code == 204

    assert materials_of(api, setup_id) == [
        STEEL_COPY,
        None,
        {**NBR, "source_material_id": nbr, "library_state": "deleted"},
    ]
    # A new material with the same name is another material: the copy stays "deleted".
    create_material(api)
    assert materials_of(api, setup_id)[2]["library_state"] == "deleted"


def test_req_si_045_an_unknown_material_is_refused_at_the_field(
    api: TestClient, setup_id: str
) -> None:
    part = part_ids(api, setup_id)[0]
    assign(api, setup_id, part, STEEL_ID)
    for body in ({"material_id": str(uuid.uuid4())}, {"material_id": "steel"}, {}):
        response = api.put(material_url(setup_id, part), json=body)
        assert response.status_code == 422
        assert response.headers["content-type"].startswith(PROBLEM)
        assert [error["field"] for error in response.json()["errors"]] == ["body.material_id"]
    extra = api.put(material_url(setup_id, part), json={"material_id": str(STEEL_ID), "x": 1})
    assert [error["field"] for error in extra.json()["errors"]] == ["body.x"]
    assert materials_of(api, setup_id)[0] == STEEL_COPY


def test_req_si_045_unknown_setups_and_parts_are_not_found(api: TestClient, setup_id: str) -> None:
    part = part_ids(api, setup_id)[0]
    other_setup = create_setup(api, "Other")
    for url in (
        material_url(str(uuid.uuid4()), part),
        material_url(setup_id, str(uuid.uuid4())),
        material_url(other_setup, part),  # a part of another setup
    ):
        assert api.put(url, json={"material_id": str(STEEL_ID)}).status_code == 404
        assert api.delete(url).status_code == 404
    assert materials_of(api, setup_id) == [None, None, None]


def test_req_si_045_an_unknown_setup_or_part_is_reported_before_an_unknown_material(
    api: TestClient, setup_id: str
) -> None:
    part = part_ids(api, setup_id)[0]
    for url in (material_url(str(uuid.uuid4()), part), material_url(setup_id, str(uuid.uuid4()))):
        assert api.put(url, json={"material_id": str(uuid.uuid4())}).status_code == 404


def test_req_si_045_the_material_is_read_before_the_setup_is_locked(
    api: TestClient, setup_id: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """One database connection per request: no second session while the setup row is locked."""
    from febio_platform import materials
    from febio_platform.core import db

    open_sessions = 0
    seen: list[int] = []
    real_scope = db.session_scope

    @contextmanager
    def counting_scope() -> Iterator[Any]:
        nonlocal open_sessions
        open_sessions += 1
        seen.append(open_sessions)
        try:
            with real_scope() as session:
                yield session
        finally:
            open_sessions -= 1

    for module in (
        "febio_platform.materials.internal.service",
        "febio_platform.simulation_setup.internal.service",
    ):
        monkeypatch.setattr(f"{module}.session_scope", counting_scope)
    part = part_ids(api, setup_id)[0]
    seen.clear()
    assert assign(api, setup_id, part, materials.STEEL_ID).status_code == 200
    assert seen and max(seen) == 1


def test_req_si_018_a_new_geometry_removes_the_assignments(
    api: TestClient,
    setup_id: str,
    fixture_file: Callable[[str], Path],
    run_jobs: Callable[[], list[uuid.UUID]],
) -> None:
    for part in part_ids(api, setup_id):
        assign(api, setup_id, part, STEEL_ID)
    assert upload(api, setup_id, fixture_file("assembly.step"), replace=True).status_code == 202
    assert materials_of(api, setup_id) == [STEEL_COPY] * 3  # kept until the new file is ready
    run_jobs()
    assert materials_of(api, setup_id) == [None, None, None]


def test_req_si_045_assignments_are_logged(
    api: TestClient, setup_id: str, log_capture: list[dict[str, object]]
) -> None:
    part = part_ids(api, setup_id)[0]
    assign(api, setup_id, part, STEEL_ID)
    api.delete(material_url(setup_id, part))
    events = [
        (entry["change"], entry["setup_id"], entry["part_id"])
        for entry in log_capture
        if entry.get("event") == "setup_changed" and "material" in str(entry.get("change"))
    ]
    assert events == [
        ("material_assigned", setup_id, part),
        ("material_removed", setup_id, part),
    ]
