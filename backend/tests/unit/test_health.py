"""US1 health endpoint with fake probes (REQ-BF-010 to REQ-BF-015, REQ-BF-073)."""

import time
from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient

from febio_platform.app import health
from febio_platform.core.health import ComponentStatus
from tests.conftest import TEST_DB_PASSWORD

OK = ComponentStatus(status="ok")
DOWN = ComponentStatus(status="unavailable", detail="OperationalError")


def _probe(result: ComponentStatus) -> Callable[[float], ComponentStatus]:
    return lambda _timeout: result


def _hang(_timeout: float) -> ComponentStatus:
    time.sleep(5)
    return OK


@pytest.fixture
def probes(monkeypatch: pytest.MonkeyPatch) -> Callable[..., None]:
    def set_probes(
        database: Callable[[float], ComponentStatus] = _probe(OK),
        queue: Callable[[float], ComponentStatus] = _probe(OK),
        worker: Callable[[float], ComponentStatus] = _probe(
            ComponentStatus(status="ok", workers=1)
        ),
        solver_worker: Callable[[float], ComponentStatus] = _probe(
            ComponentStatus(status="ok", workers=1, version="4.13.0")
        ),
    ) -> None:
        monkeypatch.setattr(health, "check_database", database)
        monkeypatch.setattr(health, "check_queue", queue)
        # check_workers reports one component per worker queue (spec 008, REQ-SR-050).
        monkeypatch.setattr(
            health,
            "check_workers",
            lambda t: {"worker": worker(t), "solver_worker": solver_worker(t)},
        )

    return set_probes


def test_req_bf_010_011_all_components_ok(client: TestClient, probes: Callable[..., None]) -> None:
    probes()
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert set(body["components"]) == {"backend", "database", "queue", "worker", "solver_worker"}
    assert all(c["status"] == "ok" for c in body["components"].values())
    assert body["components"]["worker"]["workers"] == 1
    assert "checked_at" in body


def test_req_bf_012_database_down_returns_503(
    client: TestClient, probes: Callable[..., None]
) -> None:
    probes(database=_probe(DOWN))
    response = client.get("/api/v1/health")
    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "unavailable"
    assert body["components"]["database"]["status"] == "unavailable"
    assert body["components"]["queue"]["status"] == "ok"


def test_req_bf_012_queue_down_returns_503(client: TestClient, probes: Callable[..., None]) -> None:
    probes(queue=_probe(DOWN))
    response = client.get("/api/v1/health")
    assert response.status_code == 503
    assert response.json()["components"]["queue"]["status"] == "unavailable"


def test_req_bf_013_hanging_probe_answers_within_2s(
    client: TestClient, probes: Callable[..., None]
) -> None:
    probes(database=_hang)
    start = time.monotonic()
    response = client.get("/api/v1/health")
    elapsed = time.monotonic() - start
    assert elapsed < 2.0
    assert response.status_code == 503
    database = response.json()["components"]["database"]
    assert database["status"] == "unavailable"
    assert "timeout" in database["detail"]


def test_req_bf_014_015_no_worker_is_informational(
    client: TestClient, probes: Callable[..., None]
) -> None:
    probes(worker=_probe(ComponentStatus(status="unavailable", detail="no worker", workers=0)))
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["components"]["worker"]["status"] == "unavailable"
    assert body["components"]["worker"]["workers"] == 0


def test_req_bf_073_health_never_leaks_database_password(
    client: TestClient, probes: Callable[..., None]
) -> None:
    probes(database=health.check_database, queue=_probe(OK))  # real probe, unreachable DB
    response = client.get("/api/v1/health")
    assert TEST_DB_PASSWORD not in response.text
