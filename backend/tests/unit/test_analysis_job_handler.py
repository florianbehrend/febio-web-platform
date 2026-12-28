"""geometry_revolution_analysis handler (REQ-ME-016)."""

from __future__ import annotations

import uuid

import pytest

from febio_platform.jobs import JobHandlerError
from febio_platform.simulation_setup.internal.analysis_job import (
    RevolutionAnalysisParams,
    run_revolution_analysis,
)


def test_req_me_016_handler_returns_ready_state(monkeypatch: pytest.MonkeyPatch) -> None:
    from febio_platform.simulation_setup.internal import analysis_job

    geometry_id = uuid.uuid4()
    monkeypatch.setattr(analysis_job.geometry, "analyse_revolution", lambda _gid: None)
    monkeypatch.setattr(
        analysis_job.geometry,
        "get_revolution_analysis",
        lambda _gid: {"state": "ready", "failure_detail": None, "bodies": [{}]},
    )
    result = run_revolution_analysis(RevolutionAnalysisParams(geometry_id=geometry_id))
    assert result["state"] == "ready"


def test_req_me_016_handler_raises_when_analysis_failed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from febio_platform.simulation_setup.internal import analysis_job

    geometry_id = uuid.uuid4()
    monkeypatch.setattr(analysis_job.geometry, "analyse_revolution", lambda _gid: None)
    monkeypatch.setattr(
        analysis_job.geometry,
        "get_revolution_analysis",
        lambda _gid: {
            "state": "failed",
            "failure_detail": "The geometry analysis did not finish.",
            "bodies": [],
        },
    )
    with pytest.raises(JobHandlerError, match="did not finish"):
        run_revolution_analysis(RevolutionAnalysisParams(geometry_id=geometry_id))


def test_req_me_016_handler_discards_missing_geometry(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from febio_platform.simulation_setup.internal import analysis_job

    def missing(_gid: uuid.UUID) -> None:
        raise analysis_job.geometry.GeometryNotFound

    monkeypatch.setattr(analysis_job.geometry, "analyse_revolution", missing)
    result = run_revolution_analysis(RevolutionAnalysisParams(geometry_id=uuid.uuid4()))
    assert result["discarded"] == "geometry_missing"
