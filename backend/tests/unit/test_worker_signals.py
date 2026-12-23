"""Spec 008: hooks shared by the default worker and the solver worker (REQ-SR-032, REQ-BF-044)."""

import pytest

from febio_platform.app import worker_signals


@pytest.fixture
def calls(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    seen: list[str] = []
    monkeypatch.setattr(
        worker_signals, "fail_jobs_of_restarted_worker", lambda name: seen.append(f"fail {name}")
    )
    monkeypatch.setattr(worker_signals, "remove_orphan_files", lambda: seen.append("orphans"))
    return seen


class Sender:
    def __init__(self, hostname: str) -> None:
        self.hostname = hostname


def test_req_sr_032_solver_worker_ready_fails_left_running_jobs(calls: list[str]) -> None:
    worker_signals.on_worker_ready(sender=Sender("solver@abc"))
    assert calls == ["fail solver@abc"]  # geometry files are the default worker's job


def test_req_bf_044_default_worker_ready_fails_jobs_and_cleans_files(calls: list[str]) -> None:
    worker_signals.on_worker_ready(sender=Sender("default@abc"))
    assert calls == ["fail default@abc", "orphans"]


def test_req_bf_044_worker_without_name_still_cleans(calls: list[str]) -> None:
    worker_signals.on_worker_ready(sender=None)
    assert calls == ["orphans"]
