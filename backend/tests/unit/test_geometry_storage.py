"""US1 file storage under STORAGE_DIR (REQ-SI-009, REQ-SI-013, REQ-SI-017)."""

import hashlib
import io
import os
import time
import uuid
from pathlib import Path

import pytest

from febio_platform.geometry.internal import storage
from febio_platform.geometry.internal.errors import EmptyFile, FileTooLarge


@pytest.fixture(autouse=True)
def storage_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("STORAGE_DIR", str(tmp_path))
    return tmp_path


def test_req_si_017_paths_are_built_from_the_id_only(storage_dir: Path) -> None:
    gid = uuid.uuid4()
    assert storage.source_path(gid) == storage_dir / "geometry" / str(gid) / "source"
    assert storage.preview_path(gid) == storage_dir / "geometry" / str(gid) / "preview.glb"
    assert storage.preview_tmp_path(gid) == storage_dir / "geometry" / str(gid) / "preview.glb.tmp"


def test_req_si_013_write_stream_returns_size_hash_and_first_bytes(storage_dir: Path) -> None:
    gid = uuid.uuid4()
    data = b"ISO-10303-21;" + b"x" * (3 * 1024 * 1024)
    written = storage.write_stream(gid, io.BytesIO(data), max_bytes=len(data))
    assert written.size_bytes == len(data)
    assert written.sha256 == hashlib.sha256(data).hexdigest()
    assert data.startswith(written.first_bytes) and len(written.first_bytes) >= 13
    assert storage.source_path(gid).read_bytes() == data


def test_req_si_013_too_long_stream_is_refused_and_leaves_nothing(storage_dir: Path) -> None:
    gid = uuid.uuid4()
    with pytest.raises(FileTooLarge) as exc:
        storage.write_stream(gid, io.BytesIO(b"x" * 2049), max_bytes=2048)
    assert exc.value.max_bytes == 2048
    assert not (storage_dir / "geometry" / str(gid)).exists()


def test_req_si_013_empty_stream_is_refused_and_leaves_nothing(storage_dir: Path) -> None:
    gid = uuid.uuid4()
    with pytest.raises(EmptyFile):
        storage.write_stream(gid, io.BytesIO(b""), max_bytes=2048)
    assert not (storage_dir / "geometry" / str(gid)).exists()


def test_req_si_009_delete_removes_the_folder_and_is_silent_when_gone(storage_dir: Path) -> None:
    gid = uuid.uuid4()
    storage.write_stream(gid, io.BytesIO(b"abc"), max_bytes=10)
    storage.preview_tmp_path(gid).write_bytes(b"tmp")
    assert storage.delete(gid) is True
    assert not (storage_dir / "geometry" / str(gid)).exists()
    assert storage.delete(gid) is False


def test_req_si_009_old_folders_are_listed_by_id_only(storage_dir: Path) -> None:
    old, young = uuid.uuid4(), uuid.uuid4()
    for gid in (old, young):
        storage.write_stream(gid, io.BytesIO(b"abc"), max_bytes=10)
    stranger = storage_dir / "geometry" / "not-a-uuid"
    stranger.mkdir()
    long_ago = time.time() - 3600
    for path in (storage_dir / "geometry" / str(old), stranger):
        os.utime(path, (long_ago, long_ago))
    assert storage.list_folders_older_than(600) == [old]
    assert storage.list_folders_older_than(600, now=time.time() + 7200) == sorted([old, young])


def test_req_si_009_listing_without_a_storage_folder_is_empty() -> None:
    assert storage.list_folders_older_than(1) == []
