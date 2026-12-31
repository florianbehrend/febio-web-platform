"""US5 the administration record (spec 013, REQ-AD-060 to REQ-AD-068).

Carla is the administrator (``admin_api``); Anna is the account she acts on.
"""

import io
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import update

from febio_platform import administration
from febio_platform.app.accounts import main
from febio_platform.core.db import session_scope
from febio_platform.identity.internal.models import Account
from tests.administration_requests import ADMIN_TEMPORARY_PASSWORD
from tests.conftest import openapi_schema
from tests.integration.administration_helpers import (
    ACCOUNTS,
    RECORD,
    Log,
    account_url,
    assert_refused,
    entry_facts,
    record_entries,
)
from tests.integration.conftest import (
    CARLA,
    NEW_TEST_PASSWORD,
    OTHER_TEST_PASSWORD,
    TEST_PASSWORD,
    TEST_SIGN_IN_NAME,
    MakeAccount,
    account_id_of,
    all_accounts,
    make_administrator,
    signed_in_as,
)

pytestmark = pytest.mark.integration

DAN = "dan@example.com"
NEW_ACCOUNT = {
    "sign_in_name": DAN,
    "display_name": "Dan Example",
    "temporary_password": ADMIN_TEMPORARY_PASSWORD,
}


def run(argv: list[str], password: str | None = None) -> int:
    return main(argv, stdin=io.StringIO(f"{password}\n" if password else ""))


def page(client: TestClient, **params: Any) -> dict[str, Any]:
    response = client.get(RECORD, params=params)
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


def test_req_ad_060_each_changing_operation_writes_one_entry_with_actor_target_and_outcome(
    admin_api: TestClient, make_account: MakeAccount
) -> None:
    make_account()
    anna, carla = account_id_of(TEST_SIGN_IN_NAME), account_id_of(CARLA)
    signed_in_as(TEST_SIGN_IN_NAME)

    dan = admin_api.post(ACCOUNTS, json=NEW_ACCOUNT).json()["account_id"]
    admin_api.put(
        account_url(anna, "temporary-password"),
        json={"temporary_password": ADMIN_TEMPORARY_PASSWORD},
    )
    admin_api.put(account_url(anna, "administrator"))
    admin_api.delete(account_url(anna, "administrator"))
    admin_api.post(account_url(anna, "deactivate"))
    admin_api.post(account_url(anna, "reactivate"))

    entries = record_entries()
    assert [(e.action, str(e.target_id), e.target_name, e.details) for e in entries] == [
        ("account_created", dan, "Dan Example", {}),
        ("temporary_password_set", str(anna), "Anna Example", {"sessions_ended": 1}),
        ("administrator_granted", str(anna), "Anna Example", {}),
        ("administrator_revoked", str(anna), "Anna Example", {}),
        (
            "account_deactivated",
            str(anna),
            "Anna Example",
            {"sessions_ended": 0, "role_removed": False},
        ),
        ("account_reactivated", str(anna), "Anna Example", {}),
    ]
    for entry in entries:
        assert (entry.actor_kind, entry.actor_account_id, entry.actor_name) == (
            "administrator",
            carla,
            "Carla Example",
        )
        assert (entry.target_kind, entry.outcome, entry.reason) == ("account", "done", None)
        assert entry.created_at is not None


def test_req_ad_060_refused_action_writes_a_refused_entry_with_its_reason(
    admin_api: TestClient, make_account: MakeAccount
) -> None:
    make_account()
    carla = account_id_of(CARLA)
    unknown = "00000000-0000-4000-8000-000000000000"

    assert admin_api.delete(account_url(carla, "administrator")).status_code == 409
    assert admin_api.post(account_url(carla, "deactivate")).status_code == 409
    assert admin_api.post(account_url(unknown, "deactivate")).status_code == 404
    assert admin_api.post(ACCOUNTS, json={**NEW_ACCOUNT, "sign_in_name": CARLA}).status_code == 409

    assert [entry_facts(entry) for entry in record_entries()] == [
        (
            "administrator_revoked",
            "administrator",
            "Carla Example",
            "refused",
            "last_administrator",
        ),
        ("account_deactivated", "administrator", "Carla Example", "refused", "own_account"),
        # The request named nothing that exists: no target (data-model.md).
        ("account_deactivated", "administrator", None, "refused", "not_found"),
        ("account_created", "administrator", "Dan Example", "refused", "duplicate_sign_in_name"),
    ]
    assert [entry.target_id for entry in record_entries()] == [carla, carla, None, None]
    assert [a.sign_in_name for a in all_accounts()] == [TEST_SIGN_IN_NAME, CARLA]


def test_req_ad_061_entry_keeps_the_names_as_they_were_at_the_time(
    admin_api: TestClient, make_account: MakeAccount
) -> None:
    """Pull request 3 adds the case of a deleted group; names are stored as text."""
    make_account()
    anna = account_id_of(TEST_SIGN_IN_NAME)
    admin_api.post(account_url(anna, "deactivate"))

    with session_scope() as session:
        session.execute(update(Account).values(display_name="Renamed"))

    [entry] = page(admin_api)["entries"]
    assert (entry["actor_name"], entry["target_name"]) == ("Carla Example", "Anna Example")


def test_req_ad_062_record_is_paged_newest_first_and_refused_to_plain_users(
    admin_api: TestClient, make_account: MakeAccount
) -> None:
    make_account()
    anna = account_id_of(TEST_SIGN_IN_NAME)
    for _ in range(3):
        admin_api.put(account_url(anna, "administrator"))
        admin_api.delete(account_url(anna, "administrator"))
    admin_api.post(account_url(anna, "deactivate"))  # 7 entries

    first = page(admin_api, limit=3)
    second = page(admin_api, limit=3, cursor=first["next_cursor"])
    third = page(admin_api, limit=3, cursor=second["next_cursor"])

    assert [len(p["entries"]) for p in (first, second, third)] == [3, 3, 1]
    assert third["next_cursor"] is None
    actions = [e["action"] for p in (first, second, third) for e in p["entries"]]
    assert actions[0] == "account_deactivated"  # newest first
    assert actions[1:] == ["administrator_revoked", "administrator_granted"] * 3
    ids = [e["entry_id"] for p in (first, second, third) for e in p["entries"]]
    assert ids == sorted(ids, reverse=True) and len(set(ids)) == 7
    assert set(first["entries"][0]) == {
        "entry_id",
        "created_at",
        "actor_kind",
        "actor_name",
        "action",
        "target_kind",
        "target_name",
        "details",
        "outcome",
        "reason",
    }
    assert len(page(admin_api)["entries"]) == 7  # default page size 50
    for params in ({"limit": 0}, {"limit": 201}, {"cursor": "x"}):
        assert admin_api.get(RECORD, params=params).status_code == 422

    admin_api.post(account_url(anna, "reactivate"))
    assert_refused(signed_in_as(TEST_SIGN_IN_NAME).get(RECORD), 403, "Not allowed")


def test_req_ad_063_api_offers_no_way_to_change_or_delete_an_entry(
    admin_api: TestClient,
) -> None:
    paths = openapi_schema()["paths"]
    record_paths = {path: set(item) for path, item in paths.items() if "/record" in path}
    assert record_paths == {RECORD: {"get"}}
    for method in ("post", "put", "patch", "delete"):
        assert admin_api.request(method, RECORD).status_code == 405
        assert admin_api.request(method, RECORD + "/1").status_code == 404


def test_req_ad_065_account_commands_write_entries_as_server_command(
    clean_db: None, capsys: pytest.CaptureFixture[str]
) -> None:
    name = ["--sign-in-name", CARLA]
    assert run(["create", *name, "--display-name", "Carla", "--password-stdin"], TEST_PASSWORD) == 0
    assert run(["grant-admin", *name]) == 0
    assert run(["set-password", *name, "--password-stdin"], NEW_TEST_PASSWORD) == 0
    assert run(["revoke-admin", *name]) == 1  # the last administrator: refused, no entry
    assert run(["deactivate", *name]) == 1
    assert run(["create", *name, "--display-name", "Carla", "--password-stdin"], TEST_PASSWORD) == 1
    assert run(["list"]) == 0  # a read: no entry (REQ-AD-068)
    emre = ["--sign-in-name", "emre@example.com"]
    assert run(["create", *emre, "--display-name", "Emre", "--password-stdin"], TEST_PASSWORD) == 0
    assert run(["grant-admin", *emre]) == 0
    assert run(["deactivate", *emre]) == 0
    assert run(["reactivate", *emre]) == 0
    capsys.readouterr()

    entries = record_entries()
    assert [(e.action, e.target_name, e.details) for e in entries] == [
        ("account_created", "Carla", {}),
        ("administrator_granted", "Carla", {}),
        ("password_set_by_command", "Carla", {"sessions_ended": 0}),
        ("account_created", "Emre", {}),
        ("administrator_granted", "Emre", {}),
        ("account_deactivated", "Emre", {"sessions_ended": 0, "role_removed": True}),
        ("account_reactivated", "Emre", {}),
    ]
    for entry in entries:
        assert (entry.actor_kind, entry.actor_account_id, entry.actor_name) == (
            "server_command",
            None,
            None,
        )
        assert (entry.outcome, entry.reason) == ("done", None)
    shown = page(signed_in_as(CARLA))["entries"]
    assert {(e["actor_kind"], e["actor_name"]) for e in shown} == {("server_command", None)}


def test_req_ad_065_command_change_and_its_entry_are_one_transaction(
    clean_db: None, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def broken(*_args: object, **_kwargs: object) -> None:
        raise RuntimeError("the record cannot be written")

    monkeypatch.setattr(administration, "record_command", broken)
    argv = ["create", "--sign-in-name", CARLA, "--display-name", "Carla", "--password-stdin"]

    with pytest.raises(RuntimeError):
        run(argv, TEST_PASSWORD)

    assert all_accounts() == []  # the change was rolled back with its entry
    assert record_entries() == []
    assert '"account_command"' not in capsys.readouterr().err  # logged only after the commit


def test_req_ad_060_action_and_its_entry_are_one_transaction_in_the_app(
    admin_api: TestClient, make_account: MakeAccount, monkeypatch: pytest.MonkeyPatch
) -> None:
    from febio_platform.administration.internal import accounts

    def broken(*_args: object, **_kwargs: object) -> None:
        raise RuntimeError("the record cannot be written")

    make_account()
    monkeypatch.setattr(accounts, "add_entry", broken)

    response = admin_api.post(account_url(account_id_of(TEST_SIGN_IN_NAME), "deactivate"))

    assert response.status_code == 500
    assert [a.is_active for a in all_accounts()] == [True, True]


def test_req_ad_066_no_entry_and_no_log_event_contains_a_password(
    admin_api: TestClient,
    make_account: MakeAccount,
    log_capture: Log,
    capsys: pytest.CaptureFixture[str],
) -> None:
    make_account()
    anna = account_id_of(TEST_SIGN_IN_NAME)
    log_capture.clear()
    responses = [
        admin_api.post(ACCOUNTS, json=NEW_ACCOUNT),
        admin_api.post(ACCOUNTS, json=NEW_ACCOUNT),  # refused: duplicate
        admin_api.post(
            ACCOUNTS,
            json={**NEW_ACCOUNT, "sign_in_name": "x@example.com", "temporary_password": "short-pw"},
        ),
        admin_api.put(
            account_url(anna, "temporary-password"),
            json={"temporary_password": ADMIN_TEMPORARY_PASSWORD},
        ),
        admin_api.put(
            account_url(anna, "temporary-password"), json={"temporary_password": "short-pw"}
        ),
        admin_api.get(ACCOUNTS),
        admin_api.get(RECORD),
    ]
    assert [r.status_code for r in responses] == [201, 409, 422, 200, 422, 200, 200]
    assert (
        run(
            ["set-password", "--sign-in-name", TEST_SIGN_IN_NAME, "--password-stdin"],
            OTHER_TEST_PASSWORD,
        )
        == 0
    )
    captured = capsys.readouterr()

    everything = (
        "".join(r.text for r in responses)
        + str(log_capture)
        + captured.out
        + captured.err
        + str([(e.target_name, e.details, e.reason) for e in record_entries()])
        + str(openapi_schema())
    )
    for secret in (ADMIN_TEMPORARY_PASSWORD, "short-pw", OTHER_TEST_PASSWORD, "argon2"):
        assert secret not in everything


def test_req_ad_068_lists_previews_and_reading_the_record_write_no_entry(
    admin_api: TestClient, make_account: MakeAccount, log_capture: Log
) -> None:
    make_account()
    make_administrator(TEST_SIGN_IN_NAME)
    log_capture.clear()

    for _ in range(2):
        assert admin_api.get(ACCOUNTS).status_code == 200
        assert admin_api.get(RECORD).status_code == 200
    assert admin_api.get(RECORD, params={"limit": 0}).status_code == 422  # a refused read

    assert record_entries() == []
    assert page(admin_api) == {"entries": [], "next_cursor": None}
    assert [e for e in log_capture if e["event"] == "administration_action"] == []
