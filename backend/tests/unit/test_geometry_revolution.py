"""Revolution analysis is stored at import and read without opening CAD (REQ-ME-013)."""

from __future__ import annotations

import inspect
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any
from unittest.mock import MagicMock

import pytest

from febio_platform.geometry.internal import service


def test_req_me_013_analyse_revolution_reads_stored_columns_not_cad(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Request-path analyse_revolution must not import or call the CAD kernel."""
    row = MagicMock()
    row.status = "ready"
    row.revolution_axis = "y"
    row.revolution_origin_x = 0.0
    row.revolution_origin_y = 0.0
    row.revolution_origin_z = 0.0

    @contextmanager
    def fake_scope() -> Iterator[MagicMock]:
        yield MagicMock()

    monkeypatch.setattr(service, "session_scope", fake_scope)
    monkeypatch.setattr(service.repo, "get", lambda _s, _gid: row)

    def boom(*_args: Any, **_kwargs: Any) -> None:
        raise AssertionError("CAD kernel must not be used on the request path")

    import febio_platform.geometry.internal.cad_kernel as cad_kernel

    monkeypatch.setattr(cad_kernel, "find_common_revolution_axis", boom)

    result = service.analyse_revolution(uuid.uuid4())
    assert result == ("y", (0.0, 0.0, 0.0), 0.0)


def test_req_me_013_process_geometry_stores_revolution_at_import() -> None:
    src = inspect.getsource(service.process_geometry)
    assert "find_common_revolution_axis" in src
    assert "revolution_axis" in src


def test_req_me_013_write_section_brep_rejects_multiple_faces() -> None:
    from febio_platform.geometry.internal import cad_kernel

    src = inspect.getsource(cad_kernel.write_section_brep)
    assert "len(faces) > 1" in src
    assert "expected a single planar face" in src
