"""Files of a geometry under ``STORAGE_DIR`` (research R6; data-model.md "Files").

Paths are built only from the configured directory and a server-generated UUID, never from
anything the user sent (REQ-SI-017).
"""

import hashlib
import shutil
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

from febio_platform.core.config import get_settings
from febio_platform.geometry.internal.errors import EmptyFile, FileTooLarge
from febio_platform.geometry.internal.validation import SNIFF_BYTES

CHUNK_BYTES = 1024 * 1024


@dataclass(frozen=True)
class WrittenFile:
    """Result of copying an upload to storage."""

    size_bytes: int
    sha256: str
    first_bytes: bytes


def _root() -> Path:
    return get_settings().storage_dir / "geometry"


def folder(geometry_id: uuid.UUID) -> Path:
    return _root() / str(geometry_id)


def source_path(geometry_id: uuid.UUID) -> Path:
    """The uploaded bytes, unchanged."""
    return folder(geometry_id) / "source"


def preview_path(geometry_id: uuid.UUID) -> Path:
    """The finished preview."""
    return folder(geometry_id) / "preview.glb"


def preview_tmp_path(geometry_id: uuid.UUID) -> Path:
    """The preview while the worker is writing it."""
    return folder(geometry_id) / "preview.glb.tmp"


def write_stream(geometry_id: uuid.UUID, stream: BinaryIO, max_bytes: int) -> WrittenFile:
    """Copy ``stream`` to the geometry's ``source`` file, at most ``max_bytes`` (REQ-SI-013).

    On any error the folder is removed again, so a refused upload leaves nothing behind.
    """
    target = source_path(geometry_id)
    target.parent.mkdir(parents=True, exist_ok=False)
    digest = hashlib.sha256()
    size = 0
    first_bytes = b""
    try:
        with target.open("wb") as out:
            while chunk := stream.read(CHUNK_BYTES):
                size += len(chunk)
                if size > max_bytes:
                    raise FileTooLarge(max_bytes)
                if len(first_bytes) < SNIFF_BYTES:
                    first_bytes += chunk[: SNIFF_BYTES - len(first_bytes)]
                digest.update(chunk)
                out.write(chunk)
        if size == 0:
            raise EmptyFile
    except BaseException:
        delete(geometry_id)
        raise
    return WrittenFile(size_bytes=size, sha256=digest.hexdigest(), first_bytes=first_bytes)


def delete(geometry_id: uuid.UUID) -> bool:
    """Remove the geometry's folder. Returns False when it was already gone."""
    path = folder(geometry_id)
    if not path.exists():
        return False
    shutil.rmtree(path, ignore_errors=True)
    return True


def list_folders_older_than(seconds: float, now: float | None = None) -> list[uuid.UUID]:
    """IDs of geometry folders last changed more than ``seconds`` ago.

    Entries whose name is not a UUID were not created by this module and are ignored.
    """
    root = _root()
    if not root.is_dir():
        return []
    limit = (time.time() if now is None else now) - seconds
    found: list[uuid.UUID] = []
    for entry in root.iterdir():
        try:
            geometry_id = uuid.UUID(entry.name)
        except ValueError:
            continue
        if entry.is_dir() and entry.stat().st_mtime < limit:
            found.append(geometry_id)
    return sorted(found)
