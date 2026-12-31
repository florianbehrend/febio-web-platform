"""ModelDescription → FEBio 4 input (spec 010 research R2, R9a, R14; REQ-RN-011, REQ-RN-066)."""

import dataclasses
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from febio_platform import solver_adapter as sa
from febio_platform.core.config import Settings
from febio_platform.solver_adapter.internal.febio import writer
from tests.unit.solver_adapter.models import CUBE_NODES, contact_model


def _root(model: sa.ModelDescription | None = None) -> ET.Element:
    # our own writer's output, not untrusted input
    return ET.fromstring(writer.feb_bytes(model or contact_model()))  # noqa: S314


def test_req_rn_011_feb_identical_twice(tmp_path: Path) -> None:
    """REQ-RN-011: the same description gives byte-identical files."""
    adapter = sa.FebioSolverAdapter(Settings())  # type: ignore[call-arg]
    adapter.write_model(contact_model(), tmp_path / "a")
    adapter.write_model(contact_model(), tmp_path / "b")
    first = (tmp_path / "a" / writer.INPUT_FILE).read_bytes()
    assert first == (tmp_path / "b" / writer.INPUT_FILE).read_bytes()
    assert first == writer.feb_bytes(contact_model())
    # prepare() finds the written input and reads its total time
    solver_input = adapter.prepare(tmp_path / "a", {})
    assert solver_input.input_file == tmp_path / "a" / writer.INPUT_FILE
    assert solver_input.total_time == pytest.approx(2.0)


def test_req_rn_001_feb_is_valid_xml_for_febio_4() -> None:
    root = _root()
    assert root.tag == "febio_spec"
    assert root.get("version") == "4.0"
    sections = [child.tag for child in root]
    assert sections == [s for s in writer.SECTION_ORDER if s in sections]
    assert {"Module", "Material", "Mesh", "MeshDomains", "Step", "LoadData", "Output"} <= set(
        sections
    )
    assert root.find("Module").get("type") == "solid"  # type: ignore[union-attr]


def test_req_rn_066_feb_output_section() -> None:
    """REQ-RN-066: plot variables and the rigid body reaction force of fixed or moved parts."""
    root = _root()
    plot = [v.get("type") for v in root.iterfind("Output/plotfile/var")]
    assert plot == ["displacement", "stress", "contact gap", "contact pressure"]
    rigid = root.findall("Output/logfile/rigid_body_data")
    assert [r.get("data") for r in rigid] == ["Fx;Fy;Fz"]
    plate_material = root.find("Material/material[@name='Plate']")
    assert plate_material is not None
    assert rigid[0].text == plate_material.get("id")
    gap = root.findall("Output/logfile/face_data")
    assert [(g.get("data"), g.get("surface")) for g in gap] == [("contact gap", "block_top")]


def test_req_rn_066_write_model_returns_reaction_files(tmp_path: Path) -> None:
    """REQ-RN-066: ``write_model`` names the reaction force file of each requested rigid part,
    so the output can be read again without building the model again (spec 012 REQ-RS-009)."""
    adapter = sa.FebioSolverAdapter(Settings())  # type: ignore[call-arg]
    written = adapter.write_model(contact_model(), tmp_path / "a")
    assert written.reaction_files == {"plate": "rigid_Plate.txt"}
    files = [r.get("file") for r in _root().iterfind("Output/logfile/rigid_body_data")]
    assert files == ["rigid_Plate.txt"]


def test_req_rn_066_reaction_files_after_a_name_clash(tmp_path: Path) -> None:
    """REQ-RN-066: names that differ only in characters FEBio does not accept ("O-Ring" and
    "O Ring") get their own file, and ``write_model`` returns the name actually written."""
    model = contact_model()
    block = dataclasses.replace(model.deformable_parts[0], name="O-Ring")
    plate = dataclasses.replace(model.rigid_parts[0], name="O Ring")
    model = dataclasses.replace(model, deformable_parts=(block,), rigid_parts=(plate,))
    adapter = sa.FebioSolverAdapter(Settings())  # type: ignore[call-arg]
    written = adapter.write_model(model, tmp_path / "a")
    assert written.reaction_files == {"plate": "rigid_O_Ring_2.txt"}
    files = [r.get("file") for r in _root(model).iterfind("Output/logfile/rigid_body_data")]
    assert files == ["rigid_O_Ring_2.txt"]


def test_req_rn_003_feb_nodes_elements_and_numbering() -> None:
    root = _root()
    nodes = root.findall("Mesh/Nodes/node")
    assert [n.get("id") for n in nodes] == [str(i) for i in range(1, 8 + 4 + 2 + 1)]
    # block nodes first (in bandwidth order), then the plate, then the spring ground points
    at = {n.get("id"): tuple(float(c) for c in (n.text or "").split(",")) for n in nodes}
    assert sorted(at[str(i)] for i in range(1, 9)) == sorted(CUBE_NODES)
    assert nodes[8].text == "-1,1,-1"
    assert nodes[12].text == "0,-5,0"
    [hexes] = root.findall("Mesh/Elements[@type='hex8']")
    [hexa] = [e.text for e in hexes]
    # the element still joins the cube's corners in the order of the description
    assert [at[i] for i in (hexa or "").split(",")] == list(CUBE_NODES)
    [shell] = root.findall("Mesh/Elements[@type='quad4']")
    assert [e.text for e in shell] == ["9,12,11,10"]
    surface = root.find("Mesh/Surface[@name='plate_surface']")
    assert surface is not None
    assert [f.text for f in surface] == ["9,12,11,10"]


def test_req_rn_006_feb_rigid_body_constraints() -> None:
    """Prescribed components override the fixation; rotations are always fixed."""
    root = _root()
    rigid = {bc.get("name"): bc for bc in root.iterfind("Rigid/rigid_bc")}
    fixed = rigid["Plate_fixed"]
    assert fixed.get("type") == "rigid_fixed"
    dofs = {child.tag: child.text for child in fixed if child.tag.endswith("_dof")}
    # x (travel) and y (press) are prescribed, z stays fixed
    assert dofs == {
        "Rx_dof": "0",
        "Ry_dof": "0",
        "Rz_dof": "1",
        "Ru_dof": "1",
        "Rv_dof": "1",
        "Rw_dof": "1",
    }
    travel = rigid["plate_travel_x"]
    assert travel.get("type") == "rigid_displacement"
    assert travel.findtext("dof") == "x"
    assert travel.findtext("value") == "0.5"
    loads = root.findall("Rigid/rigid_load")
    assert [(r.get("type"), r.findtext("dof"), r.findtext("value")) for r in loads] == [
        ("rigid_force", "Rz", "0.1")
    ]


def test_req_rn_005_feb_symmetry_planes() -> None:
    """A plane normal to a global axis fixes that dof; any other plane is a constraint."""
    root = _root()
    bc = root.find("Boundary/bc[@name='block_z0']")
    assert bc is not None
    assert bc.get("type") == "zero displacement"
    assert (bc.findtext("x_dof"), bc.findtext("y_dof"), bc.findtext("z_dof")) == ("0", "0", "1")
    constraint = root.find("Constraints/constraint[@name='block_tilted']")
    assert constraint is not None
    assert constraint.get("type") == "symmetry plane"
    assert constraint.get("surface") == "block_tilted"


def test_req_rn_007_feb_contact_with_friction_curve() -> None:
    root = _root()
    [contact] = root.findall("Contact/contact")
    assert contact.get("type") == "sliding-elastic"
    assert contact.get("surface_pair") == "block_plate"
    assert contact.findtext("penalty") == "500"
    assert contact.findtext("two_pass") == "0"
    friction = contact.find("fric_coeff")
    assert friction is not None
    assert friction.text == "1"
    curve_ids = {lc.get("id") for lc in root.iterfind("LoadData/load_controller")}
    assert friction.get("lc") in curve_ids
    constant = _root(contact_model(friction_curve=False)).find("Contact/contact/fric_coeff")
    assert constant is not None
    assert constant.text == "0.05"
    assert constant.get("lc") is None


def test_req_rn_009_feb_steps_controls_and_step_boundary() -> None:
    root = _root()
    steps = root.findall("Step/step")
    assert [s.get("name") for s in steps] == ["fit_and_seat", "movement"]
    control = steps[1].find("Control")
    assert control is not None
    assert control.findtext("analysis") == "STATIC"
    assert control.findtext("time_steps") == "10"
    assert control.findtext("step_size") == "0.1"
    assert control.findtext("solver/dtol") == "0.001"
    assert control.findtext("solver/etol") == "0.01"
    assert control.findtext("solver/min_residual") == "1e-06"
    # full Newton: no quasi-Newton updates
    assert control.findtext("solver/qn_method/max_ups") == "0"
    assert control.findtext("time_stepper/dtmax") == "0.1"
    assert control.findtext("time_stepper/cutback") == "0.5"
    # the seating displacement belongs to step 1 only; its zero components are not written
    assert steps[0].findall("Boundary/bc") == []
    model = contact_model()
    seat = dataclasses.replace(model.nodal_displacements[0], displacement=(0.0, -0.3, 0.0))
    steps = _root(dataclasses.replace(model, nodal_displacements=(seat,))).findall("Step/step")
    [bc] = steps[0].findall("Boundary/bc")
    assert (bc.get("type"), bc.findtext("dof"), bc.findtext("value")) == (
        "prescribed displacement",
        "y",
        "-0.3",
    )
    assert steps[1].findall("Boundary/bc") == []


def test_req_rn_009_feb_springs() -> None:
    root = _root()
    springs = root.findall("Mesh/DiscreteSet/delem")
    at = {n.get("id"): n.text for n in root.iterfind("Mesh/Nodes/node")}
    pairs = [(at[a], at[b]) for a, b in ((s.text or "").split(",") for s in springs)]
    # from the block's nodes 0 and 1 to ground points 5 mm below them
    assert pairs == [("0,0,0", "0,-5,0"), ("1,0,0", "1,-5,0")]
    material = root.find("Discrete/discrete_material")
    assert material is not None
    assert material.get("type") == "linear spring"
    assert material.findtext("E") == "0.0015"
    ground = {
        bc.get("type"): bc for bc in root.iterfind("Boundary/bc") if "ground" in bc.get("name", "")
    }
    zero = ground["zero displacement"]
    assert (zero.findtext("x_dof"), zero.findtext("y_dof"), zero.findtext("z_dof")) == (
        "1",
        "0",
        "1",
    )
    assert ground["prescribed displacement"].findtext("dof") == "y"


def test_req_rn_002_feb_material_and_domains() -> None:
    root = _root()
    block = root.find("Material/material[@name='Block']")
    assert block is not None
    assert block.get("type") == "Yeoh"
    assert block.findtext("c2") == "-0.0048"
    plate = root.find("Material/material[@name='Plate']")
    assert plate is not None
    assert plate.get("type") == "rigid body"
    assert plate.findtext("center_of_mass") == "0.5,1.5,0.5"
    domains = [(d.tag, d.get("name"), d.get("mat")) for d in root.find("MeshDomains")]  # type: ignore[union-attr]
    assert domains == [("SolidDomain", "Block_hex8", "Block"), ("ShellDomain", "Plate", "Plate")]


def test_req_rn_006_feb_refuses_two_motions_on_one_dof() -> None:
    model = contact_model()
    twice = sa.RigidMotion("again", "plate", (0.1, 0.0, 0.0), "press")
    with pytest.raises(sa.SolverError, match="plate"):
        writer.feb_bytes(dataclasses.replace(model, rigid_motions=(*model.rigid_motions, twice)))


def _bandwidth(root: ET.Element) -> int:
    width = 0
    for elements in root.iterfind("Mesh/Elements"):
        if elements.get("type") == "quad4":
            continue
        for e in elements:
            ids = [int(i) for i in (e.text or "").split(",")]
            width = max(width, max(ids) - min(ids))
    return width


def test_req_rn_001_feb_numbers_nodes_for_a_small_bandwidth() -> None:
    """FEBio's Skyline solver works on the profile of the matrix: nodes are renumbered
    (reverse Cuthill-McKee) so that an element's nodes have close ids, as spec 009's layout
    (all nodes of one cut plane, then all of the other) is not."""
    n = 40  # a strip of 39 hex8 in a row, laid out like a revolved section
    bottom = [(float(i), 0.0, 0.0) for i in range(n)] + [(float(i), 1.0, 0.0) for i in range(n)]
    top = [(x, y, 1.0) for x, y, _ in bottom]
    nodes = tuple(bottom + top)
    m = 2 * n
    hexes = tuple(
        (i, i + 1, n + i + 1, n + i, m + i, m + i + 1, m + n + i + 1, m + n + i)
        for i in range(n - 1)
    )
    part = sa.DeformablePart(
        "strip",
        "Strip",
        nodes,
        (sa.ElementBlock("hex8", hexes),),
        contact_model().deformable_parts[0].material,
    )
    model = dataclasses.replace(
        contact_model(),
        deformable_parts=(part,),
        rigid_parts=(),
        surfaces=(),
        symmetry_planes=(),
        fixations=(),
        rigid_motions=(),
        nodal_displacements=(),
        springs=(),
        forces=(),
        contacts=(),
        outputs=sa.OutputRequests.default(()),
    )
    root = _root(model)
    assert _bandwidth(root) <= 8
    # the nodes are the same points, only in another order
    written = sorted(
        tuple(map(float, (n.text or "").split(","))) for n in root.iterfind("Mesh/Nodes/node")
    )
    assert written == sorted(nodes)


def test_req_rn_001_names_unique_after_sanitising() -> None:
    """REQ-RN-001: part names that differ only in characters FEBio does not accept
    ("O-Ring", "O Ring") are both valid in a setup and get distinct names in the input."""
    model = contact_model()
    plate = dataclasses.replace(model.rigid_parts[0], name="O Ring")
    block = dataclasses.replace(model.deformable_parts[0], name="O-Ring")
    surfaces = (
        dataclasses.replace(model.surfaces[0], name="O-Ring surface"),
        dataclasses.replace(model.surfaces[1], name="O Ring surface"),
    )
    contact = dataclasses.replace(
        model.contacts[0], primary="O-Ring surface", secondary="O Ring surface"
    )
    root = _root(
        dataclasses.replace(
            model,
            deformable_parts=(block,),
            rigid_parts=(plate,),
            surfaces=surfaces,
            contacts=(contact,),
        )
    )
    names = [m.get("name") for m in root.iterfind("Material/material")]
    assert len(set(names)) == 2
    surface_names = [s.get("name") for s in root.iterfind("Mesh/Surface")]
    assert len(set(surface_names)) == len(surface_names)
    pair = root.find("Mesh/SurfacePair")
    assert pair is not None
    assert {pair.findtext("primary"), pair.findtext("secondary")} <= set(surface_names)
    assert pair.findtext("primary") != pair.findtext("secondary")
