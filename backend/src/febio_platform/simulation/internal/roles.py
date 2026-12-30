"""The roles of the parts in a run's model (spec 010 Assumptions, ADR-014).

Held-stiff parts are rigid, every other part is deformable (REQ-RN-003). A seat is a rigid part
in a contact with a deformable part whose section overlaps it; a moving part is a rigid part
with a prescribed movement. There may be several of each. Contacts are those of the setup
(REQ-RN-007); a contact between two rigid parts cannot be modelled with rigid surfaces and is
left out.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from uuid import UUID

from febio_platform.geometry import Axis
from febio_platform.simulation.schemas import Mark
from febio_platform.simulation_setup import ContactSnapshot, PartSnapshot, SetupSnapshot

DEFORMABLE_CONTACT = Mark(
    code="deformable_contact", text="not validated: contact between two deformable parts"
)


class ModelRefused(Exception):
    """The setup cannot become a model; ``code`` is stable, ``reason`` is shown to the user."""

    def __init__(self, code: str, reason: str) -> None:
        super().__init__(reason)
        self.code = code
        self.reason = reason


@dataclass(frozen=True)
class Roles:
    deformable: tuple[PartSnapshot, ...]
    rigid: tuple[PartSnapshot, ...]
    movers: tuple[PartSnapshot, ...]
    #: ``(deformable part, rigid part)`` of every modelled contact whose sections overlap.
    seats: tuple[tuple[UUID, UUID], ...]
    #: The contacts of the setup that are modelled, in snapshot order.
    contacts: tuple[ContactSnapshot, ...]
    #: Contacts between two rigid parts.
    skipped_contacts: tuple[ContactSnapshot, ...]
    marks: tuple[Mark, ...]


def assign_roles(
    snapshot: SetupSnapshot, interferences: Mapping[tuple[UUID, UUID], float | None]
) -> Roles:
    """Split the parts and contacts by role; raise ``ModelRefused`` without a deformable part.

    ``interferences`` maps ``(deformable part, rigid part)`` to the interference found, or
    ``None`` where the sections do not overlap; missing pairs count as not overlapping.
    """
    deformable = tuple(p for p in snapshot.parts if not p.held_stiff)
    if not deformable:
        raise ModelRefused("no_deformable_part", "At least one part must be deformable.")
    rigid = tuple(p for p in snapshot.parts if p.held_stiff)
    rigid_ids = {p.part_id for p in rigid}
    contacts, skipped, seats = [], [], []
    marks: list[Mark] = []
    for contact in snapshot.contacts:
        a, b = contact.part_a_id, contact.part_b_id
        if a in rigid_ids and b in rigid_ids:
            skipped.append(contact)
            continue
        contacts.append(contact)
        if a not in rigid_ids and b not in rigid_ids:
            if DEFORMABLE_CONTACT not in marks:
                marks.append(DEFORMABLE_CONTACT)
            continue
        seal, other = (a, b) if b in rigid_ids else (b, a)
        if interferences.get((seal, other)) is not None:
            seats.append((seal, other))
    return Roles(
        deformable=deformable,
        rigid=rigid,
        movers=tuple(p for p in rigid if p.movement is not None),
        seats=tuple(seats),
        contacts=tuple(contacts),
        skipped_contacts=tuple(skipped),
        marks=tuple(marks),
    )


def travel_direction(movers: tuple[PartSnapshot, ...], axis: Axis) -> int:
    """Sign (+1 or -1) of the movements along the axis: the direction moving parts push a
    seal in (REQ-RN-009). Movements across the axis are ignored; +1 without any."""
    for part in movers:
        m = part.movement
        if m is None:
            continue
        a = axis.vector
        along = m.dx_mm * a[0] + m.dy_mm * a[1] + m.dz_mm * a[2]
        if abs(along) > 1e-9:
            return -1 if along < 0 else 1
    return 1
