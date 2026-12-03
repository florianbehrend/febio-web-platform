"""The session dependency on a minimal app, without a database (REQ-AU-010, REQ-AU-013)."""

import uuid
from typing import Annotated

import pytest
from fastapi import APIRouter, Depends, FastAPI
from fastapi.testclient import TestClient

from febio_platform import identity
from febio_platform.core.errors import install_error_handlers
from febio_platform.identity.internal import dependencies
from tests.conftest import make_settings

ACCOUNT = identity.CurrentAccount(
    account_id=uuid.uuid4(),
    sign_in_name="anna@example.com",
    display_name="Anna Example",
    session_id=uuid.uuid4(),
)


def _app() -> FastAPI:
    app = FastAPI()
    app.state.settings = make_settings()
    install_error_handlers(app)
    router = APIRouter()

    @router.get("/api/v1/me", operation_id="getMe")
    def me(
        account: Annotated[identity.CurrentAccount, Depends(identity.current_account)],
    ) -> dict[str, str]:
        return {"display_name": account.display_name}

    identity.include_protected(app, router)
    return app


def test_req_au_010_missing_cookie_is_401_problem_that_clears_the_cookie() -> None:
    response = TestClient(_app()).get("/api/v1/me")
    assert response.status_code == 401
    assert response.headers["content-type"].startswith("application/problem+json")
    assert response.json()["title"] == "Not authenticated"
    assert "max-age=0" in response.headers["set-cookie"].lower()


def test_req_au_010_unknown_cookie_is_401(monkeypatch: pytest.MonkeyPatch) -> None:
    class FakeScope:
        def __enter__(self) -> object:
            return object()

        def __exit__(self, *_exc: object) -> None:
            return None

    monkeypatch.setattr(dependencies, "session_scope", FakeScope)
    monkeypatch.setattr(dependencies, "find_valid_session", lambda *_args: None)
    client = TestClient(_app())
    client.cookies.set("febio_session", "not-a-session", path="/api")
    assert client.get("/api/v1/me").status_code == 401


def test_req_au_010_valid_session_reaches_the_endpoint_with_the_account(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class FakeScope:
        def __enter__(self) -> object:
            return object()

        def __exit__(self, *_exc: object) -> None:
            return None

    monkeypatch.setattr(dependencies, "session_scope", FakeScope)
    monkeypatch.setattr(dependencies, "find_valid_session", lambda *_args: ACCOUNT)
    client = TestClient(_app())
    client.cookies.set("febio_session", "a-valid-secret", path="/api")
    response = client.get("/api/v1/me")
    assert response.status_code == 200
    assert response.json() == {"display_name": "Anna Example"}


def test_req_au_013_protected_operation_documents_cookie_and_401() -> None:
    schema = _app().openapi()
    operation = schema["paths"]["/api/v1/me"]["get"]
    assert operation["security"] == [{"sessionCookie": []}]
    assert "401" in operation["responses"]
    assert schema["components"]["securitySchemes"]["sessionCookie"] == {
        "type": "apiKey",
        "in": "cookie",
        "name": "febio_session",
        "description": dependencies.cookie_scheme.model.description,
    }


def test_req_au_010_current_account_outside_a_protected_route_is_an_error() -> None:
    app = FastAPI()

    @app.get("/open")
    def open_endpoint(
        account: Annotated[identity.CurrentAccount, Depends(identity.current_account)],
    ) -> None:
        return None

    with pytest.raises(RuntimeError, match="protected routes"):
        TestClient(app).get("/open")
