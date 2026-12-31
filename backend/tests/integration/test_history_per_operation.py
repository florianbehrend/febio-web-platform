"""Each write operation records exactly its declared entry (spec 014, REQ-CH-090, SC-003).

The operations and their entries come from ``tests/ownership_requests.py``;
``tests/contract/test_history_declared.py`` makes sure that none is missing.
"""

import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.integration.conftest import ClientAs
from tests.integration.geometry_helpers import get_setup, upload
from tests.integration.test_ownership_enforced import send
from tests.ownership_requests import OWNER_ONLY_REQUESTS, recording_history

pytestmark = pytest.mark.integration


def entries(api: TestClient, item_id: str, items: str = "setups") -> list[dict[str, Any]]:
    response = api.get(f"/api/v1/{items}/{item_id}/history", params={"limit": 200})
    assert response.status_code == 200, response.text
    found: list[dict[str, Any]] = response.json()["entries"]
    return found


@pytest.mark.parametrize("operation_id", recording_history("setup"))
def test_req_ch_090_every_setup_write_operation_records_exactly_its_declared_entry(
    operation_id: str,
    api: TestClient,
    owned_setup: dict[str, str],
    client_as: ClientAs,
    fixture_file: Callable[[str], Path],
    run_jobs: Callable[[], list[uuid.UUID]],
) -> None:
    request = OWNER_ONLY_REQUESTS[operation_id]
    setup_id = owned_setup["setup_id"]
    if operation_id == "dismissGeometryImport":  # needs a failed upload to change something
        failing = upload(api, setup_id, fixture_file("open_surfaces.igs"), replace=True)
        assert failing.status_code == 202
        run_jobs()
    before = entries(api, setup_id)
    version = get_setup(api, setup_id)["version"]

    bert = client_as("bert@example.com", "Bert Example")
    assert send(bert, request, owned_setup, fixture_file).status_code == 403
    assert entries(api, setup_id) == before

    changed = send(api, request, owned_setup, fixture_file)
    assert changed.is_success, changed.text
    after = entries(api, setup_id)
    assert after[1:] == before
    assert (after[0]["version"], after[0]["source"]) == (version + 1, "request")
    assert after[0]["changed_by"] == "Anna Example"
    assert {change["field"] for change in after[0]["changes"]} == request.history
    assert get_setup(api, setup_id)["version"] == version + 1

    if request.always_records:
        run_jobs()  # an upload is refused while the one before it is processed
        after = entries(api, setup_id)
        assert send(api, request, owned_setup, fixture_file).is_success
        again = entries(api, setup_id)
        assert again[1:] == after
        assert {change["field"] for change in again[0]["changes"]} == request.history
    else:
        # Accepted, or refused because the contact exists or is gone; never a server error.
        assert send(api, request, owned_setup, fixture_file).status_code < 500
        assert entries(api, setup_id) == after


@pytest.mark.parametrize("operation_id", recording_history("material"))
def test_req_ch_090_every_material_write_operation_records_exactly_its_declared_entry(
    operation_id: str,
    api: TestClient,
    owned_material: dict[str, str],
    client_as: ClientAs,
    fixture_file: Callable[[str], Path],
) -> None:
    request = OWNER_ONLY_REQUESTS[operation_id]
    material_id = owned_material["material_id"]
    before = entries(api, material_id, "materials")

    bert = client_as("bert@example.com", "Bert Example")
    assert send(bert, request, owned_material, fixture_file).status_code == 403
    assert entries(api, material_id, "materials") == before

    changed = send(api, request, owned_material, fixture_file)
    assert changed.is_success, changed.text
    after = entries(api, material_id, "materials")
    assert after[1:] == before
    assert (after[0]["version"], after[0]["source"]) == (2, "request")
    assert after[0]["changed_by"] == "Anna Example"
    assert {change["field"] for change in after[0]["changes"]} == request.history

    assert send(api, request, owned_material, fixture_file).is_success  # the same values again
    assert entries(api, material_id, "materials") == after
