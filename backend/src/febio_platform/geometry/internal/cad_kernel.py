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
from OCP.TopAbs import TopAbs_EDGE, TopAbs_FACE, TopAbs_REVERSED, TopAbs_SHELL, TopAbs_SOLID
from OCP.TopExp import TopExp_Explorer
from OCP.TopLoc import TopLoc_Location
from OCP.TopoDS import TopoDS, TopoDS_Shell

from febio_platform.geometry.internal.errors import (
    AnalysisFailed,
    DegeneratePartError,
    KernelError,
    NoDisplayMeshError,
    NoSolidsError,
    OpenSurfacesError,
    UnreadableFileError,
)
from febio_platform.geometry.internal.validation import FORMAT_LABELS
from febio_platform.geometry.schemas import GeometryFormat, Outline

#: Gaps up to this size between surfaces are closed when sewing (research R2).
SEWING_TOLERANCE_MM = 0.01
#: Triangulation accuracy as a share of the whole model's bounding-box diagonal (research R8).
LINEAR_DEFLECTION_SHARE = 0.001
ANGULAR_DEFLECTION_RAD = 0.3
#: A sewn shell with less volume than this is not a part.
MIN_VOLUME_MM3 = 1e-9
#: CAD surface samples must stay this close after rotation (REQ-ME-013, REQ-ME-016).
REVOLUTION_TOLERANCE_MM = 0.05
#: Revolved section volume must match the solid within this share (REQ-ME-016).
REVOLVED_VOLUME_TOLERANCE = 0.01
#: A section point this close to the axis counts as touching it (REQ-ME-015).
AXIS_CONTACT_MM = 0.05
#: Cap CAD surface samples so the revolution check stays inside the job time limit.
MAX_REVOLUTION_SAMPLES = 400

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


@dataclass(frozen=True)
class BodyRevolutionResult:
    """Stored revolution analysis of one solid (REQ-ME-016)."""

    is_revolution: bool
    axis_name: str | None
    axis_origin: Vector | None
    section_area_mm2: float | None
    section_touches_axis: bool | None
    worst_mm: float


def analyse_solids_of_revolution(
    path: Path, fmt: GeometryFormat, body_indexes: list[int]
) -> list[BodyRevolutionResult]:
    """Analyse each requested solid. Empty section cuts raise :class:`AnalysisFailed`."""
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeVertex
    from OCP.BRepExtrema import BRepExtrema_DistShapeShape
    from OCP.gp import gp_Ax1, gp_Dir, gp_Pnt

    solids = _raw_solids(path, fmt)
    if not solids:
        raise AnalysisFailed("The geometry analysis did not finish.")
    model_low, model_high = _bounding_box_of_shapes(solids)
    origin: Vector = (
        (model_low[0] + model_high[0]) / 2,
        (model_low[1] + model_high[1]) / 2,
        (model_low[2] + model_high[2]) / 2,
    )
    axes = {"x": (1.0, 0.0, 0.0), "y": (0.0, 1.0, 0.0), "z": (0.0, 0.0, 1.0)}
    results: list[BodyRevolutionResult] = []
    for index in body_indexes:
        if index < 0 or index >= len(solids):
            raise AnalysisFailed("The geometry analysis did not finish.")
        solid = solids[index]
        shell = _first_shell(solid)
        points = _cad_surface_points(solid)
        best_name: str | None = None
        best_worst = float("inf")
        extrema = BRepExtrema_DistShapeShape()
        extrema.LoadS2(shell)
        for name, direction in axes.items():
            ax = gp_Ax1(gp_Pnt(*origin), gp_Dir(*direction))
            worst = 0.0
            for theta in (0.65, 1.57, 3.5):
                for point in points:
                    rotated = gp_Pnt(*point).Rotated(ax, theta)
                    extrema.LoadS1(BRepBuilderAPI_MakeVertex(rotated).Vertex())
                    extrema.Perform()
                    dist = extrema.Value()
                    worst = max(worst, dist)
                    if worst > REVOLUTION_TOLERANCE_MM:
                        break
                if worst > REVOLUTION_TOLERANCE_MM:
                    break
            if worst < best_worst:
                best_worst = worst
                best_name = name
        if best_name is None or not (best_worst <= REVOLUTION_TOLERANCE_MM):
            results.append(
                BodyRevolutionResult(
                    is_revolution=False,
                    axis_name=None,
                    axis_origin=None,
                    section_area_mm2=None,
                    section_touches_axis=None,
                    worst_mm=best_worst,
                )
            )
            continue
        section = _section_face(
            solid, best_name, origin, model_low=model_low, model_high=model_high
        )
        area, centroid = _face_area_and_centroid(section)
        touches = _section_touches_axis(section, best_name, origin)
        radius = _radial_distance(centroid, best_name, origin)
        revolved = 2.0 * math.pi * radius * area
        volume = _volume(solid)
        volume_ok = volume > 0 and abs(revolved - volume) / volume <= REVOLVED_VOLUME_TOLERANCE
        is_rev = volume_ok and area > 0
        results.append(
            BodyRevolutionResult(
                is_revolution=is_rev,
                axis_name=best_name if is_rev else None,
                axis_origin=origin if is_rev else None,
                section_area_mm2=area if area > 0 else None,
                section_touches_axis=touches,
                worst_mm=best_worst,
            )
        )
    if results and all(item.is_revolution for item in results):
        axis_names = {item.axis_name for item in results}
        if len(axis_names) != 1:
            results = [
                BodyRevolutionResult(
                    is_revolution=False,
                    axis_name=None,
                    axis_origin=None,
                    section_area_mm2=item.section_area_mm2,
                    section_touches_axis=item.section_touches_axis,
                    worst_mm=item.worst_mm,
                )
                for item in results
            ]
    return results


def find_common_revolution_axis(
    path: Path, fmt: GeometryFormat, tolerance_mm: float = REVOLUTION_TOLERANCE_MM
) -> tuple[str, tuple[float, float, float], float] | None:
    """Return ``(axis_name, origin, worst_mm)`` if every solid is a body of revolution."""
    solids = _raw_solids(path, fmt)
    results = analyse_solids_of_revolution(path, fmt, list(range(len(solids))))
    if not results or not all(item.is_revolution for item in results):
        return None
    first = results[0]
    if first.axis_name is None or first.axis_origin is None:
        return None
    worst = max(item.worst_mm for item in results)
    if worst > tolerance_mm:
        return None
    return first.axis_name, first.axis_origin, worst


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
    size = _section_plane_size(solid, origin)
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


def write_section_breps(
    path: Path,
    fmt: GeometryFormat,
    cuts: list[tuple[int, Path]],
    axis_name: str,
    origin: tuple[float, float, float],
) -> None:
    """Write one section BREP per body, reading the CAD file once."""
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Common
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace, BRepBuilderAPI_MakePolygon
    from OCP.BRepTools import BRepTools
    from OCP.gp import gp_Pnt
    from OCP.TopAbs import TopAbs_FACE

    solids = _raw_solids(path, fmt)
    model_low, model_high = _bounding_box_of_shapes(solids)
    axes = {"x": (1.0, 0.0, 0.0), "y": (0.0, 1.0, 0.0), "z": (0.0, 0.0, 1.0)}
    radial = {
        "x": ((0.0, 1.0, 0.0), (0.0, 0.0, 1.0)),
        "y": ((1.0, 0.0, 0.0), (0.0, 0.0, 1.0)),
        "z": ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0)),
    }
    if axis_name not in axes:
        raise KernelError("Unknown revolution axis.")
    u0, _w0 = radial[axis_name]
    axis = axes[axis_name]
    for body_index, dest in cuts:
        if body_index < 0 or body_index >= len(solids):
            raise KernelError("Unknown part shape for meshing.")
        solid = solids[body_index]
        size = _section_plane_size(solid, origin, model_low=model_low, model_high=model_high)
        pts = [
            gp_Pnt(*(origin[k] + r * u0[k] + y * axis[k] for k in range(3)))
            for r, y in ((0.0, -size), (size, -size), (size, size), (0.0, size))
        ]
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


def _cad_surface_points(solid: Shape, samples_per_face: int = 10) -> list[Vector]:
    """Sample points on CAD surfaces, not on a triangulation (REQ-ME-016)."""
    from OCP.BRepAdaptor import BRepAdaptor_Curve, BRepAdaptor_Surface
    from OCP.BRepClass import BRepClass_FaceClassifier
    from OCP.gp import gp_Pnt2d
    from OCP.TopAbs import TopAbs_EDGE, TopAbs_IN, TopAbs_ON

    points: list[Vector] = []
    for face_shape in _sub_shapes(solid, TopAbs_FACE):
        face = TopoDS.Face(face_shape)
        adaptor = BRepAdaptor_Surface(face)
        u0, u1 = adaptor.FirstUParameter(), adaptor.LastUParameter()
        v0, v1 = adaptor.FirstVParameter(), adaptor.LastVParameter()
        if not all(math.isfinite(value) for value in (u0, u1, v0, v1)):
            continue
        for i in range(samples_per_face):
            u = u0 + (u1 - u0) * (i + 0.5) / samples_per_face
            for j in range(samples_per_face):
                v = v0 + (v1 - v0) * (j + 0.5) / samples_per_face
                classifier = BRepClass_FaceClassifier(face, gp_Pnt2d(u, v), 1e-7)
                if classifier.State() not in {TopAbs_IN, TopAbs_ON}:
                    continue
                point = adaptor.Value(u, v)
                points.append((point.X(), point.Y(), point.Z()))
        for edge_shape in _sub_shapes(face, TopAbs_EDGE):
            curve = BRepAdaptor_Curve(TopoDS.Edge(edge_shape))
            t0, t1 = curve.FirstParameter(), curve.LastParameter()
            if not (math.isfinite(t0) and math.isfinite(t1)):
                continue
            for k in range(8):
                t = t0 + (t1 - t0) * (k + 0.5) / 8
                point = curve.Value(t)
                points.append((point.X(), point.Y(), point.Z()))
    if not points:
        raise AnalysisFailed("The geometry analysis did not finish.")
    if len(points) > MAX_REVOLUTION_SAMPLES:
        step = len(points) / MAX_REVOLUTION_SAMPLES
        points = [points[int(i * step)] for i in range(MAX_REVOLUTION_SAMPLES)]
    return points


def _section_plane_size(
    solid: Shape,
    origin: Vector,
    *,
    model_low: Vector | None = None,
    model_high: Vector | None = None,
) -> float:
    """Half-plane extent that still reaches a body far from the model centre."""
    low, high = _bounding_box(solid)
    corners = [
        (x, y, z) for x in (low[0], high[0]) for y in (low[1], high[1]) for z in (low[2], high[2])
    ]
    reach = max(math.dist(origin, corner) for corner in corners)
    size = max(reach + math.dist(low, high), math.dist(low, high) * 2.0, 1.0)
    if model_low is not None and model_high is not None:
        size = max(size, math.dist(model_low, model_high))
    return size


def _section_face(
    solid: Shape,
    axis_name: str,
    origin: Vector,
    *,
    model_low: Vector | None = None,
    model_high: Vector | None = None,
) -> Shape:
    """Half-plane section at 0°. An empty cut is a failed analysis (REQ-ME-016)."""
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Common
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace, BRepBuilderAPI_MakePolygon
    from OCP.gp import gp_Pnt

    axes = {"x": (1.0, 0.0, 0.0), "y": (0.0, 1.0, 0.0), "z": (0.0, 0.0, 1.0)}
    radial = {
        "x": ((0.0, 1.0, 0.0), (0.0, 0.0, 1.0)),
        "y": ((1.0, 0.0, 0.0), (0.0, 0.0, 1.0)),
        "z": ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0)),
    }
    if axis_name not in axes:
        raise AnalysisFailed("The geometry analysis did not finish.")
    size = _section_plane_size(solid, origin, model_low=model_low, model_high=model_high)
    u0, _w0 = radial[axis_name]
    axis = axes[axis_name]
    pts = [
        gp_Pnt(*(origin[k] + r * u0[k] + y * axis[k] for k in range(3)))
        for r, y in ((0.0, -size), (size, -size), (size, size), (0.0, size))
    ]
    plane = BRepBuilderAPI_MakeFace(BRepBuilderAPI_MakePolygon(*pts, True).Wire()).Face()
    section = BRepAlgoAPI_Common(plane, solid).Shape()
    faces = _sub_shapes(section, TopAbs_FACE)
    if not faces:
        raise AnalysisFailed("The geometry analysis failed: a section cut returned no face.")
    if len(faces) > 1:
        raise AnalysisFailed("The geometry analysis failed: a section cut returned several faces.")
    return faces[0]


def _face_area_and_centroid(face: Shape) -> tuple[float, Vector]:
    props = GProp_GProps()
    BRepGProp.SurfaceProperties_s(face, props)
    centre = props.CentreOfMass()
    return float(props.Mass()), (centre.X(), centre.Y(), centre.Z())


def _radial_distance(point: Vector, axis_name: str, origin: Vector) -> float:
    axes = {"x": 0, "y": 1, "z": 2}
    axis = axes[axis_name]
    delta = [point[k] - origin[k] for k in range(3)]
    delta[axis] = 0.0
    return math.sqrt(sum(value * value for value in delta))


def _section_touches_axis(face: Shape, axis_name: str, origin: Vector) -> bool:
    from OCP.BRepAdaptor import BRepAdaptor_Curve
    from OCP.TopAbs import TopAbs_EDGE

    for edge_shape in _sub_shapes(face, TopAbs_EDGE):
        curve = BRepAdaptor_Curve(TopoDS.Edge(edge_shape))
        t0, t1 = curve.FirstParameter(), curve.LastParameter()
        for i in range(9):
            t = t0 + (t1 - t0) * i / 8
            point = curve.Value(t)
            if (
                _radial_distance((point.X(), point.Y(), point.Z()), axis_name, origin)
                <= AXIS_CONTACT_MM
            ):
                return True
    return False


def read_section_brep(path: Path) -> Shape:
    from OCP.BRepTools import BRepTools
    from OCP.TopoDS import TopoDS_Shape

    shape = TopoDS_Shape()
    builder = BRep_Builder()
    if not BRepTools.Read_s(shape, str(path), builder):
        raise KernelError("Could not read the section shape for meshing.")
    return shape


def project_points_onto_section_outline(section_brep: Path, points: list[Vector]) -> list[Vector]:
    """Closest points on the section face boundary (REQ-ME-007)."""
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeVertex
    from OCP.BRepExtrema import BRepExtrema_DistShapeShape
    from OCP.gp import gp_Pnt

    face = read_section_brep(section_brep)
    projected: list[Vector] = []
    for point in points:
        vertex = BRepBuilderAPI_MakeVertex(gp_Pnt(*point)).Vertex()
        best: Vector | None = None
        best_dist = float("inf")
        for edge_shape in _sub_shapes(face, TopAbs_EDGE):
            extrema = BRepExtrema_DistShapeShape(vertex, edge_shape)
            if not extrema.IsDone() or extrema.NbSolution() < 1:
                continue
            dist = extrema.Value()
            if dist < best_dist:
                closest = extrema.PointOnShape2(1)
                best = (closest.X(), closest.Y(), closest.Z())
                best_dist = dist
        projected.append(best if best is not None else point)
    return projected


def distances_to_section_outline_mm(section_brep: Path, points: list[Vector]) -> list[float]:
    projected = project_points_onto_section_outline(section_brep, points)
    return [math.dist(a, b) for a, b in zip(points, projected, strict=True)]


# -- section outlines, interference and axial play (spec 010 research R3) ------------------
#
# Ported from ``spikes/042-mesher-idealisation/idealise.py``. Each function cuts the solids
# with the half-plane at angle 0, as the mesher does (spec 009), and works on the planar
# section faces: moving a face radially or along the axis and measuring how far it is from
# another face is enough for bodies of revolution, and boolean cuts at other angles are not
# reliable on B-spline solids (spike 2).

#: Chord deviation of the section outlines (research R3).
OUTLINE_DEFLECTION_MM = 0.002
OUTLINE_ANGLE_RAD = 0.08
#: Bisection stops when the bracket is this narrow (REQ-RN-008: to within 0.005 mm).
SEARCH_RESOLUTION_MM = 0.0005
#: Largest radial move tried when separating two overlapping sections.
MAX_RADIAL_SEARCH_MM = 2.0
#: Largest axial move tried when looking for the flank or a moving part.
MAX_AXIAL_SEARCH_MM = 10.0
#: An overlap of the section faces smaller than this area (mm²) counts as touching.
OVERLAP_AREA_MM2 = 1e-9

_AXES = {"x": (1.0, 0.0, 0.0), "y": (0.0, 1.0, 0.0), "z": (0.0, 0.0, 1.0)}
_RADIAL_U0 = {"x": (0.0, 1.0, 0.0), "y": (1.0, 0.0, 0.0), "z": (1.0, 0.0, 0.0)}


def _section_faces(path: Path, fmt: GeometryFormat, axis_name: str, origin: Vector) -> list[Shape]:
    if axis_name not in _AXES:
        raise KernelError("Unknown revolution axis.")
    solids = _raw_solids(path, fmt)
    low, high = _bounding_box_of_shapes(solids)
    try:
        return [
            _section_face(solid, axis_name, origin, model_low=low, model_high=high)
            for solid in solids
        ]
    except AnalysisFailed as exc:
        raise KernelError(str(exc)) from exc


def _to_rz(point: Shape, axis_name: str, origin: Vector) -> tuple[float, float]:
    d = (point.X() - origin[0], point.Y() - origin[1], point.Z() - origin[2])
    u, a = _RADIAL_U0[axis_name], _AXES[axis_name]
    return (sum(d[k] * u[k] for k in range(3)), sum(d[k] * a[k] for k in range(3)))


def _outline_points(face: Shape, axis_name: str, origin: Vector) -> list[tuple[float, float]]:
    """Outer boundary of a section face, clockwise in (r, z), first point not repeated."""
    from OCP.BRepAdaptor import BRepAdaptor_Curve
    from OCP.BRepTools import BRepTools, BRepTools_WireExplorer
    from OCP.GCPnts import GCPnts_TangentialDeflection

    face = TopoDS.Face(face)
    points: list[tuple[float, float]] = []
    explorer = BRepTools_WireExplorer(BRepTools.OuterWire_s(face), face)
    while explorer.More():
        edge = explorer.Current()
        curve = BRepAdaptor_Curve(edge)
        sampled = GCPnts_TangentialDeflection(curve, OUTLINE_ANGLE_RAD, OUTLINE_DEFLECTION_MM)
        segment = [
            _to_rz(sampled.Value(i), axis_name, origin) for i in range(1, sampled.NbPoints() + 1)
        ]
        if edge.Orientation() == TopAbs_REVERSED:
            segment.reverse()
        if points and math.dist(points[-1], segment[0]) < 1e-6:
            segment = segment[1:]
        points += segment
        explorer.Next()
    if len(points) > 1 and math.dist(points[0], points[-1]) < 1e-6:
        points.pop()
    if len(points) < 3:
        raise KernelError("A section outline has fewer than three points.")
    twice_area = sum(
        a[0] * b[1] - b[0] * a[1] for a, b in zip(points, points[1:] + points[:1], strict=True)
    )
    if twice_area > 0:
        points.reverse()
    return points


def section_outlines(
    path: Path, fmt: GeometryFormat, axis_name: str, origin: Vector
) -> list[Outline]:
    """The section outline of every solid, in file order (research R3)."""
    outlines = []
    for face in _section_faces(path, fmt, axis_name, origin):
        area, centre = _face_area_and_centroid(face)
        d = (centre[0] - origin[0], centre[1] - origin[1], centre[2] - origin[2])
        u, a = _RADIAL_U0[axis_name], _AXES[axis_name]
        centroid = (sum(d[k] * u[k] for k in range(3)), sum(d[k] * a[k] for k in range(3)))
        outlines.append(
            Outline(
                points=tuple(_outline_points(face, axis_name, origin)),
                area_mm2=abs(area),
                centroid=centroid,
            )
        )
    return outlines


def _moved(shape: Shape, vector: Vector) -> Shape:
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
    from OCP.gp import gp_Trsf, gp_Vec

    transform = gp_Trsf()
    transform.SetTranslation(gp_Vec(*vector))
    return BRepBuilderAPI_Transform(shape, transform, True).Shape()


def _clearance(a: Shape, b: Shape) -> float:
    """Distance between two section faces, or minus the square root of their overlap."""
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Common
    from OCP.BRepExtrema import BRepExtrema_DistShapeShape

    area, _ = _face_area_and_centroid(BRepAlgoAPI_Common(a, b).Shape())
    if abs(area) > OVERLAP_AREA_MM2:
        return -math.sqrt(abs(area))
    return float(BRepExtrema_DistShapeShape(a, b).Value())


def _scaled(direction: Vector, length: float) -> Vector:
    return (direction[0] * length, direction[1] * length, direction[2] * length)


def _separation(a: Shape, b: Shape, direction: Vector, limit: float) -> float | None:
    """Smallest move of ``a`` along ``direction`` (at most ``limit``) that clears ``b``."""
    if _clearance(_moved(a, _scaled(direction, limit)), b) < 0:
        return None
    low, high = 0.0, limit
    while high - low > SEARCH_RESOLUTION_MM:
        mid = (low + high) / 2
        if _clearance(_moved(a, _scaled(direction, mid)), b) < 0:
            low = mid
        else:
            high = mid
    return high


#: Step of the scan along the axis; a thinner wall than this could be passed through.
AXIAL_SCAN_STEP_MM = 0.1


def _contact_distance(a: Shape, b: Shape, direction: Vector, limit: float) -> float | None:
    """Largest move of ``a`` along ``direction`` before it touches ``b``: 0 if it touches
    already, ``None`` if it does not within ``limit``. Scans in steps of 0.1 mm, then bisects
    the step in which the two meet."""
    if _clearance(a, b) <= 0:
        return 0.0
    steps = max(1, math.ceil(limit / AXIAL_SCAN_STEP_MM))
    low = 0.0
    for k in range(1, steps + 1):
        high = limit * k / steps
        if _clearance(_moved(a, _scaled(direction, high)), b) <= 0:
            break
        low = high
    else:
        return None
    while high - low > SEARCH_RESOLUTION_MM:
        mid = (low + high) / 2
        if _clearance(_moved(a, _scaled(direction, mid)), b) > 0:
            low = mid
        else:
            high = mid
    return low


def radial_interference(
    path: Path,
    fmt: GeometryFormat,
    index_a: int,
    index_b: int,
    axis_name: str,
    origin: Vector,
) -> float | None:
    """Smallest radial move of solid ``b``'s section that clears solid ``a``'s (REQ-RN-008).

    Positive: ``b`` moves towards the axis (a seal stretched over its seat); negative: ``b``
    moves away from it (a seal pressed into a bore). ``None`` when the sections do not
    overlap. To within 0.001 mm.
    """
    faces = _section_faces(path, fmt, axis_name, origin)
    a, b = faces[index_a], faces[index_b]
    if _clearance(a, b) >= 0:
        return None
    u = _RADIAL_U0[axis_name]
    inward = _separation(b, a, _scaled(u, -1.0), MAX_RADIAL_SEARCH_MM)
    outward = _separation(b, a, u, MAX_RADIAL_SEARCH_MM)
    if inward is None and outward is None:
        raise KernelError("Two overlapping parts cannot be separated by a radial move.")
    if outward is None or (inward is not None and inward <= outward):
        return inward
    return -outward


def axial_play(
    path: Path,
    fmt: GeometryFormat,
    index_a: int,
    index_b: int,
    axis_name: str,
    origin: Vector,
    *,
    direction: int,
    radial_offset_mm: float = 0.0,
) -> float | None:
    """How far solid ``a``'s section moves along the axis before it touches solid ``b``'s.

    ``direction`` is +1 or -1 along the axis. ``a`` is first moved radially by
    ``radial_offset_mm`` (outward if positive), for example a seal stretched by its
    interference (REQ-RN-009). ``None`` if they do not meet within 10 mm.
    """
    if direction not in (1, -1):
        raise KernelError("The direction along the axis must be +1 or -1.")
    faces = _section_faces(path, fmt, axis_name, origin)
    a, b = faces[index_a], faces[index_b]
    if radial_offset_mm:
        a = _moved(a, _scaled(_RADIAL_U0[axis_name], radial_offset_mm))
    along = _scaled(_AXES[axis_name], float(direction))
    return _contact_distance(a, b, along, MAX_AXIAL_SEARCH_MM)
