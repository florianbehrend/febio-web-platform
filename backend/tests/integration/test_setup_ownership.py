"""US2 and US3 ownership of setups (spec 006).

Every operation as a non-owner is in ``test_ownership_enforced.py``; this module covers the
rules around it.
"""

import threading
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import update

from febio_platform import identity, simulation_setup
from febio_platform.core.db import session_scope
from febio_platform.core.http_preconditions import NO_VERSION_CHECK
from febio_platform.core.ownership import SingleItem
from febio_platform.simulation_setup.internal import repository as repo
from febio_platform.simulation_setup.internal import service
from febio_platform.simulation_setup.internal.errors import NotSetupOwner
from febio_platform.simulation_setup.internal.models import Setup
from febio_platform.simulation_setup.schemas import Fixation
from tests.integration.conftest import (
    TEST_SIGN_IN_NAME,
    ClientAs,
    deactivate_account,
)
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


ANNA = "Anna Example"
BERT = "Bert Example"


def _listed(client: TestClient, setup_id: str) -> dict[str, Any]:
    [row] = [row for row in client.get("/api/v1/setups").json() if row["setup_id"] == setup_id]
    return row


def _ownership(body: dict[str, Any]) -> tuple[object, object]:
    return body["owner_display_name"], body["may_change"]


def test_req_ow_002_created_setup_belongs_to_creator(api: TestClient) -> None:
    created = api.post("/api/v1/setups", json={"name": "Mine"})

    assert created.status_code == 201
    assert _ownership(created.json()) == (ANNA, True)
    assert _ownership(_listed(api, created.json()["setup_id"])) == (ANNA, True)


def test_req_ow_003_duplicate_of_someone_elses_setup_belongs_to_duplicator(
    api: TestClient, owned_setup: dict[str, str], client_as: ClientAs
) -> None:
    bert = client_as("bert@example.com", BERT)

    copy = bert.post(f"/api/v1/setups/{owned_setup['setup_id']}/duplicate")

    assert copy.status_code == 201
    assert _ownership(copy.json()) == (BERT, True)
    assert _ownership(get_setup(api, copy.json()["setup_id"])) == (BERT, False)
    renamed = bert.patch(f"/api/v1/setups/{copy.json()['setup_id']}", json={"name": "Bert's"})
    assert renamed.status_code == 200


def test_req_ow_010_non_owner_reads_list_detail_readiness_and_preview(
    api: TestClient, owned_setup: dict[str, str], client_as: ClientAs
) -> None:
    bert = client_as("bert@example.com", BERT)
    setup_id = owned_setup["setup_id"]
    annas_view = get_setup(api, setup_id)

    berts_view = get_setup(bert, setup_id)

    rights = ("owned_by_me", "may_change", "may_delete", "may_share")
    assert {**berts_view, **dict.fromkeys(rights, True)} == annas_view  # every input, read-only
    assert bert.get(f"/api/v1/setups/{setup_id}/readiness").json() == annas_view["readiness"]
    assert bert.get(berts_view["geometry"]["preview_url"]).status_code == 200
    assert _listed(bert, setup_id)["name"] == "O-ring demo"


def test_req_ow_013_014_owner_name_and_may_change_per_viewer(
    api: TestClient, owned_setup: dict[str, str], client_as: ClientAs
) -> None:
    bert = client_as("bert@example.com", BERT)
    setup_id = owned_setup["setup_id"]
    unowned = create_setup(api, "From before spec 006")
    with session_scope() as s:
        s.execute(update(Setup).where(Setup.id == uuid.UUID(unowned)).values(owner_id=None))

    assert _ownership(get_setup(api, setup_id)) == (ANNA, True)
    assert _ownership(get_setup(bert, setup_id)) == (ANNA, False)
    assert _ownership(_listed(bert, setup_id)) == (ANNA, False)
    for client in (api, bert):
        assert _ownership(get_setup(client, unowned)) == (None, False)
        assert _ownership(_listed(client, unowned)) == (None, False)


def test_req_ow_050_no_account_id_or_sign_in_name_in_any_response(
    api: TestClient, owned_setup: dict[str, str], client_as: ClientAs
) -> None:
    """SC-004: Bert's responses never contain Anna's sign-in name or account ID."""
    bert = client_as("bert@example.com", BERT)
    setup_id = owned_setup["setup_id"]
    anna_id = str(identity.find_account(TEST_SIGN_IN_NAME).account_id)
    responses = [
        bert.get("/api/v1/setups"),
        bert.get(f"/api/v1/setups/{setup_id}"),
        bert.get(f"/api/v1/setups/{setup_id}/readiness"),
        bert.patch(f"/api/v1/setups/{setup_id}", json={"name": "x"}),
        bert.post(f"/api/v1/setups/{setup_id}/duplicate"),
    ]
    for response in responses:
        assert TEST_SIGN_IN_NAME not in response.text
        assert anna_id not in response.text
    assert ANNA in responses[1].text  # the display name is what others see


def test_req_ow_044_deactivated_owner_keeps_name_and_items_are_read_only(
    api: TestClient, owned_setup: dict[str, str], client_as: ClientAs
) -> None:
    bert = client_as("bert@example.com", BERT)
    setup_id = owned_setup["setup_id"]

    deactivate_account(TEST_SIGN_IN_NAME)

    assert _ownership(get_setup(bert, setup_id)) == (ANNA, False)
    assert bert.patch(f"/api/v1/setups/{setup_id}", json={"name": "x"}).status_code == 403
    assert api.patch(f"/api/v1/setups/{setup_id}", json={"name": "x"}).status_code == 401


def test_req_ow_024_change_waiting_on_lock_is_refused_after_transfer(
    api: TestClient, owned_setup: dict[str, str], client_as: ClientAs
) -> None:
    """A change that waits for the row lock sees the owner that holds after the wait."""
    client_as("bert@example.com", BERT)
    setup_id = uuid.UUID(owned_setup["setup_id"])
    part_id = uuid.UUID(owned_setup["part_id"])
    anna = identity.find_account(TEST_SIGN_IN_NAME).account_id
    bert = identity.find_account("bert@example.com").account_id
    before = get_setup(api, str(setup_id))
    locked, change_started = threading.Event(), threading.Event()
    result: list[object] = []

    def transfer() -> None:
        with session_scope() as s:
            setup = repo.lock_setup(s, setup_id)
            assert setup is not None
            setup.owner_id = bert
            locked.set()
            change_started.wait(timeout=10)
            threading.Event().wait(0.3)  # the change is now waiting for the lock

    def change() -> None:
        locked.wait(timeout=10)
        change_started.set()
        try:
            result.append(
                service.set_fixation(
                    setup_id,
                    part_id,
                    Fixation(x=True, y=False, z=False),
                    actor=anna,
                    expected_version=NO_VERSION_CHECK,
                )
            )
        except Exception as exc:  # the test looks at what was raised
            result.append(exc)

    threads = [threading.Thread(target=transfer), threading.Thread(target=change)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)

    [outcome] = result
    assert isinstance(outcome, NotSetupOwner)
    after = get_setup(client_as("carla@example.com", "Carla Example"), str(setup_id))
    assert after["parts"] == before["parts"]
    assert after["owner_display_name"] == BERT


def test_req_ow_024_change_waiting_on_the_transfer_command_is_refused(
    api: TestClient, owned_setup: dict[str, str], client_as: ClientAs
) -> None:
    """As above, with the bulk UPDATE the transfer command really runs (review of PR 69)."""
    client_as("bert@example.com", BERT)
    setup_id = uuid.UUID(owned_setup["setup_id"])
    part_id = uuid.UUID(owned_setup["part_id"])
    anna = identity.find_account(TEST_SIGN_IN_NAME).account_id
    bert = identity.find_account("bert@example.com").account_id
    before = get_setup(api, str(setup_id))
    locked, change_started = threading.Event(), threading.Event()
    result: list[object] = []

    def transfer() -> None:
        with session_scope() as s:
            moved = simulation_setup.transfer_setups(
                session=s, to=bert, source=SingleItem(setup_id)
            )
            assert moved == 1
            locked.set()
            change_started.wait(timeout=10)
            threading.Event().wait(0.3)  # the change is now waiting for the lock

    def change() -> None:
        locked.wait(timeout=10)
        change_started.set()
        try:
            result.append(
                service.set_fixation(
                    setup_id,
                    part_id,
                    Fixation(x=True, y=False, z=False),
                    actor=anna,
                    expected_version=NO_VERSION_CHECK,
                )
            )
        except Exception as exc:  # the test looks at what was raised
            result.append(exc)

    threads = [threading.Thread(target=transfer), threading.Thread(target=change)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)

    [outcome] = result
    assert isinstance(outcome, NotSetupOwner)
    after = get_setup(client_as("carla@example.com", "Carla Example"), str(setup_id))
    assert after["parts"] == before["parts"]
    assert after["owner_display_name"] == BERT


def test_req_ow_012_any_library_material_can_be_assigned_to_an_own_part(
    owned_setup: dict[str, str], client_as: ClientAs
) -> None:
    """Bert duplicates Anna's setup and assigns a library material to a part of his copy."""
    from febio_platform.materials import STEEL_ID

    bert = client_as("bert@example.com", BERT)
    copy = bert.post(f"/api/v1/setups/{owned_setup['setup_id']}/duplicate", json={})
    assert copy.status_code == 201, copy.text
    part_id = copy.json()["parts"][1]["part_id"]
    assigned = bert.put(
        f"/api/v1/setups/{copy.json()['setup_id']}/parts/{part_id}/material",
        json={"material_id": str(STEEL_ID)},
    )
    assert assigned.status_code == 200, assigned.text
