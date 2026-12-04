"""US5 duplicating a setup (REQ-SI-006 to REQ-SI-008; data-model.md, "Duplicate")."""

import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from febio_platform.geometry.internal.models import Geometry
from febio_platform.simulation_setup.internal.models import Setup, SetupPart
from tests.integration.geometry_helpers import (
    count,
    create_setup,
    get_setup,
    stored_folders,
    upload,
)
from tests.integration.reference_helpers import enter_reference_case, inputs_by_part_name, ok

pytestmark = pytest.mark.integration

Files = Callable[[str], Path]
RunJobs = Callable[[], list[uuid.UUID]]
PROBLEM = "application/problem+json"


def duplicate(api: TestClient, setup_id: str, **body: str) -> dict[str, Any]:
    response = api.post(f"/api/v1/setups/{setup_id}/duplicate", json=body or None)
    return ok(response, 201)


def test_req_si_006_the_copy_has_every_input_of_the_original(
    api: TestClient, fixture_file: Files, run_jobs: RunJobs, storage_dir: Path
) -> None:
    original_id, _ = enter_reference_case(api, fixture_file, run_jobs)
    base = f"/api/v1/setups/{original_id}/parts"
    # A force too, so that every kind of input is copied.
    ring = next(p for p in get_setup(api, original_id)["parts"] if p["name"] == "O-Ring")
    ok(api.put(f"{base}/{ring['part_id']}/force", json={"fx_n": 0, "fy_n": -2.5, "fz_n": 0}))
    original = get_setup(api, original_id)

    copy = duplicate(api, original_id)

    assert copy["setup_id"] != original_id
    assert copy["name"] == "O-ring reference copy"
    assert copy == get_setup(api, str(copy["setup_id"]))
    assert copy["geometry"] == original["geometry"]  # the same file, not uploaded again
    assert copy["geometry_import"] is None
    assert inputs_by_part_name(copy) == inputs_by_part_name(original)
    assert copy["readiness"] == {"ready": True, "findings": []}

    # The copy has its own parts and contacts; its contacts point at its own parts.
    copy_parts = {p["part_id"] for p in copy["parts"]}
    assert copy_parts.isdisjoint(p["part_id"] for p in original["parts"])
    for contact in copy["contacts"]:
        assert {contact["part_a_id"], contact["part_b_id"]} <= copy_parts
    assert {c["contact_id"] for c in copy["contacts"]}.isdisjoint(
        c["contact_id"] for c in original["contacts"]
    )
    assert (count(Setup), count(SetupPart), count(Geometry)) == (2, 6, 1)
    assert len(stored_folders(storage_dir)) == 1

    assert get_setup(api, original_id) == original  # the original is untouched
    assert [s["name"] for s in api.get("/api/v1/setups").json()] == [
        "O-ring reference copy",
        "O-ring reference",
    ]


def test_req_si_006_the_copy_can_be_given_a_name(
    api: TestClient, fixture_file: Files, run_jobs: RunJobs
) -> None:
    original_id, _ = enter_reference_case(api, fixture_file, run_jobs)
    assert duplicate(api, original_id, name="  Friction 0.01 ")["name"] == "Friction 0.01"

    for name in ("", "   ", "x" * 101):
        refused = api.post(f"/api/v1/setups/{original_id}/duplicate", json={"name": name})
        assert refused.status_code == 422
        assert refused.headers["content-type"].startswith(PROBLEM)
        assert refused.json()["errors"][0]["field"] == "body.name"
    assert count(Setup) == 2


def test_req_si_006_a_long_name_still_gets_a_default_name_that_fits(api: TestClient) -> None:
    original_id = create_setup(api, "n" * 100)
    copy = duplicate(api, original_id)
    assert len(str(copy["name"])) == 100 and str(copy["name"]).endswith(" copy")


def test_req_si_007_changing_the_copy_leaves_the_original(
    api: TestClient, fixture_file: Files, run_jobs: RunJobs
) -> None:
    """Quickstart Scenario 2: the second friction variant."""
    original_id, _ = enter_reference_case(api, fixture_file, run_jobs, friction=0.05)
    original = get_setup(api, original_id)
    copy = duplicate(api, original_id)
    copy_id = str(copy["setup_id"])

    for contact in copy["contacts"]:
        ok(
            api.patch(
                f"/api/v1/setups/{copy_id}/contacts/{contact['contact_id']}",
                json={"friction_coefficient": 0.01},
            )
        )
    part = get_setup(api, copy_id)["parts"][0]
    ok(api.patch(f"/api/v1/setups/{copy_id}/parts/{part['part_id']}", json={"name": "Renamed"}))
    ok(api.delete(f"/api/v1/setups/{copy_id}/parts/{part['part_id']}/material"))

    changed = get_setup(api, copy_id)
    assert [c["friction_coefficient"] for c in changed["contacts"]] == [0.01, 0.01]
    assert changed["readiness"]["ready"] is False
    assert get_setup(api, original_id) == original
    assert [c["friction_coefficient"] for c in original["contacts"]] == [0.05, 0.05]

    # And the other way round.
    first = original["parts"][0]["part_id"]
    ok(api.delete(f"/api/v1/setups/{original_id}/parts/{first}/movement"))
    assert get_setup(api, copy_id) == changed


def test_req_si_007_deleting_one_leaves_the_other_and_the_last_removes_the_file(
    api: TestClient, fixture_file: Files, run_jobs: RunJobs, storage_dir: Path
) -> None:
    original_id, _ = enter_reference_case(api, fixture_file, run_jobs)
    copy = duplicate(api, original_id)
    copy_id = str(copy["setup_id"])

    assert api.delete(f"/api/v1/setups/{original_id}").status_code == 204
    after = get_setup(api, copy_id)
    assert inputs_by_part_name(after) == inputs_by_part_name(copy)
    preview = api.get(after["geometry"]["preview_url"])
    assert preview.status_code == 200 and preview.content[:4] == b"glTF"
    assert (count(Geometry), len(stored_folders(storage_dir))) == (1, 1)

    assert api.delete(f"/api/v1/setups/{copy_id}").status_code == 204
    assert (count(Geometry), stored_folders(storage_dir)) == (0, [])


def test_req_si_007_a_new_geometry_in_the_copy_leaves_the_original(
    api: TestClient, fixture_file: Files, run_jobs: RunJobs, storage_dir: Path
) -> None:
    original_id, _ = enter_reference_case(api, fixture_file, run_jobs)
    original = get_setup(api, original_id)
    copy_id = str(duplicate(api, original_id)["setup_id"])

    assert upload(api, copy_id, fixture_file("assembly.iges"), replace=True).status_code == 202
    run_jobs()

    assert get_setup(api, copy_id)["geometry"]["format"] == "iges"
    assert get_setup(api, original_id) == original
    assert api.get(original["geometry"]["preview_url"]).status_code == 200
    assert (count(Geometry), len(stored_folders(storage_dir))) == (2, 2)


def test_req_si_008_a_setup_that_is_processing_cannot_be_duplicated(
    api: TestClient, fixture_file: Files, run_jobs: RunJobs
) -> None:
    setup_id = create_setup(api)
    assert upload(api, setup_id, fixture_file("assembly.step")).status_code == 202

    refused = api.post(f"/api/v1/setups/{setup_id}/duplicate")
    assert refused.status_code == 409
    assert refused.headers["content-type"].startswith(PROBLEM)
    assert "still being processed" in refused.json()["detail"]
    assert count(Setup) == 1

    run_jobs()
    assert api.post(f"/api/v1/setups/{setup_id}/duplicate").status_code == 201


def test_req_si_008_replacing_a_geometry_also_blocks_while_it_is_processed(
    api: TestClient, fixture_file: Files, run_jobs: RunJobs
) -> None:
    setup_id, _ = enter_reference_case(api, fixture_file, run_jobs)
    assert upload(api, setup_id, fixture_file("assembly.iges"), replace=True).status_code == 202
    assert api.post(f"/api/v1/setups/{setup_id}/duplicate").status_code == 409


def test_req_si_006_a_setup_without_geometry_gives_a_copy_with_the_name_only(
    api: TestClient,
) -> None:
    setup_id = create_setup(api, "Empty")
    copy = duplicate(api, setup_id)
    assert (copy["name"], copy["geometry"], copy["geometry_import"]) == ("Empty copy", None, None)
    assert copy["parts"] == [] and copy["contacts"] == []


def test_req_si_006_a_failed_upload_is_not_copied(
    api: TestClient, fixture_file: Files, run_jobs: RunJobs, storage_dir: Path
) -> None:
    setup_id = create_setup(api, "Failed")
    assert upload(api, setup_id, fixture_file("open_surfaces.igs")).status_code == 202
    run_jobs()
    assert get_setup(api, setup_id)["geometry_import"]["status"] == "failed"

    copy = duplicate(api, setup_id)
    assert (copy["name"], copy["geometry"], copy["geometry_import"]) == ("Failed copy", None, None)
    # Deleting the copy does not touch the failed upload the original still shows.
    assert api.delete(f"/api/v1/setups/{copy['setup_id']}").status_code == 204
    assert get_setup(api, setup_id)["geometry_import"]["status"] == "failed"
    assert len(stored_folders(storage_dir)) == 1


def test_req_si_006_unknown_setup_is_a_404_problem(api: TestClient) -> None:
    response = api.post(f"/api/v1/setups/{uuid.uuid4()}/duplicate")
    assert response.status_code == 404
    assert response.headers["content-type"].startswith(PROBLEM)
