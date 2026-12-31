"""US1 accounts in the app (spec 013, REQ-AD-010 to REQ-AD-016, REQ-AD-020, REQ-AD-064,
REQ-AD-068, REQ-AD-070).

Carla is the administrator (``admin_api``).
"""

from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from tests.administration_requests import ADMIN_TEMPORARY_PASSWORD
from tests.conftest import make_settings
from tests.integration.administration_helpers import (
    ACCOUNTS,
    Log,
    account_rows,
    account_url,
    assert_refused,
    events,
    listed,
    record_entries,
)
from tests.integration.conftest import (
    CARLA,
    TEST_PASSWORD,
    TEST_SIGN_IN_NAME,
    MakeAccount,
    account_id_of,
    deactivate_account,
    signed_in_as,
)

pytestmark = pytest.mark.integration

SESSION = "/api/v1/auth/session"
DAN = "dan@example.com"
NEW_ACCOUNT = {
    "sign_in_name": " Dan@Example.com ",
    "display_name": "Dan Example",
    "temporary_password": ADMIN_TEMPORARY_PASSWORD,
}


def sign_in(name: str, password: str) -> tuple[TestClient, int]:
    from febio_platform.app.main import create_app

    client = TestClient(create_app(make_settings()), raise_server_exceptions=False)
    status = client.post(SESSION, json={"sign_in_name": name, "password": password}).status_code
    return client, status


def test_req_ad_010_list_has_sign_in_names_for_administrators_and_no_password_data(
    admin_api: TestClient, make_account: MakeAccount
) -> None:
    make_account()
    deactivate_account(TEST_SIGN_IN_NAME)

    response = admin_api.get(ACCOUNTS)

    assert response.status_code == 200
    anna, carla = response.json()  # ordered by sign-in name
    assert set(anna) == {
        "account_id",
        "sign_in_name",
        "display_name",
        "is_active",
        "is_administrator",
        "must_change_password",
        "temporary_password_expires_at",
        "created_at",
        "last_sign_in_at",
    }
    assert (anna["sign_in_name"], anna["display_name"], anna["is_active"]) == (
        TEST_SIGN_IN_NAME,
        "Anna Example",
        False,
    )
    assert (carla["sign_in_name"], carla["is_active"], carla["is_administrator"]) == (
        CARLA,
        True,
        True,
    )
    assert anna["must_change_password"] is False
    assert anna["temporary_password_expires_at"] is None
    assert "argon2" not in response.text


def test_req_ad_011_create_account_with_temporary_password(admin_api: TestClient) -> None:
    created = admin_api.post(ACCOUNTS, json=NEW_ACCOUNT)

    assert created.status_code == 201, created.text
    body = created.json()
    assert (body["sign_in_name"], body["display_name"]) == (DAN, "Dan Example")  # REQ-AU-004
    assert (body["is_active"], body["is_administrator"]) == (True, False)
    assert ADMIN_TEMPORARY_PASSWORD not in created.text  # REQ-AD-016
    assert listed(admin_api)[DAN]["account_id"] == body["account_id"]
    client, status = sign_in(DAN, ADMIN_TEMPORARY_PASSWORD)
    assert status == 200
    assert client.get(SESSION).json()["must_change_password"] is True


def test_req_ad_020_account_created_or_reset_in_the_app_is_marked_must_change_password(
    admin_api: TestClient, make_account: MakeAccount
) -> None:
    make_account()
    created = admin_api.post(ACCOUNTS, json=NEW_ACCOUNT).json()
    assert created["must_change_password"] is True

    reset = admin_api.put(
        account_url(account_id_of(TEST_SIGN_IN_NAME), "temporary-password"),
        json={"temporary_password": ADMIN_TEMPORARY_PASSWORD},
    )

    assert reset.status_code == 200, reset.text
    assert reset.json()["must_change_password"] is True
    assert ADMIN_TEMPORARY_PASSWORD not in reset.text
    states = listed(admin_api)
    assert states[TEST_SIGN_IN_NAME]["must_change_password"] is True
    assert states[CARLA]["must_change_password"] is False


def test_req_ad_011_duplicate_sign_in_name_and_password_rule_are_refused(
    admin_api: TestClient, make_account: MakeAccount
) -> None:
    make_account()
    before = account_rows()

    duplicate = admin_api.post(ACCOUNTS, json={**NEW_ACCOUNT, "sign_in_name": " ANNA@example.com "})
    assert_refused(duplicate, 409, "Sign-in name taken")

    short = admin_api.post(ACCOUNTS, json={**NEW_ACCOUNT, "temporary_password": "short"})
    assert short.status_code == 422
    assert short.json()["errors"] == [
        {
            "field": "temporary_password",
            "message": "The password must have at least 12 characters.",
        }
    ]
    same = admin_api.post(ACCOUNTS, json={**NEW_ACCOUNT, "temporary_password": DAN})
    assert same.status_code == 422  # REQ-AU-052: not the sign-in name
    invalid = admin_api.post(ACCOUNTS, json={**NEW_ACCOUNT, "sign_in_name": "d"})
    assert invalid.status_code == 422
    assert invalid.json()["errors"][0]["field"] == "sign_in_name"

    assert account_rows() == before
    # A refused action is in the record; an invalid body is not (rest-api.md, "Refusals").
    assert [(e.outcome, e.reason, e.target_id) for e in record_entries()] == [
        ("refused", "duplicate_sign_in_name", None),
        ("refused", "password_rule", None),
        ("refused", "password_rule", None),
    ]
    for response in (duplicate, short, same, invalid):
        assert ADMIN_TEMPORARY_PASSWORD not in response.text
        assert "short" not in response.json().get("detail", "")


def test_req_ad_012_temporary_password_ends_all_sessions_of_the_account(
    admin_api: TestClient, make_account: MakeAccount
) -> None:
    make_account()
    first, second = signed_in_as(TEST_SIGN_IN_NAME), signed_in_as(TEST_SIGN_IN_NAME)
    assert first.get(SESSION).status_code == second.get(SESSION).status_code == 200

    reset = admin_api.put(
        account_url(account_id_of(TEST_SIGN_IN_NAME), "temporary-password"),
        json={"temporary_password": ADMIN_TEMPORARY_PASSWORD},
    )

    assert reset.status_code == 200, reset.text
    assert first.get(SESSION).status_code == second.get(SESSION).status_code == 401
    assert sign_in(TEST_SIGN_IN_NAME, TEST_PASSWORD)[1] == 401  # the old password is gone
    assert sign_in(TEST_SIGN_IN_NAME, ADMIN_TEMPORARY_PASSWORD)[1] == 200
    assert record_entries()[-1].details == {"sessions_ended": 2}
    assert admin_api.get(SESSION).status_code == 200  # the administrator's session stays


def test_req_ad_013_deactivate_and_reactivate(
    admin_api: TestClient, make_account: MakeAccount
) -> None:
    make_account()
    anna = account_id_of(TEST_SIGN_IN_NAME)
    client = signed_in_as(TEST_SIGN_IN_NAME)

    deactivated = admin_api.post(account_url(anna, "deactivate"))
    assert deactivated.status_code == 200, deactivated.text
    assert deactivated.json()["is_active"] is False
    assert client.get(SESSION).status_code == 401
    assert sign_in(TEST_SIGN_IN_NAME, TEST_PASSWORD)[1] == 401

    reactivated = admin_api.post(account_url(anna, "reactivate"))
    assert reactivated.status_code == 200, reactivated.text
    assert reactivated.json()["is_active"] is True
    assert client.get(SESSION).status_code == 401  # old sessions stay ended (REQ-AU-050)
    assert sign_in(TEST_SIGN_IN_NAME, TEST_PASSWORD)[1] == 200

    unknown = "00000000-0000-4000-8000-000000000000"
    assert_refused(admin_api.post(account_url(unknown, "deactivate")), 404, "Account not found")
    assert_refused(admin_api.post(account_url(unknown, "reactivate")), 404, "Account not found")
    assert admin_api.post(account_url("not-an-id", "deactivate")).status_code == 422


def test_req_ad_014_own_account_cannot_be_deactivated_or_reset(
    admin_api: TestClient, make_account: MakeAccount
) -> None:
    make_account()  # so that Carla is not refused as the only account
    carla = account_id_of(CARLA)
    before = account_rows()

    deactivate = admin_api.post(account_url(carla, "deactivate"))
    reset = admin_api.put(
        account_url(carla, "temporary-password"),
        json={"temporary_password": ADMIN_TEMPORARY_PASSWORD},
    )

    assert assert_refused(deactivate, 409, "Own account")["detail"] == (
        "You cannot deactivate your own account."
    )
    assert "own account" in assert_refused(reset, 409, "Own account")["detail"]
    assert account_rows() == before
    assert admin_api.get(SESSION).status_code == 200
    assert [(e.action, e.reason, e.target_name) for e in record_entries()] == [
        ("account_deactivated", "own_account", "Carla Example"),
        ("temporary_password_set", "own_account", "Carla Example"),
    ]


def test_req_ad_070_plain_users_never_see_sign_in_names(
    admin_api: TestClient, make_account: MakeAccount
) -> None:
    make_account()
    anna = signed_in_as(TEST_SIGN_IN_NAME)

    assert CARLA in admin_api.get(ACCOUNTS).text
    refused = anna.get(ACCOUNTS)
    assert refused.status_code == 403
    assert CARLA not in refused.text
    # The own sign-in name in the own session answer is all a plain user gets (REQ-AU-015).
    for path in (SESSION, "/api/v1/setups", "/api/v1/materials"):
        assert CARLA not in anna.get(path).text


def test_req_ad_064_action_in_the_app_logs_one_event_and_no_account_command(
    admin_api: TestClient, make_account: MakeAccount, log_capture: Log
) -> None:
    make_account()
    anna, carla = account_id_of(TEST_SIGN_IN_NAME), account_id_of(CARLA)
    signed_in_as(TEST_SIGN_IN_NAME)
    log_capture.clear()

    assert admin_api.post(account_url(anna, "deactivate")).status_code == 200
    assert admin_api.delete(account_url(carla, "administrator")).status_code == 409

    done, refused = events(log_capture, "administration_action")
    assert {key: done[key] for key in done if key not in {"event", "log_level"}} == {
        "action": "account_deactivated",
        "actor_account_id": str(carla),
        "target_kind": "account",
        "target_id": str(anna),
        "outcome": "done",
        "reason": None,
        "sessions_ended": 1,
        "role_removed": False,
    }
    assert (refused["action"], refused["outcome"], refused["reason"], refused["log_level"]) == (
        "administrator_revoked",
        "refused",
        "last_administrator",
        "warning",
    )
    assert events(log_capture, "account_command") == []
    text = str(events(log_capture, "administration_action"))
    for name in (TEST_SIGN_IN_NAME, CARLA, "Anna", "Carla"):
        assert name not in text


def test_req_ad_068_listing_accounts_logs_no_event(admin_api: TestClient, log_capture: Log) -> None:
    log_capture.clear()

    assert admin_api.get(ACCOUNTS).status_code == 200

    assert events(log_capture, "administration_action") == []
    assert events(log_capture, "account_command") == []
    assert record_entries() == []


def test_req_ad_023_answer_states_when_the_temporary_password_stops_working(
    make_account: MakeAccount,
) -> None:
    from febio_platform.app.main import create_app
    from tests.integration.conftest import make_administrator, open_session

    make_account(CARLA, TEST_PASSWORD, "Carla Example")
    make_administrator(CARLA)
    client = TestClient(create_app(make_settings(temporary_password_valid_days=3)))
    client.cookies.set("febio_session", open_session(CARLA), path="/api")

    created = client.post(ACCOUNTS, json=NEW_ACCOUNT).json()

    expires_at = datetime.fromisoformat(created["temporary_password_expires_at"])
    set_at = account_rows()[DAN][5]
    assert expires_at - set_at == timedelta(days=3)
    assert (
        listed(client)[DAN]["temporary_password_expires_at"]
        == (created["temporary_password_expires_at"])
    )
