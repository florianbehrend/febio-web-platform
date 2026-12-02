"""US1 sign-in with sign-in name and password (REQ-AU-001 to REQ-AU-005, REQ-AU-026)."""

import uuid
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from argon2 import PasswordHasher
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from febio_platform.app.main import create_app
from febio_platform.core.db import session_scope
from febio_platform.identity.internal.models import Account
from tests.conftest import make_settings
from tests.integration.conftest import (
    TEST_PASSWORD,
    TEST_SIGN_IN_NAME,
    WRONG_TEST_PASSWORD,
    MakeAccount,
)

pytestmark = pytest.mark.integration

SIGN_IN = "/api/v1/auth/session"


@pytest.fixture
def client(make_account: MakeAccount) -> TestClient:
    make_account()
    return TestClient(create_app(make_settings()))


def _sign_in(client: TestClient, name: str = TEST_SIGN_IN_NAME, password: str = TEST_PASSWORD):
    return client.post(SIGN_IN, json={"sign_in_name": name, "password": password})


def _secret(response: httpx.Response) -> str:
    cookie = response.cookies.get("febio_session")
    assert cookie
    return cookie


def _account() -> Account:
    with session_scope() as db:
        account = db.scalar(select(Account).where(Account.sign_in_name == TEST_SIGN_IN_NAME))
        assert account is not None
        return account


def test_req_au_001_valid_sign_in_returns_session_and_cookie(client: TestClient) -> None:
    response = _sign_in(client)
    assert response.status_code == 200
    body = response.json()
    assert body["account"] == {"sign_in_name": TEST_SIGN_IN_NAME, "display_name": "Anna Example"}
    assert body["idle_timeout_seconds"] == 28800
    expires_at = datetime.fromisoformat(body["expires_at"])
    assert abs(expires_at - (datetime.now(UTC) + timedelta(days=7))) < timedelta(minutes=1)
    set_cookie = response.headers["set-cookie"]
    attributes = [part.strip().lower() for part in set_cookie.split(";")]
    assert set_cookie.startswith("febio_session=")
    assert "httponly" in attributes
    assert "path=/api" in attributes
    assert "samesite=strict" in attributes
    assert any(a.startswith("max-age=") and int(a.split("=")[1]) > 0 for a in attributes)


def test_req_au_001_cookie_from_sign_in_opens_protected_endpoint(client: TestClient) -> None:
    assert _sign_in(client).status_code == 200
    response = client.get(f"/api/v1/jobs/{uuid.uuid4()}")
    assert response.status_code == 404


def test_req_au_004_sign_in_name_with_other_case_and_spaces_works(client: TestClient) -> None:
    response = _sign_in(client, name=" Anna@Example.COM ")
    assert response.status_code == 200
    assert response.json()["account"]["sign_in_name"] == TEST_SIGN_IN_NAME


def test_req_au_005_every_sign_in_issues_a_new_secret(client: TestClient) -> None:
    first = _secret(_sign_in(client))
    client.cookies.set("febio_session", first, path="/api")
    second = _secret(_sign_in(client))
    assert second != first


def _comparable(response: httpx.Response) -> tuple[int, dict[str, str], dict[str, object]]:
    headers = {k: v for k, v in response.headers.items() if k not in {"date", "x-request-id"}}
    body = {k: v for k, v in response.json().items() if k not in {"request_id", "instance"}}
    return response.status_code, headers, body


def test_req_au_002_unknown_wrong_and_deactivated_give_identical_401(
    make_account: MakeAccount,
) -> None:
    make_account()
    make_account(sign_in_name="bert@example.com", password=TEST_PASSWORD)
    with session_scope() as db:
        db.execute(
            update(Account)
            .where(Account.sign_in_name == "bert@example.com")
            .values(is_active=False)
        )
    client = TestClient(create_app(make_settings()))
    unknown = _sign_in(client, name="nobody@example.com")
    wrong = _sign_in(client, password=WRONG_TEST_PASSWORD)
    deactivated = _sign_in(client, name="bert@example.com")
    assert unknown.status_code == 401
    assert unknown.json()["title"] == "Sign-in failed"
    assert unknown.json()["detail"] == "The sign-in name or password is incorrect."
    assert _comparable(unknown) == _comparable(wrong) == _comparable(deactivated)
    for response in (unknown, wrong, deactivated):
        assert "febio_session" not in response.cookies


def test_req_au_001_sign_in_sets_last_sign_in_at(client: TestClient) -> None:
    assert _account().last_sign_in_at is None
    assert _sign_in(client).status_code == 200
    last = _account().last_sign_in_at
    assert last is not None
    assert abs(last - datetime.now(UTC)) < timedelta(minutes=1)


def test_req_au_026_rehash_when_parameters_changed(client: TestClient) -> None:
    weak_hash = PasswordHasher(time_cost=1, memory_cost=8, parallelism=1).hash(TEST_PASSWORD)
    with session_scope() as db:
        db.execute(
            update(Account)
            .where(Account.sign_in_name == TEST_SIGN_IN_NAME)
            .values(password_hash=weak_hash)
        )
    assert _sign_in(client).status_code == 200
    stored = _account().password_hash
    assert stored != weak_hash
    assert not PasswordHasher().check_needs_rehash(stored)
    assert PasswordHasher().verify(stored, TEST_PASSWORD)


@pytest.mark.parametrize(
    "body",
    [
        {"password": TEST_PASSWORD},
        {"sign_in_name": TEST_SIGN_IN_NAME},
        {"sign_in_name": TEST_SIGN_IN_NAME, "password": TEST_PASSWORD * 50},
        {"sign_in_name": TEST_SIGN_IN_NAME, "password": TEST_PASSWORD, "extra": TEST_PASSWORD},
    ],
    ids=["no-name", "no-password", "password-too-long", "unknown-field"],
)
def test_req_au_010_sign_in_request_with_missing_fields_returns_422_without_values(
    client: TestClient, body: dict[str, str]
) -> None:
    response = client.post(SIGN_IN, json=body)
    assert response.status_code == 422
    assert response.json()["errors"]
    assert TEST_PASSWORD not in response.text
