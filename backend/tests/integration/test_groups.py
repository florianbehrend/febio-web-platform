"""US2 groups and their members (spec 011, REQ-GR-001 to REQ-GR-012, REQ-GR-081, REQ-GR-111).

"Every group write by every kind of caller" is in ``test_ownership_enforced.py`` (REQ-GR-121).
"""

import json
import threading
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from httpx import Response

from febio_platform import groups
from febio_platform.core.db import session_scope
from febio_platform.groups.internal.models import AccountGroup
from tests.integration.conftest import (
    MakeAccount,
    Team,
    add_member,
    create_group,
    deactivate_account,
    share_setup,
    signed_in_as,
)
from tests.integration.geometry_helpers import create_setup, get_setup

pytestmark = pytest.mark.integration

PROBLEM = "application/problem+json"
NOT_MANAGER = "Only a manager of this group can change it."
LAST_MANAGER = "Name another manager first, or delete the group."
Log = list[dict[str, object]]


def _group(client: TestClient, group_id: str) -> dict[str, Any]:
    response = client.get(f"/api/v1/groups/{group_id}")
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


def _member(client: TestClient, group_id: str, account_id: str) -> dict[str, Any] | None:
    members = _group(client, group_id)["members"]
    return next((m for m in members if m["account_id"] == account_id), None)


def _set_manager(client: TestClient, group_id: str, account_id: str, manager: bool) -> Response:
    return client.patch(
        f"/api/v1/groups/{group_id}/members/{account_id}", json={"manager": manager}
    )


def _remove(client: TestClient, group_id: str, account_id: str) -> Response:
    return client.delete(f"/api/v1/groups/{group_id}/members/{account_id}")


def _problem(response: Response, status: int, detail: str) -> None:
    assert response.status_code == status, response.text
    assert response.headers["content-type"].startswith(PROBLEM)
    assert response.json()["detail"] == detail


def _group_events(log: Log) -> Log:
    return [entry for entry in log if str(entry["event"]).startswith("group_")]


def test_req_gr_001_creator_is_the_only_member_and_manager(api: TestClient) -> None:
    response = api.post("/api/v1/groups", json={"name": "O-ring team"})

    assert response.status_code == 201, response.text
    body = response.json()
    assert (body["name"], body["member_count"]) == ("O-ring team", 1)
    assert (body["i_am_member"], body["i_am_manager"]) == (True, True)
    [member] = body["members"]
    assert (member["display_name"], member["manager"], member["active"]) == (
        "Anna Example",
        True,
        True,
    )
    assert _group(api, body["id"]) == body


def test_req_gr_002_name_is_trimmed_and_1_to_80_characters(api: TestClient) -> None:
    url = "/api/v1/groups"
    created = api.post(url, json={"name": "  O-ring team  "})
    assert (created.status_code, created.json()["name"]) == (201, "O-ring team")
    group_id = created.json()["id"]
    assert api.post(url, json={"name": f" {'x' * 80} "}).status_code == 201

    for name in ("", "   ", "x" * 81, "a\x00b", "a\nb"):
        for response in (
            api.post(url, json={"name": name}),
            api.patch(f"{url}/{group_id}", json={"name": name}),
        ):
            assert response.status_code == 422, (name, response.text)
            assert response.headers["content-type"].startswith(PROBLEM)
    assert api.post(url, json={"name": "Mine", "manager": "me"}).status_code == 422
    assert _group(api, group_id)["name"] == "O-ring team"


def test_req_gr_003_name_taken_ignoring_case_is_409(team: Team) -> None:
    taken = "A group named “O-ring team” already exists."
    _problem(team.clara.post("/api/v1/groups", json={"name": " o-RING team "}), 409, taken)
    url = f"/api/v1/groups/{team.other_group_id}"
    _problem(team.dora.patch(url, json={"name": "O-RING TEAM"}), 409, taken)
    assert _group(team.dora, team.other_group_id)["name"] == "Materials team"
    # A group may change the letter case of its own name.
    own = team.anna.patch(f"/api/v1/groups/{team.group_id}", json={"name": "O-Ring Team"})
    assert (own.status_code, own.json()["name"]) == (200, "O-Ring Team")


def test_req_gr_004_manager_adds_renames_removes_and_names_managers(team: Team) -> None:
    group, ids = team.group_id, team.account_ids
    assert _set_manager(team.anna, group, ids["bert"], True).status_code == 200

    # Bert is a manager now and does the rest.
    add_member(team.bert, group, ids["clara"])
    assert _member(team.anna, group, ids["clara"]) == {
        "account_id": ids["clara"],
        "display_name": "Clara Example",
        "me": False,
        "manager": False,
        "active": True,
    }
    renamed = team.bert.patch(f"/api/v1/groups/{group}", json={"name": "Seals"})
    assert (renamed.status_code, renamed.json()["name"]) == (200, "Seals")
    assert _remove(team.bert, group, ids["clara"]).status_code == 204
    assert _member(team.anna, group, ids["clara"]) is None
    stopped = _set_manager(team.bert, group, ids["anna"], False)
    assert stopped.status_code == 200
    assert _member(team.anna, group, ids["anna"])["manager"] is False  # type: ignore[index]
    _problem(_set_manager(team.anna, group, ids["emil"], True), 403, NOT_MANAGER)


def test_req_gr_004_unknown_group_account_or_membership_is_404(team: Team) -> None:
    nowhere = str(uuid.uuid4())
    group, ids = team.group_id, team.account_ids
    for response in (
        team.anna.get(f"/api/v1/groups/{nowhere}"),
        team.anna.patch(f"/api/v1/groups/{nowhere}", json={"name": "x"}),
        team.anna.delete(f"/api/v1/groups/{nowhere}"),
        team.anna.put(f"/api/v1/groups/{nowhere}/members/{ids['clara']}"),
        team.anna.put(f"/api/v1/groups/{group}/members/{nowhere}"),
        _set_manager(team.anna, group, ids["clara"], True),
        _remove(team.anna, group, ids["clara"]),
        # Leaving a group one is not in.
        _remove(team.clara, group, ids["clara"]),
    ):
        assert response.status_code == 404, response.text
        assert response.headers["content-type"].startswith(PROBLEM)


def test_req_gr_005_member_is_added_without_accepting(team: Team) -> None:
    add_member(team.anna, team.group_id, team.account_ids["clara"])

    [mine, *others] = team.clara.get("/api/v1/groups").json()
    assert (mine["name"], mine["i_am_member"], mine["i_am_manager"]) == (
        "O-ring team",
        True,
        False,
    )
    assert [group["i_am_member"] for group in others] == [False]


def test_req_gr_005_adding_a_member_again_changes_nothing(team: Team, log_capture: Log) -> None:
    bert = team.account_ids["bert"]
    assert _set_manager(team.anna, team.group_id, bert, True).status_code == 200
    before = _group(team.anna, team.group_id)
    log_capture.clear()

    add_member(team.anna, team.group_id, bert)

    assert _group(team.anna, team.group_id) == before
    assert _group_events(log_capture) == []


def test_req_gr_006_member_leaves(team: Team, log_capture: Log) -> None:
    bert = team.account_ids["bert"]
    log_capture.clear()

    assert _remove(team.bert, team.group_id, bert).status_code == 204

    assert _member(team.anna, team.group_id, bert) is None
    [event] = _group_events(log_capture)
    assert (event["event"], event["left"]) == ("group_member_removed", True)


def test_req_gr_007_last_manager_cannot_leave_or_step_down(team: Team, log_capture: Log) -> None:
    anna, group = team.account_ids["anna"], team.group_id
    before = _group(team.anna, group)
    log_capture.clear()

    _problem(_remove(team.anna, group, anna), 409, LAST_MANAGER)
    _problem(_set_manager(team.anna, group, anna, False), 409, LAST_MANAGER)

    assert _group(team.anna, group) == before
    assert [(e["event"], e["reason"]) for e in _group_events(log_capture)] == [
        ("group_change_refused", "last_manager")
    ] * 2
    # With another manager she may.
    assert _set_manager(team.anna, group, team.account_ids["bert"], True).status_code == 200
    assert _remove(team.anna, group, anna).status_code == 204


def test_req_gr_007_two_managers_stepping_down_at_once_refuse_the_second(team: Team) -> None:
    group, ids = team.group_id, team.account_ids
    assert _set_manager(team.anna, group, ids["bert"], True).status_code == 200
    answers: list[int] = []

    def step_down(client: TestClient, account_id: str) -> None:
        answers.append(_set_manager(client, group, account_id, False).status_code)

    threads = [
        threading.Thread(target=step_down, args=(team.anna, ids["anna"])),
        threading.Thread(target=step_down, args=(team.bert, ids["bert"])),
    ]
    # Both wait for the lock on the group, then run one after the other (research R9).
    with session_scope() as s:
        s.get(AccountGroup, uuid.UUID(group), with_for_update=True)
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=0.5)
        assert answers == []
    for thread in threads:
        thread.join(timeout=10)

    assert sorted(answers) == [200, 409]
    assert [m["manager"] for m in _group(team.anna, group)["members"]].count(True) == 1


def test_req_gr_008_deleting_a_group_removes_its_sharings_and_keeps_the_items(
    team: Team, log_capture: Log
) -> None:
    setup_id = create_setup(team.anna, "O-ring demo")
    share_setup(team.anna, setup_id, team.group_id)
    version = get_setup(team.anna, setup_id)["version"]
    log_capture.clear()

    assert team.anna.delete(f"/api/v1/groups/{team.group_id}").status_code == 204

    assert team.anna.get(f"/api/v1/groups/{team.group_id}").status_code == 404
    setup = get_setup(team.anna, setup_id)
    assert (setup["shared_with"], setup["owned_by_me"], setup["version"]) == ([], True, version)
    refused = team.bert.patch(f"/api/v1/setups/{setup_id}", json={"name": "Bert's"})
    assert refused.status_code == 403
    assert _group_events(log_capture) == [
        {
            "event": "group_deleted",
            "log_level": "info",
            "account_id": team.account_ids["anna"],
            "group_id": team.group_id,
        }
    ]


def test_req_gr_009_non_manager_is_refused_and_the_group_is_unchanged(
    team: Team, log_capture: Log
) -> None:
    before = _group(team.anna, team.group_id)
    log_capture.clear()

    _problem(team.clara.delete(f"/api/v1/groups/{team.group_id}"), 403, NOT_MANAGER)

    assert _group(team.anna, team.group_id) == before
    assert _group_events(log_capture) == [
        {
            "event": "group_change_refused",
            "log_level": "warning",
            "account_id": team.account_ids["clara"],
            "group_id": team.group_id,
            "reason": "not_manager",
        }
    ]


def test_req_gr_010_every_user_lists_groups_with_members_managers_and_deactivated(
    team: Team,
) -> None:
    create_group(team.anna, "a first group")
    deactivate_account("emil@example.com")

    listed = team.dora.get("/api/v1/groups").json()

    # Dora's own first, then the others by name, whatever the letter case (REQ-GR-077).
    assert [(g["name"], g["member_count"], g["i_am_member"]) for g in listed] == [
        ("Materials team", 1, True),
        ("a first group", 1, False),
        ("O-ring team", 3, False),
    ]
    detail = _group(team.clara, team.group_id)
    assert [(m["display_name"], m["manager"], m["active"]) for m in detail["members"]] == [
        ("Anna Example", True, True),
        ("Bert Example", False, True),
        ("Emil Example", False, False),
    ]


def test_req_gr_011_list_accounts_returns_active_accounts_without_sign_in_names(
    team: Team,
) -> None:
    deactivate_account("emil@example.com")

    response = team.clara.get("/api/v1/accounts")

    assert response.status_code == 200, response.text
    assert response.json() == [
        {"id": team.account_ids[name.lower()], "display_name": f"{name} Example"}
        for name in ("Anna", "Bert", "Clara", "Dora")
    ]


def test_req_gr_012_deactivated_account_stays_a_member(team: Team) -> None:
    emil = team.account_ids["emil"]
    deactivate_account("emil@example.com")

    member = _member(team.anna, team.group_id, emil)
    assert member is not None
    assert member["active"] is False
    # A manager can remove them.
    assert _remove(team.anna, team.group_id, emil).status_code == 204


def test_req_gr_012_account_is_in_several_groups(team: Team) -> None:
    bert = uuid.UUID(team.account_ids["bert"])
    add_member(team.dora, team.other_group_id, str(bert))
    with session_scope() as s:
        assert groups.groups_of(s, bert) == {
            uuid.UUID(team.group_id),
            uuid.UUID(team.other_group_id),
        }


def test_req_gr_081_deactivated_account_cannot_be_added(
    team: Team, make_account: MakeAccount
) -> None:
    frida = str(make_account("frida@example.com", display_name="Frida").account_id)
    deactivate_account("frida@example.com")

    refused = team.anna.put(f"/api/v1/groups/{team.group_id}/members/{frida}")

    _problem(refused, 422, "This account is deactivated.")
    assert _member(team.anna, team.group_id, frida) is None


def test_req_gr_004_deactivated_member_cannot_become_manager(team: Team) -> None:
    deactivate_account("emil@example.com")
    refused = _set_manager(team.anna, team.group_id, team.account_ids["emil"], True)
    _problem(refused, 422, "This account is deactivated.")


def test_req_gr_111_each_group_change_writes_one_event_without_names(
    api: TestClient, make_account: MakeAccount, log_capture: Log
) -> None:
    anna = _group(api, create_group(api, "First"))["members"][0]["account_id"]
    bert = str(make_account("bert@example.com", display_name="Bert Example").account_id)
    log_capture.clear()

    group_id = create_group(api, "O-ring team")
    assert api.patch(f"/api/v1/groups/{group_id}", json={"name": "Seals"}).status_code == 200
    add_member(api, group_id, bert)
    assert _set_manager(api, group_id, bert, True).status_code == 200
    assert _set_manager(api, group_id, bert, False).status_code == 200
    # Unchanged values write no event.
    assert _set_manager(api, group_id, bert, False).status_code == 200
    assert api.patch(f"/api/v1/groups/{group_id}", json={"name": "Seals"}).status_code == 200
    assert _remove(api, group_id, bert).status_code == 204
    assert api.delete(f"/api/v1/groups/{group_id}").status_code == 204

    common = {"log_level": "info", "account_id": anna, "group_id": group_id}
    assert _group_events(log_capture) == [
        {"event": "group_created", **common},
        {"event": "group_renamed", **common},
        {"event": "group_member_added", **common, "member_id": bert},
        {"event": "group_manager_changed", **common, "member_id": bert, "manager": True},
        {"event": "group_manager_changed", **common, "member_id": bert, "manager": False},
        {"event": "group_member_removed", **common, "member_id": bert, "left": False},
        {"event": "group_deleted", **common},
    ]


@pytest.fixture
def everything_answered_and_logged(
    team: Team,
    owned_setup: dict[str, str],
    log_capture: Log,
    fixture_file: Callable[[str], Path],
) -> tuple[str, str]:
    """All answers to every reader and the log after a sharing, refusals and group changes."""
    log_capture.clear()
    setup_id = owned_setup["setup_id"]
    share_setup(team.anna, setup_id, team.group_id)
    answers: list[Response] = []
    for client in (team.anna, team.bert, team.clara, team.dora):
        answers += [
            client.patch(f"/api/v1/setups/{setup_id}", json={"name": "Renamed"}),
            client.delete(f"/api/v1/setups/{setup_id}/shares/{team.other_group_id}"),
            client.patch(f"/api/v1/groups/{team.group_id}", json={"name": "Seals"}),
            client.get("/api/v1/accounts"),
            client.get("/api/v1/groups"),
            client.get(f"/api/v1/groups/{team.group_id}"),
            client.get("/api/v1/setups"),
            client.get(f"/api/v1/setups/{setup_id}"),
        ]
    # An old version names who changed the setup last (REQ-GR-053).
    stale = team.anna.patch(
        f"/api/v1/setups/{setup_id}", json={"name": "Old"}, headers={"If-Match": '"1"'}
    )
    assert stale.status_code == 412
    answers.append(stale)
    log = json.dumps(log_capture, default=str)
    return "\n".join(answer.text for answer in answers), log


def test_req_gr_110_no_response_of_the_test_run_holds_another_users_sign_in_name(
    everything_answered_and_logged: tuple[str, str],
) -> None:
    answers, _ = everything_answered_and_logged
    assert "Bert Example" in answers
    assert "@example.com" not in answers


def test_req_gr_111_log_holds_no_names_or_secrets(
    everything_answered_and_logged: tuple[str, str],
) -> None:
    _, log = everything_answered_and_logged
    assert "item_shared" in log
    for secret in ("@example.com", "Example", "O-ring team", "Seals", "febio_session"):
        assert secret not in log, secret


def test_req_gr_010_a_signed_in_member_can_read_after_the_group_changes(team: Team) -> None:
    """A new session of the same account sees its group first (no state in the session)."""
    [mine, *_] = signed_in_as("bert@example.com").get("/api/v1/groups").json()
    assert mine["id"] == team.group_id
