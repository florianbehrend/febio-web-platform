"""Build a surface-edge glTF for the mesh viewer (REQ-ME-040, REQ-ME-044, research R11)."""

from __future__ import annotations

import struct
import uuid
from pathlib import Path
from typing import Any

from febio_platform.simulation_setup.internal.mesh_storage import ensure_dirs, preview_path


def write_preview_glb(
    setup_id: uuid.UUID,
    part_meshes: list[tuple[uuid.UUID, dict[str, Any]]],
    surface_element_limit: int,
    generation_id: uuid.UUID,
) -> bool:
    """Write ``preview.glb`` with line edges. Return False if over the view limit."""
    edges_by_part: list[tuple[uuid.UUID, list[tuple[list[float], list[float]]]]] = []
    surface_count = 0
    for part_id, mesh in part_meshes:
        faces = _surface_faces(mesh)
        surface_count += len(faces)
        edges_by_part.append((part_id, _surface_edges(mesh)))
    if surface_count > surface_element_limit:
        return False
    ensure_dirs(setup_id, generation_id)
    _write_lines_glb(preview_path(setup_id, generation_id), edges_by_part)
    return True


def _surface_faces(mesh: dict[str, Any]) -> list[tuple[int, ...]]:
    """Faces used by exactly one element (research R11)."""
    count: dict[tuple[int, ...], int] = {}
    original: dict[tuple[int, ...], tuple[int, ...]] = {}
    for kind, conn in mesh["elements"].items():
        for element in conn:
            for face in _local_faces(kind, element):
                key = tuple(sorted(face))
                count[key] = count.get(key, 0) + 1
                original[key] = face
    return [original[key] for key, n in count.items() if n == 1]


def _surface_edges(mesh: dict[str, Any]) -> list[tuple[list[float], list[float]]]:
    """Edges of faces used by exactly one element."""
    nodes = mesh["nodes"]
    edges: dict[tuple[int, int], None] = {}
    for face in _surface_faces(mesh):
        for i, a in enumerate(face):
            b = face[(i + 1) % len(face)]
            edges[(min(a, b), max(a, b))] = None
    return [(nodes[a], nodes[b]) for a, b in edges]


def _local_faces(kind: str, element: list[int]) -> list[tuple[int, ...]]:
    if kind == "hex8":
        hex_faces: tuple[tuple[int, ...], ...] = (
            (0, 1, 2, 3),
            (4, 5, 6, 7),
            (0, 1, 5, 4),
            (1, 2, 6, 5),
            (2, 3, 7, 6),
            (3, 0, 4, 7),
        )
        return [tuple(element[i] for i in face) for face in hex_faces]
    if kind == "tet4":
        tet_faces: tuple[tuple[int, ...], ...] = ((0, 1, 2), (0, 1, 3), (0, 2, 3), (1, 2, 3))
        return [tuple(element[i] for i in face) for face in tet_faces]
    if kind == "penta6":
        penta_faces: tuple[tuple[int, ...], ...] = (
            (0, 1, 2),
            (3, 4, 5),
            (0, 1, 4, 3),
            (1, 2, 5, 4),
            (2, 0, 3, 5),
        )
        return [tuple(element[i] for i in face) for face in penta_faces]
    return []


def _write_lines_glb(
    dest: Path,
    edges_by_part: list[tuple[uuid.UUID, list[tuple[list[float], list[float]]]]],
) -> None:
    """Minimal glTF binary with LINE primitives named by part id (same idea as geometry glb)."""
    import json

    bin_chunks: list[bytes] = []
    accessors: list[dict[str, Any]] = []
    buffer_views: list[dict[str, Any]] = []
    meshes: list[dict[str, Any]] = []
    nodes: list[dict[str, Any]] = []
    offset = 0
    for part_id, edges in edges_by_part:
        if not edges:
            continue
        positions: list[float] = []
        for a, b in edges:
            positions.extend(a[:3])
            positions.extend(b[:3])
        raw = struct.pack(f"<{len(positions)}f", *positions)
        bin_chunks.append(raw)
        byte_length = len(raw)
        buffer_views.append(
            {"buffer": 0, "byteOffset": offset, "byteLength": byte_length, "target": 34962}
        )
        mins = [min(positions[i::3]) for i in range(3)]
        maxs = [max(positions[i::3]) for i in range(3)]
        accessors.append(
            {
                "bufferView": len(buffer_views) - 1,
                "componentType": 5126,
                "count": len(positions) // 3,
                "type": "VEC3",
                "min": mins,
                "max": maxs,
            }
        )
        meshes.append(
            {
                "primitives": [
                    {
                        "attributes": {"POSITION": len(accessors) - 1},
                        "mode": 1,  # LINES
                    }
                ]
            }
        )
        nodes.append({"name": str(part_id), "mesh": len(meshes) - 1})
        offset += byte_length

    binary = b"".join(bin_chunks)
    while len(binary) % 4:
        binary += b"\x00"

    gltf = {
        "asset": {"version": "2.0"},
        "buffers": [{"byteLength": len(binary)}],
        "bufferViews": buffer_views,
        "accessors": accessors,
        "meshes": meshes,
        "nodes": nodes,
        "scenes": [{"nodes": list(range(len(nodes)))}],
        "scene": 0,
    }
    json_bytes = json.dumps(gltf, separators=(",", ":")).encode("utf-8")
    while len(json_bytes) % 4:
        json_bytes += b" "
    total = 12 + 8 + len(json_bytes) + 8 + len(binary)
    header = struct.pack("<4sII", b"glTF", 2, total)
    json_chunk = struct.pack("<I4s", len(json_bytes), b"JSON") + json_bytes
    bin_chunk = struct.pack("<I4s", len(binary), b"BIN\x00") + binary
    dest.write_bytes(header + json_chunk + bin_chunk)
