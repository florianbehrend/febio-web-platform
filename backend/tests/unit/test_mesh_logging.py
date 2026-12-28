"""Mesh generation log events omit mesh payloads (REQ-ME-066)."""

import inspect

from febio_platform.simulation_setup.internal import mesh_job, mesh_service


def test_req_me_066_start_success_events_have_setup_account_counts_no_mesh_payload() -> None:
    start_src = inspect.getsource(mesh_service.start_mesh_generation)
    assert "mesh_generation_started" in start_src
    assert "setup_id=" in start_src
    assert "account_id=" in start_src
    assert "nodes=" not in start_src  # no mesh coordinates in start log

    job_src = inspect.getsource(mesh_job._run)
    assert "mesh_generation_succeeded" in job_src
    assert "total_elements=" in job_src
    assert "total_nodes=" in job_src
    # Must not log the full mesh dict / node coordinates.
    assert "part_meshes" not in job_src or "log.info" not in job_src.split("part_meshes")[0][-80:]


def test_req_me_066_mesh_generation_failed_logs_job_id_from_context() -> None:
    fail_src = inspect.getsource(mesh_job._fail)
    assert 'get_contextvars().get("job_id")' in fail_src
    assert "job_id=None" not in fail_src
