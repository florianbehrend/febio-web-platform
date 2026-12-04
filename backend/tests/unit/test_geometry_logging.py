"""What the upload of a geometry writes to the log (contracts/configuration-and-logs.md).

REQ-SI-011 to REQ-SI-014, REQ-SI-017. Runs without a database: the row is built in memory.
The events of the import job, of setups and of materials need the database and are checked
in tests/integration/test_setup_logging.py. ``setup_id``, ``request_id`` and ``job_id`` are
bound to the logging context by the request and the job, not passed with each event.
"""

import io
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from febio_platform import geometry
from febio_platform.core import config
from febio_platform.geometry.internal import repository
from febio_platform.geometry.internal.models import Geometry

STEP_CONTENT = b"ISO-10303-21;\nHEADER;\nFILE_DESCRIPTION(('secret part data'),'2;1');\nENDSEC;\n"
Log = list[dict[str, object]]


@pytest.fixture(autouse=True)
def storage_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("STORAGE_DIR", str(tmp_path))
    monkeypatch.setenv("MAX_UPLOAD_BYTES", "1024")
    config.get_settings.cache_clear()
    return tmp_path


@pytest.fixture(autouse=True)
def rows_in_memory(monkeypatch: pytest.MonkeyPatch) -> None:
    def create(
        _session: object, geometry_id: uuid.UUID, name: str, fmt: str, size: int, sha256: str
    ) -> Geometry:
        return Geometry(
            id=geometry_id,
            original_filename=name,
            format=fmt,
            size_bytes=size,
            sha256=sha256,
            status="processing",
            uploaded_at=datetime(2026, 12, 4, tzinfo=UTC),
        )

    monkeypatch.setattr(repository, "create", create)


def _upload(filename: str, content: bytes) -> Any:
    return geometry.store_upload(filename, io.BytesIO(content), session=object())  # type: ignore[arg-type]


def _events(log: Log, name: str) -> Log:
    return [entry for entry in log if entry.get("event") == name]


def test_req_si_014_an_accepted_upload_is_logged_with_its_fields(log_capture: Log) -> None:
    view = _upload("seal.step", STEP_CONTENT)

    [entry] = _events(log_capture, "geometry_upload_accepted")
    assert entry == {
        "event": "geometry_upload_accepted",
        "log_level": "info",
        "geometry_id": str(view.id),
        "format": "step",
        "size_bytes": len(STEP_CONTENT),
        "filename": "seal.step",
    }


def test_req_si_017_the_logged_file_name_is_short_and_has_no_path(log_capture: Log) -> None:
    name = "../../etc/" + "long\x00name\n" * 30 + ".step"
    _upload(name, STEP_CONTENT)

    [entry] = _events(log_capture, "geometry_upload_accepted")
    logged = str(entry["filename"])
    assert len(logged) == 100
    assert "/" not in logged and "\x00" not in logged and "\n" not in logged
    assert logged.startswith("longname")


@pytest.mark.parametrize(
    ("filename", "content", "error", "reason"),
    [
        ("seal.x_t", STEP_CONTENT, geometry.UnsupportedFormat, "unsupported_format"),
        ("seal.step", b"", geometry.EmptyFile, "empty"),
        ("seal.step", b"ISO-10303-21;" + b"x" * 2000, geometry.FileTooLarge, "too_large"),
        ("seal.step", b"this is not a STEP file", geometry.ContentMismatch, "content_mismatch"),
    ],
)
def test_req_si_011_to_013_a_refused_upload_is_logged_with_its_reason(
    log_capture: Log,
    storage_dir: Path,
    filename: str,
    content: bytes,
    error: type[Exception],
    reason: str,
) -> None:
    with pytest.raises(error):
        _upload(filename, content)

    [entry] = _events(log_capture, "geometry_upload_rejected")
    assert (entry["log_level"], entry["reason"]) == ("warning", reason)
    assert set(entry) <= {"event", "log_level", "reason", "size_bytes"}
    assert _events(log_capture, "geometry_upload_accepted") == []
    assert not any(path.is_file() for path in storage_dir.rglob("*"))  # nothing is kept


def test_req_si_017_no_upload_event_contains_file_content_or_a_path(
    log_capture: Log, storage_dir: Path
) -> None:
    _upload("seal.step", STEP_CONTENT)
    with pytest.raises(geometry.ContentMismatch):
        _upload("other.step", b"secret part data, but not a STEP file")

    assert len(log_capture) >= 2
    for entry in log_capture:
        text = repr(entry)
        assert "secret part data" not in text and "ISO-10303" not in text
        assert str(storage_dir) not in text and "/source" not in text
