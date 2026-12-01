"""Reconciler only treats a worker as lost after two missed pings (REQ-BF-044, review #4)."""

from typing import Any

from febio_platform.jobs.internal.tasks import find_alive_workers


class FakePing:
    def __init__(self, *rounds: list[str]) -> None:
        self.rounds = list(rounds)
        self.calls: list[tuple[list[str] | None, float]] = []

    def __call__(self, destination: list[str] | None, timeout: float) -> list[dict[str, Any]]:
        self.calls.append((destination, timeout))
        names = self.rounds.pop(0) if self.rounds else []
        return [{name: {"ok": "pong"}} for name in names]


def test_req_bf_044_all_answer_first_time_needs_one_ping() -> None:
    ping = FakePing(["w1", "w2"])
    assert find_alive_workers(ping, {"w1", "w2"}) == {"w1", "w2"}
    assert len(ping.calls) == 1


def test_req_bf_044_slow_worker_answering_second_ping_is_alive() -> None:
    ping = FakePing(["w1"], ["w2"])
    assert find_alive_workers(ping, {"w1", "w2"}) == {"w1", "w2"}
    assert ping.calls[1][0] == ["w2"]  # second ping only goes to the missing worker
    assert ping.calls[1][1] > ping.calls[0][1]  # and waits longer


def test_req_bf_044_worker_missing_both_pings_is_lost() -> None:
    ping = FakePing(["w1"], [])
    assert find_alive_workers(ping, {"w1", "gone"}) == {"w1"}
