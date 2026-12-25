"""Spec 008: the solver worker in the health report (REQ-SR-050 to REQ-SR-052, REQ-SR-054)."""

import time
from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient

from febio_platform.core.health import ComponentStatus
from tests.unit.test_health import _probe, probes

__all__ = ["probes"]

DOWN = ComponentStatus(status="unavailable", detail="no worker answered", workers=0)


def test_req_sr_050_solver_worker_reported_with_version(
    client: TestClient, probes: Callable[..., None]
) -> None:
    probes()
    body = client.get("/api/v1/health").json()
    assert body["components"]["solver_worker"] == {
        "status": "ok",
        "workers": 1,
        "version": "4.13.0",
    }
    assert "version" not in body["components"]["worker"]  # omitted when None


def test_req_sr_051_missing_solver_worker_is_informational(
    client: TestClient, probes: Callable[..., None]
) -> None:
    probes(solver_worker=_probe(DOWN))
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["components"]["solver_worker"]["status"] == "unavailable"
    assert body["components"]["solver_worker"]["detail"] == "no worker answered"


def test_req_sr_052_hanging_worker_probe_answers_within_2s(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, probes: Callable[..., None]
) -> None:
    from febio_platform.app import health

    probes()

    def hang(_timeout: float) -> dict[str, ComponentStatus]:
        time.sleep(5)
        return {}

    monkeypatch.setattr(health, "check_workers", hang)
    start = time.monotonic()
    response = client.get("/api/v1/health")
    assert time.monotonic() - start < 2.0
    assert response.status_code == 200
    components = response.json()["components"]
    for name in ("worker", "solver_worker"):
        assert components[name]["status"] == "unavailable"
        assert "timeout" in components[name]["detail"]
