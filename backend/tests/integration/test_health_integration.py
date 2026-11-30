"""US1 health with real PostgreSQL and Valkey, no worker (REQ-BF-010 to REQ-BF-015)."""

import time

import pytest
from fastapi.testclient import TestClient

from febio_platform.app.main import create_app
from tests.conftest import make_settings

pytestmark = pytest.mark.integration


def test_req_bf_010_015_real_services_without_worker() -> None:
    client = TestClient(create_app(make_settings()))
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    components = response.json()["components"]
    assert components["database"]["status"] == "ok"
    assert components["queue"]["status"] == "ok"
    assert components["worker"]["status"] == "unavailable"


def test_req_bf_012_013_unreachable_queue_returns_503_quickly() -> None:
    client = TestClient(create_app(make_settings(broker_url="redis://127.0.0.1:1/0")))
    start = time.monotonic()
    response = client.get("/api/v1/health")
    assert time.monotonic() - start < 2.0
    assert response.status_code == 503
    assert response.json()["components"]["queue"]["status"] == "unavailable"
