"""US1 sign-in while the account store is unreachable (REQ-AU-006)."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from febio_platform.app.main import create_app
from febio_platform.identity.internal import sessions
from tests.conftest import make_settings

BODY = {"sign_in_name": "anna@example.com", "password": "anna-unit-pw-2026"}


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    def unreachable(*_args: object) -> None:
        raise OperationalError("SELECT account", {}, ConnectionError("database down"))

    monkeypatch.setattr(sessions, "find_account", unreachable)
    return TestClient(create_app(make_settings()))


def test_req_au_006_database_error_during_sign_in_returns_503_problem(
    client: TestClient,
) -> None:
    response = client.post("/api/v1/auth/session", json=BODY)
    assert response.status_code == 503
    assert response.headers["content-type"].startswith("application/problem+json")
    assert response.json()["title"] == "Service Unavailable"
    assert response.json()["detail"] == "The service is temporarily unavailable. Try again later."
    assert "febio_session" not in response.cookies


def test_req_au_006_unavailable_attempt_is_not_counted(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[object] = []
    monkeypatch.setattr(sessions, "record_failure", lambda *args: calls.append(args))
    assert client.post("/api/v1/auth/session", json=BODY).status_code == 503
    assert calls == []
