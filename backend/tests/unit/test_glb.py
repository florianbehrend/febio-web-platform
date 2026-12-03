"""US1 the preview file is valid binary glTF 2.0 (REQ-SI-024)."""

import json
import struct
from pathlib import Path

from febio_platform.geometry.internal.glb import GlbMesh, write_glb

TRIANGLE = GlbMesh(
    name="11111111-1111-4111-8111-111111111111",
    positions=[0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 2.0, 0.0],
    normals=[0.0, 0.0, 1.0] * 3,
    indices=[0, 1, 2],
)
QUAD = GlbMesh(
    name="22222222-2222-4222-8222-222222222222",
    positions=[0.0, 0.0, 5.0, 1.0, 0.0, 5.0, 1.0, 1.0, 5.0, 0.0, 1.0, 5.0],
    normals=[0.0, 0.0, -1.0] * 4,
    indices=[0, 2, 1, 0, 3, 2],
)


def _chunks(data: bytes) -> tuple[dict[str, object], bytes]:
    magic, version, length = struct.unpack_from("<4sII", data, 0)
    assert magic == b"glTF"
    assert version == 2
    assert length == len(data)
    json_length, json_type = struct.unpack_from("<I4s", data, 12)
    assert json_type == b"JSON"
    assert json_length % 4 == 0
    document = json.loads(data[20 : 20 + json_length])
    bin_length, bin_type = struct.unpack_from("<I4s", data, 20 + json_length)
    assert bin_type == b"BIN\x00"
    assert bin_length % 4 == 0
    binary = data[28 + json_length :]
    assert len(binary) == bin_length
    return document, binary


def test_req_si_024_glb_has_one_named_node_per_mesh(tmp_path: Path) -> None:
    out = tmp_path / "preview.glb.tmp"
    write_glb([TRIANGLE, QUAD], out)
    document, binary = _chunks(out.read_bytes())

    assert document["asset"] == {"version": "2.0", "generator": "febio-web-platform"}
    nodes = document["nodes"]
    assert isinstance(nodes, list)
    assert [node["name"] for node in nodes] == [TRIANGLE.name, QUAD.name]
    assert [node["mesh"] for node in nodes] == [0, 1]
    assert document["scenes"] == [{"nodes": [0, 1]}]
    assert document["buffers"] == [{"byteLength": len(binary)}]


def test_req_si_024_accessors_match_the_input(tmp_path: Path) -> None:
    out = tmp_path / "preview.glb"
    write_glb([TRIANGLE, QUAD], out)
    document, binary = _chunks(out.read_bytes())
    accessors = document["accessors"]
    views = document["bufferViews"]
    meshes = document["meshes"]
    assert isinstance(accessors, list) and isinstance(views, list) and isinstance(meshes, list)

    for mesh, source in zip(meshes, (TRIANGLE, QUAD), strict=True):
        primitive = mesh["primitives"][0]
        position = accessors[primitive["attributes"]["POSITION"]]
        normal = accessors[primitive["attributes"]["NORMAL"]]
        index = accessors[primitive["indices"]]
        vertex_count = len(source.positions) // 3
        assert position["count"] == normal["count"] == vertex_count
        assert position["componentType"] == normal["componentType"] == 5126  # FLOAT
        assert position["type"] == normal["type"] == "VEC3"
        assert index["count"] == len(source.indices)
        assert index["componentType"] == 5125  # UNSIGNED_INT
        assert index["type"] == "SCALAR"
        xs, ys, zs = source.positions[0::3], source.positions[1::3], source.positions[2::3]
        assert position["min"] == [min(xs), min(ys), min(zs)]
        assert position["max"] == [max(xs), max(ys), max(zs)]

        view = views[index["bufferView"]]
        start = view["byteOffset"]
        assert start % 4 == 0
        stored = struct.unpack_from(f"<{len(source.indices)}I", binary, start)
        assert list(stored) == source.indices
        view = views[position["bufferView"]]
        stored_positions = struct.unpack_from(
            f"<{len(source.positions)}f", binary, view["byteOffset"]
        )
        assert list(stored_positions) == source.positions


def test_req_si_024_no_partial_file_is_left_under_the_final_name(tmp_path: Path) -> None:
    out = tmp_path / "preview.glb"
    write_glb([TRIANGLE], out)
    assert [p.name for p in tmp_path.iterdir()] == ["preview.glb"]
