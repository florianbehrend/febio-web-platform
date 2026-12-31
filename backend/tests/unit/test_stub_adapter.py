"""The stub adapter writes the model description for handler tests (spec 010, T009)."""

import json
from pathlib import Path

from febio_platform.solver_adapter import SolverAdapter, StubSolverAdapter
from tests.unit.solver_adapter.test_model_description import _model


def test_req_rn_001_stub_writes_model(tmp_path: Path) -> None:
    """REQ-RN-001: ``write_model`` is part of the protocol; the stub keeps the description."""
    adapter = StubSolverAdapter()
    assert isinstance(adapter, SolverAdapter)
    written = adapter.write_model(_model(), tmp_path / "run")
    assert written.reaction_files == {
        part_id: f"rigid_{part_id}.json" for part_id in _model().outputs.rigid_reaction_forces
    }
    first = (tmp_path / "run" / "model.json").read_bytes()
    data = json.loads(first)
    assert data["title"] == "test"
    assert data["deformable_parts"][0]["material"]["model"] == "yeoh"
    assert len(data["steps"]) == 2
    adapter.write_model(_model(), tmp_path / "again")
    assert (tmp_path / "again" / "model.json").read_bytes() == first
