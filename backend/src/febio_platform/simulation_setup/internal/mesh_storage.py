"""On-disk mesh files under STORAGE_DIR (spec 009 data-model.md)."""

from __future__ import annotations

import json
import shutil
import uuid
from pathlib import Path
from typing import Any, cast

from febio_platform.core.config import get_settings


def mesh_root(setup_id: uuid.UUID) -> Path:
    return get_settings().storage_dir / "setups" / str(setup_id) / "mesh"


def generation_root(setup_id: uuid.UUID, generation_id: uuid.UUID) -> Path:
    return mesh_root(setup_id) / str(generation_id)


def part_path(setup_id: uuid.UUID, generation_id: uuid.UUID, part_id: uuid.UUID) -> Path:
    return generation_root(setup_id, generation_id) / "parts" / f"{part_id}.mesh.json"


def preview_path(setup_id: uuid.UUID, generation_id: uuid.UUID) -> Path:
    return generation_root(setup_id, generation_id) / "preview.glb"


def ensure_dirs(setup_id: uuid.UUID, generation_id: uuid.UUID) -> None:
    (generation_root(setup_id, generation_id) / "parts").mkdir(parents=True, exist_ok=True)


def write_part_mesh(
    setup_id: uuid.UUID,
    generation_id: uuid.UUID,
    part_id: uuid.UUID,
    mesh: dict[str, Any],
) -> str:
    ensure_dirs(setup_id, generation_id)
    path = part_path(setup_id, generation_id, part_id)
    path.write_text(json.dumps(mesh), encoding="utf-8")
    return f"{generation_id}/parts/{part_id}.mesh.json"


def read_part_mesh(
    setup_id: uuid.UUID, generation_id: uuid.UUID, part_id: uuid.UUID
) -> dict[str, Any]:
    return cast(
        dict[str, Any],
        json.loads(part_path(setup_id, generation_id, part_id).read_text(encoding="utf-8")),
    )


def delete_generation_files(setup_id: uuid.UUID, generation_id: uuid.UUID) -> None:
    root = generation_root(setup_id, generation_id)
    if root.exists():
        shutil.rmtree(root, ignore_errors=True)


def delete_mesh_files(setup_id: uuid.UUID) -> None:
    root = mesh_root(setup_id)
    if root.exists():
        shutil.rmtree(root, ignore_errors=True)


def storage_key_for_part(generation_id: uuid.UUID, part_id: uuid.UUID) -> str:
    return f"{generation_id}/parts/{part_id}.mesh.json"
