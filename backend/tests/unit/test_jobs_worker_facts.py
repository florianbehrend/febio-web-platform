"""Spec 008: workers per queue and worker facts in the health probe.

REQ-SR-050, REQ-SR-051, REQ-SR-052, REQ-SR-054 (contracts/jobs-module.md, research R10).
"""

from collections.abc import Iterator
from typing import Any

import pytest

from febio_platform.jobs import check_workers, declare_worker_queue, set_worker_facts
from febio_platform.jobs.internal import control

Broadcast = list[dict[str, Any]]


@pytest.fixture(autouse=True)
def _reset() -> Iterator[None]:
    control.reset_for_tests()
    yield
    control.reset_for_tests()


@pytest.fixture
def replies(monkeypatch: pytest.MonkeyPatch) -> list[Any]:
    """Set the broadcast answer; records the (timeout, limit) of each call."""
    calls: list[Any] = []
    answer: Broadcast = []

    def broadcast(timeout: float, limit: int) -> Broadcast:
        calls.append((timeout, limit))
        return answer

    monkeypatch.setattr(control, "broadcast_worker_facts", broadcast)
    calls.append(answer)  # calls[0] is the answer list the test fills
    return calls


def test_req_sr_050_components_per_declared_queue(replies: list[Any]) -> None:
    declare_worker_queue("solver")
    replies[0].extend(
        [
            {"default@a": {"facts": {}}},
            {"solver@b": {"facts": {"solver_version": "4.13.0"}}},
        ]
    )
    result = check_workers(2.0)
    assert set(result) == {"worker", "solver_worker"}
    assert result["worker"].status == "ok"
    assert result["worker"].workers == 1
    assert result["solver_worker"].status == "ok"
    assert result["solver_worker"].version == "4.13.0"


def test_req_sr_051_missing_solver_worker_unavailable(replies: list[Any]) -> None:
    declare_worker_queue("solver")
    replies[0].append({"default@a": {"facts": {}}})
    result = check_workers(2.0)
    assert result["worker"].status == "ok"
    assert result["solver_worker"].status == "unavailable"
    assert result["solver_worker"].detail == "no worker answered"
    assert result["solver_worker"].workers == 0


def test_req_sr_052_waits_at_most_80_percent_and_stops_when_all_answered(
    replies: list[Any],
) -> None:
    declare_worker_queue("solver")
    check_workers(2.0)
    timeout, limit = replies[1]
    assert timeout == pytest.approx(1.6)
    assert limit == 2


def test_req_bf_014_only_default_queue_without_declarations(replies: list[Any]) -> None:
    replies[0].append({"celery@old-name": {"facts": {}}})  # worker started without -n
    result = check_workers(2.0)
    assert set(result) == {"worker"}
    assert result["worker"].status == "ok"
    assert replies[1][1] == 1


def test_req_bf_014_broker_error_is_unavailable(monkeypatch: pytest.MonkeyPatch) -> None:
    declare_worker_queue("solver")

    def broken(timeout: float, limit: int) -> Broadcast:
        raise ConnectionError("broker down")

    monkeypatch.setattr(control, "broadcast_worker_facts", broken)
    result = check_workers(2.0)
    assert {c.status for c in result.values()} == {"unavailable"}
    assert result["solver_worker"].detail == "ConnectionError"


def test_req_sr_054_worker_reports_its_facts() -> None:
    set_worker_facts({"solver_version": "4.13.0"})
    assert control.worker_facts_reply() == {"facts": {"solver_version": "4.13.0"}}


def test_req_sr_050_declaring_default_queue_adds_nothing(replies: list[Any]) -> None:
    declare_worker_queue("celery")
    assert set(check_workers(2.0)) == {"worker"}
