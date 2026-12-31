"""US1 how the setup endpoints answer, with the service replaced (no database needed).

Covers the mapping of errors to Problem Details (REQ-SI-011 to REQ-SI-013, REQ-SI-018,
REQ-SI-023, REQ-SI-092) and the first readiness rule (REQ-SI-081). The behaviour behind the
endpoints is tested in tests/integration/.
"""

import sys
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from febio_platform import geometry, jobs, simulation_setup
from febio_platform.simulation_setup.internal import service
from febio_platform.simulation_setup.internal.errors import (
    DuplicateConflict,
    MeshSizeTooLarge,
    PartNameTaken,
    PartNotFound,
    SetupNotFound,
    UploadConflict,
)
from febio_platform.simulation_setup.schemas import (
    Dimensions,
    GeometryInfo,
    PartUpdate,
    PartView,
    ReadinessReport,
    SetupDetail,
    SetupSummary,
)
from tests.conftest import TEST_ACCOUNT

NOW = datetime(2026, 12, 3, 12, 0, tzinfo=UTC)
SETUP_ID = uuid.uuid4()
PART_ID = uuid.uuid4()
PROBLEM = "application/problem+json"


@pytest.fixture
def client(authenticated_client: TestClient) -> TestClient:
    """The setup routes need a session (spec 004, REQ-AU-011)."""
    return authenticated_client


def _detail(with_geometry: bool = False) -> SetupDetail:
    info = None
    if with_geometry:
        geometry_id = uuid.uuid4()
        info = GeometryInfo(
            geometry_id=geometry_id,
            original_filename="seal.step",
            format=geometry.GeometryFormat.STEP,
            size_bytes=10,
            uploaded_at=NOW,
            preview_url=f"/api/v1/geometries/{geometry_id}/preview",
        )
    detail = SetupDetail(
        setup_id=SETUP_ID,
        name="Seal",
        geometry=info,
        geometry_import=None,
        parts=[],
        readiness=ReadinessReport(ready=False, findings=[]),
        created_at=NOW,
        updated_at=NOW,
        version=1,
        last_changed_by="Test User",
        last_changed_at=NOW,
        owner_display_name="Test User",
        owner_is_active=True,
        owned_by_me=True,
        may_change=True,
        may_delete=True,
        may_share=True,
        shared_with=[],
    )
    return detail.model_copy(update={"readiness": simulation_setup.evaluate_readiness(detail)})


def _part() -> PartView:
    return PartView(
        part_id=PART_ID,
        body_id=uuid.uuid4(),
        name="O-Ring",
        dimensions_mm=Dimensions(x=17.9, y=1.5, z=17.9),
        volume_mm3=91.0,
        max_mesh_size_mm=0.15,
    )


def _raises(error: Exception) -> Any:
    def raiser(*_args: object, **_kwargs: object) -> None:
        raise error

    return raiser


def _upload(client: TestClient, query: str = "") -> Any:
    return client.post(
        f"/api/v1/setups/{SETUP_ID}/geometry{query}",
        files={"file": ("seal.step", b"ISO-10303-21;", "application/octet-stream")},
    )


def test_req_si_081_readiness_reports_a_missing_geometry() -> None:
    report = _detail().readiness
    assert report.ready is False
    (finding,) = report.findings
    assert (finding.code, finding.severity, finding.step) == (
        "geometry_missing",
        "blocking",
        "geometry",
    )
    # REQ-SI-085: the same setup always gives the same report.
    assert simulation_setup.evaluate_readiness(_detail()) == report


def test_req_si_001_002_endpoints_return_what_the_service_gives(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    summary = SetupSummary(
        setup_id=SETUP_ID,
        name="Seal",
        ready=False,
        part_count=0,
        created_at=NOW,
        updated_at=NOW,
        version=1,
        last_changed_by="Test User",
        last_changed_at=NOW,
        owner_display_name="Test User",
        owner_is_active=True,
        owned_by_me=True,
        may_change=True,
        may_delete=True,
        may_share=True,
        shared_with=[],
    )
    calls: list[tuple[object, ...]] = []
    monkeypatch.setattr(service, "list_setups", lambda viewer: [summary])
    monkeypatch.setattr(
        service, "create_setup", lambda name, actor: calls.append((name, actor)) or _detail()
    )
    monkeypatch.setattr(service, "get_setup", lambda setup_id, viewer: _detail())
    monkeypatch.setattr(
        service,
        "rename_setup",
        lambda setup_id, name, actor, expected_version: (
            calls.append((setup_id, name, actor, expected_version)) or _detail()
        ),
    )
    monkeypatch.setattr(
        service,
        "delete_setup",
        lambda setup_id, actor, expected_version: calls.append((setup_id, actor, expected_version)),
    )

    assert client.get("/api/v1/setups").json()[0]["setup_id"] == str(SETUP_ID)
    created = client.post("/api/v1/setups", json={"name": "  Seal "})
    assert created.status_code == 201 and created.json()["name"] == "Seal"
    assert client.get(f"/api/v1/setups/{SETUP_ID}").status_code == 200
    headers = {"If-Match": '"4"'}
    renamed = client.patch(f"/api/v1/setups/{SETUP_ID}", json={"name": "New"}, headers=headers)
    assert (renamed.status_code, renamed.headers["ETag"]) == (200, '"1"')
    deleted = client.delete(f"/api/v1/setups/{SETUP_ID}")
    assert deleted.status_code == 204 and deleted.content == b""
    # Names arrive trimmed; every call names the signed-in account (spec 006) and passes on the
    # version in If-Match, or that there is none (spec 011).
    actor = TEST_ACCOUNT.account_id
    assert calls == [("Seal", actor), (SETUP_ID, "New", actor, 4), (SETUP_ID, actor, None)]


def test_req_si_002_unknown_setup_is_a_404_problem(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name in ("get_setup", "rename_setup", "delete_setup", "start_geometry_upload"):
        monkeypatch.setattr(service, name, _raises(SetupNotFound(str(SETUP_ID))))
    monkeypatch.setattr(service, "update_part", _raises(SetupNotFound(str(SETUP_ID))))
    for response in (
        client.get(f"/api/v1/setups/{SETUP_ID}"),
        client.patch(f"/api/v1/setups/{SETUP_ID}", json={"name": "x"}),
        client.delete(f"/api/v1/setups/{SETUP_ID}"),
        _upload(client),
        client.patch(f"/api/v1/setups/{SETUP_ID}/parts/{PART_ID}", json={"name": "x"}),
    ):
        assert response.status_code == 404
        assert response.headers["content-type"].startswith(PROBLEM)
        assert response.json()["detail"] == f"Setup {SETUP_ID} does not exist."


def test_req_si_014_upload_passes_name_stream_and_flag_to_the_service(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: dict[str, object] = {}

    def start(
        setup_id: uuid.UUID,
        filename: str,
        stream: Any,
        replace: bool,
        actor: uuid.UUID,
        expected_version: int | None,
    ) -> SetupDetail:
        seen.update(
            setup_id=setup_id,
            filename=filename,
            content=stream.read(),
            replace=replace,
            actor=actor,
            expected_version=expected_version,
        )
        return _detail()

    monkeypatch.setattr(service, "start_geometry_upload", start)
    assert _upload(client, "?replace=true").status_code == 202
    assert seen == {
        "setup_id": SETUP_ID,
        "filename": "seal.step",
        "content": b"ISO-10303-21;",
        "replace": True,
        "actor": TEST_ACCOUNT.account_id,
        "expected_version": None,
    }
    assert _upload(client).status_code == 202
    assert seen["replace"] is False


@pytest.mark.parametrize(
    ("error", "status", "title", "detail"),
    [
        (UploadConflict("Still being processed."), 409, "Conflict", "Still being processed."),
        (
            geometry.UnsupportedFormat("Use STEP or IGES."),
            415,
            "Unsupported Media Type",
            "Use STEP",
        ),
        (geometry.ContentMismatch("Not a STEP file."), 415, "Unsupported Media Type", "Not a STEP"),
        (geometry.FileTooLarge(52_428_800), 413, "Content Too Large", "limit of 50 MB"),
        (jobs.QueueUnavailable("down"), 503, "Service Unavailable", "job queue is unreachable"),
    ],
)
def test_req_si_011_to_018_upload_errors_are_readable_problems(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    error: Exception,
    status: int,
    title: str,
    detail: str,
) -> None:
    monkeypatch.setattr(service, "start_geometry_upload", _raises(error))
    response = _upload(client)
    assert response.status_code == status
    assert response.headers["content-type"].startswith(PROBLEM)
    body = response.json()
    assert body["title"] == title and detail in body["detail"]
    assert body["instance"] == f"/api/v1/setups/{SETUP_ID}/geometry"


def test_req_si_013_empty_file_is_reported_at_the_file_field(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(service, "start_geometry_upload", _raises(geometry.EmptyFile()))
    response = _upload(client)
    assert response.status_code == 422
    assert response.json()["errors"] == [{"field": "body.file", "message": "The file is empty."}]


def test_req_si_022_023_part_rename_answers(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    url = f"/api/v1/setups/{SETUP_ID}/parts/{PART_ID}"
    seen: list[PartUpdate] = []
    monkeypatch.setattr(
        service,
        "update_part",
        lambda setup_id, part_id, change, actor, expected_version: (
            seen.append(change) or service.Versioned(_part(), 2)
        ),
    )
    response = client.patch(url, json={"name": " O-Ring "})
    assert response.status_code == 200 and response.json()["part_id"] == str(PART_ID)
    assert seen == [PartUpdate(name="O-Ring")]

    monkeypatch.setattr(service, "update_part", _raises(PartNotFound(str(PART_ID))))
    response = client.patch(url, json={"name": "x"})
    assert response.status_code == 404 and str(PART_ID) in response.json()["detail"]

    monkeypatch.setattr(service, "update_part", _raises(PartNameTaken("Name already used.")))
    response = client.patch(url, json={"name": "x"})
    assert response.status_code == 422
    assert response.json()["errors"] == [{"field": "body.name", "message": "Name already used."}]


def test_req_si_071_072_mesh_size_answers(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    url = f"/api/v1/setups/{SETUP_ID}/parts/{PART_ID}"
    seen: list[PartUpdate] = []
    monkeypatch.setattr(
        service,
        "update_part",
        lambda setup_id, part_id, change, actor, expected_version: (
            seen.append(change) or service.Versioned(_part(), 2)
        ),
    )
    assert client.patch(url, json={"max_mesh_size_mm": 0.1}).status_code == 200
    assert client.patch(url, json={"name": "O-Ring", "max_mesh_size_mm": 1}).status_code == 200
    assert seen == [
        PartUpdate(max_mesh_size_mm=0.1),
        PartUpdate(name="O-Ring", max_mesh_size_mm=1.0),
    ]

    # REQ-SI-072: not a number, below 0.01 mm, or nothing to change.
    for body in (
        {"max_mesh_size_mm": 0},
        {"max_mesh_size_mm": -0.5},
        {"max_mesh_size_mm": 1e-9},
        {"max_mesh_size_mm": 0.0099},
        {"max_mesh_size_mm": "0.5"},
        {"max_mesh_size_mm": True},
        {},
        {"max_mesh_size_mm": 0.5, "colour": "red"},
    ):
        response = client.patch(url, json=body)
        assert response.status_code == 422, body
        assert response.headers["content-type"].startswith(PROBLEM)
        assert all(error["message"] for error in response.json()["errors"])
    assert len(seen) == 2

    message = (
        "The maximum mesh size cannot be larger than the largest dimension of the part (17.9 mm)."
    )
    monkeypatch.setattr(service, "update_part", _raises(MeshSizeTooLarge(message)))
    response = client.patch(url, json={"max_mesh_size_mm": 50})
    assert response.status_code == 422
    assert response.json()["errors"] == [{"field": "body.max_mesh_size_mm", "message": message}]


def test_req_si_072_a_mesh_size_below_the_minimum_states_the_limit(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    url = f"/api/v1/setups/{SETUP_ID}/parts/{PART_ID}"
    monkeypatch.setattr(
        service, "update_part", lambda *args, **kwargs: service.Versioned(_part(), 2)
    )
    response = client.patch(url, json={"max_mesh_size_mm": 0.0099})
    assert response.status_code == 422
    [error] = response.json()["errors"]
    assert error["field"] == "body.max_mesh_size_mm"
    assert "0.01" in error["message"]
    assert client.patch(url, json={"max_mesh_size_mm": 0.01}).status_code == 200


def test_req_si_006_008_duplicate_answers(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    url = f"/api/v1/setups/{SETUP_ID}/duplicate"
    seen: list[tuple[object, ...]] = []
    monkeypatch.setattr(
        service,
        "duplicate_setup",
        lambda setup_id, name, actor: seen.append((setup_id, name)) or _detail(),
    )
    without_body = client.post(url)
    assert without_body.status_code == 201 and without_body.json()["setup_id"] == str(SETUP_ID)
    assert client.post(url, json={}).status_code == 201
    assert client.post(url, json={"name": "  Friction 0.01 "}).status_code == 201
    assert seen == [(SETUP_ID, None), (SETUP_ID, None), (SETUP_ID, "Friction 0.01")]

    for body in ({"name": ""}, {"name": "x" * 101}, {"name": 5}, {"title": "x"}):
        response = client.post(url, json=body)
        assert response.status_code == 422, body
        assert response.headers["content-type"].startswith(PROBLEM)
    assert len(seen) == 3

    monkeypatch.setattr(service, "duplicate_setup", _raises(SetupNotFound(str(SETUP_ID))))
    response = client.post(url)
    assert response.status_code == 404 and str(SETUP_ID) in response.json()["detail"]

    monkeypatch.setattr(
        service, "duplicate_setup", _raises(DuplicateConflict("Still being processed."))
    )
    response = client.post(url)
    assert response.status_code == 409
    assert response.headers["content-type"].startswith(PROBLEM)
    assert response.json()["detail"] == "Still being processed."


def test_req_si_080_readiness_endpoint_answers(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    url = f"/api/v1/setups/{SETUP_ID}/readiness"
    report = _detail().readiness
    monkeypatch.setattr(service, "get_setup", lambda setup_id, viewer: _detail())
    response = client.get(url)
    assert response.status_code == 200
    assert response.json() == report.model_dump(mode="json")
    assert response.json()["findings"][0] == {
        "code": "geometry_missing",
        "severity": "blocking",
        "message": "Upload a geometry file.",
        "step": "geometry",
        "part_id": None,
        "contact_id": None,
    }

    monkeypatch.setattr(service, "get_setup", _raises(SetupNotFound(str(SETUP_ID))))
    response = client.get(url)
    assert response.status_code == 404
    assert response.headers["content-type"].startswith(PROBLEM)


def test_req_si_024_preview_endpoint(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    # The package exports its APIRouter as ``router``, which hides the module of that name.
    geometry_router = sys.modules["febio_platform.geometry.router"]

    preview = tmp_path / "preview.glb"
    preview.write_bytes(b"glTF-bytes")
    monkeypatch.setattr(geometry_router, "open_preview", lambda geometry_id: preview)
    response = client.get(f"/api/v1/geometries/{uuid.uuid4()}/preview")
    assert response.status_code == 200 and response.content == b"glTF-bytes"
    assert response.headers["content-type"] == "model/gltf-binary"
    assert response.headers["cache-control"] == "private, max-age=31536000, immutable"

    monkeypatch.setattr(geometry_router, "open_preview", _raises(geometry.GeometryNotFound("x")))
    response = client.get(f"/api/v1/geometries/{uuid.uuid4()}/preview")
    assert response.status_code == 404
    assert response.headers["content-type"].startswith(PROBLEM)


def test_req_si_015_job_type_is_registered_once(client: TestClient) -> None:
    assert jobs.is_job_type_registered("geometry_import")
    simulation_setup.register_job_types()  # a second call changes nothing
    assert jobs.is_job_type_registered("geometry_import")
