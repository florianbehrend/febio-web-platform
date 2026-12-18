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
) -> bool:
    """Write ``preview.glb`` with line edges. Return False if over the view limit."""
    edges_by_part: list[tuple[uuid.UUID, list[tuple[list[float], list[float]]]]] = []
    surface_count = 0
    for part_id, mesh in part_meshes:
        edges = _surface_edges(mesh)
        surface_count += len(edges)
        edges_by_part.append((part_id, edges))
    if surface_count > surface_element_limit:
        return False
    ensure_dirs(setup_id)
    _write_lines_glb(preview_path(setup_id), edges_by_part)
    return True


def _surface_edges(mesh: dict[str, Any]) -> list[tuple[list[float], list[float]]]:
    """Unique edges that appear on exactly one face (approximate surface edges)."""
    nodes = mesh["nodes"]
    count: dict[tuple[int, int], int] = {}
    for kind, conn in mesh["elements"].items():
        for element in conn:
            for a, b in _local_edges(kind, element):
                key = (min(a, b), max(a, b))
                count[key] = count.get(key, 0) + 1
    return [(nodes[a], nodes[b]) for (a, b), n in count.items() if n == 1]


def _local_edges(kind: str, element: list[int]) -> list[tuple[int, int]]:
    if kind == "hex8":
        pairs = [
            (0, 1),
            (1, 2),
            (2, 3),
            (3, 0),
            (4, 5),
            (5, 6),
            (6, 7),
            (7, 4),
            (0, 4),
            (1, 5),
            (2, 6),
            (3, 7),
        ]
        return [(element[i], element[j]) for i, j in pairs]
    if kind == "tet4":
        pairs = [(0, 1), (1, 2), (2, 0), (0, 3), (1, 3), (2, 3)]
        return [(element[i], element[j]) for i, j in pairs]
    if kind == "tet10":
        pairs = [(0, 1), (1, 2), (2, 0), (0, 3), (1, 3), (2, 3)]
        return [(element[i], element[j]) for i, j in pairs]
    if kind == "penta6":
        pairs = [(0, 1), (1, 2), (2, 0), (3, 4), (4, 5), (5, 3), (0, 3), (1, 4), (2, 5)]
        return [(element[i], element[j]) for i, j in pairs]
    return []


def _write_lines_glb(
    dest: Path,
    edges_by_part: list[tuple[uuid.UUID, list[tuple[list[float], list[float]]]]],
) -> None:
    """Minimal glTF binary with LINE primitives named by part id (same idea as geometry glb)."""
    import json

    # Flatten all segments into one buffer for simplicity; one mesh per part.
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
    # Pad binary to 4-byte alignment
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
