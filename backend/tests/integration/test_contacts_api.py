"""US4 contacts between parts (REQ-SI-060 to REQ-SI-064)."""

import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from febio_platform.core.db import session_scope
from febio_platform.simulation_setup.internal.models import Contact
from tests.integration.geometry_helpers import create_setup, get_setup, upload
from tests.integration.loads_helpers import PROBLEM, part_ids, setup_with_three_parts

pytestmark = pytest.mark.integration


@pytest.fixture
def setup_id(
    api: TestClient, fixture_file: Callable[[str], Path], run_jobs: Callable[[], list[uuid.UUID]]
) -> str:
    return setup_with_three_parts(api, fixture_file, run_jobs)


def contacts_url(setup_id: str) -> str:
    return f"/api/v1/setups/{setup_id}/contacts"


def create(api: TestClient, setup_id: str, a: str, b: str, friction: Any = 0.05) -> Any:
    return api.post(
        contacts_url(setup_id),
        json={"part_a_id": a, "part_b_id": b, "friction_coefficient": friction},
    )


def stored() -> int:
    with session_scope() as s:
        return s.scalar(select(func.count()).select_from(Contact)) or 0


def error_fields(response: Any) -> list[str]:
    assert response.status_code == 422, response.text
    assert response.headers["content-type"].startswith(PROBLEM)
    return sorted(error["field"] for error in response.json()["errors"])


def test_req_si_060_064_create_a_contact_and_see_it_in_the_setup(
    api: TestClient, setup_id: str
) -> None:
    before = get_setup(api, setup_id)
    assert before["contacts"] == []
    housing, seating, ring = part_ids(api, setup_id)

    response = create(api, setup_id, ring, housing, 0.05)
    assert response.status_code == 201
    contact = response.json()
    assert contact == {
        "contact_id": contact["contact_id"],
        "part_a_id": contact["part_a_id"],
        "part_b_id": contact["part_b_id"],
        "friction_coefficient": 0.05,
        "warnings": [],
    }
    assert {contact["part_a_id"], contact["part_b_id"]} == {ring, housing}

    second = create(api, setup_id, seating, ring, 0).json()  # no friction is a valid value
    assert second["friction_coefficient"] == 0

    after = get_setup(api, setup_id)
    assert sorted(after["contacts"], key=lambda c: c["contact_id"]) == sorted(
        [contact, second], key=lambda c: c["contact_id"]
    )
    assert after["updated_at"] > before["updated_at"]


def test_req_si_061_the_same_pair_again_is_refused_in_either_order(
    api: TestClient, setup_id: str
) -> None:
    housing, _, ring = part_ids(api, setup_id)
    assert create(api, setup_id, ring, housing).status_code == 201
    for a, b in ((ring, housing), (housing, ring)):
        refused = create(api, setup_id, a, b, 0.2)
        assert refused.status_code == 409
        assert refused.headers["content-type"].startswith(PROBLEM)
        assert "already" in refused.json()["detail"]
    assert stored() == 1
    assert get_setup(api, setup_id)["contacts"][0]["friction_coefficient"] == 0.05


def test_req_si_061_invalid_contacts_are_not_saved_and_name_the_field(
    api: TestClient, setup_id: str
) -> None:
    housing, seating, _ = part_ids(api, setup_id)
    other_setup = create_setup(api, "Other")
    assert error_fields(create(api, setup_id, housing, housing)) == ["body.part_b_id"]
    assert error_fields(create(api, setup_id, housing, str(uuid.uuid4()))) == ["body.part_b_id"]
    assert error_fields(create(api, setup_id, str(uuid.uuid4()), seating)) == ["body.part_a_id"]
    for friction in (-0.1, "smooth", None):
        assert error_fields(create(api, setup_id, housing, seating, friction)) == [
            "body.friction_coefficient"
        ]
    assert error_fields(api.post(contacts_url(setup_id), json={"part_a_id": housing})) == [
        "body.friction_coefficient",
        "body.part_b_id",
    ]
    # Parts of this setup cannot be joined in another setup.
    assert error_fields(create(api, other_setup, housing, seating)) == [
        "body.part_a_id",
        "body.part_b_id",
    ]
    assert stored() == 0


def test_req_si_062_friction_above_1_is_stored_with_a_warning(
    api: TestClient, setup_id: str
) -> None:
    housing, seating, ring = part_ids(api, setup_id)
    high = create(api, setup_id, housing, ring, 1.5)
    assert high.status_code == 201
    [warning] = high.json()["warnings"]
    assert "unusually high" in warning
    assert create(api, setup_id, seating, ring, 1.0).json()["warnings"] == []

    listed = {
        c["friction_coefficient"]: c["warnings"] for c in get_setup(api, setup_id)["contacts"]
    }
    assert listed == {1.5: [warning], 1.0: []}


def test_req_si_063_change_the_friction_and_remove_the_contact(
    api: TestClient, setup_id: str
) -> None:
    housing, seating, ring = part_ids(api, setup_id)
    contact = create(api, setup_id, ring, housing, 0.05).json()
    keep = create(api, setup_id, ring, seating, 0.05).json()
    url = f"{contacts_url(setup_id)}/{contact['contact_id']}"

    changed = api.patch(url, json={"friction_coefficient": 0.01})
    assert changed.status_code == 200
    assert changed.json() == {**contact, "friction_coefficient": 0.01}
    assert api.patch(url, json={"friction_coefficient": 2}).json()["warnings"] != []
    for body in ({"friction_coefficient": -1}, {}, {"friction_coefficient": 0.1, "x": 1}):
        assert api.patch(url, json=body).status_code == 422
    assert api.patch(url, json={"friction_coefficient": 0.01}).json()["warnings"] == []

    assert api.delete(url).status_code == 204
    assert get_setup(api, setup_id)["contacts"] == [keep]
    assert api.delete(url).status_code == 404
    assert api.patch(url, json={"friction_coefficient": 0.01}).status_code == 404
    assert create(api, setup_id, housing, ring).status_code == 201  # the pair is free again


def test_req_si_063_unknown_setups_and_contacts_are_not_found(
    api: TestClient, setup_id: str
) -> None:
    housing, _, ring = part_ids(api, setup_id)
    contact_id = create(api, setup_id, ring, housing).json()["contact_id"]
    other_setup = create_setup(api, "Other")
    unknown = str(uuid.uuid4())
    assert create(api, unknown, ring, housing).status_code == 404
    for url in (
        f"{contacts_url(unknown)}/{contact_id}",
        f"{contacts_url(setup_id)}/{unknown}",
        f"{contacts_url(other_setup)}/{contact_id}",  # a contact of another setup
    ):
        for response in (api.patch(url, json={"friction_coefficient": 0.3}), api.delete(url)):
            assert response.status_code == 404
            assert response.headers["content-type"].startswith(PROBLEM)
    assert get_setup(api, setup_id)["contacts"][0]["friction_coefficient"] == 0.05


def test_req_si_018_a_new_geometry_removes_the_contacts(
    api: TestClient,
    setup_id: str,
    fixture_file: Callable[[str], Path],
    run_jobs: Callable[[], list[uuid.UUID]],
) -> None:
    housing, _, ring = part_ids(api, setup_id)
    create(api, setup_id, ring, housing)
    assert upload(api, setup_id, fixture_file("assembly.step"), replace=True).status_code == 202
    assert len(get_setup(api, setup_id)["contacts"]) == 1  # kept until the new file is ready
    run_jobs()
    assert get_setup(api, setup_id)["contacts"] == []
    assert stored() == 0


def test_req_si_004_deleting_the_setup_removes_its_contacts(api: TestClient, setup_id: str) -> None:
    housing, _, ring = part_ids(api, setup_id)
    create(api, setup_id, ring, housing)
    assert api.delete(f"/api/v1/setups/{setup_id}").status_code == 204
    assert stored() == 0


def test_req_si_063_changes_are_logged(
    api: TestClient, setup_id: str, log_capture: list[dict[str, object]]
) -> None:
    housing, _, ring = part_ids(api, setup_id)
    contact_id = create(api, setup_id, ring, housing).json()["contact_id"]
    url = f"{contacts_url(setup_id)}/{contact_id}"
    api.patch(url, json={"friction_coefficient": 0.01})
    api.delete(url)
    changes = [
        (entry["change"], entry["setup_id"], entry["contact_id"])
        for entry in log_capture
        if entry.get("event") == "setup_changed" and str(entry.get("change")).startswith("contact")
    ]
    assert changes == [
        ("contact_created", setup_id, contact_id),
        ("contact_updated", setup_id, contact_id),
        ("contact_deleted", setup_id, contact_id),
    ]


@pytest.mark.parametrize("value", ["NaN", "Infinity"])
def test_req_si_061_the_database_refuses_a_friction_that_is_not_finite(
    api: TestClient, setup_id: str, value: str
) -> None:
    a, b, _ = sorted(uuid.UUID(part_id) for part_id in part_ids(api, setup_id))
    with pytest.raises(IntegrityError, match="finite"), session_scope() as s:
        s.add(
            Contact(
                setup_id=uuid.UUID(setup_id),
                part_a_id=a,
                part_b_id=b,
                friction_coefficient=float(value),
            )
        )
