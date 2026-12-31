"""What entering, duplicating and deleting a setup writes to the log.

contracts/configuration-and-logs.md; REQ-SI-009, REQ-SI-015, REQ-SI-016, REQ-SI-036,
REQ-SI-094. The upload events are checked without a database in
tests/unit/test_geometry_logging.py. ``setup_id`` of the import events, ``request_id`` and
``job_id`` come from the logging context of the request and the job.
"""

import uuid
from collections.abc import Callable
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from febio_platform import identity
from tests.integration.conftest import TEST_SIGN_IN_NAME
from tests.integration.geometry_helpers import create_setup, get_setup, upload
from tests.integration.reference_helpers import enter_reference_case, ok

pytestmark = pytest.mark.integration

Files = Callable[[str], Path]
RunJobs = Callable[[], list[uuid.UUID]]
Log = list[dict[str, object]]


def _events(log: Log, name: str) -> Log:
    return [entry for entry in log if entry.get("event") == name]


def test_req_si_094_every_change_of_a_setup_is_logged_with_what_changed(
    api: TestClient, fixture_file: Files, run_jobs: RunJobs, log_capture: Log
) -> None:
    setup_id, ids = enter_reference_case(api, fixture_file, run_jobs)
    base = f"/api/v1/setups/{setup_id}"
    ok(api.put(f"{base}/parts/{ids['O-Ring']}/force", json={"fx_n": 0, "fy_n": -1, "fz_n": 0}))
    ok(api.patch(base, json={"name": "Renamed"}))
    copy_id = ok(api.post(f"{base}/duplicate"), 201)["setup_id"]
    contact_id = get_setup(api, setup_id)["contacts"][0]["contact_id"]
    ok(api.patch(f"{base}/contacts/{contact_id}", json={"friction_coefficient": 0.01}))
    assert api.delete(f"{base}/contacts/{contact_id}").status_code == 204
    for kind in ("force", "movement", "fixation", "material"):
        for part_id in ids.values():
            ok(api.delete(f"{base}/parts/{part_id}/{kind}"))
    assert api.delete(base).status_code == 204

    changes = _events(log_capture, "setup_changed")
    assert {str(entry["change"]) for entry in changes} == {
        "created",
        "geometry_uploaded",
        "part_renamed",
        "material_assigned",
        "fixation_set",
        "movement_set",
        "force_set",
        "contact_created",
        "mesh_size_set",
        "renamed",
        "duplicated",
        "contact_updated",
        "contact_deleted",
        "force_removed",
        "movement_removed",
        "fixation_removed",
        "material_removed",
        "deleted",
    }
    part_ids = set(ids.values())
    allowed = {"event", "log_level", "setup_id", "change", "account_id", "version"}
    # REQ-OW-053: every change names the acting account.
    actor = str(identity.find_account(TEST_SIGN_IN_NAME).account_id)
    for entry in changes:
        assert entry["log_level"] == "info"
        assert entry["account_id"] == actor
        change = str(entry["change"])
        if change == "duplicated":
            assert (entry["setup_id"], entry["source_setup_id"]) == (copy_id, setup_id)
            assert set(entry) == allowed | {"source_setup_id"}
        elif change.startswith("contact_"):
            assert entry["setup_id"] == setup_id and uuid.UUID(str(entry["contact_id"]))
            assert set(entry) == allowed | {"contact_id"}
        elif change in ("created", "renamed", "deleted", "geometry_uploaded"):
            assert entry["setup_id"] == setup_id and set(entry) == allowed
        else:
            assert entry["setup_id"] == setup_id and entry["part_id"] in part_ids
            assert set(entry) == allowed | {"part_id"}


def test_req_si_015_016_009_the_import_events_carry_their_fields(
    api: TestClient, fixture_file: Files, run_jobs: RunJobs, log_capture: Log, storage_dir: Path
) -> None:
    imported = create_setup(api, "Imported")
    assert upload(api, imported, fixture_file("assembly.step")).status_code == 202
    failing = create_setup(api, "Failing")
    assert upload(api, failing, fixture_file("open_surfaces.igs")).status_code == 202
    deleted = create_setup(api, "Deleted while processing")
    assert upload(api, deleted, fixture_file("assembly.step")).status_code == 202
    assert api.delete(f"/api/v1/setups/{deleted}").status_code == 204
    run_jobs()
    geometry_id = get_setup(api, imported)["geometry"]["geometry_id"]

    [succeeded] = _events(log_capture, "geometry_import_succeeded")
    assert (succeeded["log_level"], succeeded["geometry_id"]) == ("info", geometry_id)
    assert succeeded["body_count"] == 3 and float(str(succeeded["duration_ms"])) >= 0

    [failed] = _events(log_capture, "geometry_import_failed")
    assert (failed["log_level"], failed["reason"]) == ("warning", "open_surfaces")
    assert uuid.UUID(str(failed["geometry_id"]))

    [discarded] = _events(log_capture, "geometry_import_discarded")
    # Deleting the setup removed its upload too, so the job finds no geometry.
    assert (discarded["log_level"], discarded["reason"]) == ("info", "geometry_deleted")
    assert discarded["setup_id"] == deleted and uuid.UUID(str(discarded["geometry_id"]))

    assert api.delete(f"/api/v1/setups/{imported}").status_code == 204
    assert geometry_id in [e["geometry_id"] for e in _events(log_capture, "geometry_deleted")]

    # Nothing of what was logged is file content or a place in the storage directory.
    source = fixture_file("assembly.step").read_text(errors="replace")
    marker = source.splitlines()[5][:40]
    assert marker
    for entry in log_capture:
        text = repr(entry)
        assert str(storage_dir) not in text and marker not in text and "ISO-10303" not in text


def test_req_si_036_every_change_of_a_material_is_logged(api: TestClient, log_capture: Log) -> None:
    body = {
        "name": "NBR 70",
        "model": "neo_hooke",
        "density_kg_m3": 1250,
        "parameters": {"c10_mpa": 0.92, "bulk_modulus_mpa": 183.0},
    }
    material_id = ok(api.post("/api/v1/materials", json=body), 201)["material_id"]
    ok(api.put(f"/api/v1/materials/{material_id}", json={**body, "density_kg_m3": 1300}))
    copy_id = ok(api.post(f"/api/v1/materials/{material_id}/copy"), 201)["material_id"]
    assert api.delete(f"/api/v1/materials/{material_id}").status_code == 204

    entries = _events(log_capture, "material_changed")
    assert [(entry["change"], entry["material_id"]) for entry in entries] == [
        ("created", material_id),
        ("updated", material_id),
        ("copied", copy_id),
        ("deleted", material_id),
    ]
    for entry in entries:
        assert entry["log_level"] == "info"
        assert set(entry) == {
            "event",
            "log_level",
            "material_id",
            "change",
            "account_id",
            "version",
        }
