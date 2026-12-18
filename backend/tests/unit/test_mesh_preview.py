"""Surface-edge preview builder (REQ-ME-040, REQ-ME-044)."""

from uuid import uuid4

from febio_platform.simulation_setup.internal.mesh_preview import (
    _surface_edges,
    write_preview_glb,
)


def _hex_cube() -> dict:
    nodes = [
        [0.0, 0.0, 0.0],
        [1.0, 0.0, 0.0],
        [1.0, 1.0, 0.0],
        [0.0, 1.0, 0.0],
        [0.0, 0.0, 1.0],
        [1.0, 0.0, 1.0],
        [1.0, 1.0, 1.0],
        [0.0, 1.0, 1.0],
    ]
    return {"dim": 3, "nodes": nodes, "elements": {"hex8": [[0, 1, 2, 3, 4, 5, 6, 7]]}}


def test_req_me_040_surface_edges_are_unique_boundary_edges() -> None:
    edges = _surface_edges(_hex_cube())
    assert len(edges) == 12


def test_req_me_044_preview_unavailable_when_over_view_limit() -> None:
    ok = write_preview_glb(uuid4(), [(uuid4(), _hex_cube())], surface_element_limit=1)
    assert ok is False
