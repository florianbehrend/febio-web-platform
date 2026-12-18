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

from febio_platform.geometry.internal.errors import (
    DegeneratePartError,
    KernelError,
    NoDisplayMeshError,
    NoSolidsError,
    OpenSurfacesError,
    UnreadableFileError,
)
from febio_platform.geometry.internal.validation import FORMAT_LABELS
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


def _sub_shapes_outside(shape: Shape, kind: Shape, container: Shape) -> list[Shape]:
    """Sub-shapes of ``kind`` that are not inside any sub-shape of kind ``container``."""
    explorer = TopExp_Explorer(shape, kind, container)
    found = []
    while explorer.More():
        found.append(explorer.Current())
        explorer.Next()
    return found


def _sew_into_solids(faces: list[Shape]) -> list[Shape]:
    """Sew loose surfaces; every closed shell becomes one solid (research R2).

    Raises :class:`OpenSurfacesError` if a surface is left that belongs to no closed shell:
    the designer would lose a part without noticing (REQ-SI-028).
    """
    sewing = BRepBuilderAPI_Sewing(SEWING_TOLERANCE_MM)
    for face in faces:
        sewing.Add(face)
    sewing.Perform()
    sewn = sewing.SewedShape()
    if sewn.IsNull():
        raise OpenSurfacesError
    shells = _sub_shapes(sewn, TopAbs_SHELL)
    closed = [TopoDS.Shell(shell) for shell in shells if shell.Closed()]
    open_surfaces = len(closed) < len(shells)
    for face in _sub_shapes_outside(sewn, TopAbs_FACE, TopAbs_SHELL):
        # A face outside every shell can still enclose a volume on its own (sphere, torus).
        shell = _single_face_shell(face)
        if shell is None:
            open_surfaces = True
        else:
            closed.append(shell)
    if open_surfaces or not closed:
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
        raise DegeneratePartError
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
        # A reversed face turns the triangles' front side around. A mirrored placement needs
        # no extra turn here: the kernel counts a mirrored solid as inside-out (negative
        # volume), and ``_outward`` has already reversed it.
        flip = face.Orientation() == TopAbs_REVERSED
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
            raise UnreadableFileError(FORMAT_LABELS[fmt])
        reader.TransferRoots()
        shape = reader.OneShape()
    except KernelError:
        raise
    except Exception as exc:
        raise UnreadableFileError(FORMAT_LABELS[fmt]) from exc
    if shape.IsNull():
        raise NoSolidsError

    solids = _sub_shapes(shape, TopAbs_SOLID)
    names: list[str | None]
    if isinstance(reader, STEPControl_Reader):
        names = [_step_name(reader, solid) for solid in solids]
    else:
        names = [None] * len(solids)
    # Surfaces that belong to no solid are a part given as surfaces only (usual in IGES).
    # They are sewn into solids; if they do not close, the whole file fails (REQ-SI-028),
    # also when the file holds solids besides them.
    loose_faces = _sub_shapes_outside(shape, TopAbs_FACE, TopAbs_SOLID)
    if loose_faces:
        sewn_solids = _sew_into_solids(loose_faces)
        solids += sewn_solids
        names += [None] * len(sewn_solids)
    if not solids:
        raise NoSolidsError

    model_low, model_high = _bounding_box(shape)
    linear_deflection = max(math.dist(model_low, model_high) * LINEAR_DEFLECTION_SHARE, 1e-4)

    bodies: list[KernelBody] = []
    for solid, name in zip(solids, names, strict=True):
        solid, volume = _outward(solid)
        low, high = _bounding_box(solid)
        positions, normals, indices = _triangulate(solid, linear_deflection)
        bodies.append(KernelBody(name, low, high, volume, positions, normals, indices))
    return bodies


def write_body_brep(path: Path, fmt: GeometryFormat, body_index: int, dest: Path) -> None:
    """Write the solid at ``body_index`` (file order, same as :func:`read_bodies`) as BREP."""
    solid = _solid_at(path, fmt, body_index)
    from OCP.BRepTools import BRepTools

    dest.parent.mkdir(parents=True, exist_ok=True)
    if not BRepTools.Write_s(solid, str(dest)):
        raise KernelError("Could not write the part shape for meshing.")


def find_common_revolution_axis(
    path: Path, fmt: GeometryFormat, tolerance_mm: float = SEWING_TOLERANCE_MM
) -> tuple[str, tuple[float, float, float], float] | None:
    """Return ``(axis_name, origin, worst_mm)`` if every solid is a body of revolution.

    Uses the spike-2 point-rotation test (ADR-014). Returns ``None`` when no global axis
    stays within ``tolerance_mm``.
    """
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeVertex
    from OCP.BRepExtrema import BRepExtrema_DistShapeShape
    from OCP.gp import gp_Ax1, gp_Dir, gp_Pnt

    solids = _raw_solids(path, fmt)
    if not solids:
        return None
    model_low, model_high = _bounding_box_of_shapes(solids)
    origin: tuple[float, float, float] = (
        (model_low[0] + model_high[0]) / 2,
        (model_low[1] + model_high[1]) / 2,
        (model_low[2] + model_high[2]) / 2,
    )
    samples = [(_first_shell(solid), _surface_points(solid)) for solid in solids]
    axes = {"x": (1.0, 0.0, 0.0), "y": (0.0, 1.0, 0.0), "z": (0.0, 0.0, 1.0)}
    best: tuple[str, tuple[float, float, float], float] | None = None
    for name, direction in axes.items():
        ax = gp_Ax1(gp_Pnt(*origin), gp_Dir(*direction))
        worst = 0.0
        for shell, points in samples:
            for theta in (0.65, 1.57, 3.5):
                for point in points:
                    q = gp_Pnt(*point).Rotated(ax, theta)
                    dist = BRepExtrema_DistShapeShape(
                        BRepBuilderAPI_MakeVertex(q).Vertex(), shell
                    ).Value()
                    worst = max(worst, dist)
                if worst > 1.0:
                    break
        if best is None or worst < best[2]:
            best = (name, origin, worst)
    if best is None or best[2] > tolerance_mm:
        return None
    return best


def write_section_brep(
    path: Path,
    fmt: GeometryFormat,
    body_index: int,
    axis_name: str,
    origin: tuple[float, float, float],
    dest: Path,
) -> None:
    """Half-plane section of a solid as a planar face BREP for Netgen (dim=2)."""
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Common
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace, BRepBuilderAPI_MakePolygon
    from OCP.BRepTools import BRepTools
    from OCP.gp import gp_Pnt
    from OCP.TopAbs import TopAbs_FACE

    solid = _solid_at(path, fmt, body_index)
    axes = {"x": (1.0, 0.0, 0.0), "y": (0.0, 1.0, 0.0), "z": (0.0, 0.0, 1.0)}
    radial = {
        "x": ((0.0, 1.0, 0.0), (0.0, 0.0, 1.0)),
        "y": ((1.0, 0.0, 0.0), (0.0, 0.0, 1.0)),
        "z": ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0)),
    }
    if axis_name not in axes:
        raise KernelError("Unknown revolution axis.")
    low, high = _bounding_box(solid)
    size = max(math.dist(low, high) * 2, 1.0)
    u0, _w0 = radial[axis_name]
    a = axes[axis_name]
    pts = []
    for r, y in ((0.0, -size), (size, -size), (size, size), (0.0, size)):
        pts.append(gp_Pnt(*(origin[k] + r * u0[k] + y * a[k] for k in range(3))))
    plane = BRepBuilderAPI_MakeFace(BRepBuilderAPI_MakePolygon(*pts, True).Wire()).Face()
    section = BRepAlgoAPI_Common(plane, solid).Shape()
    faces = _sub_shapes(section, TopAbs_FACE)
    if not faces:
        raise KernelError("Could not cut a section of this part for meshing.")
    if len(faces) > 1:
        raise KernelError(
            f"Section cut produced {len(faces)} faces; expected a single planar face."
        )
    dest.parent.mkdir(parents=True, exist_ok=True)
    if not BRepTools.Write_s(faces[0], str(dest)):
        raise KernelError("Could not write the section shape for meshing.")


def _raw_solids(path: Path, fmt: GeometryFormat) -> list[Shape]:
    _silence_kernel_output()
    reader = STEPControl_Reader() if fmt is GeometryFormat.STEP else IGESControl_Reader()
    if reader.ReadFile(str(path)) != IFSelect_RetDone:
        raise UnreadableFileError(FORMAT_LABELS[fmt])
    reader.TransferRoots()
    shape = reader.OneShape()
    if shape.IsNull():
        raise NoSolidsError
    solids = _sub_shapes(shape, TopAbs_SOLID)
    loose_faces = _sub_shapes_outside(shape, TopAbs_FACE, TopAbs_SOLID)
    if loose_faces:
        solids += _sew_into_solids(loose_faces)
    return [_outward(solid)[0] for solid in solids]


def _solid_at(path: Path, fmt: GeometryFormat, body_index: int) -> Shape:
    solids = _raw_solids(path, fmt)
    if body_index < 0 or body_index >= len(solids):
        raise KernelError("Unknown part shape for meshing.")
    return solids[body_index]


def _bounding_box_of_shapes(shapes: list[Shape]) -> tuple[Vector, Vector]:
    from OCP.Bnd import Bnd_Box
    from OCP.BRepBndLib import BRepBndLib

    box = Bnd_Box()
    for shape in shapes:
        BRepBndLib.Add_s(shape, box)
    low, high = box.CornerMin(), box.CornerMax()
    return (low.X(), low.Y(), low.Z()), (high.X(), high.Y(), high.Z())


def _first_shell(solid: Shape) -> Shape:
    shells = _sub_shapes(solid, TopAbs_SHELL)
    if not shells:
        raise KernelError("Part has no boundary for revolution check.")
    return shells[0]


def _surface_points(solid: Shape, count: int = 40) -> list[Vector]:
    BRepMesh_IncrementalMesh(solid, 0.05, False, 0.3, True)
    points: list[Vector] = []
    for face_shape in _sub_shapes(solid, TopAbs_FACE):
        face = TopoDS.Face(face_shape)
        location = TopLoc_Location()
        triangulation = BRep_Tool.Triangulation_s(face, location)
        if triangulation is None:
            continue
        transformation = location.Transformation()
        for node in range(1, triangulation.NbNodes() + 1):
            point = triangulation.Node(node).Transformed(transformation)
            points.append((point.X(), point.Y(), point.Z()))
    if not points:
        return []
    step = max(1, len(points) // count)
    return points[::step]
