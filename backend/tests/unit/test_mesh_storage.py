"""Mesh files live under a generation folder (REQ-ME-010, data-model.md)."""

from uuid import uuid4

from febio_platform.simulation_setup.internal import mesh_storage


def test_req_me_010_part_files_use_generation_folder(tmp_path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    from types import SimpleNamespace

    monkeypatch.setattr(
        mesh_storage,
        "get_settings",
        lambda: SimpleNamespace(storage_dir=tmp_path),
    )
    setup_id = uuid4()
    generation_id = uuid4()
    part_id = uuid4()
    mesh = {"dim": 3, "nodes": [[0.0, 0.0, 0.0]], "elements": {"hex8": []}}
    key = mesh_storage.write_part_mesh(setup_id, generation_id, part_id, mesh)
    assert str(generation_id) in key
    assert "parts" in key
    path = mesh_storage.part_path(setup_id, generation_id, part_id)
    assert path.is_file()
    assert path.parent.name == "parts"
    assert path.parent.parent.name == str(generation_id)
    loaded = mesh_storage.read_part_mesh(setup_id, generation_id, part_id)
    assert loaded["nodes"] == mesh["nodes"]
    mesh_storage.delete_generation_files(setup_id, generation_id)
    assert not path.exists()
    mesh_storage.write_part_mesh(setup_id, generation_id, part_id, mesh)
    mesh_storage.delete_mesh_files(setup_id)
    assert not mesh_storage.mesh_root(setup_id).exists()
    assert mesh_storage.storage_key_for_part(generation_id, part_id).endswith(
        f"{part_id}.mesh.json"
    )
