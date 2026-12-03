"""The CAD kernel: the only file that imports ``OCP`` (ADR-007; research R1, R2, R8).

Reads a STEP or IGES file, finds its solids (sewing surfaces into solids where a file has
none), measures them and triangulates them for the preview. Returns plain dataclasses, so the
rest of the code needs no kernel types. Runs only in workers, never in the API process.
"""

import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from OCP.Bnd import Bnd_Box
from OCP.BRep import BRep_Builder, BRep_Tool
from OCP.BRepBndLib import BRepBndLib
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeSolid, BRepBuilderAPI_Sewing
from OCP.BRepGProp import BRepGProp
from OCP.BRepMesh import BRepMesh_IncrementalMesh
from OCP.GProp import GProp_GProps
from OCP.IFSelect import IFSelect_RetDone
from OCP.IGESControl import IGESControl_Reader
from OCP.Message import Message
from OCP.STEPControl import STEPControl_Reader
from OCP.TopAbs import TopAbs_FACE, TopAbs_REVERSED, TopAbs_SHELL, TopAbs_SOLID
from OCP.TopExp import TopExp_Explorer
from OCP.TopLoc import TopLoc_Location
from OCP.TopoDS import TopoDS, TopoDS_Shell

from febio_platform.geometry.schemas import GeometryFormat

#: Gaps up to this size between surfaces are closed when sewing (research R2).
SEWING_TOLERANCE_MM = 0.01
#: Triangulation accuracy as a share of the whole model's bounding-box diagonal (research R8).
LINEAR_DEFLECTION_SHARE = 0.001
ANGULAR_DEFLECTION_RAD = 0.3
#: A sewn shell with less volume than this is not a part.
MIN_VOLUME_MM3 = 1e-9

Vector = tuple[float, float, float]
#: A kernel shape. The bindings have no type stubs (ADR-007), so shapes are untyped here.
Shape = Any

_FORMAT_LABELS = {GeometryFormat.STEP: "STEP", GeometryFormat.IGES: "IGES"}


class KernelError(Exception):
    """The file cannot be imported. The message is readable; ``reason`` is a log code."""

    reason = "internal"


class UnreadableFileError(KernelError):
    """The kernel could not read the file at all (REQ-SI-016)."""

    reason = "unreadable"

    def __init__(self, fmt: GeometryFormat) -> None:
        super().__init__(
            f"The file could not be read as a {_FORMAT_LABELS[fmt]} file. "
            "Export the model again from your CAD program and upload it."
        )


class NoSolidsError(KernelError):
    """The file holds no solid body (REQ-SI-016)."""

    reason = "no_solids"

    def __init__(self) -> None:
        super().__init__(
            "The file contains no solid parts. Export the model as solid bodies, "
            "not as single surfaces, and upload it again."
        )


class OpenSurfacesError(KernelError):
    """Some surfaces belong to no closed part, so a part would be lost (REQ-SI-028)."""

    reason = "open_surfaces"

    def __init__(self) -> None:
        super().__init__(
            "The file contains surfaces that do not form a closed part. Export the model "
            "as solid bodies, preferably as a STEP file, and upload it again."
        )


class NoDisplayMeshError(KernelError):
    """A part could not be triangulated for the preview."""

    def __init__(self) -> None:
        super().__init__("A part of the model could not be prepared for display.")


@dataclass(frozen=True)
class KernelBody:
    """One solid: measurements in mm and a triangle mesh as flat lists."""

    source_name: str | None
    bbox_min: Vector
    bbox_max: Vector
    volume_mm3: float
    positions: list[float]
    normals: list[float]
    indices: list[int]


def _silence_kernel_output() -> None:
    """The kernel prints transfer statistics to stdout; our logs are structured (ADR-004)."""
    Message.DefaultMessenger_s().ChangePrinters().Clear()


def _sub_shapes(shape: Shape, kind: Shape) -> list[Shape]:
    explorer = TopExp_Explorer(shape, kind)
    found = []
    while explorer.More():
        found.append(explorer.Current())
        explorer.Next()
    return found


def _volume(shape: Shape) -> float:
    properties = GProp_GProps()
    BRepGProp.VolumeProperties_s(shape, properties)
    return float(properties.Mass())


def _bounding_box(shape: Shape) -> tuple[Vector, Vector]:
    box = Bnd_Box()
    BRepBndLib.AddOptimal_s(shape, box, False, False)
    low, high = box.CornerMin(), box.CornerMax()
    return (low.X(), low.Y(), low.Z()), (high.X(), high.Y(), high.Z())


def _step_name(reader: STEPControl_Reader, solid: Shape) -> str | None:
    """Name of the STEP entity the solid came from (``MANIFOLD_SOLID_BREP('name', …)``)."""
    try:
        entity = reader.WS().TransferReader().EntityFromShapeResult(solid, -1)
        name = str(entity.Name().ToCString()).strip() if entity is not None else ""
    except Exception:
        # Names are a convenience; a file whose names cannot be read is still imported.
        return None
    return name or None


def _sew_into_solids(shape: Shape) -> list[Shape]:
    """Sew loose surfaces; every closed shell becomes one solid (research R2)."""
    sewing = BRepBuilderAPI_Sewing(SEWING_TOLERANCE_MM)
    sewing.Add(shape)
    sewing.Perform()
    sewn = sewing.SewedShape()
    if sewn.IsNull():
        raise NoSolidsError
    shells = _sub_shapes(sewn, TopAbs_SHELL)
    closed = [TopoDS.Shell(shell) for shell in shells if shell.Closed()]
    faces_in_shells = [face for shell in shells for face in _sub_shapes(shell, TopAbs_FACE)]
    open_surfaces = len(closed) < len(shells)
    for face in _sub_shapes(sewn, TopAbs_FACE):
        if any(face.IsSame(other) for other in faces_in_shells):
            continue
        # A face outside every shell can still enclose a volume on its own (sphere, torus).
        shell = _single_face_shell(face)
        if shell is None:
            open_surfaces = True
        else:
            closed.append(shell)
    if not closed:
        raise NoSolidsError
    if open_surfaces:
        raise OpenSurfacesError
    return [BRepBuilderAPI_MakeSolid(shell).Solid() for shell in closed]


def _single_face_shell(face: Shape) -> Shape | None:
    """A shell made of this one face if the face is closed in itself, otherwise None."""
    builder = BRep_Builder()
    shell = TopoDS_Shell()
    builder.MakeShell(shell)
    builder.Add(shell, face)
    return shell if BRep_Tool.IsClosed_s(shell) else None


def _outward(solid: Shape) -> tuple[Shape, float]:
    """The solid with its material inside, and its volume. Sewn shells can be inside-out."""
    volume = _volume(solid)
    if volume < 0:
        solid = solid.Reversed()
        volume = -volume
    if volume < MIN_VOLUME_MM3:
        raise NoSolidsError
    return solid, volume


def _triangulate(
    solid: Shape, linear_deflection: float
) -> tuple[list[float], list[float], list[int]]:
    BRepMesh_IncrementalMesh(solid, linear_deflection, False, ANGULAR_DEFLECTION_RAD, True)
    positions: list[float] = []
    indices: list[int] = []
    for face_shape in _sub_shapes(solid, TopAbs_FACE):
        face = TopoDS.Face(face_shape)
        location = TopLoc_Location()
        triangulation = BRep_Tool.Triangulation_s(face, location)
        if triangulation is None:
            continue
        transformation = location.Transformation()
        # A reversed face, or a mirrored placement, turns the triangles' front side around.
        flip = (face.Orientation() == TopAbs_REVERSED) != transformation.IsNegative()
        first = len(positions) // 3
        for node in range(1, triangulation.NbNodes() + 1):
            point = triangulation.Node(node).Transformed(transformation)
            positions += (point.X(), point.Y(), point.Z())
        for triangle in range(1, triangulation.NbTriangles() + 1):
            a, b, c = triangulation.Triangle(triangle).Get()
            if flip:
                b, c = c, b
            indices += (first + a - 1, first + b - 1, first + c - 1)
    if not indices:
        raise NoDisplayMeshError
    return positions, _vertex_normals(positions, indices), indices


def _vertex_normals(positions: list[float], indices: list[int]) -> list[float]:
    """Smooth normals: each vertex gets the area-weighted mean of its triangles' normals.

    Vertices are not shared between faces of the model, so edges between faces stay sharp.
    """
    normals = [0.0] * len(positions)
    for t in range(0, len(indices), 3):
        a, b, c = indices[t] * 3, indices[t + 1] * 3, indices[t + 2] * 3
        ux, uy, uz = (positions[b + k] - positions[a + k] for k in range(3))
        vx, vy, vz = (positions[c + k] - positions[a + k] for k in range(3))
        nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
        for vertex in (a, b, c):
            normals[vertex] += nx
            normals[vertex + 1] += ny
            normals[vertex + 2] += nz
    for i in range(0, len(normals), 3):
        length = math.sqrt(normals[i] ** 2 + normals[i + 1] ** 2 + normals[i + 2] ** 2)
        if length > 0:
            normals[i] /= length
            normals[i + 1] /= length
            normals[i + 2] /= length
        else:
            normals[i + 2] = 1.0
    return normals


def read_bodies(path: Path, fmt: GeometryFormat) -> list[KernelBody]:
    """Read the file and return its solids in file order.

    Raises :class:`UnreadableFileError`, :class:`NoSolidsError` or :class:`OpenSurfacesError`
    (all :class:`KernelError`) with a readable message.
    """
    _silence_kernel_output()
    reader = STEPControl_Reader() if fmt is GeometryFormat.STEP else IGESControl_Reader()
    try:
        if reader.ReadFile(str(path)) != IFSelect_RetDone:
            raise UnreadableFileError(fmt)
        reader.TransferRoots()
        shape = reader.OneShape()
    except KernelError:
        raise
    except Exception as exc:
        raise UnreadableFileError(fmt) from exc
    if shape.IsNull():
        raise NoSolidsError

    solids = _sub_shapes(shape, TopAbs_SOLID)
    names: list[str | None]
    if solids:
        if isinstance(reader, STEPControl_Reader):
            names = [_step_name(reader, solid) for solid in solids]
        else:
            names = [None] * len(solids)
    else:
        solids = _sew_into_solids(shape)
        names = [None] * len(solids)

    model_low, model_high = _bounding_box(shape)
    linear_deflection = max(math.dist(model_low, model_high) * LINEAR_DEFLECTION_SHARE, 1e-4)

    bodies: list[KernelBody] = []
    for solid, name in zip(solids, names, strict=True):
        solid, volume = _outward(solid)
        low, high = _bounding_box(solid)
        positions, normals, indices = _triangulate(solid, linear_deflection)
        bodies.append(KernelBody(name, low, high, volume, positions, normals, indices))
    return bodies
