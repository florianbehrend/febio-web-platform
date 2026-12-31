"""US6 the administrator repairs a group with the ``groups`` command (spec 011, REQ-GR-100 to
REQ-GR-102, REQ-GR-114; contracts/groups-cli.md)."""

import json
import uuid
from typing import Any

import pytest
from sqlalchemy import update

from febio_platform.app import groups as groups_command
from febio_platform.core.db import session_scope
from febio_platform.materials import STEEL_ID
from febio_platform.simulation_setup.internal.models import Setup
from tests.integration.conftest import Team, create_group, deactivate_account, share_setup
from tests.integration.geometry_helpers import create_setup, get_setup

pytestmark = pytest.mark.integration

Capture = pytest.CaptureFixture[str]


def _run(capsys: Capture, *argv: str) -> tuple[int, str, str, list[dict[str, Any]]]:
    """Exit code, standard output, messages on standard error, and log events of one run."""
    capsys.readouterr()
    code = groups_command.main(list(argv))
    out, err = capsys.readouterr()
    lines = err.splitlines()
    events = [json.loads(line) for line in lines if line.startswith("{")]
    return (
        code,
        out,
        "\n".join(line for line in lines if not line.startswith("{")),
        [event for event in events if event["event"] == "groups_admin_command"],
    )


def _managers(team: Team) -> list[str]:
    members = team.clara.get(f"/api/v1/groups/{team.group_id}").json()["members"]
    return [m["display_name"] for m in members if m["manager"]]


def test_req_gr_100_list_shows_groups_with_managers_and_members(
    team: Team, capsys: Capture
) -> None:
    deactivate_account("emil@example.com")

    code, out, err, _ = _run(capsys, "list")

    assert (code, err) == (0, "")
    row = next(line for line in out.splitlines() if team.group_id in line)
    # The administrator sees sign-in names (contracts/groups-cli.md).
    for text in ("O-ring team", "anna@example.com", "bert@example.com", "emil@example.com"):
        assert text in row
    assert "emil@example.com (deactivated)" in row
    assert team.other_group_id in out


def test_req_gr_100_make_manager_names_an_active_member(team: Team, capsys: Capture) -> None:
    deactivate_account("anna@example.com")
    url = f"/api/v1/groups/{team.group_id}"
    assert team.bert.patch(url, json={"name": "Seals"}).status_code == 403

    argv = ("make-manager", "--group", team.group_id, "--account", " Bert@Example.com ")
    code, out, _, _ = _run(capsys, *argv)

    assert (code, out) == (0, "bert@example.com is now a manager of O-ring team.\n")
    assert team.bert.patch(url, json={"name": "Seals"}).status_code == 200


def test_req_gr_101_non_member_deactivated_or_unknown_account_changes_nothing_and_exits_1(
    team: Team, capsys: Capture
) -> None:
    deactivate_account("emil@example.com")
    reasons = {
        "clara@example.com": "clara@example.com is not a member of O-ring team.",
        "emil@example.com": "The account emil@example.com is deactivated.",
        "nobody@example.com": "No account with this sign-in name: nobody@example.com.",
    }
    for name, reason in reasons.items():
        argv = ("make-manager", "--group", team.group_id, "--account", name)
        code, out, err, _ = _run(capsys, *argv)
        assert (code, out, err) == (1, "", f"{reason} Nothing was changed.")
    assert _managers(team) == ["Anna Example"]


def test_req_gr_101_unknown_group_or_item_changes_nothing_and_exits_1(
    team: Team, capsys: Capture
) -> None:
    nowhere = str(uuid.uuid4())
    setup_id = create_setup(team.anna)
    no_group = f"No group has the ID {nowhere}. Nothing was changed."
    for argv in (
        ("make-manager", "--group", nowhere, "--account", "bert@example.com"),
        ("delete", "--group", nowhere),
        ("share", "--group", nowhere, "--item", setup_id),
        ("unshare", "--group", nowhere, "--item", setup_id),
    ):
        code, out, err, _ = _run(capsys, *argv)
        assert (code, out, err) == (1, "", no_group), argv
    for command in ("share", "unshare"):
        code, _, err, _ = _run(capsys, command, "--group", team.group_id, "--item", nowhere)
        assert code == 1
        assert err == f"No setup or material has the ID {nowhere}. Nothing was changed."


def test_req_gr_100_share_and_unshare_an_item_of_a_deactivated_owner(
    team: Team, capsys: Capture
) -> None:
    setup_id = create_setup(team.anna, "O-ring demo")
    version = get_setup(team.bert, setup_id)["version"]
    deactivate_account("anna@example.com")
    # Also with a group the owner is not in.
    for group_id, name in ((team.group_id, "O-ring team"), (team.other_group_id, "Materials team")):
        argv = ("--group", group_id, "--item", setup_id)
        code, out, _, _ = _run(capsys, "share", *argv)
        assert (code, out) == (0, f"Shared O-ring demo with {name}.\n")
    assert get_setup(team.bert, setup_id)["may_change"] is True

    for group_id, name in ((team.group_id, "O-ring team"), (team.other_group_id, "Materials team")):
        argv = ("--group", group_id, "--item", setup_id)
        code, out, _, _ = _run(capsys, "unshare", *argv)
        assert (code, out) == (0, f"O-ring demo is no longer shared with {name}.\n")
    body = get_setup(team.bert, setup_id)
    assert (body["shared_with"], body["may_change"], body["version"]) == ([], False, version)


def test_req_gr_101_predefined_or_unowned_item_cannot_be_shared(
    team: Team, capsys: Capture
) -> None:
    setup_id = create_setup(team.anna, "O-ring demo")
    with session_scope() as s:
        s.execute(update(Setup).where(Setup.id == uuid.UUID(setup_id)).values(owner_id=None))
    reasons = {
        str(STEEL_ID): "Predefined materials cannot be shared.",
        setup_id: "An item without an owner cannot be shared.",
    }
    for item, reason in reasons.items():
        code, out, err, _ = _run(capsys, "share", "--group", team.group_id, "--item", item)
        assert (code, out, err) == (1, "", f"{reason} Nothing was changed.")
    assert get_setup(team.anna, setup_id)["shared_with"] == []


def test_req_gr_101_materials_are_refused_until_they_can_be_shared(
    team: Team, owned_material: dict[str, str], capsys: Capture
) -> None:
    item = owned_material["material_id"]
    code, _, err, _ = _run(capsys, "share", "--group", team.group_id, "--item", item)
    assert (code, err) == (1, "Materials cannot be shared yet. Nothing was changed.")


def test_req_gr_102_delete_reports_the_sharings_lost(team: Team, capsys: Capture) -> None:
    for name in ("First", "Second"):
        share_setup(team.anna, create_setup(team.anna, name), team.group_id)

    code, out, _, _ = _run(capsys, "delete", "--group", team.group_id)

    message = "Deleted O-ring team; 2 setups and 0 materials are no longer shared.\n"
    assert (code, out) == (0, message)
    assert team.anna.get(f"/api/v1/groups/{team.group_id}").status_code == 404
    assert [s["shared_with"] for s in team.anna.get("/api/v1/setups").json()] == [[], []]


def test_req_gr_114_each_run_writes_one_event_without_names(team: Team, capsys: Capture) -> None:
    setup_id = create_setup(team.anna, "O-ring demo")
    bert = team.account_ids["bert"]
    group = ("--group", team.group_id)
    runs: list[tuple[tuple[str, ...], dict[str, Any]]] = [
        (("list",), {"outcome": "ok"}),
        (
            ("make-manager", *group, "--account", "bert@example.com"),
            {"group_id": team.group_id, "account_id": bert, "outcome": "ok"},
        ),
        (
            ("make-manager", *group, "--account", "clara@example.com"),
            {"account_id": team.account_ids["clara"], "outcome": "not_a_member"},
        ),
        (
            ("share", *group, "--item", setup_id),
            {"group_id": team.group_id, "item_id": setup_id, "outcome": "ok"},
        ),
        (("unshare", *group, "--item", setup_id), {"item_id": setup_id, "outcome": "ok"}),
        (("delete", *group), {"group_id": team.group_id, "setups": 0, "materials": 0}),
        (("delete", *group), {"group_id": team.group_id, "outcome": "group_not_found"}),
    ]
    for argv, expected in runs:
        _, _, _, events = _run(capsys, *argv)
        [event] = events
        assert event["subcommand"] == argv[0]
        assert expected.items() <= event.items(), argv
        for name in ("example.com", "Example", "O-ring"):
            assert name not in json.dumps(event), argv


def test_req_gr_100_usage_errors_exit_2(capsys: Capture) -> None:
    for argv in ((), ("share",), ("delete", "--group", "not-an-id"), ("unknown",)):
        assert groups_command.main(list(argv)) == 2


def test_req_gr_100_two_groups_are_listed_by_name(team: Team, capsys: Capture) -> None:
    create_group(team.anna, "a first group")
    _, out, _, _ = _run(capsys, "list")
    names = ["a first group", "Materials team", "O-ring team"]
    positions = [out.index(name) for name in names]
    assert positions == sorted(positions)
