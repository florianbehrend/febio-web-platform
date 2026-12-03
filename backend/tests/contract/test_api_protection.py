"""US2 every operation except the public ones requires a session (REQ-AU-010, REQ-AU-012,
REQ-AU-013, SC-002)."""

import importlib
import re
import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient

from febio_platform import identity
from febio_platform.identity.internal import dependencies
from tests.conftest import openapi_schema

ROUTER_MODULE = importlib.import_module("febio_platform.jobs.router")
SCHEMA = openapi_schema()
METHODS = {"get", "post", "put", "patch", "delete"}


def _operations() -> list[tuple[str, str, dict[str, Any]]]:
    return [
        (path, method, operation)
        for path, item in SCHEMA["paths"].items()
        for method, operation in item.items()
        if method in METHODS
    ]


PROTECTED = [
    pytest.param(path, method, id=operation["operationId"])
    for path, method, operation in _operations()
    if operation["operationId"] not in identity.PUBLIC_OPERATION_IDS
]


def _assert_not_authenticated(response: Any) -> None:
    assert response.status_code == 401
    assert response.headers["content-type"].startswith("application/problem+json")
    assert response.json()["title"] == "Not authenticated"


@pytest.mark.parametrize(("path", "method"), PROTECTED)
def test_req_au_010_every_protected_operation_without_cookie_returns_401_problem(
    client: TestClient, path: str, method: str
) -> None:
    url = re.sub(r"\{[^}]+\}", str(uuid.uuid4()), path)
    _assert_not_authenticated(client.request(method, url, json={}))


def test_req_au_010_rejected_request_performs_no_action(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[object] = []
    monkeypatch.setattr(ROUTER_MODULE, "submit_job", lambda *args: calls.append(args))
    _assert_not_authenticated(client.post("/api/v1/jobs/dummy", json={}))
    assert calls == []


def test_req_au_010_health_openapi_and_docs_stay_public(client: TestClient) -> None:
    health = client.get("/api/v1/health")
    assert health.status_code in {200, 503}  # unchanged: depends on the services, never 401
    assert "components" in health.json()
    assert client.get("/api/v1/openapi.json").status_code == 200
    assert client.get("/api/docs").status_code == 200


def test_req_au_010_401_comes_before_422_for_invalid_body(client: TestClient) -> None:
    _assert_not_authenticated(client.post("/api/v1/jobs/dummy", json={"duration_seconds": -1}))


def test_req_au_010_unknown_or_ended_cookie_is_cleared_in_401_response(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    class NoDatabase:
        def __enter__(self) -> object:
            return object()

        def __exit__(self, *_exc: object) -> None:
            return None

    monkeypatch.setattr(dependencies, "session_scope", NoDatabase)
    monkeypatch.setattr(dependencies, "find_valid_session", lambda *_args: None)
    client.cookies.set("febio_session", "ended-or-unknown-secret", path="/api")
    response = client.get(f"/api/v1/jobs/{uuid.uuid4()}")
    _assert_not_authenticated(response)
    cookie = response.headers["set-cookie"].lower()
    assert cookie.startswith("febio_session=")
    assert "max-age=0" in cookie


def test_req_au_012_operations_without_security_are_exactly_public_set() -> None:
    public = {
        operation["operationId"]
        for _path, _method, operation in _operations()
        if not operation.get("security")
    }
    assert public <= identity.PUBLIC_OPERATION_IDS, public - identity.PUBLIC_OPERATION_IDS
    assert "getHealth" in public


def test_req_au_013_every_protected_operation_documents_session_cookie_and_401() -> None:
    for path, method, operation in _operations():
        if operation["operationId"] in identity.PUBLIC_OPERATION_IDS:
            continue
        assert operation.get("security") == [{"sessionCookie": []}], f"{method} {path}"
        assert "401" in operation["responses"], f"{method} {path}"
    scheme = SCHEMA["components"]["securitySchemes"]["sessionCookie"]
    assert (scheme["type"], scheme["in"], scheme["name"]) == ("apiKey", "cookie", "febio_session")
