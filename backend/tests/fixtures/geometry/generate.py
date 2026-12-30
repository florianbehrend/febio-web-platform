"""Builds the CAD files the geometry tests use (spec 003, research R17).

The models the project partner provided are not committed (see ``README.md`` in this folder), so the
tests generate equivalent files with the kernel: three ring-shaped solids with the bounding
boxes of the provided O-ring assembly and volumes known from their formulas.
"""

import math
import re
from dataclasses import dataclass
from pathlib import Path

from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
from OCP.BRepBuilderAPI import (
    BRepBuilderAPI_MakeEdge,
    BRepBuilderAPI_MakeFace,
    BRepBuilderAPI_MakePolygon,
)
from OCP.BRepPrimAPI import (
    BRepPrimAPI_MakeBox,
    BRepPrimAPI_MakeCylinder,
    BRepPrimAPI_MakeRevol,
    BRepPrimAPI_MakeTorus,
)
from OCP.gp import gp_Ax1, gp_Ax2, gp_Dir, gp_Pln, gp_Pnt
from OCP.IFSelect import IFSelect_RetDone
from OCP.IGESControl import IGESControl_Writer
from OCP.Interface import Interface_Static
from OCP.Message import Message
from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer
from OCP.TopAbs import TopAbs_FACE
from OCP.TopExp import TopExp_Explorer
from OCP.TopoDS import TopoDS_Shape

STEP_NAME = "assembly.step"
IGES_NAME = "assembly.iges"
OPEN_IGES_NAME = "open_surfaces.igs"
FACE_ONLY_STEP_NAME = "face_only.step"
WIRE_ONLY_STEP_NAME = "wire_only.step"
SINGLE_OPEN_IGES_NAME = "single_part_open.igs"
SOLIDS_AND_OPEN_STEP_NAME = "solids_and_open_surfaces.step"
SOLIDS_AND_CLOSED_STEP_NAME = "solids_and_closed_surfaces.step"
NOT_STEP_NAME = "not_step_content.stp"
PARASOLID_NAME = "parasolid.x_t"
MIXED_STEP_NAME = "mixed_ring_and_box.step"
FAR_RINGS_STEP_NAME = "far_apart_rings.step"
GROOVE_STEP_NAME = "groove_assembly.step"
SHARP_GROOVE_STEP_NAME = "groove_sharp_assembly.step"


@dataclass(frozen=True)
class ExpectedBody:
    """What the kernel must report for one generated solid."""

    source_name: str
    extents: tuple[float, float, float]
    volume_mm3: float


def _ring_volume(r_in: float, r_out: float, height: float) -> float:
    return math.pi * (r_out**2 - r_in**2) * height


#: Housing, seating and O-ring, in file order. Extents match the provided v2 assembly.
EXPECTED_BODIES = (
    ExpectedBody("Assembly", (21.84, 4.48, 21.84), _ring_volume(9.0, 10.92, 4.48)),
    ExpectedBody("Assembly.2", (17.29, 4.0, 17.29), _ring_volume(3.0, 8.645, 4.0)),
    ExpectedBody("Assembly.3", (17.9, 1.5, 17.9), 2 * math.pi**2 * 8.2 * 0.75**2),
)


def _axis(y: float) -> gp_Ax2:
    return gp_Ax2(gp_Pnt(0.0, y, 0.0), gp_Dir(0.0, 1.0, 0.0))


def _ring(r_in: float, r_out: float, height: float, y: float) -> TopoDS_Shape:
    outer = BRepPrimAPI_MakeCylinder(_axis(y), r_out, height).Shape()
    inner = BRepPrimAPI_MakeCylinder(_axis(y), r_in, height).Shape()
    return BRepAlgoAPI_Cut(outer, inner).Shape()


def _solids() -> list[TopoDS_Shape]:
    return [
        _ring(9.0, 10.92, 4.48, 0.0),
        _ring(3.0, 8.645, 4.0, 5.0),
        BRepPrimAPI_MakeTorus(_axis(10.0), 8.2, 0.75).Shape(),
    ]


# A seal in a groove with an interference fit (spec 010). Solids of revolution about the y axis,
# built from (r, y) profiles with the overall sizes of the provided O-ring assembly, not its
# profiles: the O-ring (centre radius 8.2 mm, section radius 0.75 mm) sits on a groove floor at
# r = 7.57 mm, so it overlaps the seating by 0.120 mm; the flank below it is 0.25 mm away. The
# housing (bore 8.75 mm) moves 4 mm along -y over it. Its 15° lead-in opens at r = 9.2 mm,
# outside the stretched seal (at most 8.95 + 0.12 = 9.07 mm); the sharp variant has no lead-in.
GROOVE_INTERFERENCE_MM = 0.12
GROOVE_AXIAL_PLAY_MM = 0.25
GROOVE_LEAD_IN_DEG = 15.0
GROOVE_BODY_NAMES = ("Housing", "Seating", "O-Ring")
_SEATING_PROFILE = ((3.0, 5.0), (8.645, 5.0), (8.645, 9.0), (7.57, 9.0), (7.57, 13.0), (3.0, 13.0))
_LEAD_IN_TOP = 11.5 + (9.2 - 8.75) / math.tan(math.radians(GROOVE_LEAD_IN_DEG))
_HOUSING_PROFILE = ((9.2, 11.5), (10.92, 11.5), (10.92, 16.0), (8.75, 16.0), (8.75, _LEAD_IN_TOP))
_SHARP_HOUSING_PROFILE = ((8.75, 11.5), (10.92, 11.5), (10.92, 16.0), (8.75, 16.0))


def _revolved(profile: tuple[tuple[float, float], ...]) -> TopoDS_Shape:
    """A solid of revolution about the y axis from a closed (r, y) polygon in the x-y plane."""
    polygon = BRepBuilderAPI_MakePolygon()
    for r, y in profile:
        polygon.Add(gp_Pnt(r, y, 0.0))
    polygon.Close()
    face = BRepBuilderAPI_MakeFace(polygon.Wire()).Face()
    return BRepPrimAPI_MakeRevol(face, gp_Ax1(gp_Pnt(0, 0, 0), gp_Dir(0, 1, 0))).Shape()


def groove_solids(*, sharp: bool = False) -> list[TopoDS_Shape]:
    """Housing, seating and O-ring of the groove assembly, in file order."""
    return [
        _revolved(_SHARP_HOUSING_PROFILE if sharp else _HOUSING_PROFILE),
        _revolved(_SEATING_PROFILE),
        BRepPrimAPI_MakeTorus(_axis(10.0), 8.2, 0.75).Shape(),
    ]


def _faces(shape: TopoDS_Shape) -> list[TopoDS_Shape]:
    explorer = TopExp_Explorer(shape, TopAbs_FACE)
    faces = []
    while explorer.More():
        faces.append(explorer.Current())
        explorer.Next()
    return faces


def _write_step(shapes: list[TopoDS_Shape], path: Path) -> None:
    writer = STEPControl_Writer()
    Interface_Static.SetCVal_s("write.step.schema", "AP214")
    for shape in shapes:
        writer.Transfer(shape, STEPControl_AsIs)
    if writer.Write(str(path)) != IFSelect_RetDone:
        raise RuntimeError(f"could not write {path.name}")


def _name_step_solids(path: Path, names: list[str]) -> None:
    """Give the solids the names a CAD system would write (``MANIFOLD_SOLID_BREP('name',…)``)."""
    remaining = iter(names)
    text = re.sub(
        r"MANIFOLD_SOLID_BREP\('[^']*'",
        lambda _match: f"MANIFOLD_SOLID_BREP('{next(remaining)}'",
        path.read_text(),
    )
    path.write_text(text)


def _write_iges_faces(faces: list[TopoDS_Shape], path: Path) -> None:
    writer = IGESControl_Writer("MM", 0)  # 0: faces as trimmed surfaces, no solids
    for face in faces:
        writer.AddShape(face)
    writer.ComputeModel()
    if not writer.Write(str(path)):
        raise RuntimeError(f"could not write {path.name}")


def generate(directory: Path) -> Path:
    """Write all fixture files into ``directory`` and return it."""
    Message.DefaultMessenger_s().ChangePrinters().Clear()  # no transfer statistics on stdout
    directory.mkdir(parents=True, exist_ok=True)
    solids = _solids()

    _write_step(solids, directory / STEP_NAME)
    _name_step_solids(directory / STEP_NAME, [body.source_name for body in EXPECTED_BODIES])

    all_faces = [face for solid in solids for face in _faces(solid)]
    _write_iges_faces(all_faces, directory / IGES_NAME)
    # The first ring loses one face, so its surfaces no longer close (REQ-SI-028).
    _write_iges_faces(all_faces[1:], directory / OPEN_IGES_NAME)

    # A single part whose surfaces do not close: nothing in the file is a closed part.
    _write_iges_faces(_faces(solids[0])[1:], directory / SINGLE_OPEN_IGES_NAME)
    # Two solids, and a third part that is given only as surfaces: once with a face missing
    # (the file must fail as a whole), once complete (it is a third part).
    # The surfaces come from a separate copy of the third part: the writer skips a face that
    # it has already written as part of a solid.
    third_ring = _ring(2.0, 4.0, 1.0, 20.0)
    _write_step([*solids[:2], *_faces(third_ring)[1:]], directory / SOLIDS_AND_OPEN_STEP_NAME)
    _write_step([*solids[:2], *_faces(solids[2])], directory / SOLIDS_AND_CLOSED_STEP_NAME)

    plane_face = BRepBuilderAPI_MakeFace(gp_Pln(), -5.0, 5.0, -5.0, 5.0).Face()
    _write_step([plane_face], directory / FACE_ONLY_STEP_NAME)
    edge = BRepBuilderAPI_MakeEdge(gp_Pnt(0.0, 0.0, 0.0), gp_Pnt(10.0, 0.0, 0.0)).Edge()
    _write_step([edge], directory / WIRE_ONLY_STEP_NAME)

    (directory / NOT_STEP_NAME).write_text(
        "This file has a STEP extension but is not a STEP file.\n" * 12
    )
    (directory / PARASOLID_NAME).write_text(
        "**ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz**************************\n"
        "**PARASOLID !\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~0123456789**************************\n"
        "**PART1;\nMC=unknown;\nFRU=test_fixture;\nFORMAT=text;\n**END_OF_HEADER*****\n"
    )
    box = BRepPrimAPI_MakeBox(gp_Pnt(-2.0, 0.0, -2.0), 4.0, 4.0, 4.0).Shape()
    _write_step([solids[0], box], directory / MIXED_STEP_NAME)
    _write_step(
        [_ring(3.0, 5.0, 10.0, 0.0), _ring(3.0, 5.0, 10.0, 1000.0)],
        directory / FAR_RINGS_STEP_NAME,
    )
    for name, sharp in ((GROOVE_STEP_NAME, False), (SHARP_GROOVE_STEP_NAME, True)):
        _write_step(groove_solids(sharp=sharp), directory / name)
        _name_step_solids(directory / name, list(GROOVE_BODY_NAMES))
    return directory
