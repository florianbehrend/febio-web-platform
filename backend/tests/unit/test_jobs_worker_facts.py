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
    """Set the broadcast answer; records the (timeout, queues) of each call."""
    calls: list[Any] = []
    answer: Broadcast = []

    def broadcast(timeout: float, queues: Any) -> Broadcast:
        calls.append((timeout, list(queues)))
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


def test_req_sr_052_waits_at_most_80_percent_for_every_queue(replies: list[Any]) -> None:
    declare_worker_queue("solver")
    check_workers(2.0)
    timeout, queues = replies[1]
    assert timeout == pytest.approx(1.6)
    assert queues == ["celery", "solver"]


def test_req_bf_014_only_default_queue_without_declarations(replies: list[Any]) -> None:
    replies[0].append({"celery@old-name": {"facts": {}}})  # worker started without -n
    result = check_workers(2.0)
    assert set(result) == {"worker"}
    assert result["worker"].status == "ok"
    assert replies[1][1] == ["celery"]


def test_req_bf_014_broker_error_is_unavailable(monkeypatch: pytest.MonkeyPatch) -> None:
    declare_worker_queue("solver")

    def broken(timeout: float, queues: Any) -> Broadcast:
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


class FakeControl:
    """Stands in for ``celery_app.control``: feeds replies to the callback one by one."""

    def __init__(self, replies: Broadcast) -> None:
        self.replies = replies
        self.delivered = 0

    def broadcast(self, command: str, **kwargs: Any) -> Broadcast:
        assert command == "worker_facts"
        assert "limit" not in kwargs  # a reply count cannot tell queues apart
        for reply in self.replies:
            self.delivered += 1
            kwargs["callback"](reply)
        return self.replies


def _broadcast_with(monkeypatch: pytest.MonkeyPatch, replies: Broadcast) -> FakeControl:
    fake = FakeControl(replies)
    monkeypatch.setattr(control.celery_app, "control", fake)
    return fake


def test_req_sr_050_two_default_replies_do_not_hide_the_solver_worker(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Review of #145: a reply limit of 2 ended the broadcast before solver@ answered."""
    declare_worker_queue("solver")
    _broadcast_with(
        monkeypatch,
        [
            {"default@a": {"facts": {}}},
            {"default@b": {"facts": {}}},
            {"solver@c": {"facts": {"solver_version": "4.13.0"}}},
        ],
    )
    result = check_workers(2.0)
    assert result["worker"].status == "ok"
    assert result["solver_worker"].status == "ok"
    assert result["solver_worker"].version == "4.13.0"


def test_req_sr_052_broadcast_stops_once_every_queue_answered(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    declare_worker_queue("solver")
    fake = _broadcast_with(
        monkeypatch,
        [
            {"solver@c": {"facts": {}}},
            {"default@a": {"facts": {}}},
            {"default@b": {"facts": {}}},
        ],
    )
    replies = control.broadcast_worker_facts(1.0, ["celery", "solver"])
    assert fake.delivered == 2
    assert [next(iter(r)) for r in replies] == ["solver@c", "default@a"]
