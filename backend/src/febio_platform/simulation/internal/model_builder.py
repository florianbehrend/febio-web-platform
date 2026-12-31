"""Snapshot + mesh + geometry measurements → solver-neutral model description (spec 010 US1).

The model of ADR-014 and solver spike 2 (``spikes/042-mesher-idealisation/build_feb.py``),
built without user input (REQ-RN-001):

- deformable parts are their spec 009 mesh with the material values of the snapshot;
  held-stiff parts are rigid surfaces revolved from their section outline over the sector and
  one sector angle beyond each cut plane, kept only within reach of a deformable part
  (REQ-RN-003);
- a sector's two cut planes are planes of symmetry (REQ-RN-005);
- step 1 (time 0 to 1) fits and seats: a seat starts moved radially by its interference plus
  0.02 mm and moves back to its true position by time 0.5 (REQ-RN-008); then the core of the
  seal moves onto the flank the moving part pushes it to, by time 1 (REQ-RN-009);
- step 2 (time 1 to 2) applies the movements and forces of the setup (REQ-RN-006);
- friction is at most 0.01 in step 1 and reaches the setup's value before the moving part
  reaches the seal (REQ-RN-009);
- springs of negligible stiffness hold each seal along the axis, as in the spike.

A pure function: no database, no files, no CAD kernel, no solver (``measure_geometry``
gets the measurements in the job). Lengths in mm, forces in N, stresses in MPa, time in s.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from uuid import UUID

from febio_platform import solver_adapter as sa
from febio_platform.geometry import Axis, Outline
from febio_platform.simulation.internal.corners import (
    near_runs,
    reachable_corners,
    round_corners,
    subdivide,
)
from febio_platform.simulation.internal.progress import progress_at
from febio_platform.simulation.internal.roles import (
    ModelRefused,
    Roles,
    assign_roles,
    travel_direction,
)
from febio_platform.simulation.schemas import Mark, RunSettings, SettingsOrigin, SharpCorner
from febio_platform.simulation_setup import MeshInfo, MeshPart, PartSnapshot, SetupSnapshot

#: The seat starts this much further away than its interference (REQ-RN-008).
FIT_CLEARANCE_MM = 0.02
#: The seal's core is moved this much further than the measured play, so it touches the flank.
FLANK_OVERCLOSURE_MM = 0.005
#: The springs' ground points move this much further than the seal's core (spike 2).
SPRING_PRELOAD_MM = 0.035
#: Springs from the seal's core to ground: together 0.003 N/mm, ground 5 mm along the axis.
SPRING_STIFFNESS_N_PER_MM = 0.003
SPRING_LENGTH_MM = 5.0
#: Nodes this close to the section's centre (share of the section's size) form the core.
CORE_SHARE = 0.47
#: Rigid surfaces reach this many seal sizes around a seal, plus the travel if they move.
REACH_SIZES = 4.0
#: Step 1: 40 steps of 0.025.
STEP1_TIME_STEPS = 40
#: Share of step 2 over which friction ramps up, at most and at least.
FRICTION_RAMP_MAX = 0.3
FRICTION_RAMP_MIN = 0.02
#: Largest component across the axis (mm or N) a movement or force of a sector model may have
#: (REQ-RN-017); anything larger is a deliberate input, not rounding.
ACROSS_AXIS_TOLERANCE = 1e-6
#: Largest force component (N) in a held direction that still counts as rounding (REQ-RN-018).
HELD_FORCE_TOLERANCE = 1e-6
#: Time steps of step 2 when the setup has forces only (no travel to divide).
FORCE_ONLY_TIME_STEPS = 20
#: Angular segments of a rigid surface in a full 3D model (3° each).
FULL3D_SEGMENTS = 120
DEFAULT_DENSITY_KG_M3 = 7850.0
UNITS = {"length": "mm", "force": "N", "stress": "MPa", "time": "s"}

FULL3D = Mark(code="full3d", text="full 3D, not validated")
TETRAHEDRA = Mark(
    code="tetrahedra",
    text="tetrahedral elements can overestimate the force considerably",
)
SETTINGS_CHANGED = Mark(code="settings_changed", text="settings changed, not validated")
SHARP_CORNER_CHANGE = (
    "corners rounded by 0.1 mm, finer rigid profiles, two-pass contact, softer contact"
)

# FEBio's (and the usual) face lists: outward for a positively oriented element.
_FACES: dict[str, tuple[tuple[int, ...], ...]] = {
    "hex8": ((0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)),
    "penta6": ((0, 2, 1), (3, 4, 5), (0, 1, 4, 3), (1, 2, 5, 4), (2, 0, 3, 5)),
    "tet4": ((0, 2, 1), (0, 1, 3), (1, 2, 3), (0, 3, 2)),
    # corners, then the mid-edge nodes (4: 01, 5: 12, 6: 20, 7: 03, 8: 13, 9: 23)
    "tet10": ((0, 2, 1, 6, 5, 4), (0, 1, 3, 4, 8, 7), (1, 2, 3, 5, 9, 8), (0, 3, 2, 7, 9, 6)),
}
_ELEMENT_ORDER = ("hex8", "penta6", "tet4", "tet10")

Vec3 = tuple[float, float, float]


@dataclass(frozen=True)
class GeometryMeasurements:
    """What the model needs from the CAD geometry (research R3), by part id.

    ``interferences`` maps ``(deformable, rigid)`` contact pairs to the interference
    (positive: the rigid part moves towards the axis to clear) or ``None``; ``plays`` maps
    ``(deformable, seat)`` to the axial play to the flank; ``approaches`` maps
    ``(moving part, deformable)`` to the travel before the moving part touches it.
    """

    outlines: Mapping[UUID, Outline]
    interferences: Mapping[tuple[UUID, UUID], float | None] = field(default_factory=dict)
    plays: Mapping[tuple[UUID, UUID], float | None] = field(default_factory=dict)
    approaches: Mapping[tuple[UUID, UUID], float | None] = field(default_factory=dict)


@dataclass(frozen=True)
class BuiltModel:
    """The model description and what the run records about it (REQ-RN-062, 063, 066)."""

    model: sa.ModelDescription
    settings: RunSettings
    marks: tuple[Mark, ...]
    automatic_changes: tuple[str, ...]
    sharp_corners: tuple[SharpCorner, ...]
    #: 360° / sector angle; 1 for full 3D (REQ-RN-005).
    force_scale: float
    step2_start_time: float
    total_travel_mm: float
    interferences_mm: dict[tuple[str, str], float]
    nodes: int
    elements: int
    contact_pairs: int
    units: dict[str, str] = field(default_factory=lambda: dict(UNITS))

    def travel_at(self, time: float) -> float:
        """Travel of the moving parts at simulation ``time``: 0 in step 1 (research R8)."""
        travel = progress_at(
            time,
            step2_start_time=self.step2_start_time,
            total_time=self.model.total_time,
            total_travel_mm=self.total_travel_mm,
        ).travel_mm
        return travel or 0.0


# -- vectors ---------------------------------------------------------------------------------


def _add(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def _sub(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _scale(a: Vec3, s: float) -> Vec3:
    return (a[0] * s, a[1] * s, a[2] * s)


def _dot(a: Vec3, b: Vec3) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a: Vec3, b: Vec3) -> Vec3:
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _clean(a: Vec3) -> Vec3:
    """Round away the last bits, so equal inputs give equal text and -0 becomes 0."""
    return tuple(round(c, 12) + 0.0 for c in a)  # type: ignore[return-value]


class _Frame:
    """Cylindrical coordinates about the mesh's axis: angle 0 is the section half-plane."""

    def __init__(self, axis: Axis) -> None:
        self.origin = axis.origin
        self.a = axis.vector
        self.u0 = axis.radial
        self.w0 = axis.tangential

    def radial(self, theta: float) -> Vec3:
        return _add(_scale(self.u0, math.cos(theta)), _scale(self.w0, math.sin(theta)))

    def point(self, r: float, z: float, theta: float) -> Vec3:
        return _add(self.origin, _add(_scale(self.radial(theta), r), _scale(self.a, z)))

    def rz(self, p: Vec3) -> tuple[float, float]:
        d = _sub(p, self.origin)
        z = _dot(d, self.a)
        radial = _sub(d, _scale(self.a, z))
        return math.sqrt(_dot(radial, radial)), z


# -- deformable parts ------------------------------------------------------------------------


def _positive(kind: str, nodes: Sequence[Vec3], element: tuple[int, ...]) -> tuple[int, ...]:
    """The element with positive volume (spike 2): mirrored node order if needed."""
    p = [nodes[i] for i in element]
    if kind in ("hex8", "penta6"):
        half = len(element) // 2
        bottom = _cross(_sub(p[1], p[0]), _sub(p[half - 1], p[0]))
        if _dot(bottom, _sub(p[half], p[0])) < 0:
            return element[half:] + element[:half]
        return element
    if _dot(_cross(_sub(p[1], p[0]), _sub(p[2], p[0])), _sub(p[3], p[0])) < 0:
        e = list(element)
        e[1], e[2] = e[2], e[1]
        if kind == "tet10":  # mid-edge nodes after swapping corners 1 and 2
            e[4], e[6] = e[6], e[4]
            e[8], e[9] = e[9], e[8]
        return tuple(e)
    return element


def _blocks(mesh: MeshPart) -> tuple[sa.ElementBlock, ...]:
    unknown = set(mesh.elements) - set(_ELEMENT_ORDER)
    if unknown:
        raise ModelRefused(
            "unsupported_element", f"Unsupported element type: {sorted(unknown)[0]}."
        )
    return tuple(
        sa.ElementBlock(kind, tuple(_positive(kind, mesh.nodes, e) for e in mesh.elements[kind]))  # type: ignore[arg-type]
        for kind in _ELEMENT_ORDER
        if mesh.elements.get(kind)
    )


def _boundary_faces(blocks: Sequence[sa.ElementBlock]) -> list[tuple[int, ...]]:
    """Faces that belong to one element only, outward, in element order."""
    count: dict[tuple[int, ...], int] = {}
    faces: list[tuple[int, ...]] = []
    for block in blocks:
        for element in block.connectivity:
            for local in _FACES[block.type]:
                face = tuple(element[i] for i in local)
                corners = tuple(sorted(face[: 4 if len(face) == 4 else 3]))
                count[corners] = count.get(corners, 0) + 1
                faces.append(face)
    return [f for f in faces if count[tuple(sorted(f[: 4 if len(f) == 4 else 3]))] == 1]


# -- the builder -----------------------------------------------------------------------------


class _Builder:
    def __init__(
        self,
        snapshot: SetupSnapshot,
        mesh_info: MeshInfo,
        mesh_parts: Mapping[UUID, MeshPart],
        measurements: GeometryMeasurements,
        settings: RunSettings,
    ) -> None:
        self.snapshot = snapshot
        self.mesh_info = mesh_info
        self.mesh_parts = mesh_parts
        self.m = measurements
        self.settings = settings
        self.sector = mesh_info.kind == "sector"
        if self.sector and not mesh_info.sector_angle_deg:
            raise ModelRefused("mesh_invalid", "The sector mesh has no sector angle.")
        self.alpha = math.radians(mesh_info.sector_angle_deg or 360.0)
        self.frame = _Frame(mesh_info.axis)
        interferences = measurements.interferences if self.sector else {}
        if not self.sector and any(v is not None for v in measurements.interferences.values()):
            raise ModelRefused(
                "overlap_full3d",
                "Parts overlap at the start. An interference fit can only be simulated for a "
                "sector model.",
            )
        self.roles: Roles = assign_roles(snapshot, interferences)
        self.names = {p.part_id: self._unique_name(p) for p in snapshot.parts}
        #: The contact outline of each held-stiff part; None for a part that touches no
        #: deformable part and is left out of the model.
        self.contact_runs = {p.part_id: self._contact_runs(p) for p in self.roles.rigid}
        # REQ-RN-018 first: its reason settles an oblique force on a held part at once.
        self._refuse_forces_without_effect()
        if self.sector:
            self._refuse_across_axis()
        self.marks: list[Mark] = list(self.roles.marks)
        self.changes: list[str] = []
        self.curves: dict[str, sa.LoadCurve] = {}
        self.surface_of: dict[UUID, str] = {}
        self.direction = travel_direction(self.roles.movers, mesh_info.axis)
        self.total_travel = max(
            (math.dist((0, 0, 0), self._movement(p)) for p in self.roles.movers), default=0.0
        )

    def _refuse_across_axis(self) -> None:
        """REQ-RN-017: a sector model can only move and push parts along its axis."""
        axis = self.mesh_info.axis.vector

        def across(v: Vec3) -> float:
            along = _dot(v, axis)
            return math.dist(v, _scale(axis, along))

        for part in self.snapshot.parts:
            m, f = part.movement, part.force
            if m is not None and across((m.dx_mm, m.dy_mm, m.dz_mm)) > ACROSS_AXIS_TOLERANCE:
                raise ModelRefused(
                    "movement_across_axis",
                    f"The movement of {self.names[part.part_id]} is not along the axis. A sector "
                    "model can only move parts along the axis.",
                )
            if f is not None and across((f.fx_n, f.fy_n, f.fz_n)) > ACROSS_AXIS_TOLERANCE:
                raise ModelRefused(
                    "force_across_axis",
                    f"The force on {self.names[part.part_id]} is not along the axis. A sector "
                    "model can only take forces along the axis.",
                )

    def _refuse_forces_without_effect(self) -> None:
        """REQ-RN-018: a force in a direction in which its part is held cannot act.

        A held-stiff part that is left out of the model is skipped: its force is not written,
        and the part is listed in the changes.
        """
        for part in self.snapshot.parts:
            force, fixation = part.force, part.fixation
            if force is None or self._left_out(part):
                continue
            components = (force.fx_n, force.fy_n, force.fz_n)
            if part.movement is not None:
                held, why = (True, True, True), "has a prescribed movement"
            elif fixation is not None:
                held, why = (fixation.x, fixation.y, fixation.z), "is fixed in that direction"
            else:
                continue
            if any(
                h and abs(c) > HELD_FORCE_TOLERANCE for h, c in zip(held, components, strict=True)
            ):
                raise ModelRefused(
                    "force_without_effect",
                    f"The force on {self.names[part.part_id]} cannot act, because the part {why}. "
                    "Remove the force, or release the part in the direction of the force.",
                )

    def _unique_name(self, part: PartSnapshot) -> str:
        same = [p for p in self.snapshot.parts if p.name == part.name]
        return part.name if len(same) == 1 else f"{part.name}_{same.index(part) + 1}"

    @staticmethod
    def _movement(part: PartSnapshot) -> Vec3:
        m = part.movement
        return (0.0, 0.0, 0.0) if m is None else (m.dx_mm, m.dy_mm, m.dz_mm)

    def _curve(self, curve_id: str, points: tuple[tuple[float, float], ...]) -> str:
        self.curves.setdefault(curve_id, sa.LoadCurve(curve_id, points))
        return curve_id

    def _outline(self, part_id: UUID) -> Outline:
        try:
            return self.m.outlines[part_id]
        except KeyError:
            raise ModelRefused("outline_missing", "A part has no section outline.") from None

    @staticmethod
    def _size(outline: Outline) -> float:
        return max(math.dist(p, outline.centroid) for p in outline.points)

    # -- deformable ------------------------------------------------------------------------

    def deformable(
        self, part: PartSnapshot
    ) -> tuple[sa.DeformablePart, list[sa.Surface | sa.SymmetryPlane]]:
        mesh = self.mesh_parts.get(part.part_id)
        if mesh is None:
            raise ModelRefused("mesh_missing", f"Part {part.name} has no mesh.")
        if part.material is None:
            raise ModelRefused("material_missing", f"Part {part.name} has no material.")
        material = sa.Material.from_stored(
            str(part.material.model), part.material.density_kg_m3, part.material.parameters
        )
        blocks = _blocks(mesh)
        name = self.names[part.part_id]
        pid = str(part.part_id)
        deformable = sa.DeformablePart(pid, name, mesh.nodes, blocks, material)
        extras: list[sa.Surface | sa.SymmetryPlane] = []
        faces = _boundary_faces(blocks)
        planes = self.mesh_info.cut_plane_nodes.get(pid, {}) if self.sector else {}
        on_plane: set[tuple[int, ...]] = set()
        for plane, theta, sign in (("plane_0", 0.0, -1.0), ("plane_1", self.alpha, 1.0)):
            ids = tuple(planes.get(plane, ()))
            if not ids:
                if self.sector:
                    raise ModelRefused(
                        "mesh_invalid", f"The mesh of {part.name} has no cut planes."
                    )
                continue
            members = set(ids)
            facets = tuple(f for f in faces if set(f) <= members)
            on_plane.update(facets)
            normal = _clean(_scale(self.frame.radial(theta + math.pi / 2), sign))
            extras.append(sa.SymmetryPlane(f"{name}_{plane}", pid, ids, facets, normal))
        surface = sa.Surface(f"{name}_surface", pid, tuple(f for f in faces if f not in on_plane))
        self.surface_of[part.part_id] = surface.name
        extras.append(surface)
        return deformable, extras

    def core_nodes(self, part: PartSnapshot) -> tuple[int, ...]:
        outline = self._outline(part.part_id)
        half = CORE_SHARE * self._size(outline)
        rc, zc = outline.centroid
        mesh = self.mesh_parts[part.part_id]
        core = []
        for i, p in enumerate(mesh.nodes):
            r, z = self.frame.rz(p)
            if abs(r - rc) <= half and abs(z - zc) <= half:
                core.append(i)
        return tuple(core)

    # -- rigid -----------------------------------------------------------------------------

    def _fit_shift(self, rigid: PartSnapshot) -> float:
        """Signed radial start offset of a seat (positive: towards the axis), or 0."""
        values = [
            self.m.interferences.get((seal, seat))
            for seal, seat in self.roles.seats
            if seat == rigid.part_id
        ]
        found = [v for v in values if v is not None]
        if not found:
            return 0.0
        worst = max(found, key=abs)
        return math.copysign(abs(worst) + FIT_CLEARANCE_MM, worst)

    def _reach(self, rigid: PartSnapshot) -> list[tuple[tuple[float, float], float]]:
        travel = math.dist((0, 0, 0), self._movement(rigid))
        reach = []
        for contact in self.roles.contacts:
            pair = {contact.part_a_id, contact.part_b_id}
            if rigid.part_id not in pair:
                continue
            for other in pair - {rigid.part_id}:
                outline = self._outline(other)
                reach.append((outline.centroid, REACH_SIZES * self._size(outline) + travel))
        return reach

    def _contact_runs(self, part: PartSnapshot) -> list[list[tuple[float, float]]] | None:
        """The parts of a held-stiff part's outline within reach of a contact, or None."""
        reach = self._reach(part)
        if not reach:
            return None
        points = list(self._outline(part.part_id).points)
        if self.settings.corner_radius_mm > 0:
            points = round_corners(points, self.settings.corner_radius_mm, closed=True)
        points = subdivide(points, self.settings.segment_length_mm, closed=True)
        return near_runs(points, reach) or None

    def _left_out(self, part: PartSnapshot) -> bool:
        return part.part_id in self.contact_runs and self.contact_runs[part.part_id] is None

    def rigid(self, part: PartSnapshot) -> tuple[sa.RigidPart, sa.Surface] | None:
        runs = self.contact_runs[part.part_id]
        if runs is None:
            return None
        outline = self._outline(part.part_id)
        shift = self._fit_shift(part)
        offset = _scale(self.frame.radial(self.alpha / 2), -shift)
        if self.sector:
            thetas = [-self.alpha, 0.0, self.alpha, 2 * self.alpha]
        else:
            thetas = [2 * math.pi * k / FULL3D_SEGMENTS for k in range(FULL3D_SEGMENTS + 1)]
        nodes: list[Vec3] = []
        index: dict[tuple[int, int, int], int] = {}

        def node(r: float, z: float, theta: float) -> int:
            if not self.sector and abs(theta - 2 * math.pi) < 1e-12:
                theta = 0.0  # close the ring
            p = _clean(_add(self.frame.point(r, z, theta), offset))
            key = (round(p[0] * 1e7), round(p[1] * 1e7), round(p[2] * 1e7))
            if key not in index:
                index[key] = len(nodes)
                nodes.append(p)
            return index[key]

        facets: list[tuple[int, int, int, int]] = []
        for run in runs:
            for (r0, z0), (r1, z1) in zip(run, run[1:], strict=False):
                n_r, n_z = -(z1 - z0), r1 - r0  # outward of the rigid part (clockwise outline)
                for t0, t1 in zip(thetas, thetas[1:], strict=False):
                    quad = (node(r0, z0, t0), node(r1, z1, t0), node(r1, z1, t1), node(r0, z0, t1))
                    tm = (t0 + t1) / 2
                    want = _add(_scale(self.frame.radial(tm), n_r), _scale(self.frame.a, n_z))
                    p = [nodes[i] for i in quad]
                    have = _cross(_sub(p[1], p[0]), _sub(p[3], p[0]))
                    if _dot(have, want) < 0:
                        quad = (quad[0], quad[3], quad[2], quad[1])
                    facets.append(quad)
        density = part.material.density_kg_m3 if part.material else DEFAULT_DENSITY_KG_M3
        name = self.names[part.part_id]
        rigid = sa.RigidPart(
            part_id=str(part.part_id),
            name=name,
            nodes=tuple(nodes),
            facets=tuple(facets),
            centre_of_mass=_clean(self.frame.point(0.0, outline.centroid[1], 0.0)),
            density_kg_m3=density,
        )
        surface = sa.Surface(f"{name}_surface", rigid.part_id, rigid.facets)
        self.surface_of[part.part_id] = surface.name
        return rigid, surface

    # -- friction --------------------------------------------------------------------------

    def _ramp_end(self, seal: UUID) -> float:
        """Share of step 2 after which friction has its full value (REQ-RN-009)."""
        if self.total_travel <= 0:
            return FRICTION_RAMP_MAX
        approaches = [self.m.approaches.get((mover.part_id, seal)) for mover in self.roles.movers]
        known = [a for a in approaches if a is not None]
        if not known:
            return FRICTION_RAMP_MAX
        share = 0.5 * min(known) / self.total_travel
        return min(FRICTION_RAMP_MAX, max(FRICTION_RAMP_MIN, share))

    # -- build -----------------------------------------------------------------------------

    def build(self) -> BuiltModel:
        roles = self.roles
        settings = self.settings
        deformable_parts: list[sa.DeformablePart] = []
        surfaces: list[sa.Surface] = []
        planes: list[sa.SymmetryPlane] = []
        nodal: list[sa.NodalDisplacement] = []
        springs: list[sa.GroundedSprings] = []
        for part in roles.deformable:
            deformable, extras = self.deformable(part)
            deformable_parts.append(deformable)
            for extra in extras:
                if isinstance(extra, sa.SymmetryPlane):
                    planes.append(extra)
                else:
                    surfaces.append(extra)
        self._seating(nodal, springs)

        rigid_parts, fixations, motions = [], [], []
        for part in roles.rigid:
            built = self.rigid(part)
            if built is None:
                self.changes.append(
                    f"{part.name} is held stiff and touches no deformable part, so it is left out"
                )
                continue
            rigid, surface = built
            rigid_parts.append(rigid)
            surfaces.append(surface)
            fixation = part.fixation
            guided = part.movement is not None
            fixations.append(
                sa.Fixation(
                    rigid.part_id,
                    guided or bool(fixation and fixation.x),
                    guided or bool(fixation and fixation.y),
                    guided or bool(fixation and fixation.z),
                )
            )
            shift = self._fit_shift(part)
            if shift:
                back = _clean(_scale(self.frame.radial(self.alpha / 2), shift))
                fit = self._curve("fit", ((0.0, 0.0), (0.5, 1.0), (2.0, 1.0)))
                motions.append(sa.RigidMotion(f"{rigid.name}_fit", rigid.part_id, back, fit))
            if part.movement is not None:
                movement = self._curve("movement", ((0.0, 0.0), (1.0, 0.0), (2.0, 1.0)))
                motions.append(
                    sa.RigidMotion(
                        f"{rigid.name}_movement",
                        rigid.part_id,
                        _clean(self._movement(part)),
                        movement,
                    )
                )
        modelled = {r.part_id for r in rigid_parts} | {d.part_id for d in deformable_parts}

        forces = []
        force_scale = 360.0 / math.degrees(self.alpha) if self.sector else 1.0
        for part in self.snapshot.parts:
            if part.force is None or str(part.part_id) not in modelled:
                continue
            vector = (part.force.fx_n, part.force.fy_n, part.force.fz_n)
            curve = self._curve("movement", ((0.0, 0.0), (1.0, 0.0), (2.0, 1.0)))
            forces.append(
                sa.Force(
                    f"{self.names[part.part_id]}_force",
                    str(part.part_id),
                    _clean(_scale(vector, 1.0 / force_scale)),
                    curve,
                )
            )

        contacts = []
        for k, contact in enumerate(roles.contacts, 1):
            a, b = contact.part_a_id, contact.part_b_id
            deformable_ids = {p.part_id for p in roles.deformable}
            primary, secondary = (a, b) if a in deformable_ids else (b, a)
            if str(secondary) not in modelled:
                continue
            mu = contact.friction_coefficient
            start = min(mu, settings.initial_friction)
            friction_curve: str | None = None
            if mu > start:
                end = 1.0 + self._ramp_end(primary)
                friction_curve = self._curve(
                    f"friction_{k}", ((0.0, start), (1.0, start), (end, mu), (2.0, mu))
                )
            contacts.append(
                sa.ContactDescription(
                    name=f"contact_{k}",
                    primary=self.surface_of[primary],
                    secondary=self.surface_of[secondary],
                    friction=mu,
                    friction_curve=friction_curve,
                    penalty=settings.contact_penalty,
                    two_pass=settings.two_pass,
                )
            )
        for skipped in roles.skipped_contacts:
            self.changes.append(
                f"the contact between {self.names[skipped.part_a_id]} and "
                f"{self.names[skipped.part_b_id]} joins two held-stiff parts and is left out"
            )

        steps = self._steps()
        self._settings_marks()
        if not self.sector:
            self.marks.insert(0, FULL3D)
            if any(b.type in ("tet4", "tet10") for d in deformable_parts for b in d.elements):
                self.marks.insert(1, TETRAHEDRA)
        reaction = tuple(
            r.part_id
            for r, part in zip(
                rigid_parts, [p for p in roles.rigid if str(p.part_id) in modelled], strict=True
            )
            if part.fixation is not None or part.movement is not None
        )
        gap_surfaces = tuple(self.surface_of[p.part_id] for p in roles.deformable)
        model = sa.ModelDescription(
            title=f"setup {self.snapshot.setup_id}",
            deformable_parts=tuple(deformable_parts),
            rigid_parts=tuple(rigid_parts),
            load_curves=tuple(self.curves.values()),
            steps=steps,
            settings=sa.SolverSettings(
                full_newton=settings.full_newton,
                displacement_tolerance=settings.displacement_tolerance,
                energy_tolerance=settings.energy_tolerance,
                min_residual=settings.min_residual_n,
                cutback=settings.cutback,
            ),
            outputs=sa.OutputRequests.default(reaction, gap_surfaces),
            surfaces=tuple(surfaces),
            symmetry_planes=tuple(planes),
            fixations=tuple(fixations),
            rigid_motions=tuple(motions),
            nodal_displacements=tuple(nodal),
            springs=tuple(springs),
            forces=tuple(forces),
            contacts=tuple(contacts),
        )
        return BuiltModel(
            model=model,
            settings=settings,
            marks=tuple(self.marks),
            automatic_changes=tuple(self.changes),
            sharp_corners=self._sharp_corners(),
            force_scale=force_scale,
            step2_start_time=steps[0].duration,
            total_travel_mm=self.total_travel,
            interferences_mm={
                (str(seal), str(seat)): value
                for seal, seat in roles.seats
                if (value := self.m.interferences.get((seal, seat))) is not None
            },
            nodes=sum(len(p.nodes) for p in deformable_parts)
            + sum(len(r.nodes) for r in rigid_parts)
            + sum(len(s.node_ids) for s in springs),
            elements=sum(len(b.connectivity) for p in deformable_parts for b in p.elements)
            + sum(len(r.facets) for r in rigid_parts),
            contact_pairs=len(contacts),
        )

    def _seating(
        self, nodal: list[sa.NodalDisplacement], springs: list[sa.GroundedSprings]
    ) -> None:
        axis = self.frame.a
        for part in self.roles.deformable:
            core = self.core_nodes(part)
            if not core:
                continue
            name = self.names[part.part_id]
            to_flank = 0.0
            seats = [seat for seal, seat in self.roles.seats if seal == part.part_id]
            plays = [self.m.plays.get((part.part_id, seat)) for seat in seats]
            known = [p for p in plays if p is not None]
            if known and self.roles.movers:
                to_flank = min(known) + FLANK_OVERCLOSURE_MM
                seating = self._curve("seating", ((0.0, 0.0), (0.5, 0.0), (1.0, 1.0), (2.0, 1.0)))
                nodal.append(
                    sa.NodalDisplacement(
                        f"{name}_seating",
                        str(part.part_id),
                        core,
                        _clean(_scale(axis, self.direction * to_flank)),
                        seating,
                        step=1,
                    )
                )
            ground_travel = self.direction * (to_flank + SPRING_PRELOAD_MM) if to_flank else 0.0
            curve = self._curve("seating", ((0.0, 0.0), (0.5, 0.0), (1.0, 1.0), (2.0, 1.0)))
            springs.append(
                sa.GroundedSprings(
                    f"{name}_springs",
                    str(part.part_id),
                    core,
                    _clean(_scale(axis, self.direction * SPRING_LENGTH_MM)),
                    SPRING_STIFFNESS_N_PER_MM,
                    _clean(_scale(axis, ground_travel)),
                    curve,
                )
            )

    def _steps(self) -> tuple[sa.Step, sa.Step]:
        step1 = sa.Step(
            "fit_and_seat", 1.0, STEP1_TIME_STEPS, 1 / STEP1_TIME_STEPS, 1 / STEP1_TIME_STEPS
        )
        if self.total_travel > 0:
            n = max(1, math.ceil(self.total_travel / self.settings.max_step_mm - 1e-9))
        else:
            n = FORCE_ONLY_TIME_STEPS
        return step1, sa.Step("movement", 1.0, n, 1 / n, 1 / n)

    def _settings_marks(self) -> None:
        s = self.settings
        if s.origin is SettingsOrigin.SHARP_CORNER:
            self.changes.append(SHARP_CORNER_CHANGE)
            self.marks.append(SETTINGS_CHANGED)
        elif s.origin is SettingsOrigin.USER:
            self.marks.append(
                Mark(
                    code="settings_changed_by_user",
                    text=(
                        "settings changed by the user, not validated: corner radius "
                        f"{s.corner_radius_mm:g} mm, contact penalty {s.contact_penalty:g}, "
                        f"largest step {s.max_step_mm:g} mm"
                    ),
                )
            )

    def _sharp_corners(self) -> tuple[SharpCorner, ...]:
        found: list[SharpCorner] = []
        for mover in self.roles.movers:
            if mover.part_id not in self.m.outlines:
                continue
            travel = math.dist((0, 0, 0), self._movement(mover))
            for contact in self.roles.contacts:
                pair = {contact.part_a_id, contact.part_b_id}
                if mover.part_id not in pair:
                    continue
                for seal in pair - {mover.part_id}:
                    if seal not in {p.part_id for p in self.roles.deformable}:
                        continue
                    stretch = [
                        self.m.interferences.get((seal, seat))
                        for s, seat in self.roles.seats
                        if s == seal
                    ]
                    offset = max((v for v in stretch if v is not None), default=0.0)
                    found += reachable_corners(
                        str(mover.part_id),
                        self._outline(mover.part_id).points,
                        self._outline(seal).points,
                        seal_offset_mm=offset,
                        travel_mm=travel,
                        direction=self.direction,
                    )
        unique = {(c.part_id, c.r_mm, c.z_mm): c for c in found}
        return tuple(unique[k] for k in sorted(unique))


def build_model(
    snapshot: SetupSnapshot,
    mesh_info: MeshInfo,
    mesh_parts: Mapping[UUID, MeshPart],
    measurements: GeometryMeasurements,
    settings: RunSettings,
) -> BuiltModel:
    """The model of one attempt; raise ``ModelRefused`` if the setup cannot be modelled."""
    return _Builder(snapshot, mesh_info, mesh_parts, measurements, settings).build()
