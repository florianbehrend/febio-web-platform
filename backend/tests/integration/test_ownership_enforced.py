"""US3 of spec 006 and US5 of spec 011: every operation that changes a setup, material or group
gives each caller the declared answer (REQ-GR-120, REQ-GR-121, REQ-OW-025, REQ-OW-060).

The operations, their requests and the answers come from ``tests/ownership_requests.py``; the
contract test ``tests/contract/test_ownership_coverage.py`` makes sure that list is complete
(REQ-GR-122). Anna owns the setup, shared with "O-ring team" (Bert), and the material; Clara is
in no group, Dora in another one. Materials have two callers, owner and outsider, until they can
be shared (spec 011, PR 3).
"""

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from httpx import Response

from febio_platform import identity
from febio_platform.geometry.internal.models import Geometry
from tests.integration.conftest import ClientAs, Team, share_setup
from tests.integration.geometry_helpers import count, get_setup, stored_folders
from tests.ownership_requests import (
    GROUP_WRITE_REQUESTS,
    ITEM_WRITE_REQUESTS,
    Caller,
    GroupCaller,
    ItemWriteRequest,
    fill,
    item_writes,
)

pytestmark = pytest.mark.integration

PROBLEM = "application/problem+json"
NOT_OWNER = "Only the owner of this setup can change it. Duplicate it to make your own copy."
NOT_MATERIAL_OWNER = (
    "Only the owner of this material can change it. Copy it to make your own version."
)

Log = list[dict[str, object]]


def send(
    client: TestClient,
    request: ItemWriteRequest,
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


def _refusal(operation_id: str, caller: Caller) -> str:
    if caller is not Caller.MEMBER:
        return NOT_OWNER
    if operation_id == "deleteSetup":
        return "Only the owner can delete this setup."
    return "Only the owner can change who this setup is shared with."


NEEDS = {"deleteSetup": "delete", "shareSetup": "share", "unshareSetup": "share"}


@pytest.mark.parametrize("operation_id", item_writes("setup"))
def test_req_gr_120_refused_calls_leave_the_setup_unchanged(
    operation_id: str,
    shared_setup: dict[str, str],
    team: Team,
    fixture_file: Callable[[str], Path],
    storage_dir: Path,
    log_capture: Log,
) -> None:
    """Every caller with a declared refusal gets it, and nothing changes (REQ-GR-031 to 033).

    An outsider hears exactly what they heard before groups existed (SC-003).
    """
    request = ITEM_WRITE_REQUESTS[operation_id]
    before = get_setup(team.anna, shared_setup["setup_id"])
    files_before = (count(Geometry), stored_folders(storage_dir))
    callers = {
        Caller.MEMBER: ("bert", team.bert),
        Caller.OUTSIDER: ("clara", team.clara),
        Caller.OTHER_GROUP_MEMBER: ("dora", team.dora),
    }
    refused_callers = [c for c, status in request.expect.items() if status == 403]
    assert {Caller.OUTSIDER, Caller.OTHER_GROUP_MEMBER} <= set(refused_callers)

    for caller in refused_callers:
        name, client = callers[caller]
        log_capture.clear()

        response = send(client, request, shared_setup, fixture_file)

        assert response.status_code == 403, (caller, response.text)
        assert response.headers["content-type"].startswith(PROBLEM)
        body = response.json()
        assert (body["title"], body["detail"]) == ("Forbidden", _refusal(operation_id, caller))
        # Nothing changed, not even the time of the last change.
        assert get_setup(team.anna, shared_setup["setup_id"]) == before
        # A refused upload stores no file and no geometry (spec 006, research R2).
        assert (count(Geometry), stored_folders(storage_dir)) == files_before
        # REQ-OW-051, REQ-GR-112: exactly one event, with IDs only.
        refused = [entry for entry in log_capture if entry["event"] == "ownership_refused"]
        assert refused == [
            {
                "event": "ownership_refused",
                "log_level": "warning",
                "account_id": team.account_ids[name],
                "item_kind": "setup",
                "item_id": shared_setup["setup_id"],
                "member": caller is Caller.MEMBER,
                "need": NEEDS.get(operation_id, "change"),
            }
        ]
        assert not [entry for entry in log_capture if entry["event"] == "setup_changed"]


@pytest.mark.parametrize("operation_id", item_writes("setup"))
def test_req_gr_120_every_setup_write_gives_the_declared_answer_to_each_caller(
    operation_id: str,
    shared_setup: dict[str, str],
    team: Team,
    fixture_file: Callable[[str], Path],
) -> None:
    """The accepted calls; each on its own copy of the setup, shared with "O-ring team".

    Together with the refusals above this covers all four callers, and shows that those are
    about the caller, not about an invalid request.
    """
    request = ITEM_WRITE_REQUESTS[operation_id]
    clients = {Caller.OWNER: team.anna, Caller.MEMBER: team.bert}
    for caller, status in request.expect.items():
        if status == 403:
            continue
        copy = team.anna.post(f"/api/v1/setups/{shared_setup['setup_id']}/duplicate")
        assert copy.status_code == 201, copy.text
        share_setup(team.anna, copy.json()["setup_id"], team.group_id)
        ids = {**ids_of(copy.json()), "group_id": team.group_id}

        response = send(clients[caller], request, ids, fixture_file)

        assert response.status_code == status, (caller, response.text)


@pytest.mark.parametrize("operation_id", sorted(GROUP_WRITE_REQUESTS))
def test_req_gr_121_every_group_write_gives_the_declared_answer_to_each_caller(
    operation_id: str, team: Team
) -> None:
    request = GROUP_WRITE_REQUESTS[operation_id]
    ids = {
        "group_id": team.group_id,
        "member_id": team.account_ids["emil"],
        "new_member_id": team.account_ids["clara"],
    }
    url = f"/api/v1/groups/{team.group_id}"
    before = team.anna.get(url).json()
    # The manager last: that call changes the group.
    for caller, client in (
        (GroupCaller.NON_MEMBER, team.clara),
        (GroupCaller.NON_MEMBER, team.dora),
        (GroupCaller.MEMBER, team.bert),
        (GroupCaller.MANAGER, team.anna),
    ):
        response = client.request(request.method, request.path.format(**ids), json=request.json)

        assert response.status_code == request.expect[caller], (caller, response.text)
        if response.status_code == 403:
            assert response.headers["content-type"].startswith(PROBLEM)
            assert response.json()["detail"] == "Only a manager of this group can change it."
            assert team.anna.get(url).json() == before


@pytest.mark.parametrize("operation_id", item_writes("material"))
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

    response = send(bert, ITEM_WRITE_REQUESTS[operation_id], owned_material, fixture_file)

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


@pytest.mark.parametrize("operation_id", item_writes("material"))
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
        ITEM_WRITE_REQUESTS[operation_id],
        {"material_id": copy.json()["material_id"]},
        fixture_file,
    )

    assert response.status_code in {200, 204}, response.text
