"""US2 unsafe cross-site requests are refused (REQ-AU-014, research R2)."""

import pytest
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import PlainTextResponse
from starlette.routing import Route
from starlette.testclient import TestClient

from febio_platform.identity import CrossSiteRequestMiddleware

METHODS = ["GET", "POST", "PUT", "PATCH", "DELETE"]


def _ok(_request: Request) -> PlainTextResponse:
    return PlainTextResponse("ok")


@pytest.fixture
def client() -> TestClient:
    app = Starlette(routes=[Route("/api/v1/thing", _ok, methods=METHODS)])
    app.add_middleware(CrossSiteRequestMiddleware)
    return TestClient(app)  # Host header: "testserver"


def _assert_refused(response: object) -> None:
    from httpx import Response

    assert isinstance(response, Response)
    assert response.status_code == 403
    assert response.headers["content-type"].startswith("application/problem+json")
    body = response.json()
    assert body["title"] == "Forbidden"
    assert body["detail"] == "Cross-site request refused."
    assert body["status"] == 403


def test_req_au_014_post_with_foreign_origin_is_refused_with_403_problem(
    client: TestClient,
) -> None:
    _assert_refused(client.post("/api/v1/thing", headers={"Origin": "https://evil.example"}))
    _assert_refused(client.post("/api/v1/thing", headers={"Origin": "null"}))
    _assert_refused(client.post("/api/v1/thing", headers={"Origin": "http://testserver:8080"}))


def test_req_au_014_post_with_sec_fetch_site_cross_site_is_refused(client: TestClient) -> None:
    _assert_refused(client.post("/api/v1/thing", headers={"Sec-Fetch-Site": "cross-site"}))


def test_req_au_014_post_with_sec_fetch_site_same_site_is_refused(client: TestClient) -> None:
    _assert_refused(client.post("/api/v1/thing", headers={"Sec-Fetch-Site": "same-site"}))


def test_req_au_014_post_from_same_origin_passes(client: TestClient) -> None:
    headers = {"Origin": "http://testserver", "Sec-Fetch-Site": "same-origin"}
    assert client.post("/api/v1/thing", headers=headers).status_code == 200
    assert client.post("/api/v1/thing", headers={"Sec-Fetch-Site": "none"}).status_code == 200
    with_port = {"Origin": "http://localhost:4200", "Host": "localhost:4200"}
    assert client.post("/api/v1/thing", headers=with_port).status_code == 200


def test_req_au_014_post_without_origin_and_fetch_metadata_passes(client: TestClient) -> None:
    assert client.post("/api/v1/thing").status_code == 200


def test_req_au_014_get_is_never_refused(client: TestClient) -> None:
    headers = {"Origin": "https://evil.example", "Sec-Fetch-Site": "cross-site"}
    assert client.get("/api/v1/thing", headers=headers).status_code == 200


@pytest.mark.parametrize("method", ["PUT", "PATCH", "DELETE"])
def test_req_au_014_put_patch_delete_are_checked_like_post(client: TestClient, method: str) -> None:
    _assert_refused(
        client.request(method, "/api/v1/thing", headers={"Origin": "https://evil.example"})
    )
    assert client.request(method, "/api/v1/thing").status_code == 200
