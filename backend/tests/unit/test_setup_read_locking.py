"""GET setup and list_setups must not lock or reconcile mesh rows (REQ-ME-030)."""

from __future__ import annotations

import inspect

from febio_platform.simulation_setup.internal import service


def test_req_me_030_get_setup_reads_mesh_without_reconcile() -> None:
    src = inspect.getsource(service._detail)
    assert "get_mesh(" not in src
    assert "reconcile_mesh_generation" not in src
    assert "read_mesh" in src or "mesh_view_for_setup" in src


def test_req_me_030_list_setups_skips_mesh_and_analysis() -> None:
    src = inspect.getsource(service.list_setups)
    assert "include_mesh=False" in src or "skip_mesh" in src
