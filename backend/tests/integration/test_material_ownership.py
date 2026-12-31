"""US1 only the owner changes a material (spec 006, PR 2, issue #27).

Every owner-only material operation as a non-owner is also in ``test_ownership_enforced.py``;
this module covers the acceptance scenarios 1.1 to 1.6 and the rules around them.
"""

import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update

from febio_platform import identity
from febio_platform.core.db import session_scope
from febio_platform.materials import RUBBER_50_SHORE_A_ID, STEEL_ID
from febio_platform.materials.internal.models import Material
from tests.integration.conftest import (
    TEST_SIGN_IN_NAME,
    ClientAs,
    deactivate_account,
)

pytestmark = pytest.mark.integration

PROBLEM = "application/problem+json"
URL = "/api/v1/materials"
ANNA = "Anna Example"
BERT = "Bert Example"
NOT_OWNER = "Only the owner of this material can change it. Copy it to make your own version."
READ_ONLY = "Predefined materials cannot be changed or deleted. Make a copy and change the copy."

NBR_70: dict[str, Any] = {
    "name": "NBR 70",
    "model": "neo_hooke",
    "density_kg_m3": 1250,
    "parameters": {"c10_mpa": 0.92, "bulk_modulus_mpa": 183.0},
}

Log = list[dict[str, object]]


def _create(client: TestClient, body: dict[str, Any] = NBR_70) -> dict[str, Any]:
    response = client.post(URL, json=body)
    assert response.status_code == 201, response.text
    created: dict[str, Any] = response.json()
    return created


def _get(client: TestClient, material_id: str) -> dict[str, Any]:
    response = client.get(f"{URL}/{material_id}")
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


def _listed(client: TestClient, material_id: str) -> dict[str, Any]:
    [row] = [row for row in client.get(URL).json() if row["material_id"] == material_id]
    return row


def _ownership(body: dict[str, Any]) -> tuple[object, object]:
    return body["owner_display_name"], body["may_change"]


def _count() -> int:
    with session_scope() as s:
        return s.scalar(select(func.count()).select_from(Material)) or 0


def _forbidden(response: Any, detail: str) -> None:
    assert response.status_code == 403, response.text
    assert response.headers["content-type"].startswith(PROBLEM)
    assert (response.json()["title"], response.json()["detail"]) == ("Forbidden", detail)


def _unown(material_id: str) -> None:
    """Make the material look like one from before spec 006 (REQ-OW-006)."""
    with session_scope() as s:
        s.execute(
            update(Material).where(Material.id == uuid.UUID(material_id)).values(owner_id=None)
        )


# Acceptance scenario 1.1


def test_req_ow_001_created_material_belongs_to_creator(api: TestClient) -> None:
    created = _create(api)

    assert _ownership(created) == (ANNA, True)
    assert _ownership(_get(api, created["material_id"])) == (ANNA, True)
    assert _ownership(_listed(api, created["material_id"])) == (ANNA, True)


# Acceptance scenario 1.2


def test_req_ow_010_013_014_non_owner_sees_the_material_and_its_owner(
    api: TestClient, client_as: ClientAs
) -> None:
    bert = client_as("bert@example.com", BERT)
    material_id = _create(api)["material_id"]

    annas_view = _get(api, material_id)
    berts_view = _get(bert, material_id)

    assert {**berts_view, "may_change": True, "last_changed_by_me": True} == annas_view
    assert _ownership(berts_view) == (ANNA, False)
    assert _ownership(_listed(bert, material_id)) == (ANNA, False)


def test_req_ow_013_014_material_fields(api: TestClient, client_as: ClientAs) -> None:
    """Predefined and unowned materials have no owner and may not be changed by anyone."""
    bert = client_as("bert@example.com", BERT)
    unowned = _create(api, {**NBR_70, "name": "From before spec 006"})["material_id"]
    _unown(unowned)

    for client in (api, bert):
        for material_id in (str(STEEL_ID), str(RUBBER_50_SHORE_A_ID), unowned):
            assert _ownership(_get(client, material_id)) == (None, False)
            assert _ownership(_listed(client, material_id)) == (None, False)


# Acceptance scenario 1.3


@pytest.mark.parametrize("source", ["annas", "predefined"])
def test_req_ow_003_copy_of_any_material_belongs_to_copier(
    api: TestClient, client_as: ClientAs, source: str
) -> None:
    bert = client_as("bert@example.com", BERT)
    material_id = _create(api)["material_id"] if source == "annas" else str(STEEL_ID)

    copy = bert.post(f"{URL}/{material_id}/copy")

    assert copy.status_code == 201, copy.text
    assert _ownership(copy.json()) == (BERT, True)
    assert _ownership(_get(api, copy.json()["material_id"])) == (BERT, False)
    # Bert may change his copy (REQ-OW-011).
    edited = bert.put(f"{URL}/{copy.json()['material_id']}", json={**NBR_70, "name": "Mine"})
    assert edited.status_code == 200, edited.text


# Acceptance scenario 1.4


def test_req_ow_012_non_owner_assigns_material_to_own_setup(
    api: TestClient, owned_setup: dict[str, str], client_as: ClientAs
) -> None:
    bert = client_as("bert@example.com", BERT)
    material_id = _create(api)["material_id"]
    copy = bert.post(f"/api/v1/setups/{owned_setup['setup_id']}/duplicate", json={})
    assert copy.status_code == 201, copy.text
    part_id = copy.json()["parts"][1]["part_id"]

    assigned = bert.put(
        f"/api/v1/setups/{copy.json()['setup_id']}/parts/{part_id}/material",
        json={"material_id": material_id},
    )

    assert assigned.status_code == 200, assigned.text
    assert assigned.json()["material"]["name"] == "NBR 70"


def test_req_ow_021_non_owner_cannot_take_over_library_values_on_someone_elses_part(
    api: TestClient, owned_setup: dict[str, str], client_as: ClientAs
) -> None:
    """Edge case (T053): assigning the same material again to Anna's part is a change."""
    bert = client_as("bert@example.com", BERT)
    setup_id, part_id = owned_setup["setup_id"], owned_setup["part_id"]

    response = bert.put(
        f"/api/v1/setups/{setup_id}/parts/{part_id}/material",
        json={"material_id": str(RUBBER_50_SHORE_A_ID)},
    )

    _forbidden(
        response, "Only the owner of this setup can change it. Duplicate it to make your own copy."
    )


# Acceptance scenario 1.5


def test_req_ow_020_non_owner_edit_and_delete_refused_unchanged(
    api: TestClient, client_as: ClientAs, log_capture: Log
) -> None:
    bert = client_as("bert@example.com", BERT)
    bert_id = str(identity.find_account("bert@example.com").account_id)
    material_id = _create(api)["material_id"]
    before = _get(api, material_id)
    log_capture.clear()

    edited = bert.put(f"{URL}/{material_id}", json={**NBR_70, "name": "Taken over"})
    deleted = bert.delete(f"{URL}/{material_id}")

    _forbidden(edited, NOT_OWNER)
    _forbidden(deleted, NOT_OWNER)
    # SC-002: nothing changed, not even the version or the time of the last change.
    assert _get(api, material_id) == before
    # REQ-OW-051: one event per refusal, with IDs only.
    refused = [entry for entry in log_capture if entry["event"] == "ownership_refused"]
    assert refused == 2 * [
        {
            "event": "ownership_refused",
            "log_level": "warning",
            "account_id": bert_id,
            "item_kind": "material",
            "item_id": material_id,
        }
    ]
    assert not [entry for entry in log_capture if entry["event"] == "material_changed"]


def test_req_ow_020_name_check_does_not_reveal_more_than_the_owner_check(
    api: TestClient, client_as: ClientAs
) -> None:
    """A non-owner is refused as such, even with a name that is already taken."""
    bert = client_as("bert@example.com", BERT)
    material_id = _create(api)["material_id"]

    response = bert.put(f"{URL}/{material_id}", json={**NBR_70, "name": "Steel"})

    _forbidden(response, NOT_OWNER)


# Acceptance scenario 1.6


def test_req_ow_005_predefined_material_answers_read_only_for_everyone(
    api: TestClient, client_as: ClientAs
) -> None:
    bert = client_as("bert@example.com", BERT)
    for client in (api, bert):
        for material_id in (STEEL_ID, RUBBER_50_SHORE_A_ID):
            _forbidden(client.put(f"{URL}/{material_id}", json=NBR_70), READ_ONLY)
            _forbidden(client.delete(f"{URL}/{material_id}"), READ_ONLY)


def test_req_ow_022_material_without_owner_refuses_everyone(
    api: TestClient, client_as: ClientAs
) -> None:
    bert = client_as("bert@example.com", BERT)
    material_id = _create(api)["material_id"]
    _unown(material_id)

    for client in (api, bert):
        _forbidden(client.put(f"{URL}/{material_id}", json={**NBR_70, "name": "x"}), NOT_OWNER)
        _forbidden(client.delete(f"{URL}/{material_id}"), NOT_OWNER)
    assert _get(api, material_id)["name"] == "NBR 70"
    # Everyone may still copy it (REQ-OW-011).
    assert bert.post(f"{URL}/{material_id}/copy").status_code == 201


def test_req_ow_023_missing_material_is_404_for_everyone(
    api: TestClient, client_as: ClientAs
) -> None:
    bert = client_as("bert@example.com", BERT)
    nowhere = str(uuid.uuid4())
    for client in (api, bert):
        for response in (
            client.put(f"{URL}/{nowhere}", json=NBR_70),
            client.delete(f"{URL}/{nowhere}"),
        ):
            assert response.status_code == 404, response.text
            assert response.headers["content-type"].startswith(PROBLEM)


def test_req_ow_044_deactivated_owner_keeps_name_and_material_is_read_only(
    api: TestClient, client_as: ClientAs
) -> None:
    bert = client_as("bert@example.com", BERT)
    material_id = _create(api)["material_id"]

    deactivate_account(TEST_SIGN_IN_NAME)

    assert _ownership(_get(bert, material_id)) == (ANNA, False)
    _forbidden(bert.delete(f"{URL}/{material_id}"), NOT_OWNER)


@pytest.mark.parametrize("field", ["owner_id", "owner"])
def test_req_ow_004_owner_field_in_material_input_refused(
    api: TestClient, client_as: ClientAs, field: str
) -> None:
    client_as("bert@example.com", BERT)
    bert_id = str(identity.find_account("bert@example.com").account_id)
    material_id = _create(api)["material_id"]
    before = _get(api, material_id)
    materials_before = _count()

    for response in (
        api.post(URL, json={**NBR_70, "name": "Mine", field: bert_id}),
        api.put(f"{URL}/{material_id}", json={**NBR_70, field: bert_id}),
    ):
        assert response.status_code == 422, response.text
        assert response.headers["content-type"].startswith(PROBLEM)

    assert _count() == materials_before
    assert _get(api, material_id) == before


def test_req_ow_050_no_ids_or_sign_in_names_in_material_responses(
    api: TestClient, client_as: ClientAs
) -> None:
    """SC-004: Bert's responses never contain Anna's sign-in name or account ID."""
    bert = client_as("bert@example.com", BERT)
    anna_id = str(identity.find_account(TEST_SIGN_IN_NAME).account_id)
    material_id = _create(api)["material_id"]

    responses = [
        bert.get(URL),
        bert.get(f"{URL}/{material_id}"),
        bert.put(f"{URL}/{material_id}", json=NBR_70),
        bert.delete(f"{URL}/{material_id}"),
        bert.post(f"{URL}/{material_id}/copy"),
    ]

    for response in responses:
        assert TEST_SIGN_IN_NAME not in response.text
        assert anna_id not in response.text
    assert ANNA in responses[1].text  # the display name is what others see


def test_req_ow_053_material_changed_names_account(api: TestClient, log_capture: Log) -> None:
    anna_id = str(identity.find_account(TEST_SIGN_IN_NAME).account_id)

    material_id = _create(api)["material_id"]
    assert api.put(f"{URL}/{material_id}", json={**NBR_70, "name": "NBR 72"}).status_code == 200
    copy_id = api.post(f"{URL}/{material_id}/copy").json()["material_id"]
    assert api.delete(f"{URL}/{material_id}").status_code == 204

    changed = [entry for entry in log_capture if entry["event"] == "material_changed"]
    assert [(entry["change"], entry["material_id"]) for entry in changed] == [
        ("created", material_id),
        ("updated", material_id),
        ("copied", copy_id),
        ("deleted", material_id),
    ]
    assert {entry["account_id"] for entry in changed} == {anna_id}
