"""Readable mesh failures and dismiss (REQ-ME-012, 020…027)."""

from __future__ import annotations

import time
import uuid
from collections.abc import Callable
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from tests.integration.geometry_helpers import get_setup
from tests.integration.reference_helpers import enter_reference_case, ok

pytestmark = pytest.mark.integration

pytest.importorskip("netgen")


def test_req_me_012_element_limit_refused_before_job(
    api: TestClient,
    fixture_file: Callable[[str], Path],
    run_jobs: Callable[[], list[uuid.UUID]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from febio_platform.core.config import get_settings

    setup_id, _ = enter_reference_case(api, fixture_file, run_jobs)
    monkeypatch.setenv("MESH_ELEMENT_LIMIT", "1")
    get_settings.cache_clear()
    try:
        response = api.post(f"/api/v1/setups/{setup_id}/mesh")
        assert response.status_code == 422, response.text
    finally:
        monkeypatch.delenv("MESH_ELEMENT_LIMIT", raising=False)
        get_settings.cache_clear()


def test_req_me_012_actual_element_count_over_limit_fails_generation(
    api: TestClient,
    fixture_file: Callable[[str], Path],
    run_jobs: Callable[[], list[uuid.UUID]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from febio_platform.core.config import get_settings

    setup_id, _ = enter_reference_case(api, fixture_file, run_jobs)
    monkeypatch.setenv("MESH_ELEMENT_LIMIT", "500")
    get_settings.cache_clear()
    try:
        start = api.post(f"/api/v1/setups/{setup_id}/mesh")
        assert start.status_code == 202, start.text
        run_jobs()
        mesh = None
        for _ in range(60):
            mesh = get_setup(api, setup_id).get("mesh")
            if mesh and mesh["state"] in {"failed", "ready"}:
                break
            time.sleep(0.05)
            run_jobs()
        assert mesh is not None
        assert mesh["state"] == "failed", mesh
        assert "500" in (mesh.get("failure_detail") or "")
        assert mesh.get("total_elements") in (None, 0)
    finally:
        monkeypatch.delenv("MESH_ELEMENT_LIMIT", raising=False)
        get_settings.cache_clear()


def test_req_me_027_first_failure_shows_failed_state(
    api: TestClient,
    fixture_file: Callable[[str], Path],
    run_jobs: Callable[[], list[uuid.UUID]],
) -> None:
    setup_id, _ = enter_reference_case(api, fixture_file, run_jobs)
    with patch(
        "febio_platform.simulation_setup.internal.mesh_job.mesh_section_to_hex8",
        side_effect=Exception("boom"),
    ):
        ok(api.post(f"/api/v1/setups/{setup_id}/mesh"), 202)
        run_jobs()
    mesh = None
    for _ in range(40):
        mesh = get_setup(api, setup_id).get("mesh")
        if mesh and mesh["state"] in {"failed", "ready"}:
            break
        time.sleep(0.05)
        run_jobs()
    assert mesh is not None
    assert mesh["state"] == "failed"
    assert mesh["failure_detail"]


def test_req_me_024_dismiss_clears_failure(
    api: TestClient,
    fixture_file: Callable[[str], Path],
    run_jobs: Callable[[], list[uuid.UUID]],
) -> None:
    setup_id, _ = enter_reference_case(api, fixture_file, run_jobs)
    with patch(
        "febio_platform.simulation_setup.internal.mesh_job.mesh_section_to_hex8",
        side_effect=Exception("boom"),
    ):
        ok(api.post(f"/api/v1/setups/{setup_id}/mesh"), 202)
        run_jobs()
    for _ in range(40):
        mesh = get_setup(api, setup_id).get("mesh")
        if mesh and mesh.get("failure_detail"):
            break
        time.sleep(0.05)
        run_jobs()
    assert api.delete(f"/api/v1/setups/{setup_id}/mesh/failure").status_code == 204
    mesh = get_setup(api, setup_id).get("mesh")
    assert mesh is None or mesh.get("failure_detail") is None


def test_req_me_023_internal_failure_generic_message_details_in_log(
    api: TestClient,
    fixture_file: Callable[[str], Path],
    run_jobs: Callable[[], list[uuid.UUID]],
    log_capture: list[dict[str, object]],
) -> None:
    setup_id, _ = enter_reference_case(api, fixture_file, run_jobs)
    with patch(
        "febio_platform.simulation_setup.internal.mesh_job.mesh_section_to_hex8",
        side_effect=RuntimeError("secret stack"),
    ):
        ok(api.post(f"/api/v1/setups/{setup_id}/mesh"), 202)
        run_jobs()
    mesh = get_setup(api, setup_id).get("mesh")
    assert mesh and mesh.get("failure_detail")
    assert "secret stack" not in (mesh["failure_detail"] or "")
    assert any(e.get("event") == "mesh_generation_failed" for e in log_capture)
