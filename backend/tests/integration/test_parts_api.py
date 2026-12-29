"""US1 renaming parts (REQ-SI-022, REQ-SI-023)."""

import uuid
from collections.abc import Callable
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tests.integration.geometry_helpers import create_setup, get_setup, upload

pytestmark = pytest.mark.integration


@pytest.fixture
def setup_id(
    api: TestClient, fixture_file: Callable[[str], Path], run_jobs: Callable[[], list[uuid.UUID]]
) -> str:
    created = create_setup(api)
    assert upload(api, created, fixture_file("assembly.step")).status_code == 202
    run_jobs()
    run_jobs()  # geometry_revolution_analysis submitted after take-over (REQ-ME-016)
    return created


def _rename(api: TestClient, setup_id: str, part_id: str, name: object) -> object:
    return api.patch(f"/api/v1/setups/{setup_id}/parts/{part_id}", json={"name": name})


def test_req_si_022_rename_is_stored_and_returned(api: TestClient, setup_id: str) -> None:
    before = get_setup(api, setup_id)
    part = before["parts"][2]
    response = api.patch(
        f"/api/v1/setups/{setup_id}/parts/{part['part_id']}", json={"name": "  O-Ring "}
    )
    assert response.status_code == 200
    assert response.json() == {**part, "name": "O-Ring"}

    after = get_setup(api, setup_id)
    assert [p["name"] for p in after["parts"]] == ["Assembly", "Assembly.2", "O-Ring"]
    assert after["parts"][2]["source_name"] == "Assembly.3"  # the name from the file stays
    assert after["updated_at"] > before["updated_at"]


@pytest.mark.parametrize("name", ["", "   ", "x" * 101, "assembly.2", "ASSEMBLY"])
def test_req_si_023_invalid_or_taken_names_are_refused_with_a_reason(
    api: TestClient, setup_id: str, name: str
) -> None:
    part = get_setup(api, setup_id)["parts"][2]
    response = api.patch(f"/api/v1/setups/{setup_id}/parts/{part['part_id']}", json={"name": name})
    assert response.status_code == 422
    assert response.headers["content-type"].startswith("application/problem+json")
    (error,) = response.json()["errors"]
    assert error["field"] == "body.name" and error["message"]
    assert get_setup(api, setup_id)["parts"][2]["name"] == "Assembly.3"


def test_req_si_023_a_part_may_keep_its_name_in_another_letter_case(
    api: TestClient, setup_id: str
) -> None:
    part = get_setup(api, setup_id)["parts"][0]
    response = api.patch(
        f"/api/v1/setups/{setup_id}/parts/{part['part_id']}", json={"name": "ASSEMBLY"}
    )
    assert response.status_code == 200
    assert response.json()["name"] == "ASSEMBLY"


def test_req_si_023_body_without_a_change_or_with_unknown_fields(
    api: TestClient, setup_id: str
) -> None:
    part = get_setup(api, setup_id)["parts"][0]
    url = f"/api/v1/setups/{setup_id}/parts/{part['part_id']}"
    assert api.patch(url, json={}).status_code == 422
    assert api.patch(url, json={"name": "ok", "colour": "red"}).status_code == 422


def test_req_si_022_part_of_another_setup_is_not_found(api: TestClient, setup_id: str) -> None:
    part_id = get_setup(api, setup_id)["parts"][0]["part_id"]
    other = create_setup(api, "Other")
    for url in (
        f"/api/v1/setups/{other}/parts/{part_id}",
        f"/api/v1/setups/{setup_id}/parts/{uuid.uuid4()}",
        f"/api/v1/setups/{uuid.uuid4()}/parts/{part_id}",
    ):
        response = api.patch(url, json={"name": "New name"})
        assert response.status_code == 404
        assert response.headers["content-type"].startswith("application/problem+json")
    assert get_setup(api, setup_id)["parts"][0]["name"] == "Assembly"
