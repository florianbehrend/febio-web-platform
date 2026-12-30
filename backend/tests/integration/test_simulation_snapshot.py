"""What a run copies at its start: snapshot and mesh (spec 010, REQ-RN-030, research R6)."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from febio_platform.simulation_setup import (
    MeshNotReady,
    copy_mesh,
    load_mesh_part,
    snapshot_setup,
)
from tests.integration.reference_helpers import enter_reference_case, ok

pytestmark = pytest.mark.integration

netgen = pytest.importorskip("netgen")

GROOVE = "groove_assembly.step"
YEOH = {
    "name": "Partner rubber (Yeoh)",
    "model": "yeoh",
    "density_kg_m3": 1400,
    "parameters": {
        "c10_mpa": 0.3901,
        "c20_mpa": -0.0048,
        "c30_mpa": 0.0015,
        "bulk_modulus_mpa": 2000,
    },
}


@pytest.fixture
def groove(
    api: TestClient, fixture_file: Callable[[str], Path], run_jobs: Callable[[], list[uuid.UUID]]
) -> tuple[uuid.UUID, dict[str, str]]:
    setup_id, parts = enter_reference_case(api, fixture_file, run_jobs, file_name=GROOVE)
    return uuid.UUID(setup_id), parts


def _mesh(api: TestClient, setup_id: uuid.UUID, run_jobs: Callable[[], list[uuid.UUID]]) -> None:
    ok(api.post(f"/api/v1/setups/{setup_id}/mesh"), 202)
    run_jobs()


def test_req_rn_030_snapshot_resolves_material_values(
    api: TestClient, groove: tuple[uuid.UUID, dict[str, str]]
) -> None:
    """REQ-RN-030: values, not ids; editing the material afterwards changes nothing."""
    setup_id, parts = groove
    material = ok(api.post("/api/v1/materials", json=YEOH), 201)
    ring = parts["O-Ring"]
    ok(
        api.put(
            f"/api/v1/setups/{setup_id}/parts/{ring}/material",
            json={"material_id": material["material_id"]},
        )
    )
    before = snapshot_setup(setup_id)
    values = before.part(uuid.UUID(ring)).material
    assert values is not None
    assert values.model == "yeoh"
    assert values.parameters["c20_mpa"] == -0.0048
    assert "material_id" not in before.canonical_json()
    changed = {**YEOH, "parameters": {**YEOH["parameters"], "c10_mpa": 0.5}}
    ok(api.put(f"/api/v1/materials/{material['material_id']}", json=changed))
    assert snapshot_setup(setup_id) == before
    seating = before.part(uuid.UUID(parts["Seating"]))
    assert seating.held_stiff and seating.fixation is not None
    housing = before.part(uuid.UUID(parts["Housing"]))
    assert housing.held_stiff and housing.movement is not None
    assert housing.movement.dy_mm == -4.0
    assert not before.part(uuid.UUID(ring)).held_stiff
    assert len(before.contacts) == 2


def test_req_rn_030_snapshot_canonical_json(groove: tuple[uuid.UUID, dict[str, str]]) -> None:
    """Research R6: the same setup gives the same bytes."""
    setup_id, _ = groove
    first = snapshot_setup(setup_id).canonical_json()
    assert snapshot_setup(setup_id).canonical_json() == first
    assert [p.part_id for p in snapshot_setup(setup_id).parts] == sorted(
        (p.part_id for p in snapshot_setup(setup_id).parts), key=str
    )


def test_req_rn_030_copy_mesh(
    api: TestClient,
    groove: tuple[uuid.UUID, dict[str, str]],
    run_jobs: Callable[[], list[uuid.UUID]],
    tmp_path: Path,
) -> None:
    """REQ-RN-030: the files are copied unchanged, with what the model builder needs."""
    setup_id, parts = groove
    _mesh(api, setup_id, run_jobs)
    info = copy_mesh(setup_id, tmp_path / "run")
    assert info.kind == "sector"
    assert info.sector_angle_deg == 3.0
    assert info.axis.name == "y"
    assert info.axis.origin == pytest.approx((0.0, 10.5, 0.0))
    assert {str(p.part_id) for p in info.parts} == set(parts.values())
    for part in info.parts:
        mesh = load_mesh_part(tmp_path / "run" / part.file)
        assert mesh.part_id == part.part_id
        assert len(mesh.nodes) == part.node_count
        assert part.element_types == {"hex8": part.element_count}
        planes = info.cut_plane_nodes[str(part.part_id)]
        assert len(planes["plane_0"]) + len(planes["plane_1"]) == part.node_count
    # a second copy of the same mesh has the same fingerprint
    assert copy_mesh(setup_id, tmp_path / "again").fingerprint == info.fingerprint


def test_req_rn_030_copy_mesh_refused_unless_ready(
    api: TestClient,
    groove: tuple[uuid.UUID, dict[str, str]],
    run_jobs: Callable[[], list[uuid.UUID]],
    tmp_path: Path,
) -> None:
    """``MeshNotReady`` names the state: missing, generating, failed, out of date."""
    setup_id, parts = groove
    with pytest.raises(MeshNotReady) as caught:
        copy_mesh(setup_id, tmp_path)
    assert caught.value.state == "missing"

    ok(api.post(f"/api/v1/setups/{setup_id}/mesh"), 202)
    with pytest.raises(MeshNotReady) as caught:
        copy_mesh(setup_id, tmp_path)
    assert caught.value.state == "generating"
    with patch(
        "febio_platform.simulation_setup.internal.mesh_job.mesh_section_to_hex8",
        side_effect=Exception("boom"),
    ):
        run_jobs()
    with pytest.raises(MeshNotReady) as caught:
        copy_mesh(setup_id, tmp_path)
    assert caught.value.state == "failed"

    _mesh(api, setup_id, run_jobs)
    copy_mesh(setup_id, tmp_path / "ready")
    ok(
        api.patch(
            f"/api/v1/setups/{setup_id}/parts/{parts['O-Ring']}", json={"max_mesh_size_mm": 0.2}
        )
    )
    with pytest.raises(MeshNotReady) as caught:
        copy_mesh(setup_id, tmp_path / "late")
    assert caught.value.state == "out_of_date"


def test_req_rn_030_mesh_state_checked_under_the_setup_lock(
    api: TestClient,
    groove: tuple[uuid.UUID, dict[str, str]],
    run_jobs: Callable[[], list[uuid.UUID]],
    tmp_path: Path,
) -> None:
    """REQ-RN-030: the state is derived after the setup row is locked, so a change of the
    setup cannot make the mesh out of date between the check and the copy."""
    from febio_platform.simulation_setup.internal import snapshot as module

    setup_id, _ = groove
    _mesh(api, setup_id, run_jobs)
    calls: list[str] = []
    lock, state = module.repo.lock_setup, module._mesh_state

    def locking(*args: object, **kwargs: object) -> object:
        calls.append("lock")
        return lock(*args, **kwargs)  # type: ignore[arg-type]

    def deriving(*args: object, **kwargs: object) -> str:
        calls.append("state")
        return state(*args, **kwargs)  # type: ignore[arg-type]

    with (
        patch.object(module.repo, "lock_setup", locking),
        patch.object(module, "_mesh_state", deriving),
    ):
        copy_mesh(setup_id, tmp_path / "run")
    assert calls == ["lock", "state"]


def test_req_rn_030_snapshot_and_mesh_under_one_lock(
    api: TestClient,
    groove: tuple[uuid.UUID, dict[str, str]],
    run_jobs: Callable[[], list[uuid.UUID]],
    tmp_path: Path,
) -> None:
    """REQ-RN-030, research R6: the snapshot and the mesh copy are taken together."""
    from febio_platform.simulation_setup import snapshot_and_copy_mesh

    setup_id, parts = groove
    _mesh(api, setup_id, run_jobs)
    snapshot, info = snapshot_and_copy_mesh(setup_id, tmp_path / "run")
    assert snapshot == snapshot_setup(setup_id)
    assert {str(p.part_id) for p in info.parts} == set(parts.values())
    assert info.fingerprint == copy_mesh(setup_id, tmp_path / "again").fingerprint
