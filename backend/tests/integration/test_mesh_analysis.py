"""Revolution analysis after take-over and mesh-start refusals (REQ-ME-013, 015, 016)."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from febio_platform.core.db import session_scope
from febio_platform.geometry.internal.models import Geometry, GeometryBody
from febio_platform.jobs.internal.models import Job
from tests.integration.geometry_helpers import get_setup
from tests.integration.reference_helpers import enter_reference_case, ok

pytestmark = pytest.mark.integration


def _geometry_id(api: TestClient, setup_id: str) -> uuid.UUID:
    return uuid.UUID(get_setup(api, setup_id)["geometry"]["geometry_id"])


def _clear_analysis(geometry_id: uuid.UUID) -> None:
    with session_scope() as s:
        geometry = s.get(Geometry, geometry_id)
        assert geometry is not None
        geometry.analysis_failure_detail = None
        for body in s.scalars(select(GeometryBody).where(GeometryBody.geometry_id == geometry_id)):
            body.is_revolution = None
            body.axis_name = None
            body.axis_origin_x = body.axis_origin_y = body.axis_origin_z = None
            body.section_area_mm2 = None
            body.section_touches_axis = None


def test_req_me_016_setup_includes_analysis_state(
    api: TestClient,
    fixture_file: Callable[[str], Path],
    run_jobs: Callable[[], list[uuid.UUID]],
) -> None:
    setup_id, _ = enter_reference_case(api, fixture_file, run_jobs)
    detail = get_setup(api, setup_id)
    assert detail["geometry_analysis"]["state"] == "ready"
    assert detail["geometry_analysis"]["failure_detail"] is None


def test_req_me_013_016_reference_case_recognised_as_body_of_revolution(
    api: TestClient,
    fixture_file: Callable[[str], Path],
    run_jobs: Callable[[], list[uuid.UUID]],
) -> None:
    setup_id, _ = enter_reference_case(api, fixture_file, run_jobs)
    geometry_id = _geometry_id(api, setup_id)
    with session_scope() as s:
        bodies = list(
            s.scalars(select(GeometryBody).where(GeometryBody.geometry_id == geometry_id))
        )
    assert len(bodies) == 3
    assert all(body.is_revolution is True for body in bodies)
    assert {body.axis_name for body in bodies} == {"y"}
    assert all(body.section_area_mm2 and body.section_area_mm2 > 0 for body in bodies)
    assert all(body.section_touches_axis is False for body in bodies)


def test_req_me_016_start_refused_when_analysis_not_ready(
    api: TestClient,
    fixture_file: Callable[[str], Path],
    run_jobs: Callable[[], list[uuid.UUID]],
) -> None:
    setup_id, _ = enter_reference_case(api, fixture_file, run_jobs)
    geometry_id = _geometry_id(api, setup_id)
    _clear_analysis(geometry_id)
    response = api.post(f"/api/v1/setups/{setup_id}/mesh")
    assert response.status_code == 422, response.text
    assert "analysis is not ready" in response.json()["detail"].lower()
    assert get_setup(api, setup_id)["geometry_analysis"]["state"] == "pending"


def test_req_me_016_start_refused_when_analysis_failed_and_job_resubmitted(
    api: TestClient,
    fixture_file: Callable[[str], Path],
    run_jobs: Callable[[], list[uuid.UUID]],
) -> None:
    setup_id, _ = enter_reference_case(api, fixture_file, run_jobs)
    geometry_id = _geometry_id(api, setup_id)
    reason = "The geometry analysis did not finish."
    with session_scope() as s:
        geometry = s.get(Geometry, geometry_id)
        assert geometry is not None
        geometry.analysis_failure_detail = reason
        for body in s.scalars(select(GeometryBody).where(GeometryBody.geometry_id == geometry_id)):
            body.is_revolution = None
    response = api.post(f"/api/v1/setups/{setup_id}/mesh")
    assert response.status_code == 422, response.text
    assert reason in response.json()["detail"]
    assert "not a body of revolution" not in response.json()["detail"].lower()
    with session_scope() as s:
        jobs = list(s.scalars(select(Job).where(Job.job_type == "geometry_revolution_analysis")))
    assert jobs


def test_req_me_016_start_does_not_queue_second_analysis_job(
    api: TestClient,
    fixture_file: Callable[[str], Path],
    run_jobs: Callable[[], list[uuid.UUID]],
) -> None:
    setup_id, _ = enter_reference_case(api, fixture_file, run_jobs)
    geometry_id = _geometry_id(api, setup_id)
    _clear_analysis(geometry_id)
    first = api.post(f"/api/v1/setups/{setup_id}/mesh")
    assert first.status_code == 422, first.text
    with session_scope() as s:
        queued = list(
            s.scalars(
                select(Job).where(
                    Job.job_type == "geometry_revolution_analysis",
                    Job.status.in_(("queued", "running")),
                )
            )
        )
        first_count = len(queued)
        geometry = s.get(Geometry, geometry_id)
        assert geometry is not None
        job_id = geometry.analysis_job_id
    second = api.post(f"/api/v1/setups/{setup_id}/mesh")
    assert second.status_code == 422, second.text
    with session_scope() as s:
        queued = list(
            s.scalars(
                select(Job).where(
                    Job.job_type == "geometry_revolution_analysis",
                    Job.status.in_(("queued", "running")),
                )
            )
        )
        geometry = s.get(Geometry, geometry_id)
        assert geometry is not None
        assert geometry.analysis_job_id == job_id
    assert len(queued) == first_count


def test_req_me_013_start_refused_when_part_is_not_revolution(
    api: TestClient,
    fixture_file: Callable[[str], Path],
    run_jobs: Callable[[], list[uuid.UUID]],
) -> None:
    setup_id, _ = enter_reference_case(api, fixture_file, run_jobs)
    geometry_id = _geometry_id(api, setup_id)
    with session_scope() as s:
        body = s.scalars(
            select(GeometryBody).where(GeometryBody.geometry_id == geometry_id)
        ).first()
        assert body is not None
        body.is_revolution = False
        body.axis_name = None
    response = api.post(f"/api/v1/setups/{setup_id}/mesh")
    assert response.status_code == 422, response.text
    assert "body of revolution" in response.json()["detail"].lower()


def test_req_me_013_start_refused_when_load_is_sideways(
    api: TestClient,
    fixture_file: Callable[[str], Path],
    run_jobs: Callable[[], list[uuid.UUID]],
) -> None:
    setup_id, parts = enter_reference_case(api, fixture_file, run_jobs)
    ok(api.delete(f"/api/v1/setups/{setup_id}/parts/{parts['Housing']}/movement"))
    ok(
        api.put(
            f"/api/v1/setups/{setup_id}/parts/{parts['Housing']}/movement",
            json={"dx_mm": -4.0, "dy_mm": 0.0, "dz_mm": 0.0},
        )
    )
    response = api.post(f"/api/v1/setups/{setup_id}/mesh")
    assert response.status_code == 422, response.text
    assert "1°" in response.json()["detail"] or "axis" in response.json()["detail"].lower()


def test_req_me_013_start_accepts_load_within_1_degree_of_axis(
    api: TestClient,
    fixture_file: Callable[[str], Path],
    run_jobs: Callable[[], list[uuid.UUID]],
) -> None:
    setup_id, parts = enter_reference_case(api, fixture_file, run_jobs)
    ok(api.delete(f"/api/v1/setups/{setup_id}/parts/{parts['Housing']}/movement"))
    ok(
        api.put(
            f"/api/v1/setups/{setup_id}/parts/{parts['Housing']}/movement",
            json={"dx_mm": 0.001, "dy_mm": -4.0, "dz_mm": 0.0},
        )
    )
    response = api.post(f"/api/v1/setups/{setup_id}/mesh")
    assert response.status_code == 202, response.text


def test_req_me_015_start_refused_when_section_touches_axis(
    api: TestClient,
    fixture_file: Callable[[str], Path],
    run_jobs: Callable[[], list[uuid.UUID]],
) -> None:
    setup_id, _ = enter_reference_case(api, fixture_file, run_jobs)
    geometry_id = _geometry_id(api, setup_id)
    with session_scope() as s:
        body = s.scalars(
            select(GeometryBody).where(GeometryBody.geometry_id == geometry_id)
        ).first()
        assert body is not None
        body.section_touches_axis = True
    response = api.post(f"/api/v1/setups/{setup_id}/mesh")
    assert response.status_code == 422, response.text
    assert "axis" in response.json()["detail"].lower()
