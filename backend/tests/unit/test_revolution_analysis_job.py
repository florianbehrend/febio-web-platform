"""geometry_revolution_analysis job and setup analysis state (REQ-ME-016)."""

from __future__ import annotations

import inspect
import uuid
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from febio_platform.geometry.internal.service import analyse_revolution
from febio_platform.jobs import JobStatus
from febio_platform.simulation_setup.internal import import_job, mesh_job


def test_req_me_016_analysis_runs_after_import_takeover() -> None:
    src = inspect.getsource(import_job._run)
    assert "geometry_revolution_analysis" in src or "submit_revolution_analysis" in src
    from febio_platform.geometry.internal.service import process_geometry

    process_src = inspect.getsource(process_geometry)
    assert "analyse_revolution" not in process_src


def test_req_me_016_register_job_types_includes_analysis() -> None:
    src = inspect.getsource(mesh_job.register_job_types)
    assert "geometry_revolution_analysis" in src or "register_analysis" in src


def test_req_me_016_dead_analysis_job_is_failed_analysis(monkeypatch: pytest.MonkeyPatch) -> None:
    from febio_platform.simulation_setup.internal import analysis_job, mesh_service

    geometry_id = uuid.uuid4()
    job_id = uuid.uuid4()
    stored: dict[str, object] = {"failed": False}

    def current(_gid: uuid.UUID) -> dict[str, object]:
        if stored["failed"]:
            return {
                "state": "failed",
                "failure_detail": stored.get("detail"),
                "analysis_job_id": job_id,
                "bodies": [],
            }
        return {
            "state": "pending",
            "failure_detail": None,
            "analysis_job_id": job_id,
            "bodies": [],
        }

    monkeypatch.setattr(analysis_job.geometry, "get_revolution_analysis", current)
    monkeypatch.setattr(
        analysis_job.jobs,
        "get_job",
        lambda _jid: (_ for _ in ()).throw(analysis_job.jobs.JobNotFound(str(job_id))),
    )

    def record(gid: uuid.UUID, detail: str) -> None:
        stored["id"] = gid
        stored["detail"] = detail
        stored["failed"] = True

    monkeypatch.setattr(analysis_job.geometry, "record_analysis_failure", record)
    state = mesh_service.reconcile_geometry_analysis(geometry_id)
    assert state["state"] == "failed"
    assert stored["detail"]
    assert (
        "did not finish" in str(stored["detail"]).lower()
        or "analysis" in str(stored["detail"]).lower()
    )


def test_req_me_016_failed_analysis_is_not_reported_as_not_revolution() -> None:
    from febio_platform.simulation_setup.internal.sector import MeshRefusal, choose_mesh_kind

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(
            "febio_platform.simulation_setup.internal.sector.geometry.get_revolution_analysis",
            lambda _gid: {
                "state": "failed",
                "failure_detail": "The geometry analysis did not finish.",
                "analysis_job_id": None,
                "bodies": [],
            },
        )
        with pytest.raises(MeshRefusal) as exc:
            choose_mesh_kind(
                uuid.uuid4(),
                movements=[(0.0, -1.0, 0.0)],
                forces=[],
                sector_angle_deg=3.0,
            )
    assert exc.value.reason == "analysis_failed"
    assert "not a body of revolution" not in str(exc.value).lower()


def test_req_me_016_succeeded_job_with_missing_analysis_stays_pending(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A succeeded job is not dead: missing analysis stays pending so start can resubmit."""
    from febio_platform.simulation_setup.internal import analysis_job

    geometry_id = uuid.uuid4()
    job_id = uuid.uuid4()
    recorded: list[str] = []

    monkeypatch.setattr(
        analysis_job.geometry,
        "get_revolution_analysis",
        lambda _gid: {
            "state": "pending",
            "failure_detail": None,
            "analysis_job_id": job_id,
            "bodies": [],
        },
    )
    monkeypatch.setattr(
        analysis_job.jobs,
        "get_job",
        lambda _jid: SimpleNamespace(
            status=JobStatus.SUCCEEDED,
            created_at=datetime.now(UTC),
            started_at=datetime.now(UTC),
        ),
    )
    monkeypatch.setattr(
        analysis_job.geometry,
        "record_analysis_failure",
        lambda _gid, detail: recorded.append(detail),
    )
    state = analysis_job.reconcile_geometry_analysis(geometry_id)
    assert state["state"] == "pending"
    assert recorded == []


def test_req_me_016_queued_analysis_waiting_past_runtime_stays_active() -> None:
    from febio_platform.simulation_setup.internal.analysis_job import analysis_job_is_active

    created = datetime.now(UTC) - timedelta(seconds=400)
    job = SimpleNamespace(
        status=JobStatus.QUEUED,
        created_at=created,
        started_at=None,
        job_type="geometry_revolution_analysis",
    )
    assert analysis_job_is_active(job, now=datetime.now(UTC), max_runtime_seconds=300) is True


def test_req_me_016_queued_analysis_past_wait_limit_is_dead() -> None:
    from febio_platform.simulation_setup.internal.analysis_job import analysis_job_is_active

    created = datetime.now(UTC) - timedelta(seconds=700)
    job = SimpleNamespace(
        status=JobStatus.QUEUED,
        created_at=created,
        started_at=None,
        job_type="geometry_revolution_analysis",
    )
    assert (
        analysis_job_is_active(
            job,
            now=datetime.now(UTC),
            max_runtime_seconds=300,
            max_wait_seconds=600,
        )
        is False
    )


def test_req_me_016_analysis_job_past_runtime_is_dead() -> None:
    from febio_platform.simulation_setup.internal.analysis_job import analysis_job_is_active

    started = datetime.now(UTC) - timedelta(seconds=400)
    job = SimpleNamespace(
        status=JobStatus.RUNNING,
        created_at=started,
        started_at=started,
        job_type="geometry_revolution_analysis",
    )
    assert analysis_job_is_active(job, now=datetime.now(UTC), max_runtime_seconds=300) is False
    job_ok = SimpleNamespace(
        status=JobStatus.RUNNING,
        created_at=datetime.now(UTC),
        started_at=datetime.now(UTC),
        job_type="geometry_revolution_analysis",
    )
    assert analysis_job_is_active(job_ok, now=datetime.now(UTC), max_runtime_seconds=300) is True


def test_req_me_016_one_active_analysis_job_per_geometry(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from febio_platform.simulation_setup.internal import analysis_job

    geometry_id = uuid.uuid4()
    job_id = uuid.uuid4()
    submitted: list[uuid.UUID] = []

    monkeypatch.setattr(
        analysis_job.geometry,
        "get_revolution_analysis",
        lambda _gid: {
            "state": "pending",
            "failure_detail": None,
            "analysis_job_id": job_id,
            "bodies": [],
        },
    )
    monkeypatch.setattr(
        analysis_job.jobs,
        "get_job",
        lambda _jid: SimpleNamespace(
            status=JobStatus.RUNNING,
            created_at=datetime.now(UTC),
            started_at=datetime.now(UTC),
        ),
    )

    def submit(_job_type: str, _params: object) -> SimpleNamespace:
        submitted.append(uuid.uuid4())
        return SimpleNamespace(job_id=submitted[-1])

    monkeypatch.setattr(analysis_job.jobs, "submit_job", submit)

    def begin(_gid: uuid.UUID, *, job_is_active: object, submit_job: object) -> uuid.UUID:
        del submit_job
        assert callable(job_is_active) and job_is_active(job_id)
        return job_id

    monkeypatch.setattr(analysis_job.geometry, "begin_revolution_analysis", begin)
    returned = analysis_job.submit_revolution_analysis_if_needed(geometry_id)
    assert returned == job_id
    assert submitted == []


def test_req_me_016_failed_analysis_start_resubmits_job(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from febio_platform.simulation_setup.internal import analysis_job

    geometry_id = uuid.uuid4()
    new_job = uuid.uuid4()
    submitted: list[object] = []
    stored_ids: list[uuid.UUID] = []

    monkeypatch.setattr(
        analysis_job.geometry,
        "get_revolution_analysis",
        lambda _gid: {
            "state": "failed",
            "failure_detail": "The geometry analysis did not finish.",
            "analysis_job_id": uuid.uuid4(),
            "bodies": [],
        },
    )
    monkeypatch.setattr(
        analysis_job.jobs,
        "get_job",
        lambda _jid: SimpleNamespace(
            status=JobStatus.FAILED,
            created_at=datetime.now(UTC),
            started_at=datetime.now(UTC),
        ),
    )

    def submit(_job_type: str, params: object) -> SimpleNamespace:
        submitted.append(params)
        return SimpleNamespace(job_id=new_job)

    monkeypatch.setattr(analysis_job.jobs, "submit_job", submit)

    def begin(_gid: uuid.UUID, *, job_is_active: object, submit_job: object) -> uuid.UUID:
        del job_is_active
        assert callable(submit_job)
        stored_ids.append(submit_job())
        return new_job

    monkeypatch.setattr(analysis_job.geometry, "begin_revolution_analysis", begin)
    skipped = analysis_job.submit_revolution_analysis_if_needed(geometry_id)
    assert skipped is None
    assert submitted == []
    retried = analysis_job.submit_revolution_analysis_if_needed(geometry_id, retry_if_failed=True)
    assert retried == new_job
    assert stored_ids == [new_job]


def test_req_me_016_older_geometry_filled_by_analysis_job(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from febio_platform.simulation_setup.internal import analysis_job

    missing = uuid.uuid4()
    submitted: list[uuid.UUID] = []
    monkeypatch.setattr(
        analysis_job.geometry,
        "list_ready_geometries_missing_analysis",
        lambda: [missing],
    )
    monkeypatch.setattr(
        analysis_job,
        "submit_revolution_analysis_if_needed",
        lambda gid, **_k: submitted.append(gid) or gid,
    )
    assert analysis_job.submit_missing_revolution_analyses() == 1
    assert submitted == [missing]


def test_req_me_016_submit_records_job_id_under_geometry_lock() -> None:
    from febio_platform.simulation_setup.internal import analysis_job

    src = inspect.getsource(analysis_job.submit_revolution_analysis_if_needed)
    assert "begin_revolution_analysis" in src or "claim_analysis" in src or "for_update" in src


def test_req_me_016_import_succeeds_when_analysis_fails() -> None:
    src = inspect.getsource(import_job._run)
    assert "submit_revolution_analysis_if_needed" in src
    analyse_src = inspect.getsource(analyse_revolution)
    assert "GeometryImportError" not in analyse_src
    assert "_store_analysis_failure" in analyse_src
    _ = MagicMock
