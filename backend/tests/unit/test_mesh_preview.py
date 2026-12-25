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


def _two_hexes() -> dict:
    """Two unit hexes sharing the face x=1; outer surface still has those shared-face edges."""
    nodes = _hex_cube()["nodes"] + [
        [2.0, 0.0, 0.0],
        [2.0, 1.0, 0.0],
        [2.0, 0.0, 1.0],
        [2.0, 1.0, 1.0],
    ]
    return {
        "dim": 3,
        "nodes": nodes,
        "elements": {
            "hex8": [
                [0, 1, 2, 3, 4, 5, 6, 7],
                [1, 8, 9, 2, 5, 10, 11, 6],
            ]
        },
    }


def test_req_me_040_surface_edges_are_unique_boundary_edges() -> None:
    edges = _surface_edges(_hex_cube())
    assert len(edges) == 12


def test_req_me_040_surface_edges_use_faces_owned_by_one_element() -> None:
    """Edges shared by two surface faces must still appear (not unique-once edges)."""
    edges = _surface_edges(_two_hexes())
    # Two cubes sharing one face: 12 + 12 - 4 shared face edges = 20 surface edges.
    assert len(edges) == 20


def test_req_me_044_preview_unavailable_when_over_view_limit() -> None:
    ok = write_preview_glb(
        uuid4(), [(uuid4(), _hex_cube())], surface_element_limit=1, generation_id=uuid4()
    )
    assert ok is False


def test_req_me_040_preview_glb_written_when_under_limit(tmp_path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    from types import SimpleNamespace

    from febio_platform.simulation_setup.internal import mesh_storage

    monkeypatch.setattr(
        mesh_storage,
        "get_settings",
        lambda: SimpleNamespace(storage_dir=tmp_path),
    )
    setup_id = uuid4()
    generation_id = uuid4()
    part_id = uuid4()
    ok = write_preview_glb(
        setup_id, [(part_id, _hex_cube())], surface_element_limit=100, generation_id=generation_id
    )
    assert ok is True
    path = mesh_storage.preview_path(setup_id, generation_id)
    assert path.is_file()
    assert path.read_bytes()[:4] == b"glTF"
