"""US1 temporary passwords (spec 013, REQ-AD-021 to REQ-AD-024).

Dan's account was created by an administrator in the app, so he must change the password.
"""

import statistics
import time
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import update

from febio_platform.app.accounts import main
from febio_platform.app.main import create_app
from febio_platform.core.db import session_scope
from febio_platform.identity.internal.models import Account
from febio_platform.identity.internal.sessions import utc_now
from tests.administration_requests import ADMIN_TEMPORARY_PASSWORD
from tests.conftest import make_settings
from tests.integration.administration_helpers import Log, account_rows, assert_refused, events
from tests.integration.conftest import (
    NEW_TEST_PASSWORD,
    TEST_PASSWORD,
    TEST_SIGN_IN_NAME,
    WRONG_TEST_PASSWORD,
    MakeAccount,
    make_temporary_account,
    signed_in_as,
)

pytestmark = pytest.mark.integration

SESSION = "/api/v1/auth/session"
PASSWORD = "/api/v1/auth/password"
DAN = "dan@example.com"


@pytest.fixture
def dan(clean_db: None) -> TestClient:
    """Dan, signed in with the temporary password an administrator gave him."""
    make_temporary_account(DAN, ADMIN_TEMPORARY_PASSWORD)
    return signed_in_as(DAN)


def change(client: TestClient, current: str, new: str) -> int:
    response = client.post(PASSWORD, json={"current_password": current, "new_password": new})
    return response.status_code


def sign_in_status(name: str, password: str, **settings: object) -> int:
    client = TestClient(create_app(make_settings(**settings)), raise_server_exceptions=False)
    return client.post(SESSION, json={"sign_in_name": name, "password": password}).status_code


def age_temporary_password(sign_in_name: str, days: float) -> None:
    with session_scope() as session:
        session.execute(
            update(Account)
            .where(Account.sign_in_name == sign_in_name)
            .values(temporary_password_set_at=utc_now() - timedelta(days=days))
        )


def test_req_ad_021_only_session_change_password_and_sign_out_are_allowed(
    dan: TestClient,
) -> None:
    assert dan.get(SESSION).json()["must_change_password"] is True
    for response in (
        dan.get("/api/v1/setups"),
        dan.post("/api/v1/setups", json={"name": "Not yet"}),
        dan.get("/api/v1/materials"),
        dan.get("/api/v1/admin/accounts"),
    ):
        problem = assert_refused(response, 403, "Password change required")
        assert problem["code"] == "password_change_required"
    assert dan.get(SESSION).status_code == 200  # the session did not end

    assert dan.delete(SESSION).status_code == 204
    assert dan.get(SESSION).status_code == 401


def test_req_ad_022_changing_the_password_removes_the_mark(dan: TestClient) -> None:
    assert change(dan, ADMIN_TEMPORARY_PASSWORD, NEW_TEST_PASSWORD) == 204

    assert dan.get(SESSION).json()["must_change_password"] is False
    assert dan.get("/api/v1/setups").status_code == 200  # the same session goes on
    row = account_rows()[DAN]
    assert (row[4], row[5]) == (False, None)
    assert sign_in_status(DAN, NEW_TEST_PASSWORD) == 200
    assert sign_in_status(DAN, ADMIN_TEMPORARY_PASSWORD) == 401


def test_req_ad_022_new_password_must_differ_from_the_temporary_one(
    dan: TestClient, log_capture: Log
) -> None:
    before = account_rows()
    log_capture.clear()

    response = dan.post(
        PASSWORD,
        json={
            "current_password": ADMIN_TEMPORARY_PASSWORD,
            "new_password": ADMIN_TEMPORARY_PASSWORD,
        },
    )

    assert response.status_code == 422
    assert response.json()["errors"] == [
        {
            "field": "new_password",
            "message": "The new password must differ from the temporary password.",
        }
    ]
    assert account_rows() == before
    assert dan.get(SESSION).json()["must_change_password"] is True
    [attempt] = events(log_capture, "password_change_attempt")
    assert attempt["outcome"] == "same_as_temporary"
    assert ADMIN_TEMPORARY_PASSWORD not in str(log_capture)


def test_req_ad_022_unmarked_account_is_not_held_to_the_differ_rule(
    make_account: MakeAccount,
) -> None:
    """REQ-AU-028 stays as it is for an account that chose its own password."""
    make_account()
    anna = signed_in_as(TEST_SIGN_IN_NAME)

    assert change(anna, TEST_PASSWORD, TEST_PASSWORD) == 204


def test_req_ad_023_expired_temporary_password_is_refused_like_a_wrong_password(
    dan: TestClient, log_capture: Log
) -> None:
    wrong = TestClient(create_app(make_settings())).post(
        SESSION, json={"sign_in_name": DAN, "password": WRONG_TEST_PASSWORD}
    )
    assert sign_in_status(DAN, ADMIN_TEMPORARY_PASSWORD) == 200  # day 0
    age_temporary_password(DAN, 6.9)
    assert sign_in_status(DAN, ADMIN_TEMPORARY_PASSWORD) == 200
    age_temporary_password(DAN, 7.1)
    log_capture.clear()

    expired = TestClient(create_app(make_settings())).post(
        SESSION, json={"sign_in_name": DAN, "password": ADMIN_TEMPORARY_PASSWORD}
    )

    assert expired.status_code == wrong.status_code == 401
    ours, theirs = expired.json(), wrong.json()
    for body in (ours, theirs):
        body.pop("request_id", None)
    assert ours == theirs  # REQ-AU-002: the answer does not say the password was right
    assert "set-cookie" not in expired.headers
    [attempt] = events(log_capture, "sign_in_attempt")
    assert attempt["outcome"] == "failed"  # counts as a failed attempt (research R8)
    # The period is configurable (REQ-AD-023).
    assert sign_in_status(DAN, ADMIN_TEMPORARY_PASSWORD, temporary_password_valid_days=8) == 200
    age_temporary_password(DAN, 1.5)
    assert sign_in_status(DAN, ADMIN_TEMPORARY_PASSWORD, temporary_password_valid_days=1) == 401


def test_req_ad_023_expired_temporary_password_counts_for_the_rate_limit(
    dan: TestClient,
) -> None:
    age_temporary_password(DAN, 30)
    limit = make_settings().sign_in_max_failures_per_name

    statuses = [sign_in_status(DAN, ADMIN_TEMPORARY_PASSWORD) for _ in range(limit + 1)]

    assert statuses == [401] * limit + [429]


def _median_seconds(name: str, password: str) -> float:
    client = TestClient(create_app(make_settings(sign_in_max_failures_per_name=1000)))
    durations = []
    for _ in range(7):
        started = time.perf_counter()
        client.post(SESSION, json={"sign_in_name": name, "password": password})
        durations.append(time.perf_counter() - started)
    return statistics.median(durations)


def test_req_ad_023_expired_and_wrong_password_take_similar_time(dan: TestClient) -> None:
    """The expiry is checked after the password, so the time does not give it away."""
    age_temporary_password(DAN, 30)
    _median_seconds(DAN, WRONG_TEST_PASSWORD)  # warm-up

    wrong = _median_seconds(DAN, WRONG_TEST_PASSWORD)
    expired = _median_seconds(DAN, ADMIN_TEMPORARY_PASSWORD)

    assert abs(expired - wrong) < 0.5 * max(expired, wrong)


def test_req_ad_024_password_set_by_command_is_not_temporary(
    dan: TestClient, capsys: pytest.CaptureFixture[str]
) -> None:
    import io

    age_temporary_password(DAN, 30)  # expired: no administrator action needed to get back in
    argv = ["set-password", "--sign-in-name", DAN, "--password-stdin"]

    assert main(argv, stdin=io.StringIO(f"{NEW_TEST_PASSWORD}\n")) == 0
    capsys.readouterr()

    row = account_rows()[DAN]
    assert (row[4], row[5]) == (False, None)
    client = TestClient(create_app(make_settings()), raise_server_exceptions=False)
    signed_in = client.post(SESSION, json={"sign_in_name": DAN, "password": NEW_TEST_PASSWORD})
    assert signed_in.status_code == 200
    assert signed_in.json()["must_change_password"] is False
    assert client.get("/api/v1/setups").status_code == 200
