"""US3 Problem Details for every error (REQ-BF-004, REQ-BF-005)."""

import importlib
import uuid

import pytest
from fastapi.testclient import TestClient

from febio_platform.jobs import JobNotFound, QueueUnavailable
from febio_platform.jobs import router as jobs_router

# jobs/__init__.py exports an APIRouter named `router`, which hides the submodule name.
ROUTER_MODULE = importlib.import_module("febio_platform.jobs.router")


def _assert_problem(response_json: dict[str, object], status: int) -> None:
    for key in ("type", "title", "status"):
        assert key in response_json
    assert response_json["status"] == status


def test_req_bf_004_validation_error_lists_fields(authenticated_client: TestClient) -> None:
    response = authenticated_client.post("/api/v1/jobs/dummy", json={"duration_seconds": -1})
    assert response.status_code == 422
    assert response.headers["content-type"].startswith("application/problem+json")
    body = response.json()
    _assert_problem(body, 422)
    assert body["errors"][0]["field"] == "body.duration_seconds"
    assert body["errors"][0]["message"]


def test_req_bf_005_unknown_job_is_404_problem(
    authenticated_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def missing(job_id: uuid.UUID) -> None:
        raise JobNotFound(str(job_id))

    monkeypatch.setattr(ROUTER_MODULE, "get_job", missing)
    response = authenticated_client.get(f"/api/v1/jobs/{uuid.uuid4()}")
    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/problem+json")
    _assert_problem(response.json(), 404)


def test_req_bf_005_malformed_job_id_is_404_problem(authenticated_client: TestClient) -> None:
    # A non-UUID can never be a job, so the path does not exist (see router.py).
    response = authenticated_client.get("/api/v1/jobs/not-a-uuid")
    assert response.status_code == 404
    _assert_problem(response.json(), 404)


def test_req_bf_005_queue_unavailable_is_503_problem(
    authenticated_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def down(*_args: object) -> None:
        raise QueueUnavailable("down")

    monkeypatch.setattr(ROUTER_MODULE, "submit_job", down)
    response = authenticated_client.post("/api/v1/jobs/dummy", json={})
    assert response.status_code == 503
    assert response.headers["content-type"].startswith("application/problem+json")
    _assert_problem(response.json(), 503)


def test_req_bf_005_unknown_route_is_404_problem(authenticated_client: TestClient) -> None:
    response = authenticated_client.get("/api/v1/nope")
    assert response.status_code == 404
    _assert_problem(response.json(), 404)


def test_router_module_is_public_surface() -> None:
    assert jobs_router.prefix == "/api/v1/jobs"
