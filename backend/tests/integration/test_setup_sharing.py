"""US3 a team edits a shared setup together (spec 011, REQ-GR-020 to REQ-GR-036, REQ-GR-060,
REQ-GR-061, REQ-GR-090, REQ-GR-091, REQ-GR-112).

"Every operation by every kind of caller" is in ``test_ownership_enforced.py`` (REQ-GR-120);
this module covers the rules around it. Names as in the spec: Anna owns the setup, Bert is a
member of "O-ring team", Clara is in no group, Dora is in "Materials team".
"""

import threading
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from httpx import Response
from sqlalchemy import select, update

from febio_platform import groups, simulation_setup
from febio_platform.app import ownership as ownership_command
from febio_platform.core.db import session_scope
from febio_platform.core.http_preconditions import NO_VERSION_CHECK
from febio_platform.core.ownership import Need, OwnerOnlyAction
from febio_platform.simulation_setup.internal import repository as repo
from febio_platform.simulation_setup.internal.errors import NotSetupOwner
from febio_platform.simulation_setup.internal.models import Setup, SetupShare
from tests.integration.conftest import (
    Team,
    account_id_of,
    add_member,
    create_group,
    deactivate_account,
    share_setup,
)
from tests.integration.geometry_helpers import create_setup, get_setup, upload

pytestmark = pytest.mark.integration

PROBLEM = "application/problem+json"
NOT_OWNER = "Only the owner of this setup can change it. Duplicate it to make your own copy."
OWNER_SHARES = "Only the owner can change who this setup is shared with."
OWNER_DELETES = "Only the owner can delete this setup."
Log = list[dict[str, object]]


def _share(client: TestClient, setup_id: str, group_id: str) -> Response:
    return client.put(f"/api/v1/setups/{setup_id}/shares/{group_id}")


def _unshare(client: TestClient, setup_id: str, group_id: str) -> Response:
    return client.delete(f"/api/v1/setups/{setup_id}/shares/{group_id}")


def _rename(client: TestClient, setup_id: str, name: str = "Renamed") -> Response:
    return client.patch(f"/api/v1/setups/{setup_id}", json={"name": name})


def _shared_with(client: TestClient, setup_id: str) -> list[str]:
    return [group["name"] for group in get_setup(client, setup_id)["shared_with"]]


def _refused(response: Response, status: int, detail: str) -> None:
    assert response.status_code == status, response.text
    assert response.headers["content-type"].startswith(PROBLEM)
    assert response.json()["detail"] == detail


def _events(log: Log, *names: str) -> Log:
    return [entry for entry in log if entry["event"] in names]


@pytest.fixture
def setup_id(team: Team) -> str:
    """An empty setup of Anna, not shared."""
    return create_setup(team.anna, "O-ring demo")


@pytest.fixture
def shared_id(team: Team, setup_id: str) -> str:
    """The same setup, shared with "O-ring team"."""
    share_setup(team.anna, setup_id, team.group_id)
    return setup_id


def test_req_gr_020_owner_shares_with_own_groups_only(
    team: Team, setup_id: str, log_capture: Log
) -> None:
    second = create_group(team.anna, "Another team")
    log_capture.clear()

    assert _share(team.anna, setup_id, team.group_id).status_code == 204
    assert _share(team.anna, setup_id, second).status_code == 204
    _refused(
        _share(team.anna, setup_id, team.other_group_id),
        422,
        "You can share only with groups you are a member of.",
    )

    # By name, whatever the letter case.
    assert _shared_with(team.clara, setup_id) == ["Another team", "O-ring team"]
    shared = _events(log_capture, "item_shared")
    assert [event["group_id"] for event in shared] == [team.group_id, second]
    assert shared[0] == {
        "event": "item_shared",
        "log_level": "info",
        "account_id": team.account_ids["anna"],
        "item_kind": "setup",
        "item_id": setup_id,
        "group_id": team.group_id,
    }


def test_req_gr_020_sharing_again_changes_nothing(
    team: Team, shared_id: str, log_capture: Log
) -> None:
    log_capture.clear()
    assert _share(team.anna, shared_id, team.group_id).status_code == 204
    assert _shared_with(team.anna, shared_id) == ["O-ring team"]
    assert _events(log_capture, "item_shared") == []


def test_req_gr_021_non_owner_or_foreign_group_is_refused(team: Team, shared_id: str) -> None:
    # Dora manages the other group, which gives her no right to the setup.
    _refused(_share(team.dora, shared_id, team.other_group_id), 403, NOT_OWNER)
    _refused(_share(team.clara, shared_id, team.group_id), 403, NOT_OWNER)
    _refused(_share(team.bert, shared_id, team.group_id), 403, OWNER_SHARES)
    assert _shared_with(team.anna, shared_id) == ["O-ring team"]


def test_req_gr_021_unknown_setup_or_group_is_404(team: Team, setup_id: str) -> None:
    nowhere = str(uuid.uuid4())
    for call in (_share, _unshare):
        for response in (
            call(team.anna, nowhere, team.group_id),
            call(team.anna, setup_id, nowhere),
        ):
            assert response.status_code == 404, response.text
            assert response.headers["content-type"].startswith(PROBLEM)


def test_req_gr_022_owner_or_group_manager_takes_the_sharing_back(
    team: Team, shared_id: str, log_capture: Log
) -> None:
    group, ids = team.group_id, team.account_ids
    _refused(_unshare(team.bert, shared_id, group), 403, OWNER_SHARES)
    _refused(_unshare(team.dora, shared_id, group), 403, NOT_OWNER)
    log_capture.clear()

    assert _unshare(team.anna, shared_id, group).status_code == 204
    assert _shared_with(team.anna, shared_id) == []
    assert _unshare(team.anna, shared_id, group).status_code == 204  # nothing left to do

    # As a manager Bert takes it back without owning the setup.
    share_setup(team.anna, shared_id, group)
    member = f"/api/v1/groups/{group}/members/{ids['bert']}"
    assert team.anna.patch(member, json={"manager": True}).status_code == 200
    assert _unshare(team.bert, shared_id, group).status_code == 204
    assert _shared_with(team.anna, shared_id) == []

    common = {
        "event": "item_unshared",
        "log_level": "info",
        "item_kind": "setup",
        "item_id": shared_id,
        "group_id": group,
    }
    assert _events(log_capture, "item_unshared") == [
        {**common, "account_id": ids["anna"], "by_manager": False},
        {**common, "account_id": ids["bert"], "by_manager": True},
    ]


def test_req_gr_022_owner_takes_back_a_sharing_with_a_group_they_left(
    team: Team, shared_id: str
) -> None:
    base = f"/api/v1/groups/{team.group_id}/members"
    bert, anna = team.account_ids["bert"], team.account_ids["anna"]
    assert team.anna.patch(f"{base}/{bert}", json={"manager": True}).status_code == 200
    assert team.anna.delete(f"{base}/{anna}").status_code == 204

    # The sharing stays when Anna leaves; she may take it back, but not share again.
    assert _shared_with(team.anna, shared_id) == ["O-ring team"]
    assert _unshare(team.anna, shared_id, team.group_id).status_code == 204
    assert _share(team.anna, shared_id, team.group_id).status_code == 422


def test_req_gr_024_duplicate_of_a_shared_setup_is_shared_with_nobody(
    team: Team, shared_id: str
) -> None:
    copy = team.bert.post(f"/api/v1/setups/{shared_id}/duplicate")
    assert copy.status_code == 201, copy.text
    body = copy.json()
    assert (body["owner_display_name"], body["owned_by_me"]) == ("Bert Example", True)
    assert body["shared_with"] == []


def test_req_gr_025_transfer_keeps_the_sharings(
    team: Team, shared_id: str, capsys: pytest.CaptureFixture[str]
) -> None:
    code = ownership_command.main(["transfer", "--to", "clara@example.com", "--item", shared_id])
    assert code == 0, capsys.readouterr()

    assert _shared_with(team.clara, shared_id) == ["O-ring team"]
    # Anna is a member now and no longer the owner; the new owner takes the sharing back.
    assert _rename(team.anna, shared_id).status_code == 200
    _refused(team.anna.delete(f"/api/v1/setups/{shared_id}"), 403, OWNER_DELETES)
    assert _unshare(team.clara, shared_id, team.group_id).status_code == 204


def test_req_gr_026_sharing_needs_no_version_and_does_not_raise_it(
    team: Team, setup_id: str
) -> None:
    before = get_setup(team.anna, setup_id)
    fields = ("version", "last_changed_by", "last_changed_at", "updated_at")

    share_setup(team.anna, setup_id, team.group_id)
    # Bert's change on the version from before the sharing is not stale.
    after = get_setup(team.anna, setup_id)
    assert [after[f] for f in fields] == [before[f] for f in fields]
    assert _unshare(team.anna, setup_id, team.group_id).status_code == 204
    after = get_setup(team.anna, setup_id)
    assert [after[f] for f in fields] == [before[f] for f in fields]


def test_req_gr_030_member_changes_every_input(
    team: Team,
    shared_setup: dict[str, str],
    fixture_file: Callable[[str], Path],
    run_jobs: Callable[[], list[uuid.UUID]],
) -> None:
    """Bert starts a new geometry too; its parts are recorded as his change (REQ-GR-051)."""
    setup_id = shared_setup["setup_id"]
    part = f"/api/v1/setups/{setup_id}/parts/{shared_setup['part_id']}"
    assert team.bert.patch(part, json={"name": "Seat"}).status_code == 200
    changed = get_setup(team.anna, setup_id)
    assert changed["last_changed_by"] == "Bert Example"
    assert "Seat" in [p["name"] for p in changed["parts"]]

    path = fixture_file("assembly.step")
    assert upload(team.bert, setup_id, path, replace=True).status_code == 202
    # Processing that Bert started finishes although he lost access (spec, "Edge Cases").
    assert _unshare(team.anna, setup_id, team.group_id).status_code == 204
    run_jobs()

    imported = get_setup(team.anna, setup_id)
    assert imported["geometry_import"] is None
    assert (imported["last_changed_by"], imported["owned_by_me"]) == ("Bert Example", True)


def test_req_gr_031_member_delete_is_403_owner_only(team: Team, shared_id: str) -> None:
    _refused(team.bert.delete(f"/api/v1/setups/{shared_id}"), 403, OWNER_DELETES)
    assert get_setup(team.anna, shared_id)["name"] == "O-ring demo"


def test_req_gr_032_member_share_is_403_owner_only(team: Team, shared_id: str) -> None:
    own_group = create_group(team.bert, "Bert's team")
    _refused(_share(team.bert, shared_id, own_group), 403, OWNER_SHARES)
    _refused(_unshare(team.bert, shared_id, team.group_id), 403, OWNER_SHARES)
    assert _shared_with(team.anna, shared_id) == ["O-ring team"]


def test_req_gr_033_outsider_and_other_group_member_get_todays_refusal_byte_for_byte(
    team: Team, shared_id: str
) -> None:
    """The answer about a shared setup is the one about a setup nobody shared (SC-003)."""
    private_id = create_setup(team.anna, "Private")
    for client in (team.clara, team.dora):
        answers = []
        for setup_id in (shared_id, private_id):
            response = _rename(client, setup_id)
            body = response.json()
            del body["request_id"]
            assert body.pop("instance") == f"/api/v1/setups/{setup_id}"
            assert body.pop("type") == "about:blank"
            answers.append((response.status_code, body))
        assert answers == [(403, {"title": "Forbidden", "status": 403, "detail": NOT_OWNER})] * 2


@pytest.mark.parametrize("lost", ["unshared", "removed from the group"])
def test_req_gr_034_change_after_unsharing_is_refused_as_outsider(
    lost: str, team: Team, shared_id: str
) -> None:
    assert _rename(team.bert, shared_id).status_code == 200
    if lost == "unshared":
        assert _unshare(team.anna, shared_id, team.group_id).status_code == 204
    else:
        member = f"/api/v1/groups/{team.group_id}/members/{team.account_ids['bert']}"
        assert team.anna.delete(member).status_code == 204

    _refused(_rename(team.bert, shared_id, "Again"), 403, NOT_OWNER)
    assert get_setup(team.bert, shared_id)["may_change"] is False


def test_req_gr_034_access_is_decided_when_the_change_is_applied(
    team: Team, shared_id: str
) -> None:
    """A change that waits for the setup's lock sees the sharing taken back meanwhile."""
    answers: list[int] = []
    waiting = threading.Thread(
        target=lambda: answers.append(_rename(team.bert, shared_id).status_code)
    )
    with session_scope() as s:
        assert repo.lock_setup(s, uuid.UUID(shared_id)) is not None
        waiting.start()
        waiting.join(timeout=0.5)
        assert answers == []
        s.delete(s.get_one(SetupShare, (uuid.UUID(shared_id), uuid.UUID(team.group_id))))
    waiting.join(timeout=10)

    assert answers == [403]
    assert get_setup(team.anna, shared_id)["name"] == "O-ring demo"


def test_req_gr_012_two_groups_one_left(team: Team, shared_id: str) -> None:
    second = create_group(team.anna, "Second team")
    add_member(team.anna, second, team.account_ids["bert"])
    share_setup(team.anna, shared_id, second)
    member = f"/api/v1/groups/{team.group_id}/members/{team.account_ids['bert']}"
    assert team.anna.delete(member).status_code == 204

    assert _rename(team.bert, shared_id).status_code == 200


def test_req_gr_035_members_change_while_the_owner_is_deactivated(
    team: Team, shared_id: str
) -> None:
    deactivate_account("anna@example.com")

    assert _rename(team.bert, shared_id).status_code == 200
    body = get_setup(team.bert, shared_id)
    assert (body["may_change"], body["may_delete"], body["may_share"]) == (True, False, False)
    _refused(team.bert.delete(f"/api/v1/setups/{shared_id}"), 403, OWNER_DELETES)
    # Nobody deletes or shares it, not even the owner's own request that was still running.
    for need in (Need.DELETE, Need.SHARE):
        with session_scope() as s, pytest.raises(NotSetupOwner):
            repo.lock_setup_for_change(
                s,
                uuid.UUID(shared_id),
                account_id_of(),
                need=need,
                expected_version=NO_VERSION_CHECK,
            )


def test_req_gr_035_manager_takes_the_sharing_back_while_the_owner_is_deactivated(
    team: Team, shared_id: str
) -> None:
    member = f"/api/v1/groups/{team.group_id}/members/{team.account_ids['bert']}"
    assert team.anna.patch(member, json={"manager": True}).status_code == 200
    deactivate_account("anna@example.com")
    assert _unshare(team.bert, shared_id, team.group_id).status_code == 204


def test_req_gr_036_a_setup_without_owner_refuses_changes_and_sharing(
    team: Team, setup_id: str
) -> None:
    with session_scope() as s:
        s.execute(update(Setup).where(Setup.id == uuid.UUID(setup_id)).values(owner_id=None))
    _refused(_share(team.anna, setup_id, team.group_id), 403, NOT_OWNER)
    _refused(_rename(team.anna, setup_id), 403, NOT_OWNER)
    body = get_setup(team.anna, setup_id)
    assert not any(body[f] for f in ("owned_by_me", "may_change", "may_delete", "may_share"))


def _rights(body: dict[str, Any]) -> tuple[bool, ...]:
    return tuple(body[f] for f in ("owned_by_me", "may_change", "may_delete", "may_share"))


def test_req_gr_060_items_state_owned_may_change_may_delete_may_share_and_shared_with(
    team: Team, shared_id: str
) -> None:
    expected = {
        "anna": (True, True, True, True),
        "bert": (False, True, False, False),
        "clara": (False, False, False, False),
        "dora": (False, False, False, False),
    }
    for name, rights in expected.items():
        client: TestClient = getattr(team, name)
        [listed] = client.get("/api/v1/setups").json()
        for body in (listed, get_setup(client, shared_id)):
            assert _rights(body) == rights, name
            assert body["shared_with"] == [{"id": team.group_id, "name": "O-ring team"}]


def test_req_gr_061_items_carry_last_changed_by_and_time(team: Team, shared_id: str) -> None:
    before = get_setup(team.anna, shared_id)
    assert _rename(team.bert, shared_id).status_code == 200
    [listed] = team.anna.get("/api/v1/setups").json()
    for body in (listed, get_setup(team.anna, shared_id)):
        assert body["last_changed_by"] == "Bert Example"
        assert body["last_changed_at"] > before["last_changed_at"]


def test_req_gr_091_member_starts_deletes_and_dismisses_the_mesh(
    team: Team, shared_setup: dict[str, str]
) -> None:
    url = f"/api/v1/setups/{shared_setup['setup_id']}/mesh"
    assert team.bert.delete(f"{url}/failure").status_code == 204
    assert team.bert.delete(url).status_code == 204
    started = team.bert.post(url)
    assert (started.status_code, started.json()["may_change"]) == (202, True)
    assert team.bert.get(url).json()["may_change"] is True
    assert team.clara.get(url).json()["may_change"] is False
    _refused(team.clara.delete(url), 403, NOT_OWNER)


def test_req_gr_090_owner_and_members_may_start_runs_outsiders_may_not(
    team: Team, shared_id: str
) -> None:
    allowed = {
        name: simulation_setup.may_start_runs(uuid.UUID(shared_id), uuid.UUID(account_id))
        for name, account_id in team.account_ids.items()
    }
    assert allowed == {"anna": True, "bert": True, "emil": True, "clara": False, "dora": False}
    with pytest.raises(simulation_setup.SetupNotFound):
        simulation_setup.may_start_runs(uuid.uuid4(), account_id_of())


def test_req_gr_112_refusal_event_states_member_and_need(
    team: Team, shared_id: str, log_capture: Log
) -> None:
    log_capture.clear()
    _rename(team.clara, shared_id)
    team.bert.delete(f"/api/v1/setups/{shared_id}")
    _share(team.bert, shared_id, team.group_id)

    refused = _events(log_capture, "ownership_refused")
    assert [(e["account_id"], e["member"], e["need"]) for e in refused] == [
        (team.account_ids["clara"], False, "change"),
        (team.account_ids["bert"], True, "delete"),
        (team.account_ids["bert"], True, "share"),
    ]


def test_req_gr_008_sharing_with_a_group_deleted_at_the_same_moment_is_404(
    team: Team, setup_id: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The foreign key is the last word when the group goes after it was looked up."""
    real = groups.is_member

    def deleted_meanwhile(session: Any, group_id: uuid.UUID, account_id: uuid.UUID) -> bool:
        answer = real(session, group_id, account_id)
        assert team.anna.delete(f"/api/v1/groups/{group_id}").status_code == 204
        return answer

    monkeypatch.setattr(repo.groups, "is_member", deleted_meanwhile)
    assert _share(team.anna, setup_id, team.group_id).status_code == 404
    with session_scope() as s:
        assert s.scalars(select(SetupShare)).all() == []


def test_req_gr_031_owner_only_action_never_names_a_group() -> None:
    assert str(OwnerOnlyAction("setup", Need.DELETE)) == OWNER_DELETES
    assert str(OwnerOnlyAction("setup", Need.SHARE)) == OWNER_SHARES
