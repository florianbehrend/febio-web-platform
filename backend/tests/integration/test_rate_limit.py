"""US5 repeated failed sign-ins are slowed down (REQ-AU-029, REQ-AU-040 to REQ-AU-044)."""

import hashlib
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update

from febio_platform.app.main import create_app
from febio_platform.core.db import session_scope
from febio_platform.identity.internal import sessions
from febio_platform.identity.internal.models import SignInFailure
from febio_platform.identity.internal.rate_limit import name_key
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
LIMITED_DETAIL = "Too many failed sign-in attempts. Try again later."


def _client() -> TestClient:
    return TestClient(create_app(make_settings()))


def _attempt(
    client: TestClient, name: str = TEST_SIGN_IN_NAME, password: str = WRONG_TEST_PASSWORD
) -> httpx.Response:
    return client.post(SESSION, json={"sign_in_name": name, "password": password})


def _fail(client: TestClient, times: int, name: str = TEST_SIGN_IN_NAME) -> None:
    for _ in range(times):
        assert _attempt(client, name).status_code == 401


def _failures() -> int:
    with session_scope() as db:
        return db.scalar(select(func.count()).select_from(SignInFailure)) or 0


def _assert_limited(response: httpx.Response) -> None:
    assert response.status_code == 429
    assert response.headers["content-type"].startswith("application/problem+json")
    assert response.json()["title"] == "Too Many Requests"
    assert response.json()["detail"] == LIMITED_DETAIL
    assert int(response.headers["retry-after"]) >= 1


@pytest.fixture
def account(make_account: MakeAccount) -> None:
    make_account()


@pytest.mark.usefixtures("account")
def test_req_au_040_sixth_attempt_after_5_failures_is_refused_with_429_and_retry_after() -> None:
    client = _client()
    _fail(client, 5)
    response = _attempt(client, password=TEST_PASSWORD)
    _assert_limited(response)
    assert int(response.headers["retry-after"]) <= 900
    assert "febio_session" not in response.cookies


@pytest.mark.usefixtures("account")
def test_req_au_040_password_is_not_checked_while_limited(monkeypatch: pytest.MonkeyPatch) -> None:
    client = _client()
    _fail(client, 5)
    calls: list[str] = []
    monkeypatch.setattr(sessions, "verify_password", lambda *_: calls.append("real") or False)
    monkeypatch.setattr(sessions, "verify_dummy", lambda *_: calls.append("dummy"))
    _assert_limited(_attempt(client))
    _assert_limited(_attempt(client, name=" ANNA@example.com "))
    assert calls == []


@pytest.mark.usefixtures("account")
def test_req_au_040_correct_password_works_after_window() -> None:
    client = _client()
    _fail(client, 5)
    _assert_limited(_attempt(client, password=TEST_PASSWORD))
    with session_scope() as db:
        db.execute(
            update(SignInFailure).values(
                attempted_at=SignInFailure.attempted_at - timedelta(seconds=901)
            )
        )
    assert _attempt(client, password=TEST_PASSWORD).status_code == 200


@pytest.mark.usefixtures("account")
def test_req_au_040_parallel_failures_do_not_exceed_the_limit() -> None:
    app = create_app(make_settings())
    start = threading.Barrier(10)

    def attempt(_: int) -> int:
        client = TestClient(app)
        start.wait()
        return _attempt(client).status_code

    with ThreadPoolExecutor(max_workers=10) as pool:
        statuses = sorted(pool.map(attempt, range(10)))
    assert statuses == [401] * 5 + [429] * 5
    assert _failures() == 5


@pytest.mark.usefixtures("account")
def test_req_au_040_refused_attempts_are_not_counted() -> None:
    client = _client()
    _fail(client, 5)
    for _ in range(3):
        _assert_limited(_attempt(client))
    assert _failures() == 5


def _comparable(response: httpx.Response) -> tuple[int, dict[str, str], dict[str, object]]:
    skipped = {"date", "x-request-id", "retry-after"}
    headers = {k: v for k, v in response.headers.items() if k not in skipped}
    body = {k: v for k, v in response.json().items() if k not in {"request_id", "instance"}}
    return response.status_code, headers, body


@pytest.mark.usefixtures("account")
def test_req_au_042_unknown_name_is_limited_identically() -> None:
    client = _client()
    known = [_attempt(client) for _ in range(6)]
    unknown = [_attempt(client, name="nobody@example.com") for _ in range(6)]
    assert [_comparable(r) for r in known] == [_comparable(r) for r in unknown]
    assert known[-1].status_code == 429
    difference = int(known[-1].headers["retry-after"]) - int(unknown[-1].headers["retry-after"])
    assert abs(difference) <= 2


@pytest.mark.usefixtures("account")
def test_req_au_041_20_failures_from_one_address_refuse_any_name() -> None:
    client = _client()
    for i in range(20):
        assert _attempt(client, name=f"user{i}@example.com").status_code == 401
    _assert_limited(_attempt(client, name="fresh@example.com"))
    _assert_limited(_attempt(client, password=TEST_PASSWORD))


@pytest.mark.usefixtures("account")
def test_req_au_044_limits_are_shared_between_two_app_instances() -> None:
    first, second = _client(), _client()
    _fail(first, 3)
    _fail(second, 2)
    _assert_limited(_attempt(first, password=TEST_PASSWORD))
    _assert_limited(_attempt(second, password=TEST_PASSWORD))


@pytest.mark.usefixtures("account")
def test_req_au_029_wrong_current_password_counts_towards_the_limit() -> None:
    client = _client()
    _fail(client, 4)
    assert _attempt(client, password=TEST_PASSWORD).status_code == 200
    response = client.post(
        "/api/v1/auth/password",
        json={"current_password": WRONG_TEST_PASSWORD, "new_password": NEW_TEST_PASSWORD},
    )
    assert response.status_code == 403
    assert _failures() == 5
    _assert_limited(_attempt(_client(), password=TEST_PASSWORD))

    limited = client.post(
        "/api/v1/auth/password",
        json={"current_password": TEST_PASSWORD, "new_password": NEW_TEST_PASSWORD},
    )
    _assert_limited(limited)


@pytest.mark.usefixtures("account")
def test_req_au_040_old_failures_are_deleted_on_insert() -> None:
    old = datetime.now(UTC) - timedelta(hours=1)
    with session_scope() as db:
        db.add(
            SignInFailure(name_key=b"\x00" * 32, client_address="198.51.100.7", attempted_at=old)
        )
    assert _failures() == 1
    _fail(_client(), 1)
    with session_scope() as db:
        rows = db.scalars(select(SignInFailure)).all()
        assert [row.client_address for row in rows] == ["testclient"]


@pytest.mark.usefixtures("account")
def test_req_au_040_name_key_is_a_hash_not_the_name() -> None:
    _fail(_client(), 1, name=" Anna@Example.COM ")
    with session_scope() as db:
        row = db.scalars(select(SignInFailure)).one()
        assert row.name_key == hashlib.sha256(TEST_SIGN_IN_NAME.encode()).digest()
        assert row.name_key == name_key(TEST_SIGN_IN_NAME)
        assert TEST_SIGN_IN_NAME.encode() not in row.name_key
        assert TEST_SIGN_IN_NAME not in row.client_address
