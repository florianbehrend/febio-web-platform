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
    monkeypatch.setattr(
        worker_signals.simulation_setup,
        "submit_missing_revolution_analyses",
        lambda: seen.append("analyses"),
    )
    monkeypatch.setattr(
        worker_signals.simulation_setup,
        "reconcile_pending_mesh_generations",
        lambda: seen.append("meshes"),
    )
    return seen


class Sender:
    def __init__(self, hostname: str) -> None:
        self.hostname = hostname


def test_req_sr_032_solver_worker_ready_fails_left_running_jobs(calls: list[str]) -> None:
    worker_signals.on_worker_ready(sender=Sender("solver@abc"))
    assert calls == ["fail solver@abc"]  # geometry and meshes are the default worker's job


def test_req_bf_044_default_worker_ready_fails_jobs_and_cleans_files(calls: list[str]) -> None:
    worker_signals.on_worker_ready(sender=Sender("default@abc"))
    assert calls == ["fail default@abc", "orphans", "analyses", "meshes"]


def test_req_bf_044_worker_without_name_still_cleans(calls: list[str]) -> None:
    worker_signals.on_worker_ready(sender=None)
    assert calls == ["orphans", "analyses", "meshes"]


@pytest.mark.parametrize(
    ("node_name", "service"),
    [("solver@abc", "solver-worker"), ("default@abc", "worker"), (None, "worker")],
)
def test_req_sr_072_solver_worker_logs_under_its_own_service(
    monkeypatch: pytest.MonkeyPatch, node_name: str | None, service: str
) -> None:
    """Review of #145: celeryd_init must not relabel the solver worker's logs as "worker"."""
    from tests.conftest import make_settings

    seen: list[str] = []
    monkeypatch.setattr(worker_signals, "configure_logging", lambda _s, name: seen.append(name))
    monkeypatch.setattr(worker_signals, "log_startup", lambda _s, name: seen.append(name))
    monkeypatch.setitem(worker_signals._state, "settings", make_settings())
    worker_signals._on_worker_init(sender=node_name)
    assert seen == [service, service]
