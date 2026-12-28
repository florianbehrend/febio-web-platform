"""Runtime timeout must not be swallowed as an internal mesh error (REQ-ME-022)."""

from __future__ import annotations

import uuid

import pytest
from celery.exceptions import SoftTimeLimitExceeded

from febio_platform.simulation_setup.internal import mesh_job


def test_req_me_022_soft_time_limit_is_not_an_internal_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    failed: list[str] = []

    def boom(_params: object) -> dict[str, object]:
        raise SoftTimeLimitExceeded()

    monkeypatch.setattr(mesh_job, "_run", boom)
    monkeypatch.setattr(mesh_job, "_fail", lambda _params, detail, **_k: failed.append(detail))
    with pytest.raises(SoftTimeLimitExceeded):
        mesh_job.run_mesh_generation(
            mesh_job.MeshGenerationParams(setup_id=uuid.uuid4(), pending_generation_id=uuid.uuid4())
        )
    assert failed == []
