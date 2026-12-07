"""US2 and US3 ownership of setups (spec 006).

Every operation as a non-owner is in ``test_ownership_enforced.py``; this module covers the
rules around it.
"""

import uuid
from collections.abc import Callable
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import update

from febio_platform.core.db import session_scope
from febio_platform.simulation_setup.internal.models import Setup
from tests.integration.conftest import ClientAs
from tests.integration.geometry_helpers import count, create_setup, get_setup

pytestmark = pytest.mark.integration

PROBLEM = "application/problem+json"


@pytest.mark.parametrize("field", ["owner_id", "owner"])
def test_req_ow_004_owner_field_in_body_is_refused(
    api: TestClient, owned_setup: dict[str, str], client_as: ClientAs, field: str
) -> None:
    someone = str(uuid.uuid4())
    setup_id, part_id = owned_setup["setup_id"], owned_setup["part_id"]
    before = get_setup(api, setup_id)
    setups_before = count(Setup)
    requests = [
        ("POST", "/api/v1/setups", {"name": "Mine", field: someone}),
        ("PATCH", f"/api/v1/setups/{setup_id}", {"name": "Mine", field: someone}),
        ("POST", f"/api/v1/setups/{setup_id}/duplicate", {"name": "Mine", field: someone}),
        ("PATCH", f"/api/v1/setups/{setup_id}/parts/{part_id}", {"name": "x", field: someone}),
    ]
    for method, url, body in requests:
        response = api.request(method, url, json=body)
        assert response.status_code == 422, (method, url, response.text)
        assert response.headers["content-type"].startswith(PROBLEM)

    assert count(Setup) == setups_before
    assert get_setup(api, setup_id) == before


def test_req_ow_022_setup_without_owner_refuses_everyone(
    api: TestClient, fixture_file: Callable[[str], Path]
) -> None:
    setup_id = create_setup(api, "From before spec 006")
    with session_scope() as s:
        s.execute(update(Setup).where(Setup.id == uuid.UUID(setup_id)).values(owner_id=None))

    renamed = api.patch(f"/api/v1/setups/{setup_id}", json={"name": "Taken over"})
    deleted = api.delete(f"/api/v1/setups/{setup_id}")

    assert (renamed.status_code, deleted.status_code) == (403, 403)
    assert get_setup(api, setup_id)["name"] == "From before spec 006"
    # Everyone may still read and duplicate it (REQ-OW-010, REQ-OW-011).
    assert api.post(f"/api/v1/setups/{setup_id}/duplicate").status_code == 201


def test_req_ow_023_missing_setup_part_or_contact_is_404_for_everyone(
    api: TestClient, owned_setup: dict[str, str], client_as: ClientAs
) -> None:
    bert = client_as("bert@example.com", "Bert Example")
    setup_id = owned_setup["setup_id"]
    nowhere = str(uuid.uuid4())
    requests = [
        ("PATCH", f"/api/v1/setups/{nowhere}", {"name": "x"}),
        ("DELETE", f"/api/v1/setups/{nowhere}", None),
        ("PATCH", f"/api/v1/setups/{setup_id}/parts/{nowhere}", {"name": "x"}),
        ("DELETE", f"/api/v1/setups/{setup_id}/parts/{nowhere}/material", None),
        (
            "PUT",
            f"/api/v1/setups/{setup_id}/parts/{nowhere}/force",
            {"fx_n": 1, "fy_n": 0, "fz_n": 0},
        ),
        ("PATCH", f"/api/v1/setups/{setup_id}/contacts/{nowhere}", {"friction_coefficient": 0.1}),
        ("DELETE", f"/api/v1/setups/{setup_id}/contacts/{nowhere}", None),
    ]
    for client in (api, bert):
        for method, url, body in requests:
            response = client.request(method, url, json=body)
            assert response.status_code == 404, (method, url, response.text)
            assert response.headers["content-type"].startswith(PROBLEM)
