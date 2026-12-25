"""Mesh start refuses analysis, sector and estimate problems (REQ-ME-012, 013, 016)."""

from __future__ import annotations

import uuid
from types import SimpleNamespace

import pytest

from febio_platform.simulation_setup.internal import mesh_service
from febio_platform.simulation_setup.internal.mesh_stats import ElementLimitExceeded
from febio_platform.simulation_setup.internal.sector import MeshRefusal


def _ready_detail(setup_id: uuid.UUID, geometry_id: uuid.UUID) -> SimpleNamespace:
    part = SimpleNamespace(
        body_id=uuid.uuid4(),
        name="O-Ring",
        max_mesh_size_mm=0.1,
        id=uuid.uuid4(),
    )
    return SimpleNamespace(
        readiness=SimpleNamespace(ready=True),
        geometry=SimpleNamespace(geometry_id=geometry_id),
        parts=[part],
        setup_id=setup_id,
    )


def test_req_me_016_start_refused_when_analysis_not_ready(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    setup_id = uuid.uuid4()
    geometry_id = uuid.uuid4()
    submitted: list[uuid.UUID] = []
    monkeypatch.setattr(mesh_service, "session_scope", lambda: _null_scope())
    monkeypatch.setattr(mesh_service, "reconcile_mesh_generation", lambda _sid: None)
    monkeypatch.setattr(mesh_service.repo, "lock_setup_for_change", lambda *_a, **_k: None)
    monkeypatch.setattr(
        "febio_platform.simulation_setup.internal.service.get_setup",
        lambda *_a, **_k: _ready_detail(setup_id, geometry_id),
    )
    monkeypatch.setattr(
        mesh_service,
        "reconcile_geometry_analysis",
        lambda _gid: {"state": "pending", "failure_detail": None},
    )
    monkeypatch.setattr(
        mesh_service,
        "submit_revolution_analysis_if_needed",
        lambda gid, **_k: submitted.append(gid),
    )
    with pytest.raises(mesh_service.MeshRefused) as exc:
        mesh_service.start_mesh_generation(setup_id, actor=uuid.uuid4())
    assert exc.value.reason == "analysis_not_ready"
    assert submitted == [geometry_id]


def test_req_me_016_start_refused_when_analysis_failed_and_job_resubmitted(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    setup_id = uuid.uuid4()
    geometry_id = uuid.uuid4()
    retries: list[bool] = []
    monkeypatch.setattr(mesh_service, "session_scope", lambda: _null_scope())
    monkeypatch.setattr(mesh_service, "reconcile_mesh_generation", lambda _sid: None)
    monkeypatch.setattr(mesh_service.repo, "lock_setup_for_change", lambda *_a, **_k: None)
    monkeypatch.setattr(
        "febio_platform.simulation_setup.internal.service.get_setup",
        lambda *_a, **_k: _ready_detail(setup_id, geometry_id),
    )
    monkeypatch.setattr(
        mesh_service,
        "reconcile_geometry_analysis",
        lambda _gid: {
            "state": "failed",
            "failure_detail": "The geometry analysis did not finish.",
        },
    )

    def submit(_gid: uuid.UUID, *, retry_if_failed: bool = False) -> None:
        retries.append(retry_if_failed)

    monkeypatch.setattr(mesh_service, "submit_revolution_analysis_if_needed", submit)
    with pytest.raises(mesh_service.MeshRefused) as exc:
        mesh_service.start_mesh_generation(setup_id, actor=uuid.uuid4())
    assert exc.value.reason == "analysis_failed"
    assert "did not finish" in str(exc.value)
    assert retries == [True]


def test_req_me_013_start_refused_when_load_is_sideways(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    setup_id = uuid.uuid4()
    geometry_id = uuid.uuid4()
    monkeypatch.setattr(mesh_service, "session_scope", lambda: _null_scope())
    monkeypatch.setattr(mesh_service, "reconcile_mesh_generation", lambda _sid: None)
    monkeypatch.setattr(
        mesh_service.repo, "lock_setup_for_change", lambda *_a, **_k: SimpleNamespace()
    )
    monkeypatch.setattr(mesh_service.mesh_repo, "get_by_setup", lambda *_a, **_k: None)
    monkeypatch.setattr(
        "febio_platform.simulation_setup.internal.service.get_setup",
        lambda *_a, **_k: _ready_detail(setup_id, geometry_id),
    )
    monkeypatch.setattr(
        mesh_service,
        "reconcile_geometry_analysis",
        lambda _gid: {"state": "ready", "failure_detail": None, "bodies": []},
    )
    monkeypatch.setattr(
        "febio_platform.simulation_setup.internal.service._read_inputs",
        lambda *_a, **_k: SimpleNamespace(movements={}, forces={}, parts=[]),
    )
    monkeypatch.setattr(
        mesh_service,
        "choose_mesh_kind",
        lambda *_a, **_k: (_ for _ in ()).throw(
            MeshRefusal("sideways_load", "A prescribed movement or force is more than 1° off.")
        ),
    )
    with pytest.raises(mesh_service.MeshRefused) as exc:
        mesh_service.start_mesh_generation(setup_id, actor=uuid.uuid4())
    assert exc.value.reason == "sideways_load"


def test_req_me_012_element_limit_refused_before_job(monkeypatch: pytest.MonkeyPatch) -> None:
    setup_id = uuid.uuid4()
    geometry_id = uuid.uuid4()
    detail = _ready_detail(setup_id, geometry_id)
    monkeypatch.setattr(mesh_service, "session_scope", lambda: _null_scope())
    monkeypatch.setattr(mesh_service, "reconcile_mesh_generation", lambda _sid: None)
    monkeypatch.setattr(
        mesh_service.repo, "lock_setup_for_change", lambda *_a, **_k: SimpleNamespace()
    )
    monkeypatch.setattr(mesh_service.mesh_repo, "get_by_setup", lambda *_a, **_k: None)
    monkeypatch.setattr(
        "febio_platform.simulation_setup.internal.service.get_setup",
        lambda *_a, **_k: detail,
    )
    monkeypatch.setattr(
        mesh_service,
        "reconcile_geometry_analysis",
        lambda _gid: {"state": "ready", "failure_detail": None, "bodies": []},
    )
    monkeypatch.setattr(
        "febio_platform.simulation_setup.internal.service._read_inputs",
        lambda *_a, **_k: SimpleNamespace(
            movements={},
            forces={},
            parts=detail.parts,
        ),
    )
    monkeypatch.setattr(
        mesh_service,
        "choose_mesh_kind",
        lambda *_a, **_k: SimpleNamespace(
            axis_name="y",
            loads_along_axis=True,
            origin=(0.0, 0.0, 0.0),
            section_areas={detail.parts[0].body_id: 1000.0},
        ),
    )
    monkeypatch.setattr(
        mesh_service,
        "get_settings",
        lambda: SimpleNamespace(
            mesh_generation_max_wait_seconds=1800,
            mesh_sector_angle_deg=3.0,
            mesh_element_limit=10,
        ),
    )
    with pytest.raises(ElementLimitExceeded):
        mesh_service.start_mesh_generation(setup_id, actor=uuid.uuid4())


def test_req_me_016_geometry_analysis_view_states(monkeypatch: pytest.MonkeyPatch) -> None:
    assert mesh_service.geometry_analysis_view(None) is None
    monkeypatch.setattr(
        mesh_service,
        "reconcile_geometry_analysis",
        lambda _gid: {"state": "ready", "failure_detail": None},
    )
    ready = mesh_service.geometry_analysis_view(uuid.uuid4())
    assert ready is not None and ready.state == "ready"
    monkeypatch.setattr(
        mesh_service,
        "reconcile_geometry_analysis",
        lambda _gid: {"state": "failed", "failure_detail": "The geometry analysis did not finish."},
    )
    failed = mesh_service.geometry_analysis_view(uuid.uuid4())
    assert failed is not None and failed.state == "failed"
    monkeypatch.setattr(
        mesh_service,
        "reconcile_geometry_analysis",
        lambda _gid: (_ for _ in ()).throw(mesh_service.geometry.GeometryNotFound()),
    )
    missing = mesh_service.geometry_analysis_view(uuid.uuid4())
    assert missing is not None and missing.state == "pending"


class _null_scope:
    def __enter__(self) -> SimpleNamespace:
        return SimpleNamespace()

    def __exit__(self, *_a: object) -> None:
        return None
