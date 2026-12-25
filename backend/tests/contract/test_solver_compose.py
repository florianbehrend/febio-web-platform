"""Spec 008: the solver worker in the Compose stack (research R10, R12).

REQ-SR-020, REQ-SR-021, REQ-SR-023, REQ-SR-053, REQ-SR-064, REQ-SR-071. Resolves the Compose
files with ``docker compose config`` like the deploy contract tests.
"""

from typing import Any

import pytest

from tests.conftest import resolved_compose
from tests.contract.test_deploy_config import PROD_ENVIRONMENT

GIB = 1024**3
#: The staging VM (GCP e2-standard-2; spec 005).
VM_CPUS = 2.0
VM_MEMORY = 8 * GIB


@pytest.fixture(scope="module")
def base(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    return resolved_compose(tmp_path_factory.mktemp("base"))["services"]


@pytest.fixture(scope="module")
def prod(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    resolved = resolved_compose(
        tmp_path_factory.mktemp("vm"), override="compose.prod.yaml", environment=PROD_ENVIRONMENT
    )
    return resolved["services"]


def test_req_sr_020_default_worker_consumes_only_default_queue(base: dict[str, Any]) -> None:
    command = base["worker"]["command"]
    assert "--queues=celery" in command
    assert "--hostname=default@%h" in command


def test_req_sr_021_solver_worker_concurrency_1(base: dict[str, Any]) -> None:
    solver = base["solver-worker"]
    assert solver["command"] == ["python", "-m", "febio_platform.app.solver_worker"]
    assert solver["init"] is True
    assert solver["stop_grace_period"] == "30s"
    assert {v["target"] for v in solver["volumes"]} == {"/data"}  # runs on the shared volume


def test_req_sr_053_solver_worker_healthcheck(base: dict[str, Any]) -> None:
    check = base["solver-worker"]["healthcheck"]
    kind, command = check["test"]
    assert kind == "CMD-SHELL"  # exec form would pass $HOSTNAME on literally
    assert "inspect worker_facts" in command
    # `docker compose config` prints $$ for a literal $; the container's shell expands it.
    assert "-d solver@$$HOSTNAME" in command
    assert check["start_period"] == "1m30s"


def test_req_sr_023_solver_worker_limits(base: dict[str, Any]) -> None:
    solver = base["solver-worker"]
    assert int(solver["mem_limit"]) == 4 * GIB
    assert "cpus" not in solver or float(solver["cpus"]) == 0  # no CPU limit locally


def test_req_sr_071_staging_leaves_half_cpu_and_2gb(prod: dict[str, Any]) -> None:
    solver = prod["solver-worker"]
    cpus = float(solver["cpus"])
    memory = int(solver["mem_limit"])
    assert (cpus, memory) == (1.5, 3 * GIB)
    assert VM_CPUS - cpus >= 0.5
    assert VM_MEMORY - memory >= 2 * GIB


def test_req_sr_064_prod_solver_worker_has_healthcheck(prod: dict[str, Any]) -> None:
    """``deploy.sh`` runs ``up --wait``, which fails while a healthcheck fails."""
    solver = prod["solver-worker"]
    assert solver["healthcheck"]["test"][0] == "CMD-SHELL"
    assert solver["environment"]["DUMMY_JOBS_ENABLED"] == "false"


def test_req_sr_053_healthcheck_is_cheap_but_starts_quickly(base: dict[str, Any]) -> None:
    """Each check imports the worker app; review of #145 asked for a longer interval."""
    check = base["solver-worker"]["healthcheck"]
    assert check["interval"] == "2m0s"
    assert check["start_interval"] == "10s"
