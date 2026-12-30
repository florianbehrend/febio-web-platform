"""A small synthetic sector case for the model builder tests (no CAD, no mesher, no database).

Axis y through the origin, 3° sector. The seal is a square section r 8.0 to 8.5 mm, z 0 to
0.5 mm, meshed as 2 × 2 quads revolved into one layer of hex8, laid out as spec 009 does: the
nodes at angle 0 first, then the same nodes rotated by the sector angle. The seating is fixed
and overlaps the seal by 0.05 mm; the housing moves 4 mm along -y over it.
"""

from __future__ import annotations

import math
import uuid
from dataclasses import replace

from febio_platform.geometry import Axis, Outline
from febio_platform.simulation import GeometryMeasurements
from febio_platform.simulation_setup import (
    ContactSnapshot,
    MaterialValues,
    MeshInfo,
    MeshPart,
    MeshPartInfo,
    PartSnapshot,
    SetupSnapshot,
)
from febio_platform.simulation_setup.schemas import Fixation, Force, Movement

ANGLE_DEG = 3.0
AXIS = Axis(name="y", origin=(0.0, 0.0, 0.0))
SEAL = uuid.UUID("00000000-0000-0000-0000-00000000000a")
SEAT = uuid.UUID("00000000-0000-0000-0000-00000000000b")
HOUSING = uuid.UUID("00000000-0000-0000-0000-00000000000c")
SETUP = uuid.UUID("00000000-0000-0000-0000-000000000001")
GEOMETRY = uuid.UUID("00000000-0000-0000-0000-000000000002")
C_SEAT = uuid.UUID("00000000-0000-0000-0000-0000000000c1")
C_HOUSING = uuid.UUID("00000000-0000-0000-0000-0000000000c2")
INTERFERENCE = 0.05
PLAY = 0.2
APPROACH = 0.5

YEOH = MaterialValues(
    name="Yeoh rubber",
    model="yeoh",
    density_kg_m3=1400.0,
    parameters={
        "c10_mpa": 0.3901,
        "c20_mpa": -0.0048,
        "c30_mpa": 0.0015,
        "bulk_modulus_mpa": 2000.0,
    },
)
STEEL = MaterialValues(
    name="Steel",
    model="linear_elastic",
    density_kg_m3=7850.0,
    parameters={"youngs_modulus_mpa": 210000.0, "poissons_ratio": 0.3},
)


def _part(part_id: uuid.UUID, name: str, material: MaterialValues, **loads: object) -> PartSnapshot:
    held = loads.get("fixation") is not None or loads.get("movement") is not None
    return PartSnapshot(
        part_id=part_id,
        body_id=part_id,
        name=name,
        max_mesh_size_mm=0.25,
        held_stiff=held,
        material=material,
        fixation=loads.get("fixation"),  # type: ignore[arg-type]
        movement=loads.get("movement"),  # type: ignore[arg-type]
        force=loads.get("force"),  # type: ignore[arg-type]
    )


def snapshot(
    friction: float = 0.05,
    *,
    housing_force: Force | None = None,
    housing_movement: Movement | None = None,
    seal_force: Force | None = None,
) -> SetupSnapshot:
    return SetupSnapshot(
        setup_id=SETUP,
        geometry_id=GEOMETRY,
        parts=(
            _part(SEAL, "O-Ring", YEOH, force=seal_force),
            _part(SEAT, "Seating", STEEL, fixation=Fixation(x=True, y=True, z=True)),
            _part(
                HOUSING,
                "Housing",
                STEEL,
                movement=housing_movement or Movement(dx_mm=0.0, dy_mm=-4.0, dz_mm=0.0),
                force=housing_force,
            ),
        ),
        contacts=(
            ContactSnapshot(
                contact_id=C_SEAT, part_a_id=SEAL, part_b_id=SEAT, friction_coefficient=friction
            ),
            ContactSnapshot(
                contact_id=C_HOUSING,
                part_a_id=HOUSING,
                part_b_id=SEAL,
                friction_coefficient=friction,
            ),
        ),
    )


def _rotate_y(point: tuple[float, float, float], angle: float) -> tuple[float, float, float]:
    # right-hand rotation about +y, as the mesher of spec 009 revolves sections
    x, y, z = point
    return (
        x * math.cos(angle) + z * math.sin(angle),
        y,
        -x * math.sin(angle) + z * math.cos(angle),
    )


def seal_mesh() -> MeshPart:
    rs, zs = (8.0, 8.25, 8.5), (0.0, 0.25, 0.5)
    plane0 = [(r, z, 0.0) for z in zs for r in rs]  # (x, y, z) with x = r, y = axial
    n0 = len(plane0)
    plane1 = [_rotate_y(p, math.radians(ANGLE_DEG)) for p in plane0]
    quads = []
    for j in range(2):
        for i in range(2):
            a = j * 3 + i
            quads.append((a, a + 1, a + 4, a + 3))
    # bottom quad in the section, top quad rotated; orientation as the mesher leaves it
    hexes = tuple((*q, *(k + n0 for k in q)) for q in quads)
    return MeshPart(part_id=SEAL, nodes=tuple(plane0 + plane1), elements={"hex8": hexes})


def mesh_info(kind: str = "sector") -> MeshInfo:
    seal = seal_mesh()
    n0 = len(seal.nodes) // 2
    return MeshInfo(
        kind=kind,  # type: ignore[arg-type]
        sector_angle_deg=ANGLE_DEG if kind == "sector" else None,
        axis=AXIS,
        parts=(
            MeshPartInfo(
                part_id=SEAL,
                file=f"{SEAL}.mesh.json",
                element_types={"hex8": 4},
                node_count=len(seal.nodes),
                element_count=4,
            ),
        ),
        cut_plane_nodes={
            str(SEAL): {"plane_0": tuple(range(n0)), "plane_1": tuple(range(n0, 2 * n0))}
        }
        if kind == "sector"
        else {},
        fingerprint="test",
    )


def _rect(r0: float, r1: float, z0: float, z1: float) -> Outline:
    # clockwise in (r, z): up the inner side, along the top, down the outer side
    points = ((r0, z0), (r0, z1), (r1, z1), (r1, z0))
    return Outline(
        points=points, area_mm2=(r1 - r0) * (z1 - z0), centroid=((r0 + r1) / 2, (z0 + z1) / 2)
    )


#: The housing: bore 8.4 mm from z = 1.0 to 6.0 mm, a sharp 90° corner at (8.4, 1.0); the
#: top is beyond the 4 mm travel.
HOUSING_OUTLINE = _rect(8.4, 10.0, 1.0, 6.0)
#: The seating: up to r = 8.05 mm, overlapping the seal's inner side by 0.05 mm.
SEAT_OUTLINE = _rect(6.0, 8.05, -2.0, 2.0)
SEAL_OUTLINE = _rect(8.0, 8.5, 0.0, 0.5)


def measurements() -> GeometryMeasurements:
    return GeometryMeasurements(
        outlines={SEAL: SEAL_OUTLINE, SEAT: SEAT_OUTLINE, HOUSING: HOUSING_OUTLINE},
        interferences={(SEAL, SEAT): INTERFERENCE, (SEAL, HOUSING): None},
        plays={(SEAL, SEAT): PLAY},
        approaches={(HOUSING, SEAL): APPROACH},
    )


def without_interference(m: GeometryMeasurements) -> GeometryMeasurements:
    return replace(m, interferences={k: None for k in m.interferences}, plays={})
