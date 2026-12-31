"""US3 every owner-only operation refuses a non-owner (REQ-OW-025, REQ-OW-060, spec 006).

The operations and their requests come from ``tests/ownership_requests.py``; the contract test
``tests/contract/test_ownership_coverage.py`` makes sure that list is complete (REQ-OW-061).
Anna owns the setup (``owned_setup``) and the material (``owned_material``); Bert sends each
request.
"""

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from httpx import Response

from febio_platform import identity
from febio_platform.geometry.internal.models import Geometry
from tests.integration.conftest import ClientAs
from tests.integration.geometry_helpers import count, get_setup, stored_folders
from tests.ownership_requests import OWNER_ONLY_REQUESTS, OwnerOnlyRequest, fill, owner_only

pytestmark = pytest.mark.integration

PROBLEM = "application/problem+json"
NOT_OWNER = "Only the owner of this setup can change it. Duplicate it to make your own copy."
NOT_MATERIAL_OWNER = (
    "Only the owner of this material can change it. Copy it to make your own version."
)

Log = list[dict[str, object]]


def send(
    client: TestClient,
    request: OwnerOnlyRequest,
    ids: dict[str, str],
    fixture_file: Callable[[str], Path],
    headers: dict[str, str] | None = None,
) -> Response:
    url = request.url(ids)
    if request.upload:
        with fixture_file("assembly.step").open("rb") as handle:
            return client.request(
                request.method,
                url,
                params=request.params,
                headers=headers,
                files={"file": ("assembly.step", handle, "application/octet-stream")},
            )
    return client.request(
        request.method,
        url,
        params=request.params,
        headers=headers,
        json=fill(request.json, ids),
    )


def ids_of(setup: dict[str, Any]) -> dict[str, str]:
    """The placeholders of ``ownership_requests`` for a setup built like ``owned_setup``."""
    first, second, third = (part["part_id"] for part in setup["parts"][:3])
    [contact] = setup["contacts"]
    return {
        "setup_id": setup["setup_id"],
        "part_id": first,
        "other_part_id": second,
        "third_part_id": third,
        "contact_id": contact["contact_id"],
    }


@pytest.mark.parametrize("operation_id", owner_only("setup"))
def test_req_ow_060_every_owner_only_setup_operation_refuses_a_non_owner(
    operation_id: str,
    api: TestClient,
    owned_setup: dict[str, str],
    client_as: ClientAs,
    fixture_file: Callable[[str], Path],
    storage_dir: Path,
    log_capture: Log,
) -> None:
    bert = client_as("bert@example.com", "Bert Example")
    bert_id = str(identity.find_account("bert@example.com").account_id)
    before = get_setup(api, owned_setup["setup_id"])
    files_before = (count(Geometry), stored_folders(storage_dir))
    log_capture.clear()

    response = send(bert, OWNER_ONLY_REQUESTS[operation_id], owned_setup, fixture_file)

    assert response.status_code == 403, response.text
    assert response.headers["content-type"].startswith(PROBLEM)
    assert (response.json()["title"], response.json()["detail"]) == ("Forbidden", NOT_OWNER)
    # SC-002: nothing changed, not even the time of the last change.
    assert get_setup(api, owned_setup["setup_id"]) == before
    # A refused upload stores no file and no geometry (research R2).
    assert (count(Geometry), stored_folders(storage_dir)) == files_before
    # SC-006, REQ-OW-051: exactly one event with IDs only.
    refused = [entry for entry in log_capture if entry["event"] == "ownership_refused"]
    assert refused == [
        {
            "event": "ownership_refused",
            "log_level": "warning",
            "account_id": bert_id,
            "item_kind": "setup",
            "item_id": owned_setup["setup_id"],
        }
    ]
    assert not [entry for entry in log_capture if entry["event"] == "setup_changed"]


@pytest.mark.parametrize("operation_id", owner_only("setup"))
def test_req_ow_060_each_listed_request_is_accepted_for_the_owner(
    operation_id: str,
    api: TestClient,
    owned_setup: dict[str, str],
    fixture_file: Callable[[str], Path],
) -> None:
    """The refusal above is about the owner, not about an invalid request."""
    copy = api.post(f"/api/v1/setups/{owned_setup['setup_id']}/duplicate")
    assert copy.status_code == 201, copy.text

    response = send(api, OWNER_ONLY_REQUESTS[operation_id], ids_of(copy.json()), fixture_file)

    assert response.status_code in {200, 201, 202, 204}, response.text


@pytest.mark.parametrize("operation_id", owner_only("material"))
def test_req_ow_060_every_owner_only_material_operation_refuses_a_non_owner(
    operation_id: str,
    api: TestClient,
    owned_material: dict[str, str],
    client_as: ClientAs,
    fixture_file: Callable[[str], Path],
    log_capture: Log,
) -> None:
    bert = client_as("bert@example.com", "Bert Example")
    bert_id = str(identity.find_account("bert@example.com").account_id)
    url = f"/api/v1/materials/{owned_material['material_id']}"
    before = api.get(url).json()
    log_capture.clear()

    response = send(bert, OWNER_ONLY_REQUESTS[operation_id], owned_material, fixture_file)

    assert response.status_code == 403, response.text
    assert response.headers["content-type"].startswith(PROBLEM)
    assert (response.json()["title"], response.json()["detail"]) == (
        "Forbidden",
        NOT_MATERIAL_OWNER,
    )
    # SC-002: nothing changed, not even the version or the time of the last change.
    assert api.get(url).json() == before
    refused = [entry for entry in log_capture if entry["event"] == "ownership_refused"]
    assert refused == [
        {
            "event": "ownership_refused",
            "log_level": "warning",
            "account_id": bert_id,
            "item_kind": "material",
            "item_id": owned_material["material_id"],
        }
    ]
    assert not [entry for entry in log_capture if entry["event"] == "material_changed"]


@pytest.mark.parametrize("operation_id", owner_only("material"))
def test_req_ow_060_each_listed_material_request_is_accepted_for_the_owner(
    operation_id: str,
    api: TestClient,
    owned_material: dict[str, str],
    fixture_file: Callable[[str], Path],
) -> None:
    """The refusal above is about the owner, not about an invalid request."""
    copy = api.post(f"/api/v1/materials/{owned_material['material_id']}/copy")
    assert copy.status_code == 201, copy.text

    response = send(
        api,
        OWNER_ONLY_REQUESTS[operation_id],
        {"material_id": copy.json()["material_id"]},
        fixture_file,
    )

    assert response.status_code in {200, 204}, response.text
