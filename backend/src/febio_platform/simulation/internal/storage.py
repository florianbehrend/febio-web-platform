"""Files of a run under ``STORAGE_DIR/runs/{run_id}/`` (data-model.md "Files on disk").

The start service writes the snapshot, the mesh copy and its description; each attempt writes
its solver input into ``attempt-N/model/`` and keeps the solver's output in
``attempt-N/output/``.
"""

import shutil
import uuid
from collections.abc import Iterable
from pathlib import Path

from febio_platform.core.config import get_settings
from febio_platform.simulation_setup import MeshInfo, MeshPart, SetupSnapshot, load_mesh_part

SNAPSHOT_FILE = "snapshot.json"
MESH_INFO_FILE = "mesh_info.json"
MESH_DIR = "mesh"


def storage_key(run_id: uuid.UUID) -> str:
    """The run's folder relative to ``STORAGE_DIR`` (``simulation_run.storage_key``)."""
    return f"runs/{run_id}"


def run_dir(run_id: uuid.UUID) -> Path:
    return get_settings().storage_dir / storage_key(run_id)


def mesh_dir(run_id: uuid.UUID) -> Path:
    return run_dir(run_id) / MESH_DIR


def attempt_dir(run_id: uuid.UUID, number: int) -> Path:
    return run_dir(run_id) / f"attempt-{number}"


def model_dir(run_id: uuid.UUID, number: int) -> Path:
    """Where the solver adapter writes the attempt's input (and runs it)."""
    return attempt_dir(run_id, number) / "model"


def output_dir(run_id: uuid.UUID, number: int) -> Path:
    """Where the attempt's output files are kept (REQ-RN-032)."""
    return attempt_dir(run_id, number) / "output"


def save_inputs(run_id: uuid.UUID, snapshot: SetupSnapshot, mesh_info: MeshInfo) -> None:
    """Write the snapshot and the mesh description next to the mesh copy (REQ-RN-030)."""
    directory = run_dir(run_id)
    directory.mkdir(parents=True, exist_ok=True)
    (directory / SNAPSHOT_FILE).write_text(snapshot.canonical_json(), encoding="utf-8")
    (directory / MESH_INFO_FILE).write_text(mesh_info.model_dump_json(), encoding="utf-8")


def load_inputs(
    run_id: uuid.UUID,
) -> tuple[SetupSnapshot, MeshInfo, dict[uuid.UUID, MeshPart]]:
    """The run's snapshot, mesh description and part meshes, as stored at its start."""
    directory = run_dir(run_id)
    snapshot = SetupSnapshot.model_validate_json(
        (directory / SNAPSHOT_FILE).read_text(encoding="utf-8")
    )
    info = MeshInfo.model_validate_json((directory / MESH_INFO_FILE).read_text(encoding="utf-8"))
    parts = {p.part_id: load_mesh_part(directory / MESH_DIR / p.file) for p in info.parts}
    return snapshot, info, parts


def keep_outputs(files: Iterable[Path], destination: Path) -> None:
    """Move the solver's output files into ``destination``."""
    destination.mkdir(parents=True, exist_ok=True)
    for path in files:
        if path.is_file():
            shutil.move(path, destination / path.name)


def files_bytes(directory: Path) -> int:
    """Total size of the files below ``directory`` (REQ-RN-062)."""
    if not directory.is_dir():
        return 0
    return sum(p.stat().st_size for p in directory.rglob("*") if p.is_file())


def remove_run_files(run_id: uuid.UUID) -> None:
    shutil.rmtree(run_dir(run_id), ignore_errors=True)
