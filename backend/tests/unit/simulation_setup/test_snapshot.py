"""Reading a copied part mesh back (spec 010, REQ-RN-030).

The snapshot and the mesh copy need the database: tests/integration/test_simulation_snapshot.py.
"""

import json
import uuid
from pathlib import Path

import pytest

from febio_platform.simulation_setup import load_mesh_part


def test_req_rn_030_load_mesh_part_round_trip(tmp_path: Path) -> None:
    part_id = uuid.uuid4()
    mesh = {
        "dim": 3,
        "nodes": [
            [0, 0, 0],
            [1, 0, 0],
            [1, 1, 0],
            [0, 1, 0],
            [0, 0, 1],
            [1, 0, 1],
            [1, 1, 1],
            [0, 1, 1],
        ],
        "elements": {"hex8": [[0, 1, 2, 3, 4, 5, 6, 7]]},
    }
    path = tmp_path / f"{part_id}.mesh.json"
    path.write_text(json.dumps(mesh))
    part = load_mesh_part(path)
    assert part.part_id == part_id
    assert part.nodes[6] == (1.0, 1.0, 1.0)
    assert part.elements == {"hex8": ((0, 1, 2, 3, 4, 5, 6, 7),)}
    with pytest.raises(ValueError, match="not a part mesh"):
        load_mesh_part(tmp_path / "other.json")
