"""US3 sessions last until idle timeout or lifetime; sign-out ends one session
(REQ-AU-015, REQ-AU-020 to REQ-AU-023, SC-006)."""

from datetime import UTC, datetime, timedelta

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from febio_platform.app.main import create_app
from febio_platform.core.db import session_scope
from febio_platform.identity.internal.models import UserSession
from febio_platform.identity.internal.tokens import hash_secret
from tests.conftest import make_settings
from tests.integration.conftest import TEST_PASSWORD, TEST_SIGN_IN_NAME, MakeAccount

pytestmark = pytest.mark.integration

SESSION = "/api/v1/auth/session"


def _signed_in() -> tuple[TestClient, str]:
    client = TestClient(create_app(make_settings()))
    response = client.post(
        SESSION, json={"sign_in_name": TEST_SIGN_IN_NAME, "password": TEST_PASSWORD}
    )
    assert response.status_code == 200
    secret = response.cookies["febio_session"]
    return client, secret


def _row(secret: str) -> UserSession:
    with session_scope() as db:
        row = db.scalar(select(UserSession).where(UserSession.token_hash == hash_secret(secret)))
        assert row is not None
        return row


def _set(secret: str, **values: object) -> None:
    with session_scope() as db:
        db.execute(
            update(UserSession)
            .where(UserSession.token_hash == hash_secret(secret))
            .values(**values)
        )


def _attributes(response: httpx.Response) -> list[str]:
    return [part.strip().lower() for part in response.headers["set-cookie"].split(";")]


def _assert_refused_and_cleared(response: httpx.Response) -> None:
    assert response.status_code == 401
    assert response.json()["title"] == "Not authenticated"
    assert "max-age=0" in _attributes(response)


@pytest.fixture
def account(make_account: MakeAccount) -> None:
    make_account()


@pytest.mark.usefixtures("account")
def test_req_au_020_cookie_has_max_age_until_expires_at() -> None:
    client = TestClient(create_app(make_settings()))
    response = client.post(
        SESSION, json={"sign_in_name": TEST_SIGN_IN_NAME, "password": TEST_PASSWORD}
    )
    max_age = next(int(a.split("=")[1]) for a in _attributes(response) if a.startswith("max-age="))
    expires_at = _row(response.cookies["febio_session"]).expires_at
    remaining = (expires_at - datetime.now(UTC)).total_seconds()
    assert abs(max_age - remaining) < 5
    assert abs(max_age - 7 * 24 * 3600) < 5


@pytest.mark.usefixtures("account")
def test_req_au_020_same_cookie_works_across_many_requests() -> None:
    client, _ = _signed_in()
    for _ in range(10):
        assert client.get(SESSION).status_code == 200


@pytest.mark.usefixtures("account")
def test_req_au_021_session_idle_longer_than_timeout_is_refused() -> None:
    client, secret = _signed_in()
    _set(secret, last_seen_at=datetime.now(UTC) - timedelta(seconds=28800 + 5))
    _assert_refused_and_cleared(client.get(SESSION))
    row = _row(secret)
    assert row.ended_at is not None
    assert row.end_reason == "idle_timeout"


@pytest.mark.usefixtures("account")
def test_req_au_022_session_past_expires_at_is_refused_even_if_active() -> None:
    client, secret = _signed_in()
    _set(
        secret,
        last_seen_at=datetime.now(UTC),
        expires_at=datetime.now(UTC) - timedelta(seconds=1),
    )
    _assert_refused_and_cleared(client.get(SESSION))
    row = _row(secret)
    assert row.ended_at is not None
    assert row.end_reason == "max_lifetime"


@pytest.mark.usefixtures("account")
def test_req_au_021_last_seen_at_is_written_at_most_once_per_60_seconds() -> None:
    client, secret = _signed_in()
    first = _row(secret).last_seen_at
    assert client.get(SESSION).status_code == 200
    assert _row(secret).last_seen_at == first

    old = datetime.now(UTC) - timedelta(seconds=61)
    _set(secret, last_seen_at=old)
    assert client.get(SESSION).status_code == 200
    refreshed = _row(secret).last_seen_at
    assert refreshed > old + timedelta(seconds=30)
    assert abs(refreshed - datetime.now(UTC)) < timedelta(seconds=30)


@pytest.mark.usefixtures("account")
def test_req_au_023_sign_out_ends_only_this_session() -> None:
    first, first_secret = _signed_in()
    second, _ = _signed_in()

    response = first.delete(SESSION)
    assert response.status_code == 204
    assert "max-age=0" in _attributes(response)
    assert _row(first_secret).end_reason == "signed_out"

    first.cookies.set("febio_session", first_secret, path="/api")
    _assert_refused_and_cleared(first.get(SESSION))
    assert second.get(SESSION).status_code == 200


@pytest.mark.usefixtures("account")
def test_req_au_023_ended_session_never_becomes_valid_again() -> None:
    client, secret = _signed_in()
    assert client.delete(SESSION).status_code == 204
    _set(
        secret,
        last_seen_at=datetime.now(UTC),
        expires_at=datetime.now(UTC) + timedelta(days=7),
    )
    for _ in range(3):
        client.cookies.set("febio_session", secret, path="/api")
        _assert_refused_and_cleared(client.get(SESSION))
    assert _row(secret).end_reason == "signed_out"


@pytest.mark.usefixtures("account")
def test_req_au_015_get_session_returns_only_account_and_expiry() -> None:
    client, secret = _signed_in()
    response = client.get(SESSION)
    assert response.status_code == 200
    body = response.json()
    # Spec 013 adds the two states of REQ-AD-008; still no password or session data.
    assert set(body) == {
        "account",
        "expires_at",
        "idle_timeout_seconds",
        "is_administrator",
        "must_change_password",
    }
    assert (body["is_administrator"], body["must_change_password"]) == (False, False)
    assert body["account"] == {"sign_in_name": TEST_SIGN_IN_NAME, "display_name": "Anna Example"}
    assert datetime.fromisoformat(body["expires_at"]) == _row(secret).expires_at
    assert body["idle_timeout_seconds"] == 28800
