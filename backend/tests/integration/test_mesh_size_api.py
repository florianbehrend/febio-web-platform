"""US6 maximum mesh size per part (REQ-SI-070 to REQ-SI-072)."""

import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import update
from sqlalchemy.exc import IntegrityError

from febio_platform.core.db import session_scope
from febio_platform.simulation_setup.internal.models import SetupPart
from tests.integration.geometry_helpers import get_setup
from tests.integration.loads_helpers import PROBLEM, part, part_ids, setup_with_three_parts

pytestmark = pytest.mark.integration

FIELD = "body.max_mesh_size_mm"


@pytest.fixture
def setup_id(
    api: TestClient, fixture_file: Callable[[str], Path], run_jobs: Callable[[], list[uuid.UUID]]
) -> str:
    return setup_with_three_parts(api, fixture_file, run_jobs)


def _set(api: TestClient, setup_id: str, part_id: str, **change: Any) -> Any:
    return api.patch(f"/api/v1/setups/{setup_id}/parts/{part_id}", json=change)


def test_req_si_070_every_part_has_a_default_from_its_dimensions(
    api: TestClient, setup_id: str
) -> None:
    sizes = [p["max_mesh_size_mm"] for p in get_setup(api, setup_id)["parts"]]
    assert sizes == pytest.approx([0.45, 0.4, 0.15])  # research R14: the O-ring gets 0.15


def test_req_si_071_a_mesh_size_is_stored_and_returned(api: TestClient, setup_id: str) -> None:
    before = get_setup(api, setup_id)
    ring = before["parts"][2]
    response = _set(api, setup_id, ring["part_id"], max_mesh_size_mm=0.5)
    assert response.status_code == 200, response.text
    assert response.json() == {**ring, "max_mesh_size_mm": 0.5}

    after = get_setup(api, setup_id)
    assert [p["max_mesh_size_mm"] for p in after["parts"]] == pytest.approx([0.45, 0.4, 0.5])
    assert after["updated_at"] > before["updated_at"]

    whole_number = _set(api, setup_id, ring["part_id"], max_mesh_size_mm=1)
    assert whole_number.status_code == 200 and whole_number.json()["max_mesh_size_mm"] == 1.0


@pytest.mark.parametrize(
    "literal", ["0", "-1", "1e-9", "0.0099", '"0.5"', '"fine"', "true", "null", "1e400"]
)
def test_req_si_072_values_that_are_no_number_from_the_minimum_up_are_refused(
    api: TestClient, setup_id: str, literal: str
) -> None:
    """``literal`` is the JSON text of the value: negative, too small, text, a boolean, ..."""
    ring = part_ids(api, setup_id)[2]
    response = api.patch(
        f"/api/v1/setups/{setup_id}/parts/{ring}",
        content=f'{{"max_mesh_size_mm": {literal}}}',
        headers={"Content-Type": "application/json"},
    )
    assert response.status_code == 422, response.text
    assert response.headers["content-type"].startswith(PROBLEM)
    errors = response.json()["errors"]
    assert errors and all(error["message"] for error in errors)
    # ``null`` is "no value given", reported for the whole body.
    assert errors[0]["field"] == ("body" if literal == "null" else FIELD)
    assert part(api, setup_id, ring)["max_mesh_size_mm"] == pytest.approx(0.15)


def test_req_si_072_larger_than_the_largest_dimension_is_refused_with_the_limit(
    api: TestClient, setup_id: str
) -> None:
    ring = get_setup(api, setup_id)["parts"][2]
    largest = max(ring["dimensions_mm"].values())
    assert largest == pytest.approx(17.9, abs=0.01)

    response = _set(api, setup_id, ring["part_id"], max_mesh_size_mm=largest + 0.01)
    assert response.status_code == 422
    assert response.headers["content-type"].startswith(PROBLEM)
    [error] = response.json()["errors"]
    assert error["field"] == FIELD
    assert "17.9 mm" in error["message"] and "largest dimension" in error["message"]
    assert part(api, setup_id, ring["part_id"])["max_mesh_size_mm"] == pytest.approx(0.15)

    at_the_limit = _set(api, setup_id, ring["part_id"], max_mesh_size_mm=largest)
    assert at_the_limit.status_code == 200, at_the_limit.text
    assert at_the_limit.json()["max_mesh_size_mm"] == largest


def test_req_si_072_the_smallest_size_allowed_is_stored(api: TestClient, setup_id: str) -> None:
    ring = part_ids(api, setup_id)[2]
    response = _set(api, setup_id, ring, max_mesh_size_mm=0.01)
    assert response.status_code == 200, response.text
    assert part(api, setup_id, ring)["max_mesh_size_mm"] == 0.01


def test_req_si_071_name_and_mesh_size_in_one_request(api: TestClient, setup_id: str) -> None:
    ring = part_ids(api, setup_id)[2]
    response = _set(api, setup_id, ring, name="O-Ring", max_mesh_size_mm=0.1)
    assert response.status_code == 200, response.text
    assert (response.json()["name"], response.json()["max_mesh_size_mm"]) == ("O-Ring", 0.1)

    # Nothing is stored when one of the two is refused.
    refused = _set(api, setup_id, ring, name="Ring", max_mesh_size_mm=500)
    assert refused.status_code == 422
    stored = part(api, setup_id, ring)
    assert (stored["name"], stored["max_mesh_size_mm"]) == ("O-Ring", 0.1)


def test_req_si_071_unknown_setup_or_part_is_a_404_problem(api: TestClient, setup_id: str) -> None:
    ring = part_ids(api, setup_id)[2]
    for url in (
        f"/api/v1/setups/{uuid.uuid4()}/parts/{ring}",
        f"/api/v1/setups/{setup_id}/parts/{uuid.uuid4()}",
    ):
        response = api.patch(url, json={"max_mesh_size_mm": 0.5})
        assert response.status_code == 404
        assert response.headers["content-type"].startswith(PROBLEM)


@pytest.mark.parametrize("value", ["NaN", "Infinity"])
def test_req_si_072_the_database_refuses_a_mesh_size_that_is_not_finite(
    api: TestClient, setup_id: str, value: str
) -> None:
    ring = uuid.UUID(part_ids(api, setup_id)[2])
    with pytest.raises(IntegrityError, match="finite"), session_scope() as s:
        s.execute(
            update(SetupPart).where(SetupPart.id == ring).values(max_mesh_size_mm=float(value))
        )


@pytest.mark.parametrize("value", [0.0, 1e-9, 0.0099])
def test_req_si_072_the_database_refuses_a_mesh_size_below_the_minimum(
    api: TestClient, setup_id: str, value: float
) -> None:
    ring = uuid.UUID(part_ids(api, setup_id)[2])
    with pytest.raises(IntegrityError, match="minimum"), session_scope() as s:
        s.execute(update(SetupPart).where(SetupPart.id == ring).values(max_mesh_size_mm=value))
