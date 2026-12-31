"""Snapshot + mesh + measurements → model description (spec 010 US1, REQ-RN-005 to 014, 041, 066).

On the synthetic 3° sector of ``cases.py``: no CAD, no mesher, no database, no solver.
"""

import math
import uuid
from dataclasses import replace

import pytest

from febio_platform import solver_adapter as sa
from febio_platform.simulation import (
    DEFAULT_SETTINGS,
    SHARP_CORNER_SETTINGS,
    BuiltModel,
    ModelRefused,
    build_model,
    user_settings,
)
from febio_platform.simulation_setup import MeshPart
from febio_platform.simulation_setup.schemas import Fixation, Force, Movement, SetupSnapshot
from tests.unit.simulation import cases

ALPHA = math.radians(cases.ANGLE_DEG)


def _build(**changes: object) -> BuiltModel:
    args: dict[str, object] = {
        "snapshot": cases.snapshot(),
        "mesh_info": cases.mesh_info(),
        "mesh_parts": {cases.SEAL: cases.seal_mesh()},
        "measurements": cases.measurements(),
        "settings": DEFAULT_SETTINGS,
    }
    args.update(changes)
    return build_model(**args)  # type: ignore[arg-type]


def _rigid(built: BuiltModel, part_id: object) -> sa.RigidPart:
    [rigid] = [r for r in built.model.rigid_parts if r.part_id == str(part_id)]
    return rigid


def _signed_volume(nodes: tuple[sa.Vec3, ...], hexa: tuple[int, ...]) -> float:
    def sub(a: sa.Vec3, b: sa.Vec3) -> sa.Vec3:
        return (a[0] - b[0], a[1] - b[1], a[2] - b[2])

    p = [nodes[i] for i in hexa]
    e1, e2, e3 = sub(p[1], p[0]), sub(p[3], p[0]), sub(p[4], p[0])
    cross = (
        e1[1] * e2[2] - e1[2] * e2[1],
        e1[2] * e2[0] - e1[0] * e2[2],
        e1[0] * e2[1] - e1[1] * e2[0],
    )
    return cross[0] * e3[0] + cross[1] * e3[1] + cross[2] * e3[2]


def test_req_rn_003_parts_and_materials() -> None:
    """REQ-RN-003: the seal is a deformable solid with its mesh, steel parts are rigid."""
    built = _build()
    [seal] = built.model.deformable_parts
    assert seal.part_id == str(cases.SEAL)
    assert seal.material.model == "yeoh"
    assert seal.material.parameter("c20_mpa") == -0.0048
    assert seal.nodes == cases.seal_mesh().nodes
    [block] = seal.elements
    assert block.type == "hex8"
    # the mesher's elements were inverted in this case; the builder turns them right
    assert all(_signed_volume(seal.nodes, h) > 0 for h in block.connectivity)
    assert {r.part_id for r in built.model.rigid_parts} == {str(cases.SEAT), str(cases.HOUSING)}
    assert _rigid(built, cases.SEAT).density_kg_m3 == 7850.0


def test_req_rn_005_symmetry_on_both_cut_planes() -> None:
    """REQ-RN-005: both cut planes are planes of symmetry; force scale 360° / sector angle."""
    built = _build()
    planes = {p.name: p for p in built.model.symmetry_planes}
    assert len(planes) == 2
    n0 = len(cases.seal_mesh().nodes) // 2
    by_nodes = {p.node_ids: p for p in planes.values()}
    zero = by_nodes[tuple(range(n0))]
    alpha = by_nodes[tuple(range(n0, 2 * n0))]
    # angle 0: the x-y plane; at 3°: the plane rotated about y
    assert zero.normal == pytest.approx((0.0, 0.0, 1.0)) or zero.normal == pytest.approx(
        (0.0, 0.0, -1.0)
    )
    assert abs(alpha.normal[0]) == pytest.approx(math.sin(ALPHA))
    assert abs(alpha.normal[2]) == pytest.approx(math.cos(ALPHA))
    assert len(zero.facets) == len(alpha.facets) == 4
    assert built.force_scale == pytest.approx(120.0)


def test_req_rn_006_movement_exact_vector_in_step_2() -> None:
    """REQ-RN-006: the housing moves by exactly (0, -4, 0), all of it in the second step."""
    built = _build()
    [movement] = [m for m in built.model.rigid_motions if m.part_id == str(cases.HOUSING)]
    assert movement.displacement == (0.0, -4.0, 0.0)
    curve = built.model.curve(movement.curve_id)
    assert curve.value(0.0) == 0.0
    assert curve.value(1.0) == 0.0
    assert curve.value(1.5) == pytest.approx(0.5)
    assert curve.value(2.0) == 1.0
    [fixation] = [f for f in built.model.fixations if f.part_id == str(cases.HOUSING)]
    assert (fixation.x, fixation.y, fixation.z) == (True, True, True)
    [seat] = [f for f in built.model.fixations if f.part_id == str(cases.SEAT)]
    assert (seat.x, seat.y, seat.z) == (True, True, True)


def test_req_rn_006_force_applied_to_part() -> None:
    """REQ-RN-006: a force acts on its part; the sector carries its share (REQ-RN-005)."""
    snapshot = cases.snapshot(seal_force=Force(fx_n=0.0, fy_n=-12.0, fz_n=0.0))
    built = _build(snapshot=snapshot)
    [force] = built.model.forces
    assert force.part_id == str(cases.SEAL)
    assert force.vector == pytest.approx((0.0, -0.1, 0.0))
    assert built.model.curve(force.curve_id).value(1.0) == 0.0


@pytest.mark.parametrize(
    ("dx", "dy", "dz"),
    [(2.0, 0.0, 0.0), (0.0, 0.0, 3.0), (0.5, -4.0, 0.0)],
    ids=["radial", "tangential", "oblique"],
)
def test_req_rn_017_sector_movement_across_axis_refused(dx: float, dy: float, dz: float) -> None:
    """REQ-RN-017: in a sector model (axis y) a movement may only be along the axis."""
    snapshot = cases.snapshot(housing_movement=Movement(dx_mm=dx, dy_mm=dy, dz_mm=dz))
    with pytest.raises(ModelRefused) as caught:
        _build(snapshot=snapshot)
    assert caught.value.code == "movement_across_axis"
    assert "Housing" in caught.value.reason
    assert "along the axis" in caught.value.reason


def test_req_rn_017_moving_seat_across_axis_refused() -> None:
    """REQ-RN-017: a seat with interference that moves outward is refused, not a solver error."""
    base = cases.snapshot()
    parts = tuple(
        p.model_copy(update={"movement": Movement(dx_mm=1.0, dy_mm=0.0, dz_mm=0.0)})
        if p.part_id == cases.SEAT
        else p
        for p in base.parts
    )
    with pytest.raises(ModelRefused) as caught:
        _build(snapshot=base.model_copy(update={"parts": parts}))
    assert caught.value.code == "movement_across_axis"
    assert "Seating" in caught.value.reason


def test_req_rn_017_sector_force_across_axis_refused() -> None:
    """REQ-RN-017: in a sector model a force may only act along the axis. The force is on the
    free O-ring; on a held part REQ-RN-018 refuses it first."""
    snapshot = cases.snapshot(seal_force=Force(fx_n=5.0, fy_n=-12.0, fz_n=0.0))
    with pytest.raises(ModelRefused) as caught:
        _build(snapshot=snapshot)
    assert caught.value.code == "force_across_axis"
    assert "O-Ring" in caught.value.reason


def test_req_rn_017_full3d_movement_across_axis_allowed() -> None:
    """REQ-RN-017 applies to sector models only: a full 3D model takes the whole vector."""
    snapshot = cases.snapshot(housing_movement=Movement(dx_mm=0.5, dy_mm=-4.0, dz_mm=0.0))
    built = _build(
        snapshot=snapshot,
        mesh_info=cases.mesh_info("full3d"),
        measurements=cases.without_interference(cases.measurements()),
    )
    [movement] = [m for m in built.model.rigid_motions if m.part_id == str(cases.HOUSING)]
    assert movement.displacement == (0.5, -4.0, 0.0)


def _with_seat(**update: object) -> SetupSnapshot:
    base = cases.snapshot()
    parts = tuple(p.model_copy(update=update) if p.part_id == cases.SEAT else p for p in base.parts)
    return base.model_copy(update={"parts": parts})


@pytest.mark.parametrize("kind", ["sector", "full3d"])
def test_req_rn_018_force_on_moving_part_refused(kind: str) -> None:
    """REQ-RN-018: a part with a prescribed movement is held in every direction, so a force
    on it cannot act; the run is refused instead of looking as if the force was applied."""
    snapshot = cases.snapshot(housing_force=Force(fx_n=0.0, fy_n=-12.0, fz_n=0.0))
    measurements = cases.measurements()
    if kind == "full3d":
        measurements = cases.without_interference(measurements)
    with pytest.raises(ModelRefused) as caught:
        _build(snapshot=snapshot, mesh_info=cases.mesh_info(kind), measurements=measurements)
    assert caught.value.code == "force_without_effect"
    assert "Housing" in caught.value.reason
    assert "movement" in caught.value.reason


def test_req_rn_018_force_on_fixed_part_refused() -> None:
    """REQ-RN-018: a force in a direction in which the part is fixed is refused."""
    snapshot = _with_seat(force=Force(fx_n=0.0, fy_n=3.0, fz_n=0.0))
    with pytest.raises(ModelRefused) as caught:
        _build(snapshot=snapshot)
    assert caught.value.code == "force_without_effect"
    assert "Seating" in caught.value.reason
    assert "fixed" in caught.value.reason


def test_req_rn_018_force_in_a_free_direction_is_written() -> None:
    """REQ-RN-018: a part fixed in x and z only still takes a force along y."""
    snapshot = _with_seat(
        fixation=Fixation(x=True, y=False, z=True), force=Force(fx_n=0.0, fy_n=3.0, fz_n=0.0)
    )
    built = _build(snapshot=snapshot)
    [force] = built.model.forces
    assert force.part_id == str(cases.SEAT)


def test_req_rn_018_force_within_the_tolerance_is_not_refused() -> None:
    """REQ-RN-018: a component of at most 1e-6 N in a held direction is rounding."""
    snapshot = _with_seat(
        fixation=Fixation(x=True, y=False, z=True), force=Force(fx_n=1e-9, fy_n=3.0, fz_n=0.0)
    )
    assert _build(snapshot=snapshot).model.forces


def test_req_rn_018_force_on_a_left_out_part_is_not_refused() -> None:
    """REQ-RN-018: a held-stiff part that touches no deformable part is left out of the model,
    so a force on it is not refused; the part is listed in the changes."""
    spare = uuid.UUID("00000000-0000-0000-0000-00000000000d")
    base = cases.snapshot()
    part = base.parts[1].model_copy(
        update={
            "part_id": spare,
            "body_id": spare,
            "name": "Spare",
            "force": Force(fx_n=0.0, fy_n=3.0, fz_n=0.0),
        }
    )
    snapshot = base.model_copy(update={"parts": (*base.parts, part)})
    measurements = cases.measurements()
    outlines = {**measurements.outlines, spare: cases.SEAT_OUTLINE}
    built = _build(snapshot=snapshot, measurements=replace(measurements, outlines=outlines))
    assert all(f.part_id != str(spare) for f in built.model.forces)
    assert any("Spare" in c and "left out" in c for c in built.automatic_changes)


def test_req_rn_018_refused_before_the_force_across_the_axis() -> None:
    """REQ-RN-018: an oblique force on a moving part in a sector is refused as a force that
    cannot act, which settles both problems, not first as a force across the axis."""
    snapshot = cases.snapshot(housing_force=Force(fx_n=5.0, fy_n=-12.0, fz_n=0.0))
    with pytest.raises(ModelRefused) as caught:
        _build(snapshot=snapshot)
    assert caught.value.code == "force_without_effect"


def _two_housings(**update: object) -> SetupSnapshot:
    """The seating renamed to "Housing", so the model names the parts Housing_1, Housing_2."""
    return _with_seat(name="Housing", **update)


def test_req_rn_018_reason_names_the_part_uniquely() -> None:
    """REQ-RN-018: with two parts of the same name, the reason uses the part's unique name."""
    with pytest.raises(ModelRefused) as caught:
        _build(snapshot=_two_housings(force=Force(fx_n=0.0, fy_n=3.0, fz_n=0.0)))
    assert caught.value.code == "force_without_effect"
    assert "Housing_1" in caught.value.reason


def test_req_rn_017_reason_names_the_part_uniquely() -> None:
    """REQ-RN-017: with two parts of the same name, the reason uses the part's unique name."""
    snapshot = _two_housings(
        fixation=Fixation(x=False, y=True, z=False), force=Force(fx_n=2.0, fy_n=0.0, fz_n=0.0)
    )
    with pytest.raises(ModelRefused) as caught:
        _build(snapshot=snapshot)
    assert caught.value.code == "force_across_axis"
    assert "Housing_1" in caught.value.reason


def test_req_rn_008_rigid_starts_moved_inward() -> None:
    """REQ-RN-008: the seat starts moved inward by interference + 0.02 mm and is back at its
    true position at the end of the first half of step 1."""
    built = _build()
    [fit] = [m for m in built.model.rigid_motions if m.part_id == str(cases.SEAT)]
    bisector = (math.cos(ALPHA / 2), 0.0, -math.sin(ALPHA / 2))
    offset = cases.INTERFERENCE + 0.02
    assert fit.displacement == pytest.approx(tuple(offset * c for c in bisector))
    curve = built.model.curve(fit.curve_id)
    assert curve.value(0.0) == 0.0
    assert curve.value(0.5) == 1.0
    assert curve.value(2.0) == 1.0
    # the seat's surface starts shifted: its outermost radius is 8.05 - offset
    seat = _rigid(built, cases.SEAT)
    r_max = max(math.hypot(x, z) for x, _, z in seat.nodes)
    assert r_max == pytest.approx(8.05 - offset, abs=1e-3)
    assert built.interferences_mm == {(str(cases.SEAL), str(cases.SEAT)): cases.INTERFERENCE}


def test_req_rn_009_two_steps_and_seating() -> None:
    """REQ-RN-009: step 1 fits and seats the seal on the flank, friction at most 0.01; the
    friction reaches the setup's value before the housing reaches the seal."""
    built = _build()
    model = built.model
    assert [s.name for s in model.steps] == ["fit_and_seat", "movement"]
    [seat_move] = model.nodal_displacements
    assert seat_move.step == 1
    assert seat_move.part_id == str(cases.SEAL)
    assert seat_move.displacement == pytest.approx((0.0, -(cases.PLAY + 0.005), 0.0))
    curve = model.curve(seat_move.curve_id)
    assert (curve.value(0.5), curve.value(1.0)) == (0.0, 1.0)
    # the core of the seal: nodes near the section's centre
    nodes = model.deformable_parts[0].nodes
    assert seat_move.node_ids and all(
        abs(math.hypot(nodes[i][0], nodes[i][2]) - 8.25) < 0.2 for i in seat_move.node_ids
    )
    [springs] = model.springs
    assert springs.ground_displacement[1] < seat_move.displacement[1]
    for contact in model.contacts:
        assert contact.friction_curve is not None
        friction = model.curve(contact.friction_curve)
        assert max(friction.value(t / 100) for t in range(101)) <= 0.01
        assert friction.value(2.0) == 0.05
        reached = min(t for t, v in friction.points if v == 0.05)
        assert reached < 1.0 + cases.APPROACH / 4.0


def test_req_rn_009_low_friction_needs_no_ramp() -> None:
    built = _build(snapshot=cases.snapshot(friction=0.01))
    assert all(c.friction_curve is None and c.friction == 0.01 for c in built.model.contacts)


def test_req_rn_007_contacts() -> None:
    """REQ-RN-007: one frictional contact per contact of the setup, seal surface first."""
    built = _build()
    model = built.model
    assert len(model.contacts) == 2
    surfaces = {s.name: s for s in model.surfaces}
    for contact in model.contacts:
        assert surfaces[contact.primary].part_id == str(cases.SEAL)
        assert contact.penalty == 500
        assert contact.two_pass is False
    assert {surfaces[c.secondary].part_id for c in model.contacts} == {
        str(cases.SEAT),
        str(cases.HOUSING),
    }
    assert built.contact_pairs == 2


def test_req_rn_010_settings_recorded() -> None:
    """REQ-RN-010: the default settings reach the solver settings and are recorded."""
    built = _build()
    s = built.model.settings
    assert (s.full_newton, s.displacement_tolerance, s.energy_tolerance, s.min_residual) == (
        True,
        0.001,
        0.01,
        1e-6,
    )
    assert s.cutback == 0.5
    step2 = built.model.steps[1]
    assert step2.time_steps == 80  # 4.0 mm in steps of 0.05 mm
    assert step2.max_step_size == pytest.approx(1 / 80)
    assert built.settings == DEFAULT_SETTINGS
    assert built.marks == ()


def test_req_rn_011_identical_twice() -> None:
    """REQ-RN-011: the same inputs give equal descriptions."""
    assert _build().model == _build().model


def test_req_rn_014_full3d_without_symmetry_or_interference() -> None:
    """REQ-RN-014: no symmetry, no interference step, marked; tetrahedra add their mark."""
    built = _build(
        mesh_info=cases.mesh_info("full3d"),
        measurements=cases.without_interference(cases.measurements()),
    )
    assert built.model.symmetry_planes == ()
    assert all(m.part_id != str(cases.SEAT) for m in built.model.rigid_motions)
    assert built.force_scale == 1.0
    assert [m.code for m in built.marks] == ["full3d"]
    assert built.marks[0].text == "full 3D, not validated"
    tet = MeshPart(
        part_id=cases.SEAL,
        nodes=((8.0, 0.0, 0.0), (8.5, 0.0, 0.0), (8.0, 0.5, 0.0), (8.0, 0.0, 0.5)),
        elements={"tet4": ((0, 1, 2, 3),)},
    )
    built = _build(
        mesh_info=cases.mesh_info("full3d"),
        mesh_parts={cases.SEAL: tet},
        measurements=cases.without_interference(cases.measurements()),
    )
    assert [m.code for m in built.marks] == ["full3d", "tetrahedra"]
    assert "overestimate the force" in built.marks[1].text


def test_req_rn_015_full3d_overlap_refused() -> None:
    with pytest.raises(ModelRefused) as caught:
        _build(mesh_info=cases.mesh_info("full3d"))
    assert caught.value.code == "overlap_full3d"


def test_req_rn_041_sharp_corner_settings_change_outlines_and_contact() -> None:
    """REQ-RN-041, REQ-RN-042: rounded corners, finer profiles, softer two-pass contact."""
    default = _build()
    sharp = _build(settings=SHARP_CORNER_SETTINGS)
    assert len(_rigid(sharp, cases.HOUSING).facets) > len(_rigid(default, cases.HOUSING).facets)
    assert all(c.penalty == 100 and c.two_pass for c in sharp.model.contacts)
    assert sharp.automatic_changes == (
        "corners rounded by 0.1 mm, finer rigid profiles, two-pass contact, softer contact",
    )
    assert [m.code for m in sharp.marks] == ["settings_changed"]
    assert sharp.marks[0].text == "settings changed, not validated"
    user = _build(
        settings=user_settings(
            SHARP_CORNER_SETTINGS, corner_radius_mm=0.2, contact_penalty=50, max_step_mm=0.02
        )
    )
    assert [m.code for m in user.marks] == ["settings_changed_by_user"]
    assert user.marks[0].text == (
        "settings changed by the user, not validated: corner radius 0.2 mm, contact penalty 50, "
        "largest step 0.02 mm"
    )
    assert user.model.steps[1].time_steps == 200


def test_req_rn_013_sharp_corners_found() -> None:
    """REQ-RN-013: the housing's bore corner lies in the stretched seal's path."""
    corners = _build().sharp_corners
    assert [(c.part_id, c.r_mm, c.z_mm) for c in corners] == [(str(cases.HOUSING), 8.4, 1.0)]


def test_req_rn_066_metadata() -> None:
    """REQ-RN-066: force scale, units, when step 2 begins, total travel; travel 0 in step 1."""
    built = _build()
    assert built.units == {"length": "mm", "force": "N", "stress": "MPa", "time": "s"}
    assert built.step2_start_time == 1.0
    assert built.total_travel_mm == 4.0
    assert built.travel_at(0.7) == 0.0
    assert built.travel_at(1.25) == pytest.approx(1.0)
    assert built.travel_at(2.5) == 4.0
    outputs = built.model.outputs
    assert set(outputs.rigid_reaction_forces) == {str(cases.SEAT), str(cases.HOUSING)}
    assert outputs.contact_gap_surfaces == tuple(
        s.name for s in built.model.surfaces if s.part_id == str(cases.SEAL)
    )
    # REQ-RN-062: model size
    assert built.nodes == sum(len(p.nodes) for p in built.model.deformable_parts) + sum(
        len(r.nodes) for r in built.model.rigid_parts
    ) + sum(len(s.node_ids) for s in built.model.springs)
    assert built.elements == 4 + sum(len(r.facets) for r in built.model.rigid_parts)


def test_req_rn_004_build_refuses_without_deformable_part() -> None:
    snapshot = cases.snapshot()
    seal = snapshot.parts[0].model_copy(
        update={"held_stiff": True, "fixation": snapshot.parts[1].fixation}
    )
    with pytest.raises(ModelRefused, match="deformable"):
        _build(snapshot=snapshot.model_copy(update={"parts": (seal, *snapshot.parts[1:])}))


def test_req_rn_001_build_writes_in_febio() -> None:
    """The built description is accepted by the FEBio writer."""
    from febio_platform.solver_adapter.internal.febio import writer

    assert writer.feb_bytes(_build().model).startswith(b"<?xml")
