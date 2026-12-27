"""Store and read revolution analysis without a live database (REQ-ME-016)."""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any
from unittest.mock import MagicMock

import pytest

from febio_platform.geometry.internal import service
from febio_platform.geometry.internal.cad_kernel import BodyRevolutionResult
from febio_platform.geometry.internal.errors import AnalysisFailed, GeometryNotFound


def _scope() -> Any:
    @contextmanager
    def fake_scope() -> Iterator[MagicMock]:
        yield MagicMock()

    return fake_scope


def test_req_me_016_get_revolution_analysis_pending_and_failed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    row = MagicMock()
    row.status = "ready"
    row.analysis_failure_detail = None
    row.analysis_job_id = uuid.uuid4()
    body = MagicMock()
    body.is_revolution = None
    monkeypatch.setattr(service, "session_scope", _scope())
    monkeypatch.setattr(service.repo, "get", lambda _s, _gid: row)
    monkeypatch.setattr(service.repo, "list_bodies", lambda _s, _gid: [body])
    pending = service.get_revolution_analysis(uuid.uuid4())
    assert pending["state"] == "pending"

    row.analysis_failure_detail = "The geometry analysis did not finish."
    failed = service.get_revolution_analysis(uuid.uuid4())
    assert failed["state"] == "failed"
    assert failed["failure_detail"] == row.analysis_failure_detail


def test_req_me_016_get_revolution_analysis_missing_geometry(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(service, "session_scope", _scope())
    monkeypatch.setattr(service.repo, "get", lambda _s, _gid: None)
    with pytest.raises(GeometryNotFound):
        service.get_revolution_analysis(uuid.uuid4())


def test_req_me_016_analyse_revolution_stores_kernel_result(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    geometry_id = uuid.uuid4()
    body_id = uuid.uuid4()
    row = MagicMock()
    row.status = "ready"
    row.format = "step"
    body = MagicMock()
    body.id = body_id
    body.index = 0
    stored_body = MagicMock()
    stored_body.id = body_id

    monkeypatch.setattr(service, "session_scope", _scope())
    monkeypatch.setattr(service.repo, "get", lambda _s, _gid, for_update=False: row)
    monkeypatch.setattr(service.repo, "list_bodies", lambda _s, _gid: [body])
    monkeypatch.setattr(service.storage, "source_path", lambda _gid: "unused.step")

    from febio_platform.geometry.internal import cad_kernel

    monkeypatch.setattr(
        cad_kernel,
        "analyse_solids_of_revolution",
        lambda *_a, **_k: [
            BodyRevolutionResult(
                is_revolution=True,
                axis_name="y",
                axis_origin=(0.0, 0.0, 0.0),
                section_area_mm2=1.5,
                section_touches_axis=False,
                worst_mm=0.01,
            )
        ],
    )
    # Second list_bodies after analysis returns the writable mock.
    calls = {"n": 0}

    def list_bodies(_s: object, _gid: uuid.UUID) -> list[MagicMock]:
        calls["n"] += 1
        return [body] if calls["n"] == 1 else [stored_body]

    monkeypatch.setattr(service.repo, "list_bodies", list_bodies)
    service.analyse_revolution(geometry_id)
    assert stored_body.is_revolution is True
    assert stored_body.axis_name == "y"
    assert stored_body.section_area_mm2 == 1.5
    assert row.analysis_failure_detail is None


def test_req_me_016_analyse_revolution_failure_does_not_fail_import(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    geometry_id = uuid.uuid4()
    row = MagicMock()
    row.status = "ready"
    row.format = "step"
    body = MagicMock()
    body.id = uuid.uuid4()
    body.index = 0
    failures: list[str] = []

    monkeypatch.setattr(service, "session_scope", _scope())
    monkeypatch.setattr(service.repo, "get", lambda _s, _gid, for_update=False: row)
    monkeypatch.setattr(service.repo, "list_bodies", lambda _s, _gid: [body])
    monkeypatch.setattr(service.storage, "source_path", lambda _gid: "unused.step")
    monkeypatch.setattr(
        service,
        "_store_analysis_failure",
        lambda _gid, detail: failures.append(detail),
    )
    from febio_platform.geometry.internal import cad_kernel

    monkeypatch.setattr(
        cad_kernel,
        "analyse_solids_of_revolution",
        lambda *_a, **_k: (_ for _ in ()).throw(
            AnalysisFailed("The geometry analysis failed: a section cut returned no face.")
        ),
    )
    service.analyse_revolution(geometry_id)
    assert failures == ["The geometry analysis failed: a section cut returned no face."]
    assert row.status == "ready"


def test_req_me_016_set_analysis_job_id_and_record_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    row = MagicMock()
    row.analysis_job_id = None
    row.analysis_failure_detail = "old"
    body = MagicMock()
    monkeypatch.setattr(service, "session_scope", _scope())
    monkeypatch.setattr(service.repo, "get", lambda _s, _gid, for_update=False: row)
    monkeypatch.setattr(service.repo, "list_bodies", lambda _s, _gid: [body])
    job_id = uuid.uuid4()
    service.set_analysis_job_id(uuid.uuid4(), job_id)
    assert row.analysis_job_id == job_id
    assert row.analysis_failure_detail == "old"
    service.record_analysis_failure(uuid.uuid4(), "The geometry analysis did not finish.")
    assert row.analysis_failure_detail == "The geometry analysis did not finish."
    assert body.is_revolution is None
