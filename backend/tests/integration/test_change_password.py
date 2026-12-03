"""US3 change one's own password (REQ-AU-028, REQ-AU-029)."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from febio_platform.app.main import create_app
from febio_platform.core.db import session_scope
from febio_platform.identity.internal.models import UserSession
from febio_platform.identity.internal.tokens import hash_secret
from tests.conftest import make_settings
from tests.integration.conftest import (
    NEW_TEST_PASSWORD,
    TEST_PASSWORD,
    TEST_SIGN_IN_NAME,
    WRONG_TEST_PASSWORD,
    MakeAccount,
)

pytestmark = pytest.mark.integration

SESSION = "/api/v1/auth/session"
PASSWORD = "/api/v1/auth/password"


def _sign_in(password: str = TEST_PASSWORD) -> tuple[TestClient, int, str | None]:
    client = TestClient(create_app(make_settings()))
    response = client.post(SESSION, json={"sign_in_name": TEST_SIGN_IN_NAME, "password": password})
    return client, response.status_code, response.cookies.get("febio_session")


def _end_reason(secret: str) -> str | None:
    with session_scope() as db:
        return db.scalar(
            select(UserSession.end_reason).where(UserSession.token_hash == hash_secret(secret))
        )


@pytest.fixture(autouse=True)
def account(make_account: MakeAccount) -> None:
    make_account()


def _change(client: TestClient, current: str, new: str):
    return client.post(PASSWORD, json={"current_password": current, "new_password": new})


def test_req_au_028_change_password_keeps_current_and_ends_other_sessions() -> None:
    browser_a, _, secret_a = _sign_in()
    browser_b, _, secret_b = _sign_in()
    assert secret_a and secret_b

    response = _change(browser_a, TEST_PASSWORD, NEW_TEST_PASSWORD)
    assert response.status_code == 204

    assert browser_a.get(SESSION).status_code == 200
    assert browser_b.get(SESSION).status_code == 401
    assert _end_reason(secret_a) is None
    assert _end_reason(secret_b) == "password_changed"
    assert _sign_in(TEST_PASSWORD)[1] == 401
    assert _sign_in(NEW_TEST_PASSWORD)[1] == 200


def test_req_au_029_wrong_current_password_returns_403_and_changes_nothing() -> None:
    browser_a, _, _ = _sign_in()
    browser_b, _, _ = _sign_in()

    response = _change(browser_a, WRONG_TEST_PASSWORD, NEW_TEST_PASSWORD)
    assert response.status_code == 403
    assert response.json()["title"] == "Current password incorrect"
    assert response.json()["detail"] == "The current password is incorrect."

    assert browser_a.get(SESSION).status_code == 200
    assert browser_b.get(SESSION).status_code == 200
    assert _sign_in(TEST_PASSWORD)[1] == 200
    assert _sign_in(NEW_TEST_PASSWORD)[1] == 401


def test_req_au_029_rule_violation_returns_422_on_new_password() -> None:
    client, _, _ = _sign_in()
    response = _change(client, TEST_PASSWORD, "too-short")
    assert response.status_code == 422
    errors = response.json()["errors"]
    assert errors[0]["field"] == "new_password"
    assert errors[0]["message"] == "The password must have at least 12 characters."
    assert "too-short" not in response.text
    assert _sign_in(TEST_PASSWORD)[1] == 200


def test_req_au_029_new_password_equal_to_sign_in_name_is_rejected() -> None:
    client, _, _ = _sign_in()
    response = _change(client, TEST_PASSWORD, "Anna@Example.COM")
    assert response.status_code == 422
    assert response.json()["errors"] == [
        {"field": "new_password", "message": "The password must not be the sign-in name."}
    ]
