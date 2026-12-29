"""Mesh job cleanup and setup locking (REQ-ME-022, REQ-ME-053)."""

from __future__ import annotations

import inspect

from febio_platform.simulation_setup.internal import import_job, mesh_job, mesh_service


def test_req_me_022_mesh_row_missing_deletes_generation_files() -> None:
    src = inspect.getsource(mesh_job._run)
    missing = src.split('return {"discarded": "mesh_row_missing"}', 1)[0]
    assert "delete_generation_files" in missing.split("if mesh_row is None:")[-1]


def test_req_me_022_fail_locks_setup_row_first() -> None:
    src = inspect.getsource(mesh_job._fail)
    lock_at = src.find("lock_setup")
    mesh_at = src.find("get_by_setup")
    assert lock_at != -1 and mesh_at != -1
    assert lock_at < mesh_at


def test_req_me_053_delete_mesh_for_setup_locks_setup_row() -> None:
    src = inspect.getsource(mesh_service.delete_mesh_for_setup)
    assert "lock_setup" in src


def test_req_me_053_import_takeover_deletes_mesh_in_the_same_transaction() -> None:
    src = inspect.getsource(import_job._run)
    takeover = src.split("took_over = True", 1)[1].split("if discard_reason", 1)[0]
    assert "delete_mesh" in takeover
    after = src.split("if took_over:", 1)[1]
    assert "delete_mesh_for_setup" not in after.split("submit_revolution", 1)[0]


def test_req_me_005_mesh_job_exports_sections_from_one_load() -> None:
    src = inspect.getsource(mesh_job._run)
    assert "export_section_brep(" not in src
    assert "export_section_breps" in src or "write_section_breps" in src


def test_req_me_007_boundary_midpoints_are_projected_in_one_call() -> None:
    from febio_platform.simulation_setup.internal import mesher

    src = inspect.getsource(mesher._split_triangles_to_quads)
    assert src.count("project_section_points") == 1
