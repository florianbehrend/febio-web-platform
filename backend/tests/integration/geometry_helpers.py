"""Helpers shared by the spec 003 integration tests."""

import uuid
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from httpx import Response
from sqlalchemy import func, select

from febio_platform.core.db import session_scope
from febio_platform.geometry.internal.models import Geometry, GeometryBody
from febio_platform.simulation_setup.internal.models import Setup, SetupPart


def create_setup(api: TestClient, name: str = "O-ring seal") -> str:
    response = api.post("/api/v1/setups", json={"name": name})
    assert response.status_code == 201, response.text
    setup_id: str = response.json()["setup_id"]
    return setup_id


def upload(
    api: TestClient, setup_id: str, path: Path, name: str | None = None, replace: bool = False
) -> Response:
    with path.open("rb") as handle:
        return api.post(
            f"/api/v1/setups/{setup_id}/geometry",
            params={"replace": "true"} if replace else None,
            files={"file": (name or path.name, handle, "application/octet-stream")},
        )


def get_setup(api: TestClient, setup_id: str) -> dict[str, Any]:
    response = api.get(f"/api/v1/setups/{setup_id}")
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


def count(model: type[Geometry | GeometryBody | Setup | SetupPart]) -> int:
    with session_scope() as s:
        return s.scalar(select(func.count()).select_from(model)) or 0


def stored_folders(storage_dir: Path) -> list[str]:
    root = storage_dir / "geometry"
    return sorted(p.name for p in root.iterdir()) if root.is_dir() else []


def job_status(job_id: uuid.UUID | str) -> str:
    from febio_platform.jobs.internal.models import Job

    with session_scope() as s:
        job = s.get(Job, uuid.UUID(str(job_id)))
        assert job is not None
        return job.status
