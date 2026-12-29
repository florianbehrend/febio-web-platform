"""The geometry measurements a run's model needs, from the CAD kernel (spec 010 research R3).

Reads the CAD file through ``geometry``; call it only from job handlers, never in a request
(uploaded files are parsed only in workers).
"""

from uuid import UUID

from febio_platform import geometry
from febio_platform.simulation.internal.model_builder import (
    FLANK_OVERCLOSURE_MM,
    GeometryMeasurements,
)
from febio_platform.simulation.internal.roles import ModelRefused, assign_roles
from febio_platform.simulation_setup import MeshInfo, SetupSnapshot


def measure_geometry(snapshot: SetupSnapshot, mesh_info: MeshInfo) -> GeometryMeasurements:
    """Outlines of every part; interference of every contact of a deformable and a rigid part;
    the axial play of each seal to its seat's flank; how far each moving part travels before
    it touches each seal it is in contact with."""
    if snapshot.geometry_id is None:
        raise ModelRefused("no_geometry", "The setup has no geometry.")
    geometry_id = snapshot.geometry_id
    axis = mesh_info.axis
    by_body = geometry.section_outlines(geometry_id, axis)
    body_of = {p.part_id: p.body_id for p in snapshot.parts}
    outlines = {p.part_id: by_body[p.body_id] for p in snapshot.parts if p.body_id in by_body}

    rigid = {p.part_id for p in snapshot.parts if p.held_stiff}
    pairs: list[tuple[UUID, UUID]] = []
    for contact in snapshot.contacts:
        a, b = contact.part_a_id, contact.part_b_id
        if (a in rigid) != (b in rigid):
            pairs.append((b, a) if a in rigid else (a, b))
    # measured for full 3D meshes too: an overlap there refuses the run (REQ-RN-015)
    interferences: dict[tuple[UUID, UUID], float | None] = {
        (seal, other): geometry.radial_interference(
            geometry_id, body_of[seal], body_of[other], axis
        )
        for seal, other in pairs
    }

    roles = assign_roles(snapshot, interferences if mesh_info.kind == "sector" else {})
    movement_along = [
        p.movement.dx_mm * axis.vector[0]
        + p.movement.dy_mm * axis.vector[1]
        + p.movement.dz_mm * axis.vector[2]
        for p in roles.movers
        if p.movement is not None
    ]
    direction = -1 if movement_along and movement_along[0] < 0 else 1

    plays: dict[tuple[UUID, UUID], float | None] = {}
    for seal, seat in roles.seats:
        interference = interferences[(seal, seat)] or 0.0
        stretch = interference + (
            FLANK_OVERCLOSURE_MM if interference >= 0 else -FLANK_OVERCLOSURE_MM
        )
        plays[(seal, seat)] = geometry.axial_play(
            geometry_id, body_of[seal], body_of[seat], axis, direction, radial_offset_mm=stretch
        )
    approaches: dict[tuple[UUID, UUID], float | None] = {}
    for mover in roles.movers:
        for seal, other in pairs:
            if other == mover.part_id:
                approaches[(mover.part_id, seal)] = geometry.axial_play(
                    geometry_id, body_of[mover.part_id], body_of[seal], axis, direction
                )
    return GeometryMeasurements(
        outlines=outlines, interferences=interferences, plays=plays, approaches=approaches
    )
