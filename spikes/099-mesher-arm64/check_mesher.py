"""Spike for issue #99: does the mesher of ADR-013 work in this image?

Builds the section of an O-ring (a disc of radius 0.75 mm at r = 8.2 mm, overall sizes only)
with the CAD kernel of the backend (cadquery-ocp, ADR-007), hands it to Netgen as a BREP file
in the same process, and meshes it as ADR-013 describes: triangles at twice the requested
size, to be split into quadrilaterals. Prints one JSON line.

    python -I check_mesher.py [--no-ocp]
"""

import json
import platform
import sys
import tempfile
import time
from importlib import metadata
from pathlib import Path

REQUESTED_MM = 0.1
RADIUS_MM = 0.75
CENTRE_MM = (8.2, 0.0)


def section_with_ocp(path: Path) -> str:
    from OCP.BRepBuilderAPI import (
        BRepBuilderAPI_MakeEdge,
        BRepBuilderAPI_MakeFace,
        BRepBuilderAPI_MakeWire,
    )
    from OCP.BRepTools import BRepTools
    from OCP.gp import gp_Ax2, gp_Circ, gp_Dir, gp_Pnt

    circle = gp_Circ(gp_Ax2(gp_Pnt(CENTRE_MM[0], CENTRE_MM[1], 0), gp_Dir(0, 0, 1)), RADIUS_MM)
    wire = BRepBuilderAPI_MakeWire(BRepBuilderAPI_MakeEdge(circle).Edge()).Wire()
    face = BRepBuilderAPI_MakeFace(wire).Face()
    BRepTools.Write_s(face, str(path))
    return metadata.version("cadquery-ocp")


def section_with_netgen(path: Path) -> None:
    from netgen.occ import Circle

    Circle(CENTRE_MM, RADIUS_MM).Face().WriteBrep(str(path))


def main() -> None:
    with_ocp = "--no-ocp" not in sys.argv
    out: dict[str, object] = {"machine": platform.machine(), "python": platform.python_version()}
    with tempfile.TemporaryDirectory() as tmp:
        brep = Path(tmp) / "section.brep"
        start = time.perf_counter()
        if with_ocp:
            out["cadquery_ocp"] = section_with_ocp(brep)
        import netgen
        from netgen.meshing import MeshingParameters
        from netgen.occ import OCCGeometry

        if not with_ocp:
            section_with_netgen(brep)
        out["netgen"] = getattr(netgen, "__version__", None) or netgen.config.version
        out["import_s"] = round(time.perf_counter() - start, 2)
        start = time.perf_counter()
        mesh = OCCGeometry(str(brep), dim=2).GenerateMesh(
            MeshingParameters(maxh=2 * REQUESTED_MM, quad_dominated=False)
        )
        out["mesh_s"] = round(time.perf_counter() - start, 3)
        triangles = sum(1 for _ in mesh.Elements2D())
        out["triangles"] = triangles
        out["hex8_after_split"] = 3 * triangles
        out["nodes"] = len(mesh.Points())
    print(json.dumps(out))


if __name__ == "__main__":
    main()
