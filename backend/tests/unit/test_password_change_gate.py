"""The "must change password" gate of the session dependency, without a database
(spec 013, REQ-AD-021, research R7)."""

import uuid
from typing import Annotated

import pytest
from fastapi import APIRouter, Depends, FastAPI
from fastapi.testclient import TestClient

from febio_platform import identity
from febio_platform.core.errors import install_error_handlers
from febio_platform.identity.internal import dependencies
from tests.conftest import make_settings

MARKED = identity.CurrentAccount(
    account_id=uuid.uuid4(),
    sign_in_name="dan@example.com",
    display_name="Dan Example",
    session_id=uuid.uuid4(),
    must_change_password=True,
)

Account = Annotated[identity.CurrentAccount, Depends(identity.current_account)]


class _FakeScope:
    def __enter__(self) -> object:
        return object()

    def __exit__(self, *_exc: object) -> None:
        return None


def _client(monkeypatch: pytest.MonkeyPatch, account: identity.CurrentAccount) -> TestClient:
    app = FastAPI()
    app.state.settings = make_settings()
    install_error_handlers(app)
    router = APIRouter(prefix="/api/v1")

    @router.get("/auth/session", operation_id="getSession")
    def get_session(account: Account) -> dict[str, bool]:
        return {"must_change_password": account.must_change_password}

    @router.post("/auth/password", operation_id="changePassword")
    def change_password(account: Account) -> dict[str, str]:
        return {"changed": account.display_name}

    @router.delete("/auth/session", operation_id="signOut")
    def sign_out(account: Account) -> dict[str, str]:
        return {"signed_out": account.display_name}

    @router.get("/setups", operation_id="listSetups")
    def list_setups(account: Account) -> list[str]:
        return []

    @router.post("/setups", operation_id="createSetup")
    def create_setup(account: Account) -> dict[str, str]:
        return {}

    identity.include_protected(app, router)
    monkeypatch.setattr(dependencies, "session_scope", _FakeScope)
    monkeypatch.setattr(dependencies, "find_valid_session", lambda *_args: account)
    client = TestClient(app)
    client.cookies.set("febio_session", "a-session", path="/api")
    return client


def test_req_ad_021_gate_allows_only_session_change_password_and_sign_out(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = _client(monkeypatch, MARKED)
    assert identity.PASSWORD_CHANGE_OPERATION_IDS == {"getSession", "changePassword", "signOut"}
    assert client.get("/api/v1/auth/session").json() == {"must_change_password": True}
    assert client.post("/api/v1/auth/password").status_code == 200
    assert client.delete("/api/v1/auth/session").status_code == 200
    assert client.get("/api/v1/setups").status_code == 403
    assert client.post("/api/v1/setups").status_code == 403


def test_req_ad_021_refusal_carries_code_password_change_required(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    response = _client(monkeypatch, MARKED).get("/api/v1/setups")
    assert response.status_code == 403
    assert response.headers["content-type"].startswith("application/problem+json")
    problem = response.json()
    assert problem["code"] == "password_change_required"
    assert "password" in problem["detail"].lower()
    # A 403, not a 401: the session stays and the cookie is not cleared.
    assert "set-cookie" not in response.headers


def test_req_ad_021_account_without_the_mark_is_not_held_back(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    unmarked = MARKED.model_copy(update={"must_change_password": False})
    response = _client(monkeypatch, unmarked).get("/api/v1/setups")
    assert response.status_code == 200


def test_req_ad_021_problem_without_a_code_has_no_code_member(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """No existing answer changes: ``code`` is left out when it is not set."""
    client = _client(monkeypatch, MARKED)
    client.cookies.clear()
    assert "code" not in client.get("/api/v1/setups").json()


def _admin_client(monkeypatch: pytest.MonkeyPatch, account: identity.CurrentAccount) -> TestClient:
    app = FastAPI()
    app.state.settings = make_settings()
    install_error_handlers(app)
    router = APIRouter(prefix="/api/v1/admin")

    @router.get("/accounts", operation_id="adminListAccounts")
    def list_accounts(
        administrator: Annotated[identity.CurrentAccount, Depends(identity.require_administrator)],
    ) -> dict[str, str]:
        return {"administrator": administrator.display_name}

    identity.include_protected(app, router)
    monkeypatch.setattr(dependencies, "session_scope", _FakeScope)
    monkeypatch.setattr(dependencies, "find_valid_session", lambda *_args: account)
    client = TestClient(app)
    client.cookies.set("febio_session", "a-session", path="/api")
    return client


def test_req_ad_007_only_an_administrator_passes_the_role_dependency(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    plain = MARKED.model_copy(update={"must_change_password": False})
    carla = plain.model_copy(update={"is_administrator": True, "display_name": "Carla"})

    refused = _admin_client(monkeypatch, plain).get("/api/v1/admin/accounts")
    allowed = _admin_client(monkeypatch, carla).get("/api/v1/admin/accounts")

    assert refused.status_code == 403
    assert refused.json()["title"] == "Not allowed"
    assert refused.json()["code"] == "not_administrator"
    assert allowed.json() == {"administrator": "Carla"}


def test_req_ad_021_password_change_comes_before_the_role(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An administrator with a temporary password changes it first (data-model.md, order of
    checks)."""
    marked_administrator = MARKED.model_copy(update={"is_administrator": True})

    response = _admin_client(monkeypatch, marked_administrator).get("/api/v1/admin/accounts")

    assert response.status_code == 403
    assert response.json()["code"] == "password_change_required"
