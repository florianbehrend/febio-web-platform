"""US1 importing an uploaded geometry in the background.

REQ-SI-009, REQ-SI-015, REQ-SI-016, REQ-SI-018 to REQ-SI-021, REQ-SI-024, REQ-SI-028,
REQ-SI-029, REQ-SI-070.
"""

import json
import struct
import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import update

from febio_platform import geometry, jobs
from febio_platform.core.db import session_scope
from febio_platform.geometry.internal import glb
from febio_platform.geometry.internal.models import Geometry, GeometryBody
from febio_platform.jobs.internal.models import Job
from febio_platform.simulation_setup.internal import service
from febio_platform.simulation_setup.internal.import_job import (
    GeometryImportParams,
    run_geometry_import,
)
from febio_platform.simulation_setup.internal.models import Setup, SetupPart
from tests.fixtures.geometry.generate import EXPECTED_BODIES
from tests.integration.geometry_helpers import (
    count,
    create_setup,
    get_setup,
    job_status,
    stored_folders,
    upload,
)

pytestmark = pytest.mark.integration

RunJobs = Callable[[], list[uuid.UUID]]
Files = Callable[[str], Path]


def _imported(api: TestClient, files: Files, run_jobs: RunJobs, name: str = "assembly.step") -> str:
    setup_id = create_setup(api)
    assert upload(api, setup_id, files(name)).status_code == 202
    run_jobs()
    run_jobs()  # geometry_revolution_analysis submitted after take-over (REQ-ME-016)
    return setup_id


def _fail_job(job_id: str, code: str) -> None:
    with session_scope() as s:
        s.execute(
            update(Job)
            .where(Job.id == uuid.UUID(job_id))
            .values(
                status="failed",
                error_code=code,
                error_message="worker lost",
                finished_at=datetime.now(UTC),
            )
        )


def test_req_si_015_import_creates_one_part_per_solid(
    api: TestClient, fixture_file: Files, run_jobs: RunJobs, log_capture: list[dict[str, object]]
) -> None:
    setup_id = _imported(api, fixture_file, run_jobs)
    setup = get_setup(api, setup_id)

    assert setup["geometry_import"] is None
    info = setup["geometry"]
    # REQ-SI-019: file name, format and upload time are shown.
    assert info["original_filename"] == "assembly.step"
    assert info["format"] == "step"
    assert info["size_bytes"] == fixture_file("assembly.step").stat().st_size
    assert datetime.fromisoformat(info["uploaded_at"]) <= datetime.now(UTC)
    assert info["preview_url"] == f"/api/v1/geometries/{info['geometry_id']}/preview"

    parts = setup["parts"]
    # REQ-SI-021: initial names come from the file.
    assert [p["name"] for p in parts] == ["Assembly", "Assembly.2", "Assembly.3"]
    assert [p["source_name"] for p in parts] == ["Assembly", "Assembly.2", "Assembly.3"]
    for part, expected in zip(parts, EXPECTED_BODIES, strict=True):
        dims = part["dimensions_mm"]
        # REQ-SI-020: dimensions and volume of each part.
        assert (dims["x"], dims["y"], dims["z"]) == pytest.approx(expected.extents, abs=0.01)
        assert part["volume_mm3"] == pytest.approx(expected.volume_mm3, rel=0.01)
        assert part["held_stiff"] is False
        assert part["material"] is None and part["fixation"] is None
        assert part["movement"] is None and part["force"] is None
    # REQ-SI-070: default mesh size is a tenth of the smallest extent.
    assert [p["max_mesh_size_mm"] for p in parts] == pytest.approx([0.45, 0.4, 0.15])
    assert len({p["part_id"] for p in parts} | {p["body_id"] for p in parts}) == 6
    # Quickstart Scenario 4: what is still missing right after an import (REQ-SI-082).
    assert setup["readiness"]["ready"] is False
    assert [finding["code"] for finding in setup["readiness"]["findings"]] == [
        *["material_missing"] * 3,
        "fixation_missing",
        "drive_missing",
        "contacts_missing",
        *["part_unused"] * 3,
    ]

    listed = api.get("/api/v1/setups").json()[0]
    assert (listed["part_count"], listed["geometry_filename"]) == (3, "assembly.step")
    succeeded = [e for e in log_capture if e.get("event") == "geometry_import_succeeded"]
    assert [e["body_count"] for e in succeeded] == [3]


def test_req_si_015_iges_file_is_imported(
    api: TestClient, fixture_file: Files, run_jobs: RunJobs
) -> None:
    setup = get_setup(api, _imported(api, fixture_file, run_jobs, "assembly.iges"))
    assert setup["geometry"]["format"] == "iges"
    assert [p["name"] for p in setup["parts"]] == ["Part 1", "Part 2", "Part 3"]


def test_req_si_024_preview_is_binary_gltf_with_one_node_per_part(
    api: TestClient, fixture_file: Files, run_jobs: RunJobs
) -> None:
    setup_id = create_setup(api)
    pending = upload(api, setup_id, fixture_file("assembly.step")).json()["geometry_import"]
    preview_url = f"/api/v1/geometries/{pending['geometry_id']}/preview"
    assert api.get(preview_url).status_code == 404  # still processing

    run_jobs()
    setup = get_setup(api, setup_id)
    response = api.get(setup["geometry"]["preview_url"])
    assert response.status_code == 200
    assert response.headers["content-type"] == "model/gltf-binary"
    assert response.headers["cache-control"] == "private, max-age=31536000, immutable"
    data = response.content
    assert data[:4] == b"glTF"
    (json_length,) = struct.unpack_from("<I", data, 12)
    document: dict[str, Any] = json.loads(data[20 : 20 + json_length])
    assert [n["name"] for n in document["nodes"]] == [p["body_id"] for p in setup["parts"]]

    unknown = api.get(f"/api/v1/geometries/{uuid.uuid4()}/preview")
    assert unknown.status_code == 404
    assert unknown.headers["content-type"].startswith("application/problem+json")


def test_req_si_016_028_failed_import_keeps_the_previous_geometry(
    api: TestClient,
    storage_dir: Path,
    fixture_file: Files,
    run_jobs: RunJobs,
    log_capture: list[dict[str, object]],
) -> None:
    setup_id = _imported(api, fixture_file, run_jobs)
    part = get_setup(api, setup_id)["parts"][2]
    part_url = f"/api/v1/setups/{setup_id}/parts/{part['part_id']}"
    renamed = api.patch(part_url, json={"name": "O-Ring"})
    assert renamed.status_code == 200
    before = get_setup(api, setup_id)

    assert upload(api, setup_id, fixture_file("open_surfaces.igs"), replace=True).status_code == 202
    (job_id,) = run_jobs()
    assert job_status(job_id) == "failed"

    after = get_setup(api, setup_id)
    failed = after["geometry_import"]
    assert failed["status"] == "failed"
    assert "do not form a closed part" in failed["error_message"]
    assert failed["original_filename"] == "open_surfaces.igs"
    assert after["geometry"] == before["geometry"]
    assert after["parts"] == before["parts"]
    assert [p["name"] for p in after["parts"]] == ["Assembly", "Assembly.2", "O-Ring"]
    assert api.get(after["geometry"]["preview_url"]).status_code == 200
    reasons = [e["reason"] for e in log_capture if e.get("event") == "geometry_import_failed"]
    assert reasons == ["open_surfaces"]

    # A failed import does not block the next upload; its files are removed then.
    assert upload(api, setup_id, fixture_file("assembly.iges"), replace=True).status_code == 202
    assert count(Geometry) == 2 and len(stored_folders(storage_dir)) == 2


def test_req_si_016_file_without_solids_fails_with_a_readable_reason(
    api: TestClient, fixture_file: Files, run_jobs: RunJobs
) -> None:
    setup = get_setup(api, _imported(api, fixture_file, run_jobs, "wire_only.step"))
    assert setup["geometry"] is None and setup["parts"] == []
    assert setup["geometry_import"]["status"] == "failed"
    assert "no solid parts" in setup["geometry_import"]["error_message"]


def test_req_si_028_open_surfaces_beside_solids_fail_the_whole_import(
    api: TestClient, fixture_file: Files, run_jobs: RunJobs
) -> None:
    """Two solids and a third part that does not close: no part is stored, nothing is lost."""
    setup = get_setup(api, _imported(api, fixture_file, run_jobs, "solids_and_open_surfaces.step"))
    assert setup["geometry"] is None and setup["parts"] == []
    assert setup["geometry_import"]["status"] == "failed"
    assert "do not form a closed part" in setup["geometry_import"]["error_message"]
    assert count(GeometryBody) == 0


def test_req_si_016_lost_worker_is_reported_as_failed(api: TestClient, fixture_file: Files) -> None:
    setup_id = create_setup(api)
    pending = upload(api, setup_id, fixture_file("assembly.step")).json()["geometry_import"]
    _fail_job(pending["job_id"], "worker_lost")

    failed = get_setup(api, setup_id)["geometry_import"]
    assert failed["status"] == "failed"
    assert failed["error_message"] == "Processing stopped unexpectedly. Upload the file again."
    assert count(Geometry) == 1  # the row itself still says "processing"


def test_req_si_018_replacement_swaps_parts_and_removes_the_old_geometry(
    api: TestClient, storage_dir: Path, fixture_file: Files, run_jobs: RunJobs
) -> None:
    setup_id = _imported(api, fixture_file, run_jobs)
    old = get_setup(api, setup_id)

    during = upload(api, setup_id, fixture_file("assembly.iges"), replace=True).json()
    # Until the new file is ready the old geometry and its parts stay.
    assert during["geometry"] == old["geometry"] and during["parts"] == old["parts"]
    # REQ-SI-081: not ready while the replacement may still change the parts.
    assert "geometry_processing" not in [f["code"] for f in old["readiness"]["findings"]]
    assert during["readiness"]["ready"] is False
    assert during["readiness"]["findings"][0]["code"] == "geometry_processing"
    run_jobs()

    new = get_setup(api, setup_id)
    assert new["geometry_import"] is None
    assert "geometry_processing" not in [f["code"] for f in new["readiness"]["findings"]]
    assert new["geometry"]["original_filename"] == "assembly.iges"
    assert new["geometry"]["geometry_id"] != old["geometry"]["geometry_id"]
    assert [p["name"] for p in new["parts"]] == ["Part 1", "Part 2", "Part 3"]
    assert not {p["part_id"] for p in new["parts"]} & {p["part_id"] for p in old["parts"]}
    assert count(Geometry) == 1 and count(GeometryBody) == 3 and count(SetupPart) == 3
    assert stored_folders(storage_dir) == [new["geometry"]["geometry_id"]]
    assert api.get(old["geometry"]["preview_url"]).status_code == 404


def test_req_si_015_running_the_import_twice_leaves_one_set_of_parts(
    api: TestClient, fixture_file: Files, run_jobs: RunJobs
) -> None:
    setup_id = _imported(api, fixture_file, run_jobs)
    before = get_setup(api, setup_id)
    params = GeometryImportParams(
        setup_id=uuid.UUID(setup_id), geometry_id=uuid.UUID(before["geometry"]["geometry_id"])
    )
    assert run_geometry_import(params)["part_count"] == 3
    assert get_setup(api, setup_id) == before
    assert count(SetupPart) == 3 and count(GeometryBody) == 3


def test_req_si_029_import_that_never_starts_fails_after_the_time_limit(
    api: TestClient,
    storage_dir: Path,
    fixture_file: Files,
    run_jobs: RunJobs,
    monkeypatch: pytest.MonkeyPatch,
    log_capture: list[dict[str, object]],
) -> None:
    setup_id = create_setup(api)
    first = upload(api, setup_id, fixture_file("assembly.step")).json()["geometry_import"]
    assert get_setup(api, setup_id)["geometry_import"]["status"] == "processing"

    # No worker picks the job up; 10 minutes pass (GEOMETRY_IMPORT_MAX_WAIT_SECONDS = 600).
    later = datetime.now(UTC) + timedelta(seconds=601)
    monkeypatch.setattr(service, "utcnow", lambda: later)
    failed = get_setup(api, setup_id)["geometry_import"]
    assert failed["status"] == "failed"
    assert failed["error_message"] == "Processing did not finish in time. Upload the file again."

    # The designer can upload again; the first upload's files are removed.
    second = upload(api, setup_id, fixture_file("assembly.iges"))
    assert second.status_code == 202
    assert second.json()["geometry_import"]["geometry_id"] != first["geometry_id"]
    assert stored_folders(storage_dir) == [second.json()["geometry_import"]["geometry_id"]]

    # Both jobs run at last: the first discards its work, the second is taken over.
    monkeypatch.setattr(service, "utcnow", lambda: datetime.now(UTC))
    jobs_run = run_jobs()
    assert [job_status(job_id) for job_id in jobs_run] == ["succeeded", "succeeded"]
    setup = get_setup(api, setup_id)
    assert setup["geometry"]["original_filename"] == "assembly.iges"
    assert setup["geometry_import"] is None
    assert count(Geometry) == 1 and count(SetupPart) == 3
    reasons = [e["reason"] for e in log_capture if e.get("event") == "geometry_import_discarded"]
    assert reasons == ["geometry_deleted"]


def test_req_si_029_job_that_runs_after_the_time_limit_keeps_the_previous_geometry(
    api: TestClient,
    fixture_file: Files,
    run_jobs: RunJobs,
    monkeypatch: pytest.MonkeyPatch,
    log_capture: list[dict[str, object]],
) -> None:
    """The designer was told "failed, previous geometry kept"; a late job must not undo that."""
    setup_id = _imported(api, fixture_file, run_jobs)
    part = get_setup(api, setup_id)["parts"][0]
    part_url = f"/api/v1/setups/{setup_id}/parts/{part['part_id']}"
    assert api.patch(part_url, json={"name": "Renamed"}).status_code == 200
    kept = get_setup(api, setup_id)

    assert upload(api, setup_id, fixture_file("assembly.iges"), replace=True).status_code == 202
    # The job waits in the queue for longer than GEOMETRY_IMPORT_MAX_WAIT_SECONDS.
    later = datetime.now(UTC) + timedelta(seconds=601)
    monkeypatch.setattr(service, "utcnow", lambda: later)
    shown = get_setup(api, setup_id)
    assert shown["geometry_import"]["status"] == "failed"

    # The designer does not upload again, and only now a worker runs the job.
    (job_id,) = run_jobs()
    assert job_status(job_id) == "succeeded"
    after = get_setup(api, setup_id)
    assert after == shown  # still reported as failed, nothing else moved
    assert after["geometry"] == kept["geometry"] and after["parts"] == kept["parts"]
    assert after["parts"][0]["name"] == "Renamed"
    reasons = [e["reason"] for e in log_capture if e.get("event") == "geometry_import_discarded"]
    assert reasons == ["timed_out"]

    # A new upload still works and removes the late geometry.
    assert upload(api, setup_id, fixture_file("assembly.iges"), replace=True).status_code == 202
    monkeypatch.setattr(service, "utcnow", lambda: datetime.now(UTC))
    run_jobs()
    done = get_setup(api, setup_id)
    assert done["geometry"]["original_filename"] == "assembly.iges"
    assert done["geometry_import"] is None and count(Geometry) == 1


def test_req_si_029_superseded_import_discards_its_geometry(
    api: TestClient,
    storage_dir: Path,
    fixture_file: Files,
    run_jobs: RunJobs,
    log_capture: list[dict[str, object]],
) -> None:
    """The earlier geometry is processed to the end and only then found to be outdated."""
    setup_id = create_setup(api)
    first = upload(api, setup_id, fixture_file("assembly.step")).json()["geometry_import"]
    # A newer upload replaces the pending one while the first row still exists.
    newer = geometry.store_upload("newer.step", fixture_file("assembly.step").open("rb"))
    with session_scope() as s:
        s.execute(
            update(Setup)
            .where(Setup.id == uuid.UUID(setup_id))
            .values(pending_geometry_id=newer.id)
        )

    run_jobs()
    reasons = [e["reason"] for e in log_capture if e.get("event") == "geometry_import_discarded"]
    assert reasons == ["superseded"]
    assert stored_folders(storage_dir) == [str(newer.id)]
    assert count(SetupPart) == 0
    assert first["geometry_id"] not in stored_folders(storage_dir)


def test_req_si_029_worker_stopped_between_ready_and_take_over(
    api: TestClient, fixture_file: Files, run_jobs: RunJobs
) -> None:
    setup_id = create_setup(api)
    pending = upload(api, setup_id, fixture_file("assembly.step")).json()["geometry_import"]
    # The geometry became ready, but the worker stopped before the setup took it over.
    view = geometry.process_geometry(uuid.UUID(pending["geometry_id"]))
    assert view is not None and view.status == "ready"

    waiting = get_setup(api, setup_id)
    assert waiting["geometry"] is None and waiting["parts"] == []
    assert waiting["geometry_import"]["status"] == "processing"  # the job can still be delivered

    # The job is delivered again: the take-over completes.
    run_jobs()
    done = get_setup(api, setup_id)
    assert done["geometry_import"] is None
    assert len(done["parts"]) == 3 and count(GeometryBody) == 3


def test_req_si_029_ready_geometry_whose_job_failed_is_reported_as_failed(
    api: TestClient, fixture_file: Files
) -> None:
    setup_id = create_setup(api)
    pending = upload(api, setup_id, fixture_file("assembly.step")).json()["geometry_import"]
    geometry.process_geometry(uuid.UUID(pending["geometry_id"]))
    _fail_job(pending["job_id"], "worker_lost")

    setup = get_setup(api, setup_id)
    assert setup["geometry"] is None
    assert setup["geometry_import"]["status"] == "failed"
    # ... and a new upload is accepted.
    assert upload(api, setup_id, fixture_file("assembly.step")).status_code == 202


def test_req_si_009_setup_deleted_while_the_worker_is_computing(
    api: TestClient,
    storage_dir: Path,
    fixture_file: Files,
    run_jobs: RunJobs,
    monkeypatch: pytest.MonkeyPatch,
    log_capture: list[dict[str, object]],
) -> None:
    setup_id = create_setup(api)
    assert upload(api, setup_id, fixture_file("assembly.step")).status_code == 202
    write_glb = glb.write_glb

    def delete_setup_then_write(*args: Any, **kwargs: Any) -> None:
        # The worker has read the file and is about to finish; the designer deletes the setup.
        assert api.delete(f"/api/v1/setups/{setup_id}").status_code == 204
        write_glb(*args, **kwargs)

    monkeypatch.setattr(glb, "write_glb", delete_setup_then_write)
    (job_id,) = run_jobs()

    assert job_status(job_id) == "succeeded"
    assert count(Geometry) == count(GeometryBody) == count(Setup) == count(SetupPart) == 0
    assert stored_folders(storage_dir) == []
    reasons = [e["reason"] for e in log_capture if e.get("event") == "geometry_import_discarded"]
    assert reasons == ["geometry_deleted"]


def test_req_si_009_setup_deleted_between_ready_and_take_over(
    api: TestClient,
    storage_dir: Path,
    fixture_file: Files,
    run_jobs: RunJobs,
    log_capture: list[dict[str, object]],
) -> None:
    setup_id = create_setup(api)
    pending = upload(api, setup_id, fixture_file("assembly.step")).json()["geometry_import"]
    geometry_id = uuid.UUID(pending["geometry_id"])
    geometry.process_geometry(geometry_id)
    # Remove only the setup row, as if its geometry delete had not run yet.
    with session_scope() as s:
        s.execute(update(Setup).values(pending_geometry_id=None))
    assert api.delete(f"/api/v1/setups/{setup_id}").status_code == 204
    assert count(Geometry) == 1

    run_jobs()
    assert count(Geometry) == 0 and stored_folders(storage_dir) == []
    reasons = [e["reason"] for e in log_capture if e.get("event") == "geometry_import_discarded"]
    assert reasons == ["setup_deleted"]


def test_req_si_009_delete_refuses_a_geometry_that_a_setup_uses(
    api: TestClient, storage_dir: Path, fixture_file: Files, run_jobs: RunJobs
) -> None:
    setup_id = _imported(api, fixture_file, run_jobs)
    geometry_id = get_setup(api, setup_id)["geometry"]["geometry_id"]
    with pytest.raises(geometry.GeometryInUse):
        geometry.delete_geometry(uuid.UUID(geometry_id))
    assert count(Geometry) == 1 and stored_folders(storage_dir) == [geometry_id]
    geometry.delete_geometry(uuid.uuid4())  # unknown IDs are ignored


def test_req_si_009_orphan_folders_are_removed_when_a_worker_starts(
    api: TestClient,
    storage_dir: Path,
    fixture_file: Files,
    run_jobs: RunJobs,
    monkeypatch: pytest.MonkeyPatch,
    log_capture: list[dict[str, object]],
) -> None:
    import os
    import time

    setup_id = _imported(api, fixture_file, run_jobs)
    kept = get_setup(api, setup_id)["geometry"]["geometry_id"]
    old_orphan, young_orphan = str(uuid.uuid4()), str(uuid.uuid4())
    long_ago = time.time() - 3600
    for name in (old_orphan, young_orphan):
        (storage_dir / "geometry" / name).mkdir()
    for name in (old_orphan, kept):
        os.utime(storage_dir / "geometry" / name, (long_ago, long_ago))

    assert geometry.remove_orphan_files() == 1
    assert stored_folders(storage_dir) == sorted([kept, young_orphan])
    assert [e["count"] for e in log_capture if e.get("event") == "geometry_orphans_removed"] == [1]
    assert geometry.remove_orphan_files() == 0


# ------------------------------------------------------- dismissing a failed upload


def _dismiss(api: TestClient, setup_id: str) -> Any:
    return api.delete(f"/api/v1/setups/{setup_id}/geometry-import")


def test_req_si_105_dismissing_a_failed_upload_keeps_geometry_parts_and_inputs(
    api: TestClient,
    storage_dir: Path,
    fixture_file: Files,
    run_jobs: RunJobs,
    log_capture: list[dict[str, object]],
) -> None:
    setup_id = _imported(api, fixture_file, run_jobs)
    part = get_setup(api, setup_id)["parts"][2]
    part_url = f"/api/v1/setups/{setup_id}/parts/{part['part_id']}"
    assert api.patch(part_url, json={"name": "O-Ring"}).status_code == 200
    fixation = {"x": True, "y": True, "z": True}
    assert api.put(f"{part_url}/fixation", json=fixation).status_code == 200
    kept = get_setup(api, setup_id)

    assert upload(api, setup_id, fixture_file("open_surfaces.igs"), replace=True).status_code == 202
    run_jobs()
    assert get_setup(api, setup_id)["geometry_import"]["status"] == "failed"
    assert count(Geometry) == 2 and len(stored_folders(storage_dir)) == 2

    response = _dismiss(api, setup_id)
    assert response.status_code == 200, response.text
    dismissed = response.json()
    assert dismissed["geometry_import"] is None
    assert dismissed["geometry"] == kept["geometry"]
    assert dismissed["parts"] == kept["parts"]
    # Also after a new read (a reload of the page), and the failed file is gone.
    assert get_setup(api, setup_id)["geometry_import"] is None
    assert count(Geometry) == 1
    assert stored_folders(storage_dir) == [kept["geometry"]["geometry_id"]]
    changes = [e["change"] for e in log_capture if e.get("event") == "setup_changed"]
    assert changes[-1] == "failed_upload_dismissed"


def test_req_si_105_dismissing_the_only_upload_leaves_a_setup_without_geometry(
    api: TestClient, storage_dir: Path, fixture_file: Files, run_jobs: RunJobs
) -> None:
    setup_id = _imported(api, fixture_file, run_jobs, "wire_only.step")
    assert get_setup(api, setup_id)["geometry_import"]["status"] == "failed"

    response = _dismiss(api, setup_id)
    assert response.status_code == 200
    setup = response.json()
    assert setup["geometry"] is None and setup["geometry_import"] is None and setup["parts"] == []
    assert count(Geometry) == 0 and stored_folders(storage_dir) == []
    # The designer can upload again without confirming a replacement.
    assert upload(api, setup_id, fixture_file("assembly.step")).status_code == 202


def test_req_si_105_dismissing_without_a_failed_upload_changes_nothing(
    api: TestClient, fixture_file: Files, run_jobs: RunJobs
) -> None:
    setup_id = _imported(api, fixture_file, run_jobs)
    before = get_setup(api, setup_id)

    for _ in range(2):
        response = _dismiss(api, setup_id)
        assert response.status_code == 200
        assert response.json() == before
    assert count(Geometry) == 1


def test_req_si_106_dismissing_while_processing_is_refused(
    api: TestClient, storage_dir: Path, fixture_file: Files
) -> None:
    setup_id = create_setup(api)
    assert upload(api, setup_id, fixture_file("assembly.step")).status_code == 202

    response = _dismiss(api, setup_id)
    assert response.status_code == 409
    assert response.headers["content-type"].startswith("application/problem+json")
    assert "still being processed" in response.json()["detail"]
    assert get_setup(api, setup_id)["geometry_import"]["status"] == "processing"
    assert count(Geometry) == 1 and len(stored_folders(storage_dir)) == 1


def test_req_si_106_an_upload_that_starts_in_between_is_not_dismissed(
    api: TestClient,
    fixture_file: Files,
    run_jobs: RunJobs,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The import state is read before the lock; under the lock the upload is another one."""
    setup_id = _imported(api, fixture_file, run_jobs, "wire_only.step")
    stale = service._pending_state(uuid.UUID(setup_id))  # the failed upload
    assert upload(api, setup_id, fixture_file("assembly.step")).status_code == 202
    monkeypatch.setattr(service, "_pending_state", lambda _setup_id: stale)

    response = _dismiss(api, setup_id)
    assert response.status_code == 409
    assert get_setup(api, setup_id)["geometry_import"]["status"] == "processing"
    assert count(Geometry) == 1


def test_req_si_105_dismissing_a_timed_out_upload_discards_its_late_job(
    api: TestClient,
    storage_dir: Path,
    fixture_file: Files,
    run_jobs: RunJobs,
    monkeypatch: pytest.MonkeyPatch,
    log_capture: list[dict[str, object]],
) -> None:
    setup_id = _imported(api, fixture_file, run_jobs)
    kept = get_setup(api, setup_id)
    assert upload(api, setup_id, fixture_file("assembly.iges"), replace=True).status_code == 202
    later = datetime.now(UTC) + timedelta(seconds=601)
    monkeypatch.setattr(service, "utcnow", lambda: later)
    assert get_setup(api, setup_id)["geometry_import"]["status"] == "failed"

    assert _dismiss(api, setup_id).status_code == 200

    # Only now a worker runs the job of the dismissed upload: it changes nothing.
    monkeypatch.setattr(service, "utcnow", lambda: datetime.now(UTC))
    (job_id,) = run_jobs()
    assert job_status(job_id) == "succeeded"
    after = get_setup(api, setup_id)
    assert after["geometry_import"] is None
    assert after["geometry"] == kept["geometry"] and after["parts"] == kept["parts"]
    assert stored_folders(storage_dir) == [kept["geometry"]["geometry_id"]]
    reasons = [e["reason"] for e in log_capture if e.get("event") == "geometry_import_discarded"]
    assert reasons == ["geometry_deleted"]


def test_req_si_105_dismissing_for_an_unknown_setup(api: TestClient) -> None:
    setup_id = str(uuid.uuid4())
    response = _dismiss(api, setup_id)
    assert response.status_code == 404
    assert response.json()["detail"] == f"Setup {setup_id} does not exist."


def test_req_gr_051_import_raises_the_version_for_the_uploader_as_processing(
    api: TestClient, fixture_file: Files, run_jobs: RunJobs
) -> None:
    setup_id = create_setup(api)
    uploaded = upload(api, setup_id, fixture_file("assembly.step"))
    assert uploaded.headers["ETag"] == f'"{uploaded.json()["version"]}"' == '"2"'
    run_jobs()

    setup = get_setup(api, setup_id)
    assert (setup["version"], setup["last_changed_by"]) == (3, "Anna Example")
    refused = api.patch(
        f"/api/v1/setups/{setup_id}", json={"name": "x"}, headers={"If-Match": '"2"'}
    ).json()
    assert refused["last_change_source"] == "processing"
    assert refused["last_changed_by_me"] is True


def test_req_gr_051_change_made_before_the_parts_arrived_is_refused(
    api: TestClient, fixture_file: Files, run_jobs: RunJobs
) -> None:
    setup_id = create_setup(api)
    seen = upload(api, setup_id, fixture_file("assembly.step")).headers["ETag"]
    run_jobs()
    before = get_setup(api, setup_id)

    response = api.patch(
        f"/api/v1/setups/{setup_id}", json={"name": "x"}, headers={"If-Match": seen}
    )

    assert response.status_code == 412
    assert get_setup(api, setup_id) == before


def _last_change(setup_id: str) -> tuple[object, ...]:
    with session_scope() as s:
        setup = s.get_one(Setup, uuid.UUID(setup_id))
        return (
            setup.version,
            setup.last_changed_by,
            setup.last_change_source,
            setup.updated_at,
            setup.pending_geometry_id,
        )


def test_req_gr_051_refused_upload_is_undone_as_a_change_of_its_own(
    api: TestClient, fixture_file: Files, run_jobs: RunJobs, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The version of the upload may have been read, so it is not used again (REQ-GR-053)."""
    setup_id = _imported(api, fixture_file, run_jobs)
    before = _last_change(setup_id)
    version = before[0]
    assert isinstance(version, int)
    assert before[2] == "processing"

    def down(*_: object, **__: object) -> None:
        raise jobs.QueueUnavailable("down")

    monkeypatch.setattr(jobs, "submit_job", down)
    assert upload(api, setup_id, fixture_file("assembly.iges"), replace=True).status_code == 503
    after = _last_change(setup_id)
    assert (after[0], after[2], after[4]) == (version + 2, "request", None)
    assert after[1] == before[1]


def test_req_gr_051_refused_upload_keeps_a_change_that_came_between(
    api: TestClient, fixture_file: Files, run_jobs: RunJobs, monkeypatch: pytest.MonkeyPatch
) -> None:
    setup_id = _imported(api, fixture_file, run_jobs)
    version = _last_change(setup_id)[0]
    assert isinstance(version, int)

    def renamed_then_down(*_: object, **__: object) -> None:
        response = api.patch(f"/api/v1/setups/{setup_id}", json={"name": "In between"})
        assert response.status_code == 200, response.text
        raise jobs.QueueUnavailable("down")

    monkeypatch.setattr(jobs, "submit_job", renamed_then_down)
    assert upload(api, setup_id, fixture_file("assembly.iges"), replace=True).status_code == 503

    after = _last_change(setup_id)
    # The upload is taken back; the upload, the rename and the undoing each have a version.
    assert (after[0], after[2], after[4]) == (version + 3, "request", None)
    assert get_setup(api, setup_id)["name"] == "In between"
