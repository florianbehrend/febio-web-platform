"""US2 the administrator role (spec 013, REQ-AD-001 to REQ-AD-009, REQ-AD-067).

Carla is an administrator (``admin_api``); Anna is a plain user (``api`` or ``make_account``).
"""

import threading
from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient
from httpx import Response
from pydantic import SecretStr

from tests.administration_requests import ADMIN_TEMPORARY_PASSWORD
from tests.integration.administration_helpers import (
    ACCOUNTS,
    RECORD,
    Log,
    account_rows,
    account_url,
    assert_refused,
    events,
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
    age_temporary_password,
    all_accounts,
    deactivate_account,
    make_administrator,
    make_temporary_account,
    set_account_password,
    signed_in_as,
)

pytestmark = pytest.mark.integration

SESSION = "/api/v1/auth/session"
EMRE = "emre@example.com"
LAST_ADMINISTRATOR = (
    "The platform needs at least one active administrator whose password is not temporary."
)


def administrators() -> list[str]:
    return sorted(a.sign_in_name for a in all_accounts() if a.is_administrator)


def test_req_ad_001_new_account_is_not_an_administrator(
    admin_api: TestClient, make_account: MakeAccount
) -> None:
    assert make_account().is_administrator is False
    created = admin_api.post(
        ACCOUNTS,
        json={
            "sign_in_name": "dan@example.com",
            "display_name": "Dan Example",
            "temporary_password": ADMIN_TEMPORARY_PASSWORD,
        },
    )
    assert created.status_code == 201, created.text
    assert created.json()["is_administrator"] is False
    assert administrators() == [CARLA]


def test_req_ad_008_session_answer_states_role_and_must_change_password(
    admin_api: TestClient, make_account: MakeAccount
) -> None:
    make_account()
    make_temporary_account("dan@example.com", ADMIN_TEMPORARY_PASSWORD)

    def states(client: TestClient) -> tuple[bool, bool]:
        body = client.get(SESSION).json()
        return body["is_administrator"], body["must_change_password"]

    assert states(admin_api) == (True, False)
    assert states(signed_in_as(TEST_SIGN_IN_NAME)) == (False, False)
    assert states(signed_in_as("dan@example.com")) == (False, True)
    # The sign-in answer states them too, so the frontend needs no second request.
    fresh = TestClient(admin_api.app)
    signed_in = fresh.post(SESSION, json={"sign_in_name": CARLA, "password": OTHER_TEST_PASSWORD})
    assert signed_in.status_code == 200
    assert (signed_in.json()["is_administrator"], signed_in.json()["must_change_password"]) == (
        True,
        False,
    )


def test_req_ad_007_plain_user_is_refused_and_nothing_changes(
    admin_api: TestClient, make_account: MakeAccount
) -> None:
    make_account()
    anna = signed_in_as(TEST_SIGN_IN_NAME)
    before = account_rows()

    for response in (
        anna.get(ACCOUNTS),
        anna.put(account_url(account_id_of(TEST_SIGN_IN_NAME), "administrator")),
        anna.post(account_url(account_id_of(CARLA), "deactivate")),
        anna.get(RECORD),
    ):
        problem = assert_refused(response, 403, "Not allowed")
        assert problem["code"] == "not_administrator"  # told from other 403 answers

    assert account_rows() == before
    assert record_entries() == []
    assert administrators() == [CARLA]


def test_req_ad_067_refused_non_administrator_logs_one_event_with_account_and_operation(
    admin_api: TestClient, make_account: MakeAccount, log_capture: Log
) -> None:
    make_account()
    anna = signed_in_as(TEST_SIGN_IN_NAME)
    log_capture.clear()

    assert anna.get(ACCOUNTS).status_code == 403

    [event] = events(log_capture, "administration_refused")
    assert event["account_id"] == str(account_id_of(TEST_SIGN_IN_NAME))
    assert event["operation_id"] == "adminListAccounts"
    assert event["reason"] == "not_administrator"
    assert event["log_level"] == "warning"
    assert TEST_SIGN_IN_NAME not in str(event) and "Anna" not in str(event)
    assert events(log_capture, "administration_action") == []


def test_req_ad_067_refused_password_change_required_logs_one_event(
    make_account: MakeAccount, log_capture: Log
) -> None:
    make_account()
    dan = make_temporary_account("dan@example.com", ADMIN_TEMPORARY_PASSWORD)
    client = signed_in_as("dan@example.com")
    log_capture.clear()

    response = client.get("/api/v1/setups")

    problem = assert_refused(response, 403, "Password change required")
    assert problem["code"] == "password_change_required"
    [event] = events(log_capture, "administration_refused")
    assert event["account_id"] == str(dan.account_id)
    assert event["operation_id"] == "listSetups"
    assert event["reason"] == "password_change_required"
    assert "dan" not in str(event).lower().replace(str(dan.account_id), "")


def test_req_ad_003_administrator_grants_and_revokes_the_role(
    admin_api: TestClient, make_account: MakeAccount
) -> None:
    make_account()
    anna = account_id_of(TEST_SIGN_IN_NAME)

    granted = admin_api.put(account_url(anna, "administrator"))
    assert granted.status_code == 200, granted.text
    assert granted.json()["is_administrator"] is True
    assert administrators() == [TEST_SIGN_IN_NAME, CARLA]

    revoked = admin_api.delete(account_url(anna, "administrator"))
    assert revoked.status_code == 200, revoked.text
    assert revoked.json()["is_administrator"] is False
    assert administrators() == [CARLA]

    assert_refused(
        admin_api.put(account_url("00000000-0000-4000-8000-000000000000", "administrator")),
        404,
        "Account not found",
    )


def test_req_ad_003_deactivated_account_cannot_get_the_role(
    admin_api: TestClient, make_account: MakeAccount
) -> None:
    make_account()
    deactivate_account(TEST_SIGN_IN_NAME)

    response = admin_api.put(account_url(account_id_of(TEST_SIGN_IN_NAME), "administrator"))

    assert_refused(response, 409, "Account deactivated")
    assert administrators() == [CARLA]
    assert record_entries()[-1].reason == "target_deactivated"


def test_req_ad_006_role_change_takes_effect_at_the_next_request_without_new_sign_in(
    admin_api: TestClient, make_account: MakeAccount
) -> None:
    make_account()
    anna = signed_in_as(TEST_SIGN_IN_NAME)
    anna_id = account_id_of(TEST_SIGN_IN_NAME)
    assert anna.get(ACCOUNTS).status_code == 403

    assert admin_api.put(account_url(anna_id, "administrator")).status_code == 200
    assert anna.get(ACCOUNTS).status_code == 200  # the same session

    assert admin_api.delete(account_url(anna_id, "administrator")).status_code == 200
    assert anna.get(ACCOUNTS).status_code == 403
    assert anna.get(SESSION).json()["is_administrator"] is False


def test_req_ad_004_last_administrator_cannot_lose_the_role(admin_api: TestClient) -> None:
    carla = account_id_of(CARLA)
    before = account_rows()

    response = admin_api.delete(account_url(carla, "administrator"))

    problem = assert_refused(response, 409, "Last administrator")
    assert problem["detail"] == LAST_ADMINISTRATOR
    assert account_rows() == before
    [entry] = record_entries()
    assert (entry.action, entry.outcome, entry.reason) == (
        "administrator_revoked",
        "refused",
        "last_administrator",
    )


def test_req_ad_004_administrator_may_give_up_the_own_role_when_another_remains(
    admin_api: TestClient, make_account: MakeAccount
) -> None:
    make_account()
    make_administrator(TEST_SIGN_IN_NAME)

    assert admin_api.delete(account_url(account_id_of(CARLA), "administrator")).status_code == 200

    assert administrators() == [TEST_SIGN_IN_NAME]
    assert admin_api.get(ACCOUNTS).status_code == 403


def test_req_ad_004_last_administrator_cannot_be_deactivated(
    admin_api: TestClient, make_account: MakeAccount
) -> None:
    """In the app the own account is refused first (REQ-AD-014); the core refuses the last
    administrator whoever asks, which is what the command relies on."""
    from febio_platform import identity
    from febio_platform.core.db import session_scope

    carla = account_id_of(CARLA)
    before = account_rows()

    assert_refused(admin_api.post(account_url(carla, "deactivate")), 409, "Own account")
    with pytest.raises(identity.LastAdministrator), session_scope() as session:
        identity.deactivate(carla, session=session)

    assert account_rows() == before
    assert admin_api.get(ACCOUNTS).status_code == 200  # the session did not end


@pytest.mark.parametrize("age_days", [0, 30], ids=["still valid", "expired"])
def test_req_ad_004_administrator_with_a_temporary_password_does_not_count(
    admin_api: TestClient, age_days: int
) -> None:
    """Issue 186: Dan may never replace the password, and then nobody could sign in."""
    from febio_platform import identity
    from febio_platform.core.db import session_scope

    make_temporary_account("dan@example.com", ADMIN_TEMPORARY_PASSWORD)
    dan = make_administrator("dan@example.com")
    age_temporary_password("dan@example.com", age_days)
    carla = account_id_of(CARLA)
    before = account_rows()

    response = admin_api.delete(account_url(carla, "administrator"))
    problem = assert_refused(response, 409, "Last administrator")
    assert problem["detail"] == LAST_ADMINISTRATOR
    with pytest.raises(identity.LastAdministrator), session_scope() as session:
        identity.deactivate(carla, session=session)
    assert account_rows() == before

    # The other way round nothing is lost: Carla remains.
    assert admin_api.delete(account_url(dan, "administrator")).status_code == 200
    assert administrators() == [CARLA]


def test_req_ad_004_administrator_counts_after_replacing_the_temporary_password(
    admin_api: TestClient,
) -> None:
    make_temporary_account("dan@example.com", ADMIN_TEMPORARY_PASSWORD)
    make_administrator("dan@example.com")
    changed = signed_in_as("dan@example.com").post(
        "/api/v1/auth/password",
        json={"current_password": ADMIN_TEMPORARY_PASSWORD, "new_password": NEW_TEST_PASSWORD},
    )
    assert changed.is_success, changed.text

    assert admin_api.delete(account_url(account_id_of(CARLA), "administrator")).status_code == 200
    assert administrators() == ["dan@example.com"]


def test_req_ad_005_deactivation_removes_the_role_and_reactivation_does_not_restore_it(
    admin_api: TestClient, make_account: MakeAccount
) -> None:
    make_account(EMRE, TEST_PASSWORD, "Emre Example")
    emre = make_administrator(EMRE)
    emre_client = signed_in_as(EMRE)
    assert emre_client.get(ACCOUNTS).status_code == 200

    deactivated = admin_api.post(account_url(emre, "deactivate"))
    assert deactivated.status_code == 200, deactivated.text
    assert (deactivated.json()["is_active"], deactivated.json()["is_administrator"]) == (
        False,
        False,
    )
    assert emre_client.get(SESSION).status_code == 401  # sessions ended (REQ-AU-024)
    assert record_entries()[-1].details == {"sessions_ended": 1, "role_removed": True}

    reactivated = admin_api.post(account_url(emre, "reactivate"))
    assert reactivated.status_code == 200, reactivated.text
    assert (reactivated.json()["is_active"], reactivated.json()["is_administrator"]) == (
        True,
        False,
    )
    assert administrators() == [CARLA]
    assert signed_in_as(EMRE).get(ACCOUNTS).status_code == 403


def together(*calls: Callable[[], Response]) -> list[Response]:
    """Send the requests at the same moment, each from its own thread."""
    barrier = threading.Barrier(len(calls))
    results: list[Response | None] = [None] * len(calls)

    def run(index: int) -> None:
        barrier.wait(timeout=10)
        results[index] = calls[index]()

    threads = [threading.Thread(target=run, args=(index,)) for index in range(len(calls))]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=60)
    assert all(not thread.is_alive() for thread in threads), "a request did not return"
    return [result for result in results if result is not None]


def test_req_ad_009_two_administrators_revoking_each_other_leave_one(
    admin_api: TestClient, make_account: MakeAccount
) -> None:
    make_account(EMRE, TEST_PASSWORD, "Emre Example")
    carla, emre = account_id_of(CARLA), account_id_of(EMRE)
    for _ in range(5):
        make_administrator(CARLA)
        make_administrator(EMRE)
        carla_client, emre_client = signed_in_as(CARLA), signed_in_as(EMRE)

        first, second = together(
            lambda client=carla_client: client.delete(account_url(emre, "administrator")),
            lambda client=emre_client: client.delete(account_url(carla, "administrator")),
        )

        # One wins. The other is refused, as the last administrator (409) or because the
        # role was already gone when its request was handled (403); never both done.
        assert sorted((first.status_code, second.status_code)) in ([200, 403], [200, 409])
        assert len(administrators()) == 1


def test_req_ad_009_revoke_and_deactivate_of_one_account_at_once_do_not_deadlock(
    admin_api: TestClient, make_account: MakeAccount
) -> None:
    make_account()
    make_account(EMRE, TEST_PASSWORD, "Emre Example")
    make_administrator(TEST_SIGN_IN_NAME)
    emre = account_id_of(EMRE)
    anna_client = signed_in_as(TEST_SIGN_IN_NAME)
    for _ in range(5):
        admin_api.post(account_url(emre, "reactivate"))
        make_administrator(EMRE)

        revoke, deactivate = together(
            lambda: admin_api.delete(account_url(emre, "administrator")),
            lambda: anna_client.post(account_url(emre, "deactivate")),
        )

        assert (revoke.status_code, deactivate.status_code) == (200, 200), (
            revoke.text,
            deactivate.text,
        )
        row = account_rows()[EMRE]
        assert (row[2], row[3]) == (False, False)
        assert administrators() == [TEST_SIGN_IN_NAME, CARLA]


def test_req_ad_009_temporary_password_and_revoke_at_once_leave_an_administrator(
    admin_api: TestClient, make_account: MakeAccount
) -> None:
    """Carla resets Emre's password while Emre takes the role from Carla (review of #188)."""
    from febio_platform import identity
    from febio_platform.core.db import session_scope

    make_account(EMRE, TEST_PASSWORD, "Emre Example")
    carla, emre = account_id_of(CARLA), make_administrator(EMRE)
    results: list[str] = []

    def revoke_carla() -> None:
        try:
            with session_scope() as session:
                identity.revoke_administrator(carla, session=session)
            results.append("revoked")
        except identity.LastAdministrator:
            results.append("refused")

    thread = threading.Thread(target=revoke_carla)
    with session_scope() as session:
        identity.set_temporary_password(emre, SecretStr(ADMIN_TEMPORARY_PASSWORD), session=session)
        thread.start()
        thread.join(timeout=1)
        assert results == []  # it waits for the reset, which is not committed yet
    thread.join(timeout=30)

    assert results == ["refused"]
    assert administrators() == [CARLA, EMRE]


def test_req_ad_004_last_administrator_gets_no_temporary_password(
    admin_api: TestClient, make_account: MakeAccount
) -> None:
    """The other order: Emre has taken the role from Carla before her reset is handled."""
    from febio_platform import identity
    from febio_platform.core.db import session_scope

    make_account(EMRE, TEST_PASSWORD, "Emre Example")
    emre = make_administrator(EMRE)
    assert admin_api.delete(account_url(account_id_of(CARLA), "administrator")).status_code == 200
    before = account_rows()

    with pytest.raises(identity.LastAdministrator), session_scope() as session:
        identity.set_temporary_password(emre, SecretStr(ADMIN_TEMPORARY_PASSWORD), session=session)

    assert account_rows() == before


def test_req_ad_012_two_administrators_resetting_each_other_do_not_deadlock(
    admin_api: TestClient, make_account: MakeAccount
) -> None:
    make_account(EMRE, TEST_PASSWORD, "Emre Example")
    make_administrator(EMRE)
    carla, emre = account_id_of(CARLA), account_id_of(EMRE)
    body = {"temporary_password": ADMIN_TEMPORARY_PASSWORD}
    for _ in range(3):
        # A reset marks the account "must change password"; start each round without it.
        set_account_password(CARLA, OTHER_TEST_PASSWORD)
        set_account_password(EMRE, TEST_PASSWORD)
        carla_client, emre_client = signed_in_as(CARLA), signed_in_as(EMRE)

        first, second = together(
            lambda client=carla_client: client.put(
                account_url(emre, "temporary-password"), json=body
            ),
            lambda client=emre_client: client.put(
                account_url(carla, "temporary-password"), json=body
            ),
        )

        # One wins. The other is refused: its session has ended (401), or nobody without a
        # temporary password would remain (409, REQ-AD-004). Never an error of the server.
        assert sorted((first.status_code, second.status_code)) in ([200, 401], [200, 409])


def test_req_ad_069_revoke_reactivate_deactivate_of_an_account_already_so_write_no_entry(
    admin_api: TestClient, make_account: MakeAccount, log_capture: Log
) -> None:
    make_account()
    anna = account_id_of(TEST_SIGN_IN_NAME)

    def unchanged(path: str, action: str) -> dict[str, object]:
        entries = len(record_entries())
        log_capture.clear()
        response = admin_api.request(
            "DELETE" if path == "administrator" else "POST", account_url(anna, path)
        )
        assert response.status_code == 200, response.text
        assert len(record_entries()) == entries
        [event] = events(log_capture, "administration_action")
        assert (event["action"], event["outcome"]) == (action, "unchanged")
        assert event["log_level"] == "info"
        body: dict[str, object] = response.json()
        return body

    # Anna is active and no administrator.
    assert unchanged("administrator", "administrator_revoked")["is_administrator"] is False
    assert unchanged("reactivate", "account_reactivated")["is_active"] is True
    assert admin_api.post(account_url(anna, "deactivate")).status_code == 200
    assert unchanged("deactivate", "account_deactivated")["is_active"] is False
    assert [entry.action for entry in record_entries()] == ["account_deactivated"]


def test_req_ad_069_granting_the_role_twice_writes_one_entry_and_logs_unchanged(
    admin_api: TestClient, make_account: MakeAccount, log_capture: Log
) -> None:
    make_account()
    anna = account_id_of(TEST_SIGN_IN_NAME)

    first = admin_api.put(account_url(anna, "administrator"))
    second = admin_api.put(account_url(anna, "administrator"))

    assert (first.status_code, second.status_code) == (200, 200)
    assert second.json()["is_administrator"] is True
    assert [entry.action for entry in record_entries()] == ["administrator_granted"]
    outcomes = [
        (event["action"], event["outcome"])
        for event in events(log_capture, "administration_action")
    ]
    assert outcomes == [("administrator_granted", "done"), ("administrator_granted", "unchanged")]
