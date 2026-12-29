"""Which part plays which role in the model (spec 010, REQ-RN-003, 004, 007, 012)."""

import uuid

import pytest

from febio_platform.simulation import ModelRefused, assign_roles
from febio_platform.simulation_setup import ContactSnapshot
from febio_platform.simulation_setup.schemas import Fixation
from tests.unit.simulation import cases


def test_req_rn_003_held_stiff_parts_are_rigid() -> None:
    """REQ-RN-003: held stiff → rigid; every other part is deformable."""
    roles = assign_roles(cases.snapshot(), cases.measurements().interferences)
    assert [p.part_id for p in roles.deformable] == [cases.SEAL]
    assert [p.part_id for p in roles.rigid] == [cases.SEAT, cases.HOUSING]


def test_req_rn_004_no_deformable_part_refused() -> None:
    """REQ-RN-004: a setup whose parts are all held stiff is refused, with the reason."""
    snapshot = cases.snapshot()
    ring = snapshot.parts[0].model_copy(
        update={"held_stiff": True, "fixation": Fixation(x=True, y=False, z=False)}
    )
    all_stiff = snapshot.model_copy(update={"parts": (ring, *snapshot.parts[1:])})
    with pytest.raises(ModelRefused) as caught:
        assign_roles(all_stiff, {})
    assert caught.value.code == "no_deformable_part"
    assert caught.value.reason == "At least one part must be deformable."


def test_req_rn_007_contacts_only_for_setup_pairs() -> None:
    """REQ-RN-007: a contact for each contact of the setup and for no other pair."""
    roles = assign_roles(cases.snapshot(), cases.measurements().interferences)
    assert [c.contact_id for c in roles.contacts] == [cases.C_SEAT, cases.C_HOUSING]
    snapshot = cases.snapshot()
    only_seat = snapshot.model_copy(update={"contacts": snapshot.contacts[:1]})
    assert [c.contact_id for c in assign_roles(only_seat, {}).contacts] == [cases.C_SEAT]


def test_req_rn_007_contact_between_two_rigid_parts_is_left_out() -> None:
    snapshot = cases.snapshot()
    rigid_pair = ContactSnapshot(
        contact_id=uuid.UUID(int=99),
        part_a_id=cases.SEAT,
        part_b_id=cases.HOUSING,
        friction_coefficient=0.1,
    )
    roles = assign_roles(
        snapshot.model_copy(update={"contacts": (*snapshot.contacts, rigid_pair)}), {}
    )
    assert rigid_pair not in roles.contacts
    assert roles.skipped_contacts == (rigid_pair,)


def test_req_rn_012_deformable_contact_marked() -> None:
    """REQ-RN-012: kept, and marked "not validated: contact between two deformable parts"."""
    snapshot = cases.snapshot()
    seat = snapshot.parts[1].model_copy(update={"held_stiff": False, "fixation": None})
    roles = assign_roles(
        snapshot.model_copy(update={"parts": (snapshot.parts[0], seat, snapshot.parts[2])}), {}
    )
    assert cases.C_SEAT in [c.contact_id for c in roles.contacts]
    [mark] = [m for m in roles.marks if m.code == "deformable_contact"]
    assert mark.text == "not validated: contact between two deformable parts"


def test_req_rn_003_roles_of_the_spec_assumptions() -> None:
    """Seat: a rigid part in contact with a seal whose section overlaps it; moving part: a
    part with a prescribed movement. Several of each are allowed."""
    roles = assign_roles(cases.snapshot(), cases.measurements().interferences)
    assert roles.seats == ((cases.SEAL, cases.SEAT),)
    assert [p.part_id for p in roles.movers] == [cases.HOUSING]
    # both rigid parts overlap the seal: two seats
    both = {(cases.SEAL, cases.SEAT): 0.05, (cases.SEAL, cases.HOUSING): -0.02}
    assert assign_roles(cases.snapshot(), both).seats == (
        (cases.SEAL, cases.SEAT),
        (cases.SEAL, cases.HOUSING),
    )


def test_req_rn_009_travel_direction_ignores_radial_movers() -> None:
    """REQ-RN-009: the direction the seal is pushed in comes from the movements along the
    axis; a part that moves only across the axis does not decide it."""
    from febio_platform.simulation import travel_direction
    from febio_platform.simulation_setup.schemas import Movement

    snapshot = cases.snapshot()
    radial = snapshot.parts[1].model_copy(
        update={"fixation": None, "movement": Movement(dx_mm=0.1, dy_mm=0.0, dz_mm=0.0)}
    )
    roles = assign_roles(
        snapshot.model_copy(update={"parts": (snapshot.parts[0], radial, snapshot.parts[2])}),
        {},
    )
    assert [p.part_id for p in roles.movers] == [cases.SEAT, cases.HOUSING]
    assert travel_direction(roles.movers, cases.AXIS) == -1
