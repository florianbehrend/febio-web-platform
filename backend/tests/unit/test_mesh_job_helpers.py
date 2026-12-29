"""Cut-plane nodes and section-outline vertices of a sector mesh (REQ-ME-007, REQ-ME-013)."""

from febio_platform.simulation_setup.internal.mesh_job import _cut_plane_nodes, _outline_nodes


def _one_hex() -> dict[str, object]:
    nodes = [
        [1.0, 0.0, 0.0],
        [2.0, 0.0, 0.0],
        [2.0, 1.0, 0.0],
        [1.0, 1.0, 0.0],
        [1.0, 0.0, 0.1],
        [2.0, 0.0, 0.1],
        [2.0, 1.0, 0.1],
        [1.0, 1.0, 0.1],
    ]
    return {"dim": 3, "nodes": nodes, "elements": {"hex8": [[0, 1, 2, 3, 4, 5, 6, 7]]}}


def test_req_me_013_cut_plane_nodes_are_the_two_section_layers() -> None:
    planes = _cut_plane_nodes(_one_hex())
    assert planes["plane_0"] == [0, 1, 2, 3]
    assert planes["plane_1"] == [4, 5, 6, 7]


def test_req_me_007_outline_nodes_are_boundary_vertices_of_the_first_cut_plane() -> None:
    outline = _outline_nodes(_one_hex())
    assert len(outline) == 4
    assert (1.0, 0.0, 0.0) in outline
    assert (2.0, 1.0, 0.0) in outline
