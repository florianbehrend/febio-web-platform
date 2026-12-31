"""ModelDescription → FEBio 4 input file (spec 010 research R2, R9a, R14).

Ported from ``spikes/042-mesher-idealisation/build_feb.py`` and written with the standard
library's ``xml.etree.ElementTree``. Equal descriptions give byte-identical files
(REQ-RN-011): every list is written in the description's order, attributes in a fixed order,
and numbers with ``format(value, ".12g")``.

Numbering: nodes of the deformable parts first, then of the rigid parts, then the spring
ground points; elements of the deformable parts first, then the rigid shells. Material ids
follow the part order (deformable, then rigid), and a rigid body is addressed by its material
id. Load curves are numbered in the description's order.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field

from febio_platform.solver_adapter import ModelDescription, SolverError, Vec3
from febio_platform.solver_adapter.internal.febio.materials import febio_material
from febio_platform.solver_adapter.schemas import (
    GroundedSprings,
    NodalDisplacement,
    RigidPart,
    Step,
)

#: The input file in the model directory; ``prepare`` expects exactly one ``.feb`` file.
INPUT_FILE = "model.feb"
#: Log files of the contact gap start with this; ``collect_results`` reads them (research R9).
GAP_FILE_PREFIX = "gap_"
#: Order of the top-level sections (FEBio reads a section after the ones it refers to).
SECTION_ORDER = (
    "Module",
    "Material",
    "Mesh",
    "MeshDomains",
    "Boundary",
    "Loads",
    "Discrete",
    "Constraints",
    "Rigid",
    "Contact",
    "Step",
    "LoadData",
    "Output",
)
#: Shell thickness of a rigid surface; it plays no role for a rigid body (spike 2).
RIGID_SHELL_THICKNESS_MM = 0.1
#: Penalty of a symmetry plane given as a constraint (spike 2).
SYMMETRY_PENALTY = 1e4
#: Stiffness values FEBio wants for a rigid body; they play no role (spike 2).
RIGID_E_MPA = 210000.0
RIGID_V = 0.3
DOFS = ("x", "y", "z")
_FACET_TAGS = {3: "tri3", 4: "quad4", 6: "tri6"}
_ZERO = 1e-12


def _f(value: float) -> str:
    """A number as FEBio reads it; the same value always gives the same text."""
    if value == 0:
        return "0"
    return format(value, ".12g")


def _vec(values: Iterable[float]) -> str:
    return ",".join(_f(v) for v in values)


def _ids(values: Iterable[int]) -> str:
    return ",".join(str(v) for v in values)


def safe_name(name: str) -> str:
    """A name FEBio accepts as an identifier: letters, digits and underscores."""
    cleaned = re.sub(r"[^A-Za-z0-9_]", "_", name).strip("_")
    return cleaned or "part"


def _sub(parent: ET.Element, tag: str, text: str | None = None, **attrs: str) -> ET.Element:
    element = ET.SubElement(parent, tag, attrs)
    if text is not None:
        element.text = text
    return element


def _axis_dof(normal: Vec3) -> int | None:
    """The index of the global axis a unit normal lies along, else ``None``."""
    big = [k for k in range(3) if abs(normal[k]) > 1 - 1e-9]
    small = [k for k in range(3) if abs(normal[k]) < 1e-9]
    return big[0] if len(big) == 1 and len(small) == 2 else None


def bandwidth_order(node_count: int, elements: Iterable[Sequence[int]]) -> list[int]:
    """Local node indices in reverse Cuthill-McKee order, for a small matrix bandwidth.

    FEBio is built without MKL and solves with its Skyline solver, whose work grows with the
    profile of the stiffness matrix; spec 009's meshes list all nodes of one cut plane before
    those of the other, so an element's nodes are far apart. Deterministic: ties go to the
    lower index. Nodes in no element keep their relative order at the end.
    """
    neighbours: list[set[int]] = [set() for _ in range(node_count)]
    for element in elements:
        for a in element:
            neighbours[a].update(element)
    for i, near in enumerate(neighbours):
        near.discard(i)
    order: list[int] = []
    seen = [False] * node_count
    while True:
        rest = [i for i in range(node_count) if not seen[i] and neighbours[i]]
        if not rest:
            break
        start = min(rest, key=lambda i: (len(neighbours[i]), i))
        seen[start] = True
        queue = [start]
        head = 0
        while head < len(queue):
            node = queue[head]
            head += 1
            for nxt in sorted(neighbours[node], key=lambda i: (len(neighbours[i]), i)):
                if not seen[nxt]:
                    seen[nxt] = True
                    queue.append(nxt)
        order += queue
    order.reverse()
    order += [i for i in range(node_count) if not seen[i]]
    return order


@dataclass
class _Numbering:
    """Global 1-based ids of the nodes of each part and of the spring ground points."""

    ids: dict[str, list[int]] = field(default_factory=dict)
    ground: dict[str, list[int]] = field(default_factory=dict)
    nodes: list[Vec3] = field(default_factory=list)

    def add_part(
        self, part_id: str, nodes: Sequence[Vec3], order: Sequence[int] | None = None
    ) -> None:
        """Number a part's nodes; ``order`` lists local indices in the order to write them."""
        if part_id in self.ids:
            raise SolverError(f"part {part_id} appears twice in the model")
        order = list(range(len(nodes))) if order is None else list(order)
        ids = [0] * len(nodes)
        for local in order:
            self.nodes.append(nodes[local])
            ids[local] = len(self.nodes)
        self.ids[part_id] = ids

    def nodes_of(self, part_id: str, local: Iterable[int]) -> list[int]:
        try:
            ids = self.ids[part_id]
        except KeyError:
            raise SolverError(f"unknown part {part_id}") from None
        return [ids[i] for i in local]


class _SafeNames:
    """FEBio identifiers for the description's names: each name gets its own, even where two
    names differ only in characters FEBio does not accept ("O-Ring", "O Ring"). Numbered in
    the order the writer first meets them, so equal descriptions give equal files."""

    def __init__(self) -> None:
        self._by_name: dict[str, str] = {}
        self._used: set[str] = set()

    def __call__(self, name: str) -> str:
        if name not in self._by_name:
            base = safe_name(name)
            candidate, k = base, 2
            while candidate in self._used:
                candidate, k = f"{base}_{k}", k + 1
            self._used.add(candidate)
            self._by_name[name] = candidate
        return self._by_name[name]


class _Writer:
    def __init__(self, model: ModelDescription) -> None:
        self.model = model
        self.root = ET.Element("febio_spec", {"version": "4.0"})
        self.numbering = _Numbering()
        self.curve_ids = {c.curve_id: i for i, c in enumerate(model.load_curves, 1)}
        if len(self.curve_ids) != len(model.load_curves):
            raise SolverError("two load curves share an id")
        parts = [p.part_id for p in model.deformable_parts] + [p.part_id for p in model.rigid_parts]
        self.material_ids = {part_id: i for i, part_id in enumerate(parts, 1)}
        self.safe = _SafeNames()
        self.names: dict[str, str] = {}
        all_parts = [(p.part_id, p.name) for p in model.deformable_parts] + [
            (p.part_id, p.name) for p in model.rigid_parts
        ]
        if len({name for _, name in all_parts}) != len(all_parts):
            raise SolverError("two parts have the same name")
        for part_id, name in all_parts:
            self.names[part_id] = self.safe(name)
        self.rigid_ids = {p.part_id for p in model.rigid_parts}
        #: ``{part_id: file name}`` of the reaction force files, filled by ``output``.
        self.reaction_files: dict[str, str] = {}
        self.sections: dict[str, ET.Element] = {}

    # -- helpers -------------------------------------------------------------------------

    def section(self, tag: str) -> ET.Element:
        if tag not in self.sections:
            self.sections[tag] = ET.Element(tag)
        return self.sections[tag]

    def lc(self, curve_id: str) -> str:
        try:
            return str(self.curve_ids[curve_id])
        except KeyError:
            raise SolverError(f"unknown load curve {curve_id}") from None

    def value(self, parent: ET.Element, tag: str, curve_id: str, value: float) -> None:
        _sub(parent, tag, _f(value), lc=self.lc(curve_id))

    # -- sections ------------------------------------------------------------------------

    def write(self) -> bytes:
        _sub(self.root, "Module", type="solid")
        self.materials()
        self.mesh()
        self.symmetry()
        self.boundary()
        self.forces()
        self.discrete()
        self.rigid()
        self.contacts()
        self.steps()
        self.load_data()
        self.output()
        for tag in SECTION_ORDER[1:]:
            if tag in self.sections and len(self.sections[tag]):
                self.root.append(self.sections[tag])
        ET.indent(self.root, space="\t")
        text: bytes = ET.tostring(self.root, encoding="utf-8", xml_declaration=True)
        return text + b"\n"

    def materials(self) -> None:
        section = self.section("Material")
        for part in self.model.deformable_parts:
            converted = febio_material(part.material)
            element = _sub(
                section,
                "material",
                id=str(self.material_ids[part.part_id]),
                name=self.names[part.part_id],
                type=converted.type,
            )
            for name, value in converted.parameters:
                _sub(element, name, _f(value))
        for rigid in self.model.rigid_parts:
            element = _sub(
                section,
                "material",
                id=str(self.material_ids[rigid.part_id]),
                name=self.names[rigid.part_id],
                type="rigid body",
            )
            _sub(element, "density", _f(rigid.density_kg_m3 * 1e-12))
            _sub(element, "E", _f(RIGID_E_MPA))
            _sub(element, "v", _f(RIGID_V))
            _sub(element, "center_of_mass", _vec(rigid.centre_of_mass))

    def mesh(self) -> None:
        model = self.model
        numbering = self.numbering
        for part in model.deformable_parts:
            all_elements = [e for block in part.elements for e in block.connectivity]
            numbering.add_part(
                part.part_id, part.nodes, bandwidth_order(len(part.nodes), all_elements)
            )
        for rigid in model.rigid_parts:
            numbering.add_part(rigid.part_id, rigid.nodes)
        for springs in model.springs:
            ground = []
            for local in springs.node_ids:
                x = model_node(model, springs.part_id, local)
                numbering.nodes.append(
                    (
                        x[0] + springs.ground_offset[0],
                        x[1] + springs.ground_offset[1],
                        x[2] + springs.ground_offset[2],
                    )
                )
                ground.append(len(numbering.nodes))
            numbering.ground[springs.name] = ground

        mesh = self.section("Mesh")
        nodes = _sub(mesh, "Nodes", name="all")
        for i, point in enumerate(numbering.nodes, 1):
            _sub(nodes, "node", _vec(point), id=str(i))
        eid = 0
        domains = self.section("MeshDomains")
        for part in model.deformable_parts:
            for block in part.elements:
                name = f"{self.names[part.part_id]}_{block.type}"
                elements = _sub(mesh, "Elements", type=block.type, name=name)
                for connectivity in block.connectivity:
                    eid += 1
                    _sub(
                        elements,
                        "elem",
                        _ids(numbering.nodes_of(part.part_id, connectivity)),
                        id=str(eid),
                    )
                _sub(domains, "SolidDomain", name=name, mat=self.names[part.part_id])
        for rigid in model.rigid_parts:
            name = self.names[rigid.part_id]
            elements = _sub(mesh, "Elements", type="quad4", name=name)
            for facet in rigid.facets:
                eid += 1
                _sub(elements, "elem", _ids(numbering.nodes_of(rigid.part_id, facet)), id=str(eid))
            shell = _sub(domains, "ShellDomain", name=name, mat=name)
            _sub(shell, "shell_thickness", _f(RIGID_SHELL_THICKNESS_MM))
        self.node_sets(mesh)
        for springs in model.springs:
            discrete = _sub(mesh, "DiscreteSet", name=self.safe(springs.name))
            nodes_from = numbering.nodes_of(springs.part_id, springs.node_ids)
            for a, b in zip(nodes_from, numbering.ground[springs.name], strict=True):
                _sub(discrete, "delem", f"{a},{b}")
        surfaces = list(model.surfaces) + [
            plane for plane in model.symmetry_planes if _axis_dof(plane.normal) is None
        ]
        seen: set[str] = set()
        for surface in surfaces:
            name = self.safe(surface.name)
            if name in seen:
                raise SolverError(f"two surfaces are named {surface.name}")
            seen.add(name)
            element = _sub(mesh, "Surface", name=name)
            for k, face in enumerate(surface.facets, 1):
                tag = _FACET_TAGS.get(len(face))
                if tag is None:
                    raise SolverError(f"surface {surface.name}: a facet has {len(face)} nodes")
                _sub(element, tag, _ids(numbering.nodes_of(surface.part_id, face)), id=str(k))
        for contact in model.contacts:
            for surface_name in (contact.primary, contact.secondary):
                if self.safe(surface_name) not in seen:
                    raise SolverError(f"contact {contact.name}: unknown surface {surface_name}")
            pair = _sub(mesh, "SurfacePair", name=self.safe(contact.name))
            _sub(pair, "primary", self.safe(contact.primary))
            _sub(pair, "secondary", self.safe(contact.secondary))

    def node_sets(self, mesh: ET.Element) -> None:
        model = self.model
        numbering = self.numbering
        sets: list[tuple[str, list[int]]] = []
        for plane in model.symmetry_planes:
            if _axis_dof(plane.normal) is not None:
                sets.append((plane.name, numbering.nodes_of(plane.part_id, plane.node_ids)))
        for nodal in model.nodal_displacements:
            sets.append((nodal.name, numbering.nodes_of(nodal.part_id, nodal.node_ids)))
        for springs in model.springs:
            sets.append((f"{springs.name}_ground", numbering.ground[springs.name]))
        for force in model.forces:
            if force.part_id not in self.rigid_ids:
                part = next(p for p in model.deformable_parts if p.part_id == force.part_id)
                sets.append(
                    (
                        f"{force.name}_nodes",
                        numbering.nodes_of(part.part_id, range(len(part.nodes))),
                    )
                )
        for name, ids in sets:
            _sub(mesh, "NodeSet", _ids(ids), name=self.safe(name))

    def symmetry(self) -> None:
        for plane in self.model.symmetry_planes:
            dof = _axis_dof(plane.normal)
            if dof is not None:
                bc = _sub(
                    self.section("Boundary"),
                    "bc",
                    name=self.safe(plane.name),
                    node_set=self.safe(plane.name),
                    type="zero displacement",
                )
                for k, axis in enumerate(DOFS):
                    _sub(bc, f"{axis}_dof", "1" if k == dof else "0")
            else:
                constraint = _sub(
                    self.section("Constraints"),
                    "constraint",
                    name=self.safe(plane.name),
                    type="symmetry plane",
                    surface=self.safe(plane.name),
                )
                _sub(constraint, "laugon", "0")
                _sub(constraint, "penalty", _f(SYMMETRY_PENALTY))

    def prescribed(self, parent: ET.Element, nodal: NodalDisplacement) -> None:
        for k, axis in enumerate(DOFS):
            if abs(nodal.displacement[k]) <= _ZERO:
                continue
            bc = _sub(
                parent,
                "bc",
                name=f"{self.safe(nodal.name)}_{axis}",
                node_set=self.safe(nodal.name),
                type="prescribed displacement",
            )
            _sub(bc, "dof", axis)
            self.value(bc, "value", nodal.curve_id, nodal.displacement[k])
            _sub(bc, "relative", "0")

    def boundary(self) -> None:
        boundary = self.section("Boundary")
        for nodal in self.model.nodal_displacements:
            if nodal.step is None:
                self.prescribed(boundary, nodal)
            elif not 1 <= nodal.step <= len(self.model.steps):
                raise SolverError(f"{nodal.name}: there is no step {nodal.step}")
        for springs in self.model.springs:
            self.ground(boundary, springs)

    def ground(self, boundary: ET.Element, springs: GroundedSprings) -> None:
        name = self.safe(f"{springs.name}_ground")
        moving = [abs(c) > _ZERO for c in springs.ground_displacement]
        if not all(moving):
            bc = _sub(boundary, "bc", name=f"{name}_fixed", node_set=name, type="zero displacement")
            for k, axis in enumerate(DOFS):
                _sub(bc, f"{axis}_dof", "0" if moving[k] else "1")
        for k, axis in enumerate(DOFS):
            if moving[k]:
                bc = _sub(
                    boundary,
                    "bc",
                    name=f"{name}_{axis}",
                    node_set=name,
                    type="prescribed displacement",
                )
                _sub(bc, "dof", axis)
                self.value(bc, "value", springs.curve_id, springs.ground_displacement[k])
                _sub(bc, "relative", "0")

    def forces(self) -> None:
        for force in self.model.forces:
            if force.part_id in self.rigid_ids:
                continue  # written in Rigid
            load = _sub(
                self.section("Loads"),
                "nodal_load",
                name=self.safe(force.name),
                type="nodal_force",
                node_set=self.safe(f"{force.name}_nodes"),
            )
            part = next(p for p in self.model.deformable_parts if p.part_id == force.part_id)
            share = 1.0 / len(part.nodes)
            _sub(load, "relative", "0")
            _sub(load, "value", _vec(c * share for c in force.vector), lc=self.lc(force.curve_id))
            _sub(load, "shell_bottom", "0")

    def discrete(self) -> None:
        for k, springs in enumerate(self.model.springs, 1):
            material = _sub(
                self.section("Discrete"),
                "discrete_material",
                id=str(k),
                name=self.safe(springs.name),
                type="linear spring",
            )
            _sub(material, "E", _f(springs.total_stiffness_n_per_mm / len(springs.node_ids)))
        for k, springs in enumerate(self.model.springs, 1):
            _sub(
                self.section("Discrete"),
                "discrete",
                dmat=str(k),
                discrete_set=self.safe(springs.name),
            )

    def rigid(self) -> None:
        model = self.model
        section = self.section("Rigid")
        for part_id in self.rigid_ids - set(self.material_ids):
            raise SolverError(f"unknown rigid part {part_id}")
        prescribed: dict[str, list[bool]] = {p.part_id: [False] * 3 for p in model.rigid_parts}
        for motion in model.rigid_motions:
            if motion.part_id not in prescribed:
                raise SolverError(f"{motion.name}: {motion.part_id} is not a rigid part")
            for k in range(3):
                if abs(motion.displacement[k]) > _ZERO:
                    if prescribed[motion.part_id][k]:
                        raise SolverError(
                            f"rigid part {motion.part_id}: two motions prescribe {DOFS[k]}"
                        )
                    prescribed[motion.part_id][k] = True
        fixed: dict[str, list[bool]] = {p.part_id: [False] * 3 for p in model.rigid_parts}
        for fixation in model.fixations:
            if fixation.part_id not in fixed:
                raise SolverError(f"fixation of {fixation.part_id}: not a rigid part")
            for k, value in enumerate((fixation.x, fixation.y, fixation.z)):
                fixed[fixation.part_id][k] = fixed[fixation.part_id][k] or value
        for rigid in model.rigid_parts:
            self.rigid_fixed(section, rigid, fixed[rigid.part_id], prescribed[rigid.part_id])
        for motion in model.rigid_motions:
            for k, axis in enumerate(DOFS):
                if abs(motion.displacement[k]) <= _ZERO:
                    continue
                bc = _sub(
                    section,
                    "rigid_bc",
                    name=f"{self.safe(motion.name)}_{axis}",
                    type="rigid_displacement",
                )
                _sub(bc, "rb", str(self.material_ids[motion.part_id]))
                _sub(bc, "dof", axis)
                self.value(bc, "value", motion.curve_id, motion.displacement[k])
                _sub(bc, "relative", "0")
        for force in model.forces:
            if force.part_id not in self.rigid_ids:
                continue
            for k, axis in enumerate(DOFS):
                if abs(force.vector[k]) <= _ZERO:
                    continue
                load = _sub(
                    section,
                    "rigid_load",
                    name=f"{self.safe(force.name)}_{axis}",
                    type="rigid_force",
                )
                _sub(load, "rb", str(self.material_ids[force.part_id]))
                _sub(load, "dof", f"R{axis}")
                self.value(load, "value", force.curve_id, force.vector[k])
                _sub(load, "load_type", "0")
                _sub(load, "relative", "0")

    def rigid_fixed(
        self, section: ET.Element, rigid: RigidPart, fixed: list[bool], prescribed: list[bool]
    ) -> None:
        bc = _sub(
            section, "rigid_bc", name=f"{self.names[rigid.part_id]}_fixed", type="rigid_fixed"
        )
        _sub(bc, "rb", str(self.material_ids[rigid.part_id]))
        for k, axis in enumerate(("Rx", "Ry", "Rz")):
            _sub(bc, f"{axis}_dof", "1" if fixed[k] and not prescribed[k] else "0")
        for axis in ("Ru", "Rv", "Rw"):
            _sub(bc, f"{axis}_dof", "1")

    def contacts(self) -> None:
        for contact in self.model.contacts:
            element = _sub(
                self.section("Contact"),
                "contact",
                name=self.safe(contact.name),
                type="sliding-elastic",
                surface_pair=self.safe(contact.name),
            )
            _sub(element, "laugon", "0")
            _sub(element, "penalty", _f(contact.penalty))
            _sub(element, "auto_penalty", "0")
            _sub(element, "two_pass", "1" if contact.two_pass else "0")
            _sub(
                element,
                "symmetric_stiffness",
                "1" if self.model.settings.symmetric_stiffness else "0",
            )
            _sub(element, "search_tol", _f(contact.search_tolerance))
            _sub(element, "search_radius", _f(contact.search_radius_mm))
            if contact.friction_curve is None:
                _sub(element, "fric_coeff", _f(contact.friction))
            else:
                self.value(element, "fric_coeff", contact.friction_curve, 1.0)

    def control(self, parent: ET.Element, step: Step) -> None:
        s = self.model.settings
        control = _sub(parent, "Control")
        _sub(control, "analysis", s.analysis.upper())
        _sub(control, "time_steps", str(step.time_steps))
        _sub(control, "step_size", _f(step.step_size))
        _sub(control, "plot_stride", str(step.plot_stride))
        solver = _sub(control, "solver", type="solid")
        _sub(
            solver,
            "symmetric_stiffness",
            "symmetric" if s.symmetric_stiffness else "non-symmetric",
        )
        _sub(solver, "max_refs", str(s.max_reformations))
        _sub(solver, "diverge_reform", "1")
        _sub(solver, "dtol", _f(s.displacement_tolerance))
        _sub(solver, "etol", _f(s.energy_tolerance))
        _sub(solver, "rtol", _f(s.residual_tolerance))
        _sub(solver, "lstol", _f(s.line_search_tolerance))
        _sub(solver, "min_residual", _f(s.min_residual))
        quasi_newton = _sub(solver, "qn_method", type="BFGS")
        _sub(quasi_newton, "max_ups", "0" if s.full_newton else "10")
        stepper = _sub(control, "time_stepper", type="default")
        _sub(stepper, "max_retries", str(s.max_retries))
        _sub(stepper, "opt_iter", str(s.optimal_iterations))
        _sub(stepper, "dtmin", _f(step.min_step_size))
        _sub(stepper, "dtmax", _f(step.max_step_size))
        _sub(stepper, "aggressiveness", "1")
        _sub(stepper, "cutback", _f(s.cutback))

    def steps(self) -> None:
        section = self.section("Step")
        for k, step in enumerate(self.model.steps, 1):
            element = _sub(section, "step", id=str(k), name=self.safe(step.name))
            self.control(element, step)
            local = [n for n in self.model.nodal_displacements if n.step == k]
            boundary = ET.Element("Boundary")
            for nodal in local:
                self.prescribed(boundary, nodal)
            if len(boundary):
                element.append(boundary)

    def load_data(self) -> None:
        section = self.section("LoadData")
        for curve in self.model.load_curves:
            controller = _sub(
                section, "load_controller", id=self.lc(curve.curve_id), type="loadcurve"
            )
            _sub(controller, "interpolate", "LINEAR")
            points = _sub(controller, "points")
            for t, v in curve.points:
                _sub(points, "pt", f"{_f(t)},{_f(v)}")

    def output(self) -> None:
        outputs = self.model.outputs
        section = self.section("Output")
        plot = _sub(section, "plotfile", type="febio")
        for wanted, name in (
            (outputs.node_displacement, "displacement"),
            (outputs.element_stress, "stress"),
            (outputs.contact_gap, "contact gap"),
            (outputs.contact_pressure, "contact pressure"),
        ):
            if wanted:
                _sub(plot, "var", type=name)
        logfile = _sub(section, "logfile")
        for part_id in outputs.rigid_reaction_forces:
            if part_id not in self.rigid_ids:
                raise SolverError(f"reaction force of {part_id}: not a rigid part")
            file = f"rigid_{self.names[part_id]}.txt"
            self.reaction_files[part_id] = file
            _sub(
                logfile,
                "rigid_body_data",
                str(self.material_ids[part_id]),
                data="Fx;Fy;Fz",
                file=file,
                delim=",",
            )
        for surface in outputs.contact_gap_surfaces:
            _sub(
                logfile,
                "face_data",
                data="contact gap",
                file=f"{GAP_FILE_PREFIX}{self.safe(surface)}.txt",
                delim=",",
                surface=self.safe(surface),
            )


def model_node(model: ModelDescription, part_id: str, local: int) -> Vec3:
    for part in model.deformable_parts:
        if part.part_id == part_id:
            return part.nodes[local]
    raise SolverError(f"springs on {part_id}: not a deformable part")


def write_feb(model: ModelDescription) -> tuple[bytes, dict[str, str]]:
    """The FEBio 4 input for ``model`` and ``{part_id: file name}`` of its reaction force
    files (REQ-RN-066); raise ``SolverError`` if it cannot be written."""
    feb = _Writer(model)
    return feb.write(), feb.reaction_files


def feb_bytes(model: ModelDescription) -> bytes:
    """The FEBio 4 input for ``model``; raise ``SolverError`` if it cannot be written."""
    return write_feb(model)[0]
