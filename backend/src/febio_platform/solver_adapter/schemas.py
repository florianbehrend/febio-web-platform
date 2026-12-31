"""The solver-neutral model description (spec 010 research R2, R9a; REQ-BF-054 amended).

The ``simulation`` module builds a :class:`ModelDescription`; the configured adapter writes it
in its own format with ``SolverAdapter.write_model``. Nothing here names a solver: materials
are in the stored form of spec 003 (model name, parameters in MPa, density in kg/m³), and the
adapter converts them (spec 003 research R11).

Units: mm, N, MPa, s. Every value is frozen and every sequence is a tuple, so two descriptions
built from the same inputs compare equal and are written identically (REQ-RN-011).

Node indices are 0-based and local to their part: an element, facet or node set of a part
refers to that part's ``nodes``. The adapter numbers the nodes of the whole model.

Time: the model runs from 0 to the sum of its step durations. Load curves are functions of
that time; a curve's value multiplies the vector or coefficient that refers to it.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Literal, get_args

Vec3 = tuple[float, float, float]
ElementType = Literal["hex8", "penta6", "tet4", "tet10"]
#: Nodes per element type.
ELEMENT_NODES: dict[str, int] = {"hex8": 8, "penta6": 6, "tet4": 4, "tet10": 10}


@dataclass(frozen=True)
class Material:
    """A material in the stored form of spec 003: ``model`` is a ``MaterialModel`` value."""

    model: str
    density_kg_m3: float
    #: ``(name, value)`` pairs sorted by name, for example ``("c10_mpa", 0.39)``.
    parameters: tuple[tuple[str, float], ...]

    @classmethod
    def from_stored(
        cls, model: str, density_kg_m3: float, parameters: Mapping[str, float]
    ) -> Material:
        return cls(
            model=model,
            density_kg_m3=float(density_kg_m3),
            parameters=tuple(sorted((k, float(v)) for k, v in parameters.items())),
        )

    def parameter(self, name: str) -> float:
        for key, value in self.parameters:
            if key == name:
                return value
        raise KeyError(f"material {self.model} has no parameter {name}")


@dataclass(frozen=True)
class ElementBlock:
    """Elements of one type; each element lists its part-local node indices."""

    type: ElementType
    connectivity: tuple[tuple[int, ...], ...]

    def __post_init__(self) -> None:
        if self.type not in get_args(ElementType):
            raise ValueError(f"unknown element type {self.type!r}")
        size = ELEMENT_NODES[self.type]
        if any(len(element) != size for element in self.connectivity):
            raise ValueError(f"every {self.type} element needs {size} nodes")


@dataclass(frozen=True)
class DeformablePart:
    """A deformable solid with its mesh (REQ-RN-003)."""

    part_id: str
    name: str
    nodes: tuple[Vec3, ...]
    elements: tuple[ElementBlock, ...]
    material: Material


@dataclass(frozen=True)
class RigidPart:
    """A rigid body, represented by a surface where deformable parts can reach it (REQ-RN-003).

    ``facets`` are quadrilaterals whose normal (right-hand rule) points away from the body,
    towards the deformable parts. Rotations of a rigid part are always fixed.
    """

    part_id: str
    name: str
    nodes: tuple[Vec3, ...]
    facets: tuple[tuple[int, int, int, int], ...]
    centre_of_mass: Vec3
    density_kg_m3: float


@dataclass(frozen=True)
class Surface:
    """Named facets of one part (tri3, quad4 or tri6 by length), normals pointing outward."""

    name: str
    part_id: str
    facets: tuple[tuple[int, ...], ...]


@dataclass(frozen=True)
class SymmetryPlane:
    """A cut plane of a sector: the nodes on it move only within the plane (REQ-RN-005)."""

    name: str
    part_id: str
    node_ids: tuple[int, ...]
    #: Facets on the plane, for solvers that constrain a plane through a surface.
    facets: tuple[tuple[int, ...], ...]
    #: Unit normal of the plane.
    normal: Vec3


@dataclass(frozen=True)
class LoadCurve:
    """Piecewise linear function of the model time: ``(time, value)`` points, time ascending."""

    curve_id: str
    points: tuple[tuple[float, float], ...]

    def __post_init__(self) -> None:
        times = [t for t, _ in self.points]
        if len(times) < 2 or times != sorted(times):
            raise ValueError(f"load curve {self.curve_id}: needs two or more ascending times")

    def value(self, time: float) -> float:
        """The curve at ``time``, held constant outside its points."""
        points = self.points
        if time <= points[0][0]:
            return points[0][1]
        for (t0, v0), (t1, v1) in zip(points, points[1:], strict=False):
            if time <= t1:
                return v0 if t1 == t0 else v0 + (v1 - v0) * (time - t0) / (t1 - t0)
        return points[-1][1]


@dataclass(frozen=True)
class Fixation:
    """Translations of a rigid part held at zero; ``True`` means fixed."""

    part_id: str
    x: bool
    y: bool
    z: bool


@dataclass(frozen=True)
class RigidMotion:
    """A prescribed translation of a rigid part: ``displacement`` × ``curve`` (mm).

    Only the non-zero components are prescribed; a prescribed component overrides a fixation.
    """

    name: str
    part_id: str
    displacement: Vec3
    curve_id: str


@dataclass(frozen=True)
class NodalDisplacement:
    """A prescribed displacement of nodes of a deformable part: ``displacement`` × ``curve``.

    With ``step`` set (1-based), it applies only during that step and is released after it.
    """

    name: str
    part_id: str
    node_ids: tuple[int, ...]
    displacement: Vec3
    curve_id: str
    step: int | None = None


@dataclass(frozen=True)
class GroundedSprings:
    """Linear springs from nodes of a deformable part to ground points.

    Each ground point sits at its node plus ``ground_offset``; together the springs have the
    stiffness ``total_stiffness_n_per_mm``. Ground points are fixed except along the non-zero
    components of ``ground_displacement``, which they follow × ``curve``. They hold a seal
    that is free along the axis without changing its force noticeably (spike 2).
    """

    name: str
    part_id: str
    node_ids: tuple[int, ...]
    ground_offset: Vec3
    total_stiffness_n_per_mm: float
    ground_displacement: Vec3
    curve_id: str


@dataclass(frozen=True)
class Force:
    """A force on a part (N, in the modelled sector) × ``curve``.

    On a rigid part it acts on the body; on a deformable part it is shared by all its nodes.
    """

    name: str
    part_id: str
    vector: Vec3
    curve_id: str


@dataclass(frozen=True)
class ContactDescription:
    """A frictional contact between two surfaces (REQ-RN-007).

    ``primary`` is the surface of a deformable part. ``friction`` is the coefficient, or, with
    ``friction_curve``, the coefficient is the curve's value.
    """

    name: str
    primary: str
    secondary: str
    friction: float
    friction_curve: str | None
    penalty: float
    two_pass: bool
    search_tolerance: float = 0.01
    search_radius_mm: float = 1.0


@dataclass(frozen=True)
class Step:
    """One analysis step of ``duration``, solved in ``time_steps`` steps of ``step_size``.

    The time stepper may cut a step back (halving) and never takes more than
    ``max_step_size``.
    """

    name: str
    duration: float
    time_steps: int
    step_size: float
    max_step_size: float
    min_step_size: float = 1e-7
    plot_stride: int = 1


@dataclass(frozen=True)
class SolverSettings:
    """How the equations are solved (REQ-RN-010; values of ADR-014, spec 010 research R10)."""

    analysis: Literal["static"] = "static"
    #: A new stiffness matrix every iteration (full Newton) rather than quasi-Newton updates.
    full_newton: bool = True
    displacement_tolerance: float = 0.001
    energy_tolerance: float = 0.01
    #: 0 switches the residual criterion off.
    residual_tolerance: float = 0.0
    line_search_tolerance: float = 0.9
    #: Residual below which an iteration counts as converged (N).
    min_residual: float = 1e-6
    max_reformations: int = 25
    #: Cutbacks per time step before the solver gives up.
    max_retries: int = 20
    optimal_iterations: int = 15
    #: Factor a failed time step is multiplied by.
    cutback: float = 0.5
    symmetric_stiffness: bool = True


@dataclass(frozen=True)
class OutputRequests:
    """What every converged time step writes (REQ-RN-066, research R9a)."""

    node_displacement: bool
    element_stress: bool
    contact_gap: bool
    contact_pressure: bool
    simulation_time: bool
    #: Rigid parts whose reaction force (x, y, z) is written.
    rigid_reaction_forces: tuple[str, ...]
    #: Surfaces whose contact gap is also written to the log, for the largest penetration.
    contact_gap_surfaces: tuple[str, ...] = ()

    @classmethod
    def default(
        cls, rigid_reaction_forces: tuple[str, ...], contact_gap_surfaces: tuple[str, ...] = ()
    ) -> OutputRequests:
        return cls(
            node_displacement=True,
            element_stress=True,
            contact_gap=True,
            contact_pressure=True,
            simulation_time=True,
            rigid_reaction_forces=rigid_reaction_forces,
            contact_gap_surfaces=contact_gap_surfaces,
        )


@dataclass(frozen=True)
class WrittenModel:
    """What ``write_model`` wrote that a reader of the output needs later (REQ-RN-066).

    The file names are the solver's own, so the output can be read again without building
    the model again (spec 012 REQ-RS-009).
    """

    #: ``{part_id: file name}`` of the reaction force file of each part in
    #: ``OutputRequests.rigid_reaction_forces``, relative to the run's output directory.
    reaction_files: dict[str, str]


@dataclass(frozen=True)
class ModelDescription:
    """Everything a solver needs to solve one run (spec 010 research R2)."""

    title: str
    deformable_parts: tuple[DeformablePart, ...]
    rigid_parts: tuple[RigidPart, ...]
    load_curves: tuple[LoadCurve, ...]
    steps: tuple[Step, ...]
    settings: SolverSettings
    outputs: OutputRequests
    surfaces: tuple[Surface, ...] = ()
    symmetry_planes: tuple[SymmetryPlane, ...] = ()
    fixations: tuple[Fixation, ...] = ()
    rigid_motions: tuple[RigidMotion, ...] = ()
    nodal_displacements: tuple[NodalDisplacement, ...] = ()
    springs: tuple[GroundedSprings, ...] = ()
    forces: tuple[Force, ...] = ()
    contacts: tuple[ContactDescription, ...] = ()
    #: Free text for the solver input's header; never geometry.
    notes: tuple[str, ...] = field(default=())

    @property
    def total_time(self) -> float:
        return sum(step.duration for step in self.steps)

    def curve(self, curve_id: str) -> LoadCurve:
        for curve in self.load_curves:
            if curve.curve_id == curve_id:
                return curve
        raise KeyError(f"no load curve {curve_id}")
