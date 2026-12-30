"""US1: the solver input of a setup with an interference fit (spec 010, REQ-RN-001 to 010).

The setup is entered through the API with the generated groove assembly: the overall sizes of
the provided O-ring assembly, an O-ring that overlaps its seating by 0.120 mm, a 4.0 mm
movement and the partner's Yeoh values (reference results may appear in tests, Workflow rule
8). No file provided by the project partner is used. The mesh is spec 009's 3° sector.
"""

from __future__ import annotations

import math
import os
import uuid
import xml.etree.ElementTree as ET
from collections.abc import Callable
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from febio_platform import solver_adapter as sa
from febio_platform.core.config import get_settings
from febio_platform.simulation import (
    DEFAULT_SETTINGS,
    BuiltModel,
    GeometryMeasurements,
    ModelRefused,
    build_model,
    measure_geometry,
)
from febio_platform.simulation_setup import copy_mesh, load_mesh_part, snapshot_setup
from tests.conftest import reference_model
from tests.integration.reference_helpers import enter_reference_case, ok

pytestmark = pytest.mark.integration

netgen = pytest.importorskip("netgen")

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
#: Writes the generated inputs here when set, to run them in the solver image by hand.
KEEP_DIR = os.environ.get("SIMULATION_INPUT_KEEP_DIR")


def _groove_case(
    api: TestClient,
    fixture_file: Callable[[str], Path],
    run_jobs: Callable[[], list[uuid.UUID]],
    friction: float,
) -> tuple[uuid.UUID, dict[str, str]]:
    setup_id, parts = enter_reference_case(
        api, fixture_file, run_jobs, friction=friction, file_name="groove_assembly.step"
    )
    material = ok(api.post("/api/v1/materials", json=YEOH), 201)
    ok(
        api.put(
            f"/api/v1/setups/{setup_id}/parts/{parts['O-Ring']}/material",
            json={"material_id": material["material_id"]},
        )
    )
    ok(api.post(f"/api/v1/setups/{setup_id}/mesh"), 202)
    run_jobs()
    return uuid.UUID(setup_id), parts


def _built(setup_id: uuid.UUID, tmp_path: Path) -> BuiltModel:
    snapshot = snapshot_setup(setup_id)
    info = copy_mesh(setup_id, tmp_path / "mesh")
    meshes = {p.part_id: load_mesh_part(tmp_path / "mesh" / p.file) for p in info.parts}
    measurements = measure_geometry(snapshot, info)
    return build_model(snapshot, info, meshes, measurements, DEFAULT_SETTINGS)


@pytest.mark.parametrize("friction", [0.01, 0.05])
def test_req_rn_001_reference_case_input(
    api: TestClient,
    fixture_file: Callable[[str], Path],
    run_jobs: Callable[[], list[uuid.UUID]],
    tmp_path: Path,
    friction: float,
) -> None:
    """REQ-RN-001 to REQ-RN-010: every element of the input, checked without the solver."""
    setup_id, parts = _groove_case(api, fixture_file, run_jobs, friction)
    built = _built(setup_id, tmp_path)
    model = built.model
    ring, seating, housing = parts["O-Ring"], parts["Seating"], parts["Housing"]

    # REQ-RN-002, REQ-RN-003: the O-ring is deformable with the Yeoh values; the rest rigid
    [seal] = model.deformable_parts
    assert seal.part_id == ring
    assert seal.material == sa.Material.from_stored("yeoh", 1400, YEOH["parameters"])
    assert {r.part_id for r in model.rigid_parts} == {seating, housing}

    # REQ-RN-005: symmetry on both cut planes, force scale 120
    assert len(model.symmetry_planes) == 2
    assert built.force_scale == pytest.approx(120.0)

    # REQ-RN-008: interference 0.120 mm ± 0.005 mm; the seating starts pulled back
    [(pair, interference)] = built.interferences_mm.items()
    assert pair == (ring, seating)
    assert interference == pytest.approx(0.120, abs=0.005)
    [fit] = [m for m in model.rigid_motions if m.part_id == seating]
    assert math.hypot(fit.displacement[0], fit.displacement[2]) == pytest.approx(
        interference + 0.02
    )

    # REQ-RN-009: seating onto the flank 0.25 mm below, in step 1
    [seat_move] = model.nodal_displacements
    assert seat_move.step == 1
    assert seat_move.displacement[1] == pytest.approx(-(0.25 + 0.005), abs=0.003)

    # REQ-RN-006: the housing moves by exactly 4.0 mm along -y in step 2
    [movement] = [m for m in model.rigid_motions if m.part_id == housing]
    assert movement.displacement == (0.0, -4.0, 0.0)
    assert built.total_travel_mm == 4.0

    # REQ-RN-007: the two contacts of the setup, with the friction reached in step 2
    assert len(model.contacts) == 2
    for contact in model.contacts:
        assert contact.friction == friction
        if friction > 0.01:
            assert contact.friction_curve is not None
            assert model.curve(contact.friction_curve).value(1.0) == 0.01
        else:
            assert contact.friction_curve is None

    # REQ-RN-010: default settings; REQ-RN-013: the 15° lead-in is not a sharp corner
    assert built.settings == DEFAULT_SETTINGS
    assert model.steps[1].time_steps == 80
    assert built.sharp_corners == ()
    assert built.marks == ()

    # the FEBio input: valid, and the same bytes twice (REQ-RN-011)
    adapter = sa.FebioSolverAdapter(get_settings())
    adapter.write_model(model, tmp_path / "a")
    data = (tmp_path / "a" / "model.feb").read_bytes()
    adapter.write_model(_built(setup_id, tmp_path / "again").model, tmp_path / "b")
    assert (tmp_path / "b" / "model.feb").read_bytes() == data
    root = ET.fromstring(data)  # noqa: S314 - our own output
    assert root.get("version") == "4.0"
    assert adapter.prepare(tmp_path / "a", {}).total_time == pytest.approx(2.0)
    if KEEP_DIR:
        keep = Path(KEEP_DIR) / f"groove_mu{friction}"
        adapter.write_model(model, keep)


def test_req_rn_013_sharp_lead_in_found(
    api: TestClient,
    fixture_file: Callable[[str], Path],
    run_jobs: Callable[[], list[uuid.UUID]],
    tmp_path: Path,
) -> None:
    """REQ-RN-013: a housing without a lead-in has a reachable 90° corner at its bore."""
    setup_id, parts = enter_reference_case(
        api, fixture_file, run_jobs, file_name="groove_sharp_assembly.step"
    )
    ok(api.post(f"/api/v1/setups/{setup_id}/mesh"), 202)
    run_jobs()
    built = _built(uuid.UUID(setup_id), tmp_path)
    [corner] = built.sharp_corners
    assert corner.part_id == parts["Housing"]
    assert corner.r_mm == pytest.approx(8.75, abs=1e-3)
    assert corner.angle_deg == pytest.approx(90.0, abs=0.5)


def test_req_rn_004_all_held_stiff_refused(
    api: TestClient,
    fixture_file: Callable[[str], Path],
    run_jobs: Callable[[], list[uuid.UUID]],
    tmp_path: Path,
) -> None:
    """REQ-RN-004: with the O-ring fixed too, no part is deformable."""
    setup_id, parts = _groove_case(api, fixture_file, run_jobs, 0.05)
    ok(
        api.put(
            f"/api/v1/setups/{setup_id}/parts/{parts['O-Ring']}/fixation",
            json={"x": True, "y": False, "z": False},
        )
    )
    snapshot = snapshot_setup(setup_id)
    info = copy_mesh(setup_id, tmp_path)
    with pytest.raises(ModelRefused) as caught:
        build_model(snapshot, info, {}, GeometryMeasurements(outlines={}), DEFAULT_SETTINGS)
    assert caught.value.code == "no_deformable_part"


@pytest.mark.parametrize("friction", [0.01, 0.05])
def test_req_rn_001_provided_reference_input(
    api: TestClient,
    run_jobs: Callable[[], list[uuid.UUID]],
    tmp_path: Path,
    friction: float,
) -> None:
    """REQ-RN-001, REQ-RN-008, REQ-RN-009 on the provided O-ring assembly (provided model,
    skipped where it is not available): the interference and the seating move of spike 2."""
    path = reference_model("oring_assembly.step")
    setup_id, parts = enter_reference_case(
        api, lambda _name: path, run_jobs, friction=friction, name="provided reference"
    )
    material = ok(api.post("/api/v1/materials", json=YEOH), 201)
    ok(
        api.put(
            f"/api/v1/setups/{setup_id}/parts/{parts['O-Ring']}/material",
            json={"material_id": material["material_id"]},
        )
    )
    ok(api.post(f"/api/v1/setups/{setup_id}/mesh"), 202)
    run_jobs()
    built = _built(uuid.UUID(setup_id), tmp_path)
    [interference] = built.interferences_mm.values()
    assert interference == pytest.approx(0.120, abs=0.005)
    [seat_move] = built.model.nodal_displacements
    # spike 2: the O-ring moves 0.307 mm onto the lower flank (NOTES.md, section 1)
    assert abs(seat_move.displacement[1]) == pytest.approx(0.307 + 0.005, abs=0.01)
    assert built.sharp_corners == ()
    assert built.total_travel_mm == 4.0
    if KEEP_DIR:
        sa.FebioSolverAdapter(get_settings()).write_model(
            built.model, Path(KEEP_DIR) / f"reference_mu{friction}"
        )
