"""US3 dummy endpoint behind a setting (REQ-BF-045, REQ-BF-046)."""

import importlib
import uuid

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from febio_platform.app.main import create_app
from febio_platform.core.config import Settings
from febio_platform.jobs import JobNotFound
from tests.conftest import make_settings, sign_in_as_test_account

# jobs/__init__.py exports an APIRouter named `router`, which hides the submodule name.
ROUTER_MODULE = importlib.import_module("febio_platform.jobs.router")


def test_req_bf_045_disabled_by_default() -> None:
    settings = Settings(  # only the required values; everything else is the default
        database_url=SecretStr("postgresql+psycopg://u:p@localhost/db"),
        broker_url=SecretStr("redis://localhost:6379/0"),
    )
    assert settings.dummy_jobs_enabled is False
    assert "/api/v1/jobs/dummy" not in create_app(settings).openapi()["paths"]


def test_req_bf_045_offered_when_enabled() -> None:
    schema = create_app(make_settings(dummy_jobs_enabled=True)).openapi()
    assert "/api/v1/jobs/dummy" in schema["paths"]


def test_req_bf_046_disabled_endpoint_is_absent(monkeypatch: pytest.MonkeyPatch) -> None:
    app = sign_in_as_test_account(create_app(make_settings(dummy_jobs_enabled=False)))
    client = TestClient(app)

    response = client.post("/api/v1/jobs/dummy", json={})
    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/problem+json")

    paths = app.openapi()["paths"]
    assert "/api/v1/jobs/dummy" not in paths
    assert "/api/v1/jobs/{job_id}" in paths

    def missing(job_id: uuid.UUID) -> None:
        raise JobNotFound(str(job_id))

    monkeypatch.setattr(ROUTER_MODULE, "get_job", missing)
    assert client.get(f"/api/v1/jobs/{uuid.uuid4()}").status_code == 404  # route still exists
