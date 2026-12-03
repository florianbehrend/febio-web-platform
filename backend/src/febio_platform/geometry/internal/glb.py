"""Writes the preview as binary glTF 2.0 (REQ-SI-024, research R8). No CAD kernel here."""

import json
import os
import struct
from array import array
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

_FLOAT = 5126
_UNSIGNED_INT = 5125
_ARRAY_BUFFER = 34962
_ELEMENT_ARRAY_BUFFER = 34963
_GLB_MAGIC = 0x46546C67  # "glTF"
_JSON_CHUNK = 0x4E4F534A
_BIN_CHUNK = 0x004E4942


@dataclass(frozen=True)
class GlbMesh:
    """One triangle mesh. ``positions`` and ``normals`` are flat x, y, z lists of equal length."""

    name: str
    positions: Sequence[float]
    normals: Sequence[float]
    indices: Sequence[int]


def _little_endian(values: "array[Any]") -> bytes:
    if struct.pack("=H", 1) != struct.pack("<H", 1):  # pragma: no cover - big-endian hosts
        values = array(values.typecode, values)
        values.byteswap()
    return values.tobytes()


def _bounds(positions: Sequence[float]) -> tuple[list[float], list[float]]:
    axes = [positions[i::3] for i in range(3)]
    return [min(axis) for axis in axes], [max(axis) for axis in axes]


def write_glb(meshes: Sequence[GlbMesh], out: Path) -> None:
    """Write one node and mesh per entry; the node name is the entry's name (the body ID).

    The file is written beside ``out`` and renamed, so ``out`` is never half-written.
    """
    binary = bytearray()
    views: list[dict[str, Any]] = []
    accessors: list[dict[str, Any]] = []
    gltf_meshes: list[dict[str, Any]] = []
    nodes: list[dict[str, Any]] = []

    def add_view(data: bytes, target: int) -> int:
        binary.extend(b"\x00" * (-len(binary) % 4))
        views.append(
            {"buffer": 0, "byteOffset": len(binary), "byteLength": len(data), "target": target}
        )
        binary.extend(data)
        return len(views) - 1

    for mesh in meshes:
        if len(mesh.positions) != len(mesh.normals) or len(mesh.positions) % 3:
            raise ValueError("positions and normals must be x, y, z lists of equal length")
        vertex_count = len(mesh.positions) // 3
        low, high = _bounds(mesh.positions)

        position_view = add_view(_little_endian(array("f", mesh.positions)), _ARRAY_BUFFER)
        accessors.append(
            {
                "bufferView": position_view,
                "componentType": _FLOAT,
                "count": vertex_count,
                "type": "VEC3",
                # glTF requires min and max of POSITION. They are converted to float32 exactly as
                # the stored values are, so they match the data in the file.
                "min": [struct.unpack("<f", struct.pack("<f", v))[0] for v in low],
                "max": [struct.unpack("<f", struct.pack("<f", v))[0] for v in high],
            }
        )
        normal_view = add_view(_little_endian(array("f", mesh.normals)), _ARRAY_BUFFER)
        accessors.append(
            {
                "bufferView": normal_view,
                "componentType": _FLOAT,
                "count": vertex_count,
                "type": "VEC3",
            }
        )
        index_view = add_view(_little_endian(array("I", mesh.indices)), _ELEMENT_ARRAY_BUFFER)
        accessors.append(
            {
                "bufferView": index_view,
                "componentType": _UNSIGNED_INT,
                "count": len(mesh.indices),
                "type": "SCALAR",
            }
        )
        first = len(accessors) - 3
        gltf_meshes.append(
            {
                "primitives": [
                    {
                        "attributes": {"POSITION": first, "NORMAL": first + 1},
                        "indices": first + 2,
                        "mode": 4,
                    }
                ]
            }
        )
        nodes.append({"name": mesh.name, "mesh": len(gltf_meshes) - 1})

    binary.extend(b"\x00" * (-len(binary) % 4))
    document = {
        "asset": {"version": "2.0", "generator": "febio-web-platform"},
        "scene": 0,
        "scenes": [{"nodes": list(range(len(nodes)))}],
        "nodes": nodes,
        "meshes": gltf_meshes,
        "accessors": accessors,
        "bufferViews": views,
        "buffers": [{"byteLength": len(binary)}],
    }
    json_bytes = json.dumps(document, separators=(",", ":")).encode()
    json_bytes += b" " * (-len(json_bytes) % 4)

    total = 12 + 8 + len(json_bytes) + 8 + len(binary)
    partial = out.with_name(out.name + ".part")
    with partial.open("wb") as handle:
        handle.write(struct.pack("<III", _GLB_MAGIC, 2, total))
        handle.write(struct.pack("<II", len(json_bytes), _JSON_CHUNK))
        handle.write(json_bytes)
        handle.write(struct.pack("<II", len(binary), _BIN_CHUNK))
        handle.write(binary)
    os.replace(partial, out)
