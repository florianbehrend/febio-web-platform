"""Stored revolution analysis is read without opening CAD (REQ-ME-016)."""

from __future__ import annotations

import inspect
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any
from unittest.mock import MagicMock

import pytest

from febio_platform.geometry.internal import service


def test_req_me_016_get_revolution_analysis_reads_stored_columns_not_cad(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Request-path analysis read must not import or call the CAD kernel."""
    row = MagicMock()
    row.status = "ready"
    row.analysis_failure_detail = None
    row.analysis_job_id = uuid.uuid4()

    body = MagicMock()
    body.id = uuid.uuid4()
    body.is_revolution = True
    body.axis_name = "y"
    body.axis_origin_x = 0.0
    body.axis_origin_y = 0.0
    body.axis_origin_z = 0.0
    body.section_area_mm2 = 12.5
    body.section_touches_axis = False

    @contextmanager
    def fake_scope() -> Iterator[MagicMock]:
        yield MagicMock()

    monkeypatch.setattr(service, "session_scope", fake_scope)
    monkeypatch.setattr(service.repo, "get", lambda _s, _gid: row)
    monkeypatch.setattr(service.repo, "list_bodies", lambda _s, _gid: [body])

    def boom(*_args: Any, **_kwargs: Any) -> None:
        raise AssertionError("CAD kernel must not be used on the request path")

    import febio_platform.geometry.internal.cad_kernel as cad_kernel

    monkeypatch.setattr(cad_kernel, "analyse_solids_of_revolution", boom)
    monkeypatch.setattr(cad_kernel, "find_common_revolution_axis", boom)

    result = service.get_revolution_analysis(uuid.uuid4())
    assert result is not None
    assert result["state"] == "ready"
    assert result["bodies"][0]["axis_name"] == "y"
    assert result["bodies"][0]["section_area_mm2"] == 12.5
    assert result["bodies"][0]["section_touches_axis"] is False


def test_req_me_016_process_geometry_does_not_run_revolution_analysis() -> None:
    src = inspect.getsource(service.process_geometry)
    assert "analyse_solids_of_revolution" not in src
    assert "find_common_revolution_axis" not in src
    assert "analyse_revolution" not in src
    assert "revolution_axis" not in src


def test_req_me_016_analyse_revolution_uses_cad_surface_samples() -> None:
    from febio_platform.geometry.internal import cad_kernel

    src = inspect.getsource(cad_kernel.analyse_solids_of_revolution)
    sample_src = inspect.getsource(cad_kernel._cad_surface_points)
    assert "BRepAdaptor_Surface" in sample_src
    assert "BRepMesh_IncrementalMesh" not in sample_src
    assert "REVOLUTION_TOLERANCE_MM" in src or "0.05" in src
    assert "REVOLVED_VOLUME_TOLERANCE" in src or "0.01" in src


def test_req_me_016_empty_section_cut_is_failed_analysis() -> None:
    from febio_platform.geometry.internal import cad_kernel

    src = inspect.getsource(cad_kernel._section_face)
    assert "AnalysisFailed" in src
    assert "no face" in src.lower() or "returned no face" in src


def test_req_me_013_write_section_brep_rejects_multiple_faces() -> None:
    from febio_platform.geometry.internal import cad_kernel

    src = inspect.getsource(cad_kernel.write_section_brep)
    assert "len(faces) > 1" in src
    assert "expected a single planar face" in src
