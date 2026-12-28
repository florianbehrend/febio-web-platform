"""mesh_generation handler paths with mocked persistence (REQ-ME-010, REQ-ME-012, REQ-ME-020)."""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import pytest

from febio_platform.jobs import JobHandlerError
from febio_platform.simulation_setup.internal import mesh_job
from febio_platform.simulation_setup.internal.mesher import MesherError
from febio_platform.simulation_setup.internal.sector import MeshKindChoice


def _hex_mesh() -> dict[str, Any]:
    nodes = [
        [1.0, 0.0, 0.0],
        [1.4, 0.0, 0.0],
        [1.4, 0.4, 0.0],
        [1.0, 0.4, 0.0],
        [1.0, 0.0, 0.1],
        [1.4, 0.0, 0.1],
        [1.4, 0.4, 0.1],
        [1.0, 0.4, 0.1],
    ]
    return {"dim": 3, "nodes": nodes, "elements": {"hex8": [[0, 1, 2, 3, 4, 5, 6, 7]]}}


def _scope() -> Any:
    @contextmanager
    def fake_scope() -> Iterator[MagicMock]:
        yield MagicMock()

    return fake_scope


def test_req_me_020_fail_records_reason_and_keeps_pending_cleared(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    setup_id = uuid.uuid4()
    pending = uuid.uuid4()
    mesh_row = SimpleNamespace(
        pending_generation_id=pending,
        failure_detail=None,
        failure_dismissed=True,
        pending_job_id=uuid.uuid4(),
        pending_fingerprint={"kind": "sector"},
        updated_at=None,
    )
    monkeypatch.setattr(mesh_job, "session_scope", _scope())
    monkeypatch.setattr(mesh_job.repo, "lock_setup", lambda _s, _id: SimpleNamespace())
    monkeypatch.setattr(mesh_job.mesh_repo, "get_by_setup", lambda *_a, **_k: mesh_row)
    monkeypatch.setattr(mesh_job, "delete_generation_files", lambda *_a, **_k: None)
    with pytest.raises(JobHandlerError, match="too thin"):
        mesh_job._fail(
            mesh_job.MeshGenerationParams(setup_id=setup_id, pending_generation_id=pending),
            "too thin",
        )
    assert mesh_row.failure_detail == "too thin"
    assert mesh_row.pending_job_id is None
    assert mesh_row.pending_generation_id is None


def test_req_me_010_stale_fail_does_not_overwrite_newer_generation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    setup_id = uuid.uuid4()
    stale = uuid.uuid4()
    current = uuid.uuid4()
    mesh_row = SimpleNamespace(
        pending_generation_id=current,
        failure_detail=None,
        failure_dismissed=True,
        pending_job_id=uuid.uuid4(),
        pending_fingerprint={"kind": "sector"},
        updated_at=None,
    )
    deleted: list[uuid.UUID] = []
    monkeypatch.setattr(mesh_job, "session_scope", _scope())
    monkeypatch.setattr(mesh_job.repo, "lock_setup", lambda _s, _id: SimpleNamespace())
    monkeypatch.setattr(mesh_job.mesh_repo, "get_by_setup", lambda *_a, **_k: mesh_row)
    monkeypatch.setattr(mesh_job, "delete_generation_files", lambda _sid, gid: deleted.append(gid))
    with pytest.raises(JobHandlerError, match="too thin"):
        mesh_job._fail(
            mesh_job.MeshGenerationParams(setup_id=setup_id, pending_generation_id=stale),
            "too thin",
        )
    assert mesh_row.failure_detail is None
    assert mesh_row.pending_generation_id == current
    assert deleted == [stale]


def test_req_me_010_stale_generation_is_discarded(monkeypatch: pytest.MonkeyPatch) -> None:
    setup_id = uuid.uuid4()
    pending = uuid.uuid4()
    setup = SimpleNamespace(geometry_id=uuid.uuid4())
    mesh_row = SimpleNamespace(pending_generation_id=uuid.uuid4(), generation_id=None)
    deleted: list[uuid.UUID] = []

    monkeypatch.setattr(mesh_job, "session_scope", _scope())
    monkeypatch.setattr(mesh_job.repo, "lock_setup", lambda _s, _id: setup)
    monkeypatch.setattr(mesh_job, "_read_inputs", lambda _s, _id: SimpleNamespace(parts=[]))
    monkeypatch.setattr(mesh_job.mesh_repo, "get_by_setup", lambda *_a, **_k: mesh_row)
    monkeypatch.setattr(
        mesh_job,
        "delete_generation_files",
        lambda _sid, gid: deleted.append(gid),
    )
    result = mesh_job._run(
        mesh_job.MeshGenerationParams(setup_id=setup_id, pending_generation_id=pending)
    )
    assert result["discarded"] == "stale_generation"
    assert deleted == [pending]


def test_req_me_020_part_mesh_failure_records_readable_reason(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    setup_id = uuid.uuid4()
    pending = uuid.uuid4()
    geometry_id = uuid.uuid4()
    part_id = uuid.uuid4()
    body_id = uuid.uuid4()
    setup = SimpleNamespace(geometry_id=geometry_id)
    mesh_row = SimpleNamespace(
        pending_generation_id=pending,
        pending_fingerprint={
            "kind": "sector",
            "parts": [{"part_id": str(part_id), "max_mesh_size_mm": 0.4}],
        },
        input_fingerprint=None,
        generation_id=None,
        failure_detail=None,
        failure_dismissed=False,
        pending_job_id=uuid.uuid4(),
        pending_fingerprint_unused=None,
    )
    part = SimpleNamespace(id=part_id, body_id=body_id, name="Housing", max_mesh_size_mm=0.4)
    inputs = SimpleNamespace(parts=[part], movements={}, forces={})
    failed: list[str] = []

    monkeypatch.setattr(mesh_job, "session_scope", _scope())
    monkeypatch.setattr(mesh_job.repo, "lock_setup", lambda _s, _id: setup)
    monkeypatch.setattr(mesh_job, "_read_inputs", lambda _s, _id: inputs)
    monkeypatch.setattr(mesh_job.mesh_repo, "get_by_setup", lambda *_a, **_k: mesh_row)
    monkeypatch.setattr(
        mesh_job,
        "choose_mesh_kind",
        lambda *_a, **_k: MeshKindChoice(
            kind="sector",
            axis_name="y",
            origin=(0.0, 0.0, 0.0),
            axis_vector=(0.0, 1.0, 0.0),
            sector_angle_deg=3.0,
            loads_along_axis=True,
            section_areas={body_id: 2.0},
        ),
    )
    monkeypatch.setattr(
        mesh_job.geometry,
        "get_geometry",
        lambda _gid: SimpleNamespace(bodies=[SimpleNamespace(id=body_id, volume_mm3=100.0)]),
    )
    monkeypatch.setattr(mesh_job.geometry, "export_section_breps", lambda *_a, **_k: None)
    monkeypatch.setattr(
        mesh_job,
        "mesh_section_to_hex8",
        lambda *_a, **_k: (_ for _ in ()).throw(MesherError("thin")),
    )

    def fail(_params: object, detail: str, **_k: object) -> None:
        failed.append(detail)
        raise JobHandlerError(detail)

    monkeypatch.setattr(mesh_job, "_fail", fail)
    with pytest.raises(JobHandlerError):
        mesh_job._run(
            mesh_job.MeshGenerationParams(setup_id=setup_id, pending_generation_id=pending)
        )
    assert failed and "Housing" in failed[0]


def test_req_me_057_meshes_with_sizes_recorded_at_start(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Any
) -> None:
    setup_id = uuid.uuid4()
    pending = uuid.uuid4()
    geometry_id = uuid.uuid4()
    part_id = uuid.uuid4()
    body_id = uuid.uuid4()
    setup = SimpleNamespace(geometry_id=geometry_id)
    mesh_row = SimpleNamespace(
        id=uuid.uuid4(),
        pending_generation_id=pending,
        pending_fingerprint={
            "kind": "sector",
            "parts": [{"part_id": str(part_id), "max_mesh_size_mm": 0.1}],
        },
        input_fingerprint=None,
        generation_id=None,
        kind=None,
        sector_angle_deg=None,
        axis=None,
        cut_plane_nodes=None,
        generated_at=None,
        duration_ms=None,
        total_elements=None,
        total_nodes=None,
        preview_available=False,
        failure_detail=None,
        failure_dismissed=False,
        pending_job_id=uuid.uuid4(),
    )
    part = SimpleNamespace(id=part_id, body_id=body_id, name="O-Ring", max_mesh_size_mm=0.06)
    inputs = SimpleNamespace(parts=[part], movements={}, forces={})
    used_sizes: list[float] = []
    stored_sizes: list[float] = []
    mesh = _hex_mesh()
    volume = mesh_job.total_volume(mesh)

    monkeypatch.setattr(mesh_job, "session_scope", _scope())
    monkeypatch.setattr(mesh_job.repo, "lock_setup", lambda _s, _id: setup)
    monkeypatch.setattr(mesh_job.repo, "touch", lambda _setup: None)
    monkeypatch.setattr(mesh_job, "_read_inputs", lambda _s, _id: inputs)
    monkeypatch.setattr(mesh_job.mesh_repo, "get_by_setup", lambda *_a, **_k: mesh_row)

    def replace_parts(_s: object, _mesh: object, rows: list[object]) -> None:
        stored_sizes.extend(row.max_mesh_size_mm for row in rows)  # type: ignore[attr-defined]

    monkeypatch.setattr(mesh_job.mesh_repo, "replace_parts", replace_parts)
    monkeypatch.setattr(
        mesh_job,
        "choose_mesh_kind",
        lambda *_a, **_k: MeshKindChoice(
            kind="sector",
            axis_name="y",
            origin=(0.0, 0.0, 0.0),
            axis_vector=(0.0, 1.0, 0.0),
            sector_angle_deg=3.0,
            loads_along_axis=True,
            section_areas={body_id: 2.0},
        ),
    )
    expected_volume = volume / (3.0 / 360.0)
    monkeypatch.setattr(
        mesh_job.geometry,
        "get_geometry",
        lambda _gid: SimpleNamespace(
            bodies=[SimpleNamespace(id=body_id, volume_mm3=expected_volume)]
        ),
    )
    monkeypatch.setattr(mesh_job.geometry, "export_section_breps", lambda *_a, **_k: None)
    monkeypatch.setattr(mesh_job.geometry, "distances_to_section_outline", lambda *_a, **_k: [0.0])
    monkeypatch.setattr(mesh_job, "max_edge_ok", lambda *_a, **_k: True)

    def mesh_with_size(_section: object, size: float, *_a: object, **_k: object) -> dict[str, Any]:
        used_sizes.append(size)
        return mesh

    monkeypatch.setattr(mesh_job, "mesh_section_to_hex8", mesh_with_size)
    monkeypatch.setattr(
        mesh_job,
        "write_part_mesh",
        lambda _s, gid, _p, _m: f"{gid}/parts/{part_id}.mesh.json",
    )
    monkeypatch.setattr(mesh_job, "write_preview_glb", lambda *_a, **_k: True)
    monkeypatch.setattr(mesh_job, "delete_generation_files", lambda *_a, **_k: None)
    mesh_job._run(mesh_job.MeshGenerationParams(setup_id=setup_id, pending_generation_id=pending))
    assert used_sizes == [0.1]
    assert stored_sizes == [0.1]
    assert mesh_row.input_fingerprint["parts"] == [
        {"part_id": str(part_id), "max_mesh_size_mm": 0.1}
    ]
    del tmp_path


def test_req_me_066_run_mesh_generation_wraps_handler(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    params = mesh_job.MeshGenerationParams(
        setup_id=uuid.uuid4(), pending_generation_id=uuid.uuid4()
    )
    monkeypatch.setattr(mesh_job, "_run", lambda _p: {"kind": "sector", "total_elements": 3})
    assert mesh_job.run_mesh_generation(params)["kind"] == "sector"


def test_req_me_010_success_writes_pending_generation_then_swaps(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Any
) -> None:
    setup_id = uuid.uuid4()
    pending = uuid.uuid4()
    previous = uuid.uuid4()
    geometry_id = uuid.uuid4()
    part_id = uuid.uuid4()
    body_id = uuid.uuid4()
    setup = SimpleNamespace(geometry_id=geometry_id)
    mesh_row = SimpleNamespace(
        id=uuid.uuid4(),
        pending_generation_id=pending,
        pending_fingerprint={
            "kind": "sector",
            "parts": [{"part_id": str(part_id), "max_mesh_size_mm": 0.4}],
        },
        input_fingerprint=None,
        generation_id=previous,
        kind=None,
        sector_angle_deg=None,
        axis=None,
        cut_plane_nodes=None,
        generated_at=None,
        duration_ms=None,
        total_elements=None,
        total_nodes=None,
        preview_available=False,
        failure_detail="old",
        failure_dismissed=False,
        pending_job_id=uuid.uuid4(),
    )
    part = SimpleNamespace(id=part_id, body_id=body_id, name="O-Ring", max_mesh_size_mm=0.4)
    inputs = SimpleNamespace(parts=[part], movements={}, forces={})
    written: list[uuid.UUID] = []
    deleted_prev: list[uuid.UUID] = []
    mesh = _hex_mesh()
    volume = mesh_job.total_volume(mesh)

    monkeypatch.setattr(mesh_job, "session_scope", _scope())
    monkeypatch.setattr(mesh_job.repo, "lock_setup", lambda _s, _id: setup)
    monkeypatch.setattr(mesh_job.repo, "touch", lambda _setup: None)
    monkeypatch.setattr(mesh_job, "_read_inputs", lambda _s, _id: inputs)
    monkeypatch.setattr(mesh_job.mesh_repo, "get_by_setup", lambda *_a, **_k: mesh_row)
    monkeypatch.setattr(mesh_job.mesh_repo, "replace_parts", lambda *_a, **_k: None)
    monkeypatch.setattr(
        mesh_job,
        "choose_mesh_kind",
        lambda *_a, **_k: MeshKindChoice(
            kind="sector",
            axis_name="y",
            origin=(0.0, 0.0, 0.0),
            axis_vector=(0.0, 1.0, 0.0),
            sector_angle_deg=3.0,
            loads_along_axis=True,
            section_areas={body_id: 2.0},
        ),
    )
    expected_volume = volume / (3.0 / 360.0)
    monkeypatch.setattr(
        mesh_job.geometry,
        "get_geometry",
        lambda _gid: SimpleNamespace(
            bodies=[SimpleNamespace(id=body_id, volume_mm3=expected_volume)]
        ),
    )
    monkeypatch.setattr(mesh_job.geometry, "export_section_breps", lambda *_a, **_k: None)
    monkeypatch.setattr(mesh_job.geometry, "distances_to_section_outline", lambda *_a, **_k: [0.0])
    monkeypatch.setattr(mesh_job, "mesh_section_to_hex8", lambda *_a, **_k: mesh)
    monkeypatch.setattr(
        mesh_job,
        "write_part_mesh",
        lambda _s, gid, _p, _m: written.append(gid) or f"{gid}/parts/{part_id}.mesh.json",
    )
    monkeypatch.setattr(mesh_job, "write_preview_glb", lambda *_a, **_k: True)
    monkeypatch.setattr(
        mesh_job,
        "delete_generation_files",
        lambda _sid, gid: deleted_prev.append(gid),
    )
    result = mesh_job._run(
        mesh_job.MeshGenerationParams(setup_id=setup_id, pending_generation_id=pending)
    )
    assert result["kind"] == "sector"
    assert mesh_row.generation_id == pending
    assert mesh_row.pending_generation_id is None
    assert mesh_row.cut_plane_nodes
    assert written == [pending]
    assert previous in deleted_prev
    del tmp_path


def test_req_me_020_missing_geometry_fails_after_the_setup_lock_is_released(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """``_fail`` locks the setup row again, so it must not run inside the locking session."""
    from contextlib import contextmanager

    open_sessions: list[int] = []

    @contextmanager
    def scope() -> Any:
        open_sessions.append(1)
        try:
            yield SimpleNamespace()
        finally:
            open_sessions.pop()

    def fail(_params: object, detail: str, **_k: object) -> None:
        assert not open_sessions, "the setup row is still locked"
        raise JobHandlerError(detail)

    pending = uuid.uuid4()
    monkeypatch.setattr(mesh_job, "session_scope", scope)
    monkeypatch.setattr(
        mesh_job.repo, "lock_setup", lambda _s, _id: SimpleNamespace(geometry_id=None)
    )
    monkeypatch.setattr(mesh_job, "_fail", fail)
    with pytest.raises(JobHandlerError, match="no geometry"):
        mesh_job._run(
            mesh_job.MeshGenerationParams(setup_id=uuid.uuid4(), pending_generation_id=pending)
        )
