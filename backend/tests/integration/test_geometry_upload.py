"""US1 uploading a geometry file (REQ-SI-010 to REQ-SI-014, REQ-SI-017, REQ-SI-018)."""

import time
import uuid
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from kombu.exceptions import OperationalError

from febio_platform.app.main import create_app
from febio_platform.core import config
from febio_platform.geometry.internal import cad_kernel
from febio_platform.geometry.internal.models import Geometry
from febio_platform.jobs.internal import service as jobs_service
from febio_platform.simulation_setup.internal import service as setup_service
from tests.conftest import make_settings
from tests.integration.geometry_helpers import (
    count,
    create_setup,
    get_setup,
    stored_folders,
    upload,
)
from tests.versioned_client import VersionedClient

pytestmark = pytest.mark.integration

PROBLEM = "application/problem+json"
MIB = 1024 * 1024


def _nothing_stored(storage_dir: Path) -> None:
    assert count(Geometry) == 0
    assert stored_folders(storage_dir) == []


@pytest.fixture
def small_limit_api(api: TestClient, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    """An API whose upload limit is 1024 bytes, signed in like ``api``."""
    monkeypatch.setenv("MAX_UPLOAD_BYTES", "1024")
    config.get_settings.cache_clear()
    client = VersionedClient(create_app(make_settings()), raise_server_exceptions=False)
    client.cookies = api.cookies
    return client


def test_req_si_014_valid_upload_answers_at_once_without_reading_the_file(
    api: TestClient,
    storage_dir: Path,
    fixture_file: Callable[[str], Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def never(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("the CAD kernel must not run in the API process")

    monkeypatch.setattr(cad_kernel, "read_bodies", never)
    setup_id = create_setup(api)
    source = fixture_file("assembly.step")

    started = time.monotonic()
    response = upload(api, setup_id, source, name="../../My Seal.STEP")
    assert time.monotonic() - started < 2.0
    assert response.status_code == 202
    body = response.json()
    assert body["geometry"] is None and body["parts"] == []
    pending = body["geometry_import"]
    assert pending["status"] == "processing"
    assert pending["error_message"] is None
    assert pending["format"] == "step"
    assert pending["original_filename"] == "My Seal.STEP"  # REQ-SI-017: text only
    assert pending["job_id"] is not None

    # REQ-SI-017: the file is stored under a server-generated name.
    (folder,) = stored_folders(storage_dir)
    assert folder == pending["geometry_id"]
    stored = storage_dir / "geometry" / folder
    assert [p.name for p in stored.iterdir()] == ["source"]
    assert (stored / "source").read_bytes() == source.read_bytes()


@pytest.mark.parametrize("name", ["parasolid.x_t", "model.stl", "model"])
def test_req_si_011_unsupported_extension_names_the_formats(
    api: TestClient, storage_dir: Path, fixture_file: Callable[[str], Path], name: str
) -> None:
    setup_id = create_setup(api)
    response = upload(api, setup_id, fixture_file("parasolid.x_t"), name=name)
    assert response.status_code == 415
    assert response.headers["content-type"].startswith(PROBLEM)
    assert "STEP" in response.json()["detail"] and "IGES" in response.json()["detail"]
    _nothing_stored(storage_dir)
    assert get_setup(api, setup_id)["geometry_import"] is None


def test_req_si_012_content_that_does_not_match_the_extension(
    api: TestClient, storage_dir: Path, fixture_file: Callable[[str], Path]
) -> None:
    setup_id = create_setup(api)
    response = upload(api, setup_id, fixture_file("not_step_content.stp"))
    assert response.status_code == 415
    assert "not a readable STEP file" in response.json()["detail"]

    response = upload(api, setup_id, fixture_file("assembly.step"), name="renamed.igs")
    assert response.status_code == 415
    assert "not a readable IGES file" in response.json()["detail"]
    _nothing_stored(storage_dir)


def test_req_si_013_file_over_the_limit_states_the_limit(
    small_limit_api: TestClient, storage_dir: Path, fixture_file: Callable[[str], Path]
) -> None:
    setup_id = create_setup(small_limit_api)
    response = upload(small_limit_api, setup_id, fixture_file("assembly.step"))
    assert response.status_code == 413
    assert response.headers["content-type"].startswith(PROBLEM)
    assert "0.000976562 MB" in response.json()["detail"]
    _nothing_stored(storage_dir)


def test_req_si_013_default_limit_is_stated_in_megabytes(
    api: TestClient, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from febio_platform.simulation_setup import upload_too_large_detail

    assert "50 MB" in upload_too_large_detail()


def test_req_si_013_empty_or_missing_file(
    api: TestClient, storage_dir: Path, tmp_path: Path
) -> None:
    setup_id = create_setup(api)
    empty = tmp_path / "empty.step"
    empty.write_bytes(b"")
    response = upload(api, setup_id, empty)
    assert response.status_code == 422
    assert response.json()["errors"] == [{"field": "body.file", "message": "The file is empty."}]

    response = api.post(f"/api/v1/setups/{setup_id}/geometry")
    assert response.status_code == 422
    assert response.json()["errors"][0]["field"] == "body.file"
    _nothing_stored(storage_dir)


def test_req_si_013_declared_oversized_body_is_refused_before_it_is_read(
    small_limit_api: TestClient, storage_dir: Path, log_capture: list[dict[str, object]]
) -> None:
    setup_id = create_setup(small_limit_api)
    response = small_limit_api.post(
        f"/api/v1/setups/{setup_id}/geometry",
        files={"file": ("big.step", b"ISO-10303-21;" + b"x" * (2 * MIB), "text/plain")},
    )
    assert response.status_code == 413
    assert response.headers["content-type"].startswith(PROBLEM)
    assert "X-Request-ID" in response.headers
    assert "larger than the limit" in response.json()["detail"]
    rejected = [e for e in log_capture if e.get("event") == "geometry_upload_rejected"]
    assert [(e["reason"], e["setup_id"]) for e in rejected] == [("body_too_large", setup_id)]
    assert int(str(rejected[0]["size_bytes"])) > 2 * MIB
    _nothing_stored(storage_dir)


def test_req_si_013_body_without_a_declared_length_is_cut_off_while_it_arrives(
    small_limit_api: TestClient, storage_dir: Path, log_capture: list[dict[str, object]]
) -> None:
    setup_id = create_setup(small_limit_api)
    boundary = "testboundary"
    sent = 0

    def chunks() -> Iterator[bytes]:
        nonlocal sent
        head = (
            f"--{boundary}\r\n"
            'Content-Disposition: form-data; name="file"; filename="big.step"\r\n\r\n'
        ).encode()
        for chunk in [head, *[b"x" * (64 * 1024)] * 64, f"\r\n--{boundary}--\r\n".encode()]:
            sent += len(chunk)
            yield chunk

    response = small_limit_api.post(
        f"/api/v1/setups/{setup_id}/geometry",
        content=chunks(),
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
    )
    assert "content-length" not in response.request.headers
    assert response.status_code == 413
    assert response.headers["content-type"].startswith(PROBLEM)
    rejected = [e for e in log_capture if e.get("event") == "geometry_upload_rejected"]
    assert [e["reason"] for e in rejected] == ["body_too_large"]
    _nothing_stored(storage_dir)


def test_req_si_014_queue_unreachable_stores_nothing(
    api: TestClient,
    storage_dir: Path,
    fixture_file: Callable[[str], Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def unreachable(*_args: object, **_kwargs: object) -> None:
        raise OperationalError("broker unreachable")

    monkeypatch.setattr(jobs_service.run, "apply_async", unreachable)
    setup_id = create_setup(api)
    response = upload(api, setup_id, fixture_file("assembly.step"))
    assert response.status_code == 503
    assert response.headers["content-type"].startswith(PROBLEM)
    _nothing_stored(storage_dir)
    assert get_setup(api, setup_id)["geometry_import"] is None


def test_req_gr_053_a_version_seen_during_a_failed_upload_is_never_used_again(
    api: TestClient, fixture_file: Callable[[str], Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Someone reads the setup between the upload and its end by 503; that version must not
    stand for a later state as well (review of pull request 191)."""
    setup_id = create_setup(api)
    before = get_setup(api, setup_id)["version"]
    seen: list[int] = []

    def unreachable(*_args: object, **_kwargs: object) -> None:
        seen.append(get_setup(api, setup_id)["version"])
        raise OperationalError("broker unreachable")

    monkeypatch.setattr(jobs_service.run, "apply_async", unreachable)
    assert upload(api, setup_id, fixture_file("assembly.step")).status_code == 503
    after = get_setup(api, setup_id)
    assert seen == [before + 1]
    assert after["version"] == before + 2
    assert (after["geometry_import"], after["last_changed_by"]) == (None, "Anna Example")

    url = f"/api/v1/setups/{setup_id}"
    late = api.patch(url, json={"name": "Late"}, headers={"If-Match": f'"{seen[0]}"'})
    assert late.status_code == 412
    assert late.json()["last_changed_by_me"] is True


def test_req_si_018_upload_while_one_is_processing_is_a_conflict(
    api: TestClient, storage_dir: Path, fixture_file: Callable[[str], Path]
) -> None:
    setup_id = create_setup(api)
    assert upload(api, setup_id, fixture_file("assembly.step")).status_code == 202
    for replace in (False, True):
        response = upload(api, setup_id, fixture_file("assembly.step"), replace=replace)
        assert response.status_code == 409
        assert response.headers["content-type"].startswith(PROBLEM)
        assert "still being processed" in response.json()["detail"]
    assert count(Geometry) == 1 and len(stored_folders(storage_dir)) == 1


def test_req_si_018_an_upload_that_starts_in_between_is_a_conflict(
    api: TestClient,
    storage_dir: Path,
    fixture_file: Callable[[str], Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The import state is read before the lock; under the lock the upload is another one."""
    setup_id = create_setup(api)
    stale = setup_service._pending_state(uuid.UUID(setup_id))
    assert upload(api, setup_id, fixture_file("assembly.step")).status_code == 202
    monkeypatch.setattr(setup_service, "_pending_state", lambda _setup_id: stale)

    response = upload(api, setup_id, fixture_file("assembly.step"))
    assert response.status_code == 409
    assert "still being processed" in response.json()["detail"]
    assert count(Geometry) == 1 and len(stored_folders(storage_dir)) == 1


def test_req_si_018_second_upload_needs_confirmation(
    api: TestClient,
    storage_dir: Path,
    fixture_file: Callable[[str], Path],
    run_jobs: Callable[[], list[uuid.UUID]],
) -> None:
    setup_id = create_setup(api)
    assert upload(api, setup_id, fixture_file("assembly.step")).status_code == 202
    run_jobs()
    before = get_setup(api, setup_id)

    response = upload(api, setup_id, fixture_file("assembly.iges"))
    assert response.status_code == 409
    assert "replaced" in response.json()["detail"]
    assert get_setup(api, setup_id) == before
    assert count(Geometry) == 1 and len(stored_folders(storage_dir)) == 1

    assert upload(api, setup_id, fixture_file("assembly.iges"), replace=True).status_code == 202


def test_req_si_014_upload_to_an_unknown_setup(
    api: TestClient, storage_dir: Path, fixture_file: Callable[[str], Path]
) -> None:
    response = upload(api, str(uuid.uuid4()), fixture_file("assembly.step"))
    assert response.status_code == 404
    _nothing_stored(storage_dir)


def test_req_au_010_upload_with_an_unknown_or_ended_session_is_refused_unread(
    api: TestClient, storage_dir: Path
) -> None:
    """The session is checked in the database before the body is read (10 MB sent here)."""
    from tests.asgi_upload import post_large_upload

    status, problem, read = post_large_upload([(b"cookie", b"febio_session=not-a-session")])
    assert (status, problem["title"], read) == (401, "Not authenticated", 0)

    secret = api.cookies.get("febio_session")
    assert secret
    assert api.delete("/api/v1/auth/session").status_code == 204  # sign out: the session ends
    status, problem, read = post_large_upload([(b"cookie", f"febio_session={secret}".encode())])
    assert (status, problem["title"], read) == (401, "Not authenticated", 0)
    _nothing_stored(storage_dir)


def test_req_au_010_upload_with_a_valid_session_is_read(api: TestClient) -> None:
    from tests.asgi_upload import post_large_upload

    secret = api.cookies.get("febio_session")
    headers = [(b"cookie", f"febio_session={secret}".encode()), (b"origin", b"http://testserver")]
    status, problem, read = post_large_upload(headers)
    assert status == 404 and "does not exist" in problem["detail"]  # the setup is unknown
    assert read > 10 * 1024 * 1024
