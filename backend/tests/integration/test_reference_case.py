"""US5 the O-ring reference case, entered through the API only (constitution Principle II).

Spec "Reference Case"; REQ-SI-081, REQ-SI-082, SC-005, SC-008. The reference is the case
the project partner provided: three parts, steel and rubber 50 Shore A, the seating fixed,
the housing moved 4.0 mm in -y, friction 0.05 (variant 0.01).
"""

import uuid
from collections.abc import Callable
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from febio_platform.materials import RUBBER_50_SHORE_A_ID, STEEL_ID
from tests.integration.geometry_helpers import get_setup
from tests.integration.reference_helpers import (
    FIXED,
    MESH_SIZES,
    MOUNTING,
    enter_reference_case,
    ok,
)

pytestmark = pytest.mark.integration

Files = Callable[[str], Path]
RunJobs = Callable[[], list[uuid.UUID]]


@pytest.mark.parametrize("friction", [0.05, 0.01])
def test_req_si_081_the_reference_case_is_stored_as_entered_and_ready(
    api: TestClient, fixture_file: Files, run_jobs: RunJobs, friction: float
) -> None:
    setup_id, ids = enter_reference_case(api, fixture_file, run_jobs, friction)

    setup = get_setup(api, setup_id)
    parts = {part["name"]: part for part in setup["parts"]}
    assert set(parts) == {"Housing", "Seating", "O-Ring"}
    assert {name: part["part_id"] for name, part in parts.items()} == ids

    for name in ("Housing", "Seating"):
        material = parts[name]["material"]
        assert material["name"] == "Steel" and material["model"] == "linear_elastic"
        assert material["parameters"]["youngs_modulus_mpa"] == 210000
        assert material["density_kg_m3"] == 7850
        assert material["source_material_id"] == str(STEEL_ID)
    rubber = parts["O-Ring"]["material"]
    assert rubber["name"] == "Rubber 50 Shore A" and rubber["model"] == "neo_hooke"
    assert rubber["density_kg_m3"] == 1400 and rubber["estimated_from_shore_a"] == 50
    assert rubber["source_material_id"] == str(RUBBER_50_SHORE_A_ID)

    assert parts["Seating"]["fixation"] == FIXED and parts["Seating"]["movement"] is None
    assert parts["Housing"]["movement"] == MOUNTING and parts["Housing"]["fixation"] is None
    assert parts["O-Ring"]["fixation"] is None and parts["O-Ring"]["movement"] is None
    assert [parts[name]["force"] for name in parts] == [None, None, None]
    assert {name: part["held_stiff"] for name, part in parts.items()} == {
        "Housing": True,
        "Seating": True,
        "O-Ring": False,
    }
    assert {name: part["max_mesh_size_mm"] for name, part in parts.items()} == MESH_SIZES

    pairs = {
        frozenset((contact["part_a_id"], contact["part_b_id"])): contact
        for contact in setup["contacts"]
    }
    assert set(pairs) == {
        frozenset((ids["O-Ring"], ids["Housing"])),
        frozenset((ids["O-Ring"], ids["Seating"])),
    }
    for contact in pairs.values():
        assert contact["friction_coefficient"] == friction and contact["warnings"] == []

    assert setup["readiness"] == {"ready": True, "findings": []}
    report = api.get(f"/api/v1/setups/{setup_id}/readiness")
    assert report.status_code == 200
    assert report.json() == {"ready": True, "findings": []}
    [listed] = api.get("/api/v1/setups").json()
    assert listed["ready"] is True


def test_req_si_082_removing_a_material_names_the_part(
    api: TestClient, fixture_file: Files, run_jobs: RunJobs
) -> None:
    setup_id, ids = enter_reference_case(api, fixture_file, run_jobs)
    ok(api.delete(f"/api/v1/setups/{setup_id}/parts/{ids['O-Ring']}/material"))

    report = ok(api.get(f"/api/v1/setups/{setup_id}/readiness"))
    assert report == {
        "ready": False,
        "findings": [
            {
                "code": "material_missing",
                "severity": "blocking",
                "message": "O-Ring has no material.",
                "step": "materials",
                "part_id": ids["O-Ring"],
                "contact_id": None,
            }
        ],
    }
    assert get_setup(api, setup_id)["readiness"] == report  # one report, two ways to read it
    [listed] = api.get("/api/v1/setups").json()
    assert listed["ready"] is False


def test_req_si_080_readiness_of_an_unknown_setup_is_a_404_problem(api: TestClient) -> None:
    response = api.get(f"/api/v1/setups/{uuid.uuid4()}/readiness")
    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/problem+json")


def test_req_si_081_each_missing_condition_is_reported_until_it_is_entered(
    api: TestClient, fixture_file: Files, run_jobs: RunJobs
) -> None:
    """SC-005: every incomplete state on the way names what is missing."""
    setup_id, ids = enter_reference_case(api, fixture_file, run_jobs)
    base = f"/api/v1/setups/{setup_id}"

    def blocking() -> list[str]:
        findings = ok(api.get(f"{base}/readiness"))["findings"]
        return [f["code"] for f in findings if f["severity"] == "blocking"]

    ok(api.delete(f"{base}/parts/{ids['Seating']}/fixation"))
    assert blocking() == ["fixation_missing"]
    ok(api.put(f"{base}/parts/{ids['Seating']}/fixation", json=FIXED))

    ok(api.delete(f"{base}/parts/{ids['Housing']}/movement"))
    assert blocking() == ["drive_missing"]
    ok(api.put(f"{base}/parts/{ids['Housing']}/movement", json=MOUNTING))

    ok(api.put(f"{base}/parts/{ids['O-Ring']}/fixation", json={"x": True, "y": False, "z": False}))
    assert blocking() == ["no_deformable_part"]
    ok(api.delete(f"{base}/parts/{ids['O-Ring']}/fixation"))
    assert blocking() == []
