"""US1, US2, US4 the history of a setup (spec 014). Anna owns the setups; Bert is an outsider."""

import json
import time
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from alembic import command
from fastapi.testclient import TestClient
from sqlalchemy import func, inspect, select, text, update
from sqlalchemy.exc import IntegrityError

from febio_platform import identity, jobs
from febio_platform.core.db import get_engine, session_scope
from febio_platform.core.history import change
from febio_platform.jobs.internal.models import Job
from febio_platform.materials import RUBBER_50_SHORE_A_ID, STEEL_ID
from febio_platform.simulation_setup.internal import import_job, service
from febio_platform.simulation_setup.internal import repository as repo
from febio_platform.simulation_setup.internal.models import Setup, SetupHistory
from tests.integration.conftest import (
    ClientAs,
    account_id_of,
    alembic_config,
    deactivate_account,
)
from tests.integration.geometry_helpers import create_setup, get_setup, job_status, upload

pytestmark = pytest.mark.integration

RunJobs = Callable[[], list[uuid.UUID]]
Files = Callable[[str], Path]
Log = list[dict[str, object]]
Entry = dict[str, Any]


def page(api: TestClient, setup_id: str, **params: Any) -> dict[str, Any]:
    response = api.get(f"/api/v1/setups/{setup_id}/history", params=params)
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


def entries(api: TestClient, setup_id: str, **params: Any) -> list[Entry]:
    found: list[Entry] = page(api, setup_id, **{"limit": 200, **params})["entries"]
    return found


def newest(api: TestClient, setup_id: str) -> Entry:
    return entries(api, setup_id)[0]


def shown(
    field: str, old: Any, new: Any, unit: str | None = None, **subject: str
) -> dict[str, Any]:
    return {"field": field, "subject": subject, "old": old, "new": new, "unit": unit}


def rename(api: TestClient, setup_id: str, name: str) -> None:
    response = api.patch(f"/api/v1/setups/{setup_id}", json={"name": name})
    assert response.status_code == 200, response.text


def part_url(ids: dict[str, str], part: str = "part_id") -> str:
    return f"/api/v1/setups/{ids['setup_id']}/parts/{ids[part]}"


def part_name(api: TestClient, ids: dict[str, str], part: str = "part_id") -> str:
    parts = get_setup(api, ids["setup_id"])["parts"]
    return next(str(p["name"]) for p in parts if p["part_id"] == ids[part])


def ok(response: Any) -> dict[str, Any]:
    assert response.is_success, response.text
    body: dict[str, Any] = response.json()
    return body


def new_material(api: TestClient, name: str) -> dict[str, Any]:
    return ok(
        api.post(
            "/api/v1/materials",
            json={
                "name": name,
                "model": "neo_hooke",
                "density_kg_m3": 1250,
                "parameters": {"c10_mpa": 0.92, "bulk_modulus_mpa": 183.0},
            },
        )
    )


def imported(api: TestClient, files: Files, run_jobs: RunJobs, name: str = "assembly.step") -> str:
    setup_id = create_setup(api)
    assert upload(api, setup_id, files(name)).status_code == 202
    run_jobs()
    run_jobs()  # revolution analysis after the take-over
    return setup_id


# --- Storage ----------------------------------------------------------------------------------


def test_req_ch_008_failed_change_leaves_no_entry_and_no_version(api: TestClient) -> None:
    setup_id = create_setup(api)
    before = entries(api, setup_id)
    actor = account_id_of()

    with pytest.raises(RuntimeError), session_scope() as s:
        setup = repo.lock_setup(s, uuid.UUID(setup_id))
        assert setup is not None
        repo.touch(setup, actor, "request", [change("setup.name", "a", "b")])
        s.flush()
        raise RuntimeError("fails after the entry was written")

    assert get_setup(api, setup_id)["version"] == 1
    assert entries(api, setup_id) == before


def test_req_ch_001_a_change_without_a_description_is_refused(api: TestClient) -> None:
    setup_id = create_setup(api)
    for write in (
        lambda setup: repo.touch(setup, None, "request", []),
        lambda setup: repo.record(setup, "shared", None, "request", []),
    ):
        with pytest.raises(ValueError, match="changes"), session_scope() as s:
            write(repo.lock_setup(s, uuid.UUID(setup_id)))
    assert get_setup(api, setup_id)["version"] == 1


def test_req_ch_020_a_system_entry_never_names_an_account(api: TestClient) -> None:
    setup_id = create_setup(api)
    with (
        pytest.raises(IntegrityError, match="ck_setup_history_system_account"),
        session_scope() as s,
    ):
        setup = repo.lock_setup(s, uuid.UUID(setup_id))
        assert setup is not None
        repo.record(setup, "baseline", account_id_of(), "system", [])


def test_req_ch_030_migration_writes_one_baseline_entry_per_existing_setup(
    migrated_database: None, clean_db: None
) -> None:
    cfg = alembic_config()
    command.downgrade(cfg, "0017")
    get_engine().dispose()
    try:
        assert "setup_history" not in inspect(get_engine()).get_table_names()
        with get_engine().begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO setup (id, name, version) VALUES "
                    "(gen_random_uuid(), 'first', 1), (gen_random_uuid(), 'second', 7)"
                )
            )
    finally:
        command.upgrade(cfg, "head")
        get_engine().dispose()

    with session_scope() as s:
        rows = s.execute(
            select(Setup.name, SetupHistory).join(Setup, Setup.id == SetupHistory.setup_id)
        ).all()
        found = {
            name: (row.version, row.kind, row.source, row.account_id, row.changes)
            for name, row in rows
        }
        assert len(rows) == 2
        assert all(row.created_at is not None for _, row in rows)
    assert found == {
        "first": (1, "baseline", "system", None, []),
        "second": (7, "baseline", "system", None, []),
    }


def test_req_ch_061_deleting_a_setup_deletes_its_history(api: TestClient) -> None:
    setup_id, other_id = create_setup(api), create_setup(api, "Other")
    rename(api, setup_id, "New")
    assert api.delete(f"/api/v1/setups/{setup_id}").status_code == 204
    with session_scope() as s:
        left = s.scalars(select(SetupHistory.setup_id)).all()
    assert [str(i) for i in left] == [other_id]
    assert api.get(f"/api/v1/setups/{setup_id}/history").status_code == 404


# --- US1: every input -------------------------------------------------------------------------


def test_req_ch_001_change_writes_one_entry_with_account_time_and_version(
    api: TestClient,
) -> None:
    setup_id = create_setup(api, "Old name")
    before = datetime.now(UTC)
    rename(api, setup_id, "New name")

    first, created = entries(api, setup_id)
    setup = get_setup(api, setup_id)
    assert (first["version"], first["kind"], first["source"]) == (2, "changed", "request")
    assert (first["changed_by"], first["changed_by_me"]) == ("Anna Example", True)
    assert first["changed_at"] == setup["last_changed_at"]
    assert before <= datetime.fromisoformat(first["changed_at"]) <= datetime.now(UTC)
    assert first["changes"] == [shown("setup.name", "Old name", "New name")]
    assert created["version"] == 1


def test_req_ch_002_entry_has_old_and_new_value_with_unit(
    api: TestClient, owned_setup: dict[str, str]
) -> None:
    setup_id = owned_setup["setup_id"]
    name = part_name(api, owned_setup)
    parts = get_setup(api, setup_id)["parts"]
    [old] = [p["max_mesh_size_mm"] for p in parts if p["part_id"] == owned_setup["part_id"]]
    ok(api.patch(part_url(owned_setup), json={"max_mesh_size_mm": 0.123}))
    assert newest(api, setup_id)["changes"] == [
        shown("part.mesh_size", old, 0.123, "mm", part=name)
    ]

    contact = f"/api/v1/setups/{setup_id}/contacts/{owned_setup['contact_id']}"
    ok(api.patch(contact, json={"friction_coefficient": 0.1}))
    [friction] = newest(api, setup_id)["changes"]
    assert (friction["field"], friction["old"], friction["new"]) == ("contact.friction", 0.05, 0.1)
    # In file order, as the input screen shows the pair, whatever order is stored.
    other = part_name(api, owned_setup, "other_part_id")
    assert friction["subject"] == {"part_a": name, "part_b": other}


def test_req_ch_002_a_fixation_is_the_list_of_fixed_directions_and_absent_is_null(
    api: TestClient, owned_setup: dict[str, str]
) -> None:
    setup_id, name = owned_setup["setup_id"], part_name(api, owned_setup)
    url = part_url(owned_setup) + "/fixation"
    ok(api.put(url, json={"x": True, "y": False, "z": True}))
    changed = [shown("part.fixation", ["x", "y", "z"], ["x", "z"], part=name)]
    assert newest(api, setup_id)["changes"] == changed
    ok(api.delete(url))
    assert newest(api, setup_id)["changes"] == [shown("part.fixation", ["x", "z"], None, part=name)]


def test_req_ch_010_movement_and_force_not_along_an_axis_are_recorded_as_vectors(
    api: TestClient, owned_setup: dict[str, str]
) -> None:
    setup_id = owned_setup["setup_id"]
    ok(
        api.put(
            part_url(owned_setup, "other_part_id") + "/movement",
            json={"dx_mm": 1.5, "dy_mm": -3.5, "dz_mm": 0},
        )
    )
    assert newest(api, setup_id)["changes"] == [
        shown(
            "part.movement",
            {"x": 0.0, "y": -4.0, "z": 0.0},
            {"x": 1.5, "y": -3.5, "z": 0.0},
            "mm",
            part=part_name(api, owned_setup, "other_part_id"),
        )
    ]
    ok(
        api.put(
            part_url(owned_setup, "third_part_id") + "/force",
            json={"fx_n": 1, "fy_n": 0, "fz_n": 2},
        )
    )
    assert newest(api, setup_id)["changes"] == [
        shown(
            "part.force",
            {"x": 0.0, "y": -1.0, "z": 0.0},
            {"x": 1.0, "y": 0.0, "z": 2.0},
            "N",
            part=part_name(api, owned_setup, "third_part_id"),
        )
    ]


def test_req_ch_004_entry_keeps_part_name_after_rename_and_delete(
    api: TestClient, owned_setup: dict[str, str], fixture_file: Files, run_jobs: RunJobs
) -> None:
    setup_id, old = owned_setup["setup_id"], part_name(api, owned_setup)
    ok(api.patch(part_url(owned_setup), json={"max_mesh_size_mm": 0.123}))
    before = newest(api, setup_id)
    ok(api.patch(part_url(owned_setup), json={"name": "Housing"}))
    assert newest(api, setup_id)["changes"] == [shown("part.name", old, "Housing", part=old)]

    assert upload(api, setup_id, fixture_file("assembly.iges"), replace=True).status_code == 202
    run_jobs()  # the part is gone
    assert before in entries(api, setup_id)
    assert before["changes"][0]["subject"] == {"part": old}


def test_req_ch_005_one_request_with_two_inputs_writes_one_entry(
    api: TestClient, owned_setup: dict[str, str]
) -> None:
    setup_id = owned_setup["setup_id"]
    before = len(entries(api, setup_id))
    ok(api.patch(part_url(owned_setup), json={"name": "Housing", "max_mesh_size_mm": 0.123}))
    after = entries(api, setup_id)
    assert len(after) == before + 1
    assert [c["field"] for c in after[0]["changes"]] == ["part.name", "part.mesh_size"]


def test_req_ch_006_unchanged_value_writes_no_entry(
    api: TestClient, owned_setup: dict[str, str], log_capture: Log
) -> None:
    """Nor does it raise the version (REQ-GR-051) or log a change that did not happen."""
    setup_id = owned_setup["setup_id"]
    setup, before = get_setup(api, setup_id), entries(api, setup_id)
    part = next(p for p in setup["parts"] if p["part_id"] == owned_setup["part_id"])
    base = f"/api/v1/setups/{setup_id}"
    log_capture.clear()
    same = [
        api.patch(base, json={"name": setup["name"]}),
        api.patch(
            part_url(owned_setup),
            json={"name": part["name"], "max_mesh_size_mm": part["max_mesh_size_mm"]},
        ),
        api.put(part_url(owned_setup) + "/material", json={"material_id": str(STEEL_ID)}),
        api.put(part_url(owned_setup) + "/fixation", json={"x": True, "y": True, "z": True}),
        api.delete(part_url(owned_setup) + "/movement"),
        api.delete(part_url(owned_setup) + "/force"),
        api.patch(
            f"{base}/contacts/{owned_setup['contact_id']}", json={"friction_coefficient": 0.05}
        ),
        api.delete(f"{base}/geometry-import"),
    ]
    assert [r.status_code for r in same] == [200] * len(same)
    assert {r.headers["ETag"] for r in same} == {f'"{setup["version"]}"'}
    assert get_setup(api, setup_id) == setup
    assert entries(api, setup_id) == before
    assert not [e for e in log_capture if e["event"] == "setup_changed"]


def test_req_ch_006_one_of_two_inputs_unchanged_names_only_the_other(
    api: TestClient, owned_setup: dict[str, str]
) -> None:
    name = part_name(api, owned_setup)
    ok(api.patch(part_url(owned_setup), json={"name": name, "max_mesh_size_mm": 0.123}))
    [only] = newest(api, owned_setup["setup_id"])["changes"]
    assert only["field"] == "part.mesh_size"


def test_req_ch_007_created_and_duplicated_first_entries(
    api: TestClient, client_as: ClientAs
) -> None:
    setup_id = create_setup(api, "Seal test")
    [created] = entries(api, setup_id)
    assert (created["version"], created["kind"], created["changes"]) == (1, "created", [])
    rename(api, setup_id, "Seal test 2")

    bert = client_as("bert@example.com", "Bert Example")
    copy = ok(bert.post(f"/api/v1/setups/{setup_id}/duplicate"))
    [first] = entries(bert, copy["setup_id"])
    assert (first["version"], first["kind"], first["source"]) == (1, "duplicated", "request")
    assert first["changed_by"] == "Bert Example"
    assert first["changes"] == [shown("setup.source", None, "Seal test 2")]


def test_req_ch_009_refused_change_writes_no_entry(
    api: TestClient, owned_setup: dict[str, str], client_as: ClientAs
) -> None:
    setup_id = owned_setup["setup_id"]
    before = entries(api, setup_id)
    bert = client_as("bert@example.com", "Bert Example")
    other = part_name(api, owned_setup, "other_part_id")
    refused = [
        (bert.patch(f"/api/v1/setups/{setup_id}", json={"name": "Mine"}), 403),
        (
            api.patch(
                f"/api/v1/setups/{setup_id}", json={"name": "Late"}, headers={"If-Match": '"1"'}
            ),
            412,
        ),
        (api.patch(part_url(owned_setup), json={"max_mesh_size_mm": -1}), 422),
        (api.patch(part_url(owned_setup), json={"name": other, "max_mesh_size_mm": 0.1}), 422),
        (
            api.put(part_url(owned_setup) + "/movement", json={"dx_mm": 1, "dy_mm": 0, "dz_mm": 0}),
            409,
        ),
    ]
    assert [r.status_code for r, _ in refused] == [status for _, status in refused]
    assert entries(api, setup_id) == before


def test_req_ch_012_material_assignment_names_materials_not_parameters(
    api: TestClient, owned_setup: dict[str, str]
) -> None:
    setup_id, name = owned_setup["setup_id"], part_name(api, owned_setup)
    url = part_url(owned_setup) + "/material"
    steel = api.get(f"/api/v1/materials/{STEEL_ID}").json()["name"]
    rubber = api.get(f"/api/v1/materials/{RUBBER_50_SHORE_A_ID}").json()["name"]

    ok(api.put(url, json={"material_id": str(RUBBER_50_SHORE_A_ID)}))
    assert newest(api, setup_id)["changes"] == [shown("part.material", steel, rubber, part=name)]
    ok(api.delete(url))
    assert newest(api, setup_id)["changes"] == [shown("part.material", rubber, None, part=name)]
    ok(api.put(url, json={"material_id": str(STEEL_ID)}))
    assert newest(api, setup_id)["changes"] == [shown("part.material", None, steel, part=name)]


def test_req_ch_012_another_material_with_the_same_name_writes_an_entry(
    api: TestClient, owned_setup: dict[str, str]
) -> None:
    """The stored data decides, not the shown names (REQ-CH-006)."""
    url = part_url(owned_setup) + "/material"
    first = new_material(api, "NBR 70")
    ok(api.put(url, json={"material_id": first["material_id"]}))
    assert api.delete(f"/api/v1/materials/{first['material_id']}").status_code == 204
    second = new_material(api, "NBR 70")
    ok(api.put(url, json={"material_id": second["material_id"]}))
    assert newest(api, owned_setup["setup_id"])["changes"] == [
        shown("part.material", "NBR 70", "NBR 70", part=part_name(api, owned_setup))
    ]


def test_req_ch_012_update_to_current_library_values_raises_the_version_and_writes_an_entry(
    api: TestClient, owned_setup: dict[str, str]
) -> None:
    setup_id, name = owned_setup["setup_id"], part_name(api, owned_setup)
    url = part_url(owned_setup) + "/material"
    material = new_material(api, "NBR 70")
    ok(api.put(url, json={"material_id": material["material_id"]}))
    fields = ("name", "model", "parameters")
    ok(
        api.put(
            f"/api/v1/materials/{material['material_id']}",
            json={**{f: material[f] for f in fields}, "density_kg_m3": 1300},
        )
    )
    before = get_setup(api, setup_id)["version"]

    ok(api.put(url, json={"material_id": material["material_id"]}))
    entry = newest(api, setup_id)
    assert entry["version"] == get_setup(api, setup_id)["version"] == before + 1
    assert entry["changes"] == [shown("part.material_values", 1, 2, part=name, material="NBR 70")]


def test_req_ch_012_assigning_an_unchanged_library_material_again_writes_no_entry(
    api: TestClient, owned_setup: dict[str, str]
) -> None:
    before = get_setup(api, owned_setup["setup_id"])
    history = entries(api, owned_setup["setup_id"])
    url = part_url(owned_setup) + "/material"
    ok(api.put(url, json={"material_id": str(STEEL_ID)}))
    assert get_setup(api, owned_setup["setup_id"]) == before
    assert entries(api, owned_setup["setup_id"]) == history


def test_req_gr_051_a_material_saved_unchanged_keeps_its_version(api: TestClient) -> None:
    material = new_material(api, "NBR 70")
    url = f"/api/v1/materials/{material['material_id']}"
    body = {f: material[f] for f in ("name", "model", "density_kg_m3", "parameters")}
    response = api.put(url, json=body)
    assert (response.status_code, response.headers["ETag"]) == (200, '"1"')
    assert api.get(url).json() == material


def test_req_ch_081_log_events_of_specs_006_and_011_are_unchanged(
    api: TestClient, owned_setup: dict[str, str], log_capture: Log
) -> None:
    log_capture.clear()
    ok(api.patch(part_url(owned_setup), json={"name": "Housing", "max_mesh_size_mm": 0.123}))
    version = get_setup(api, owned_setup["setup_id"])["version"]
    assert [e for e in log_capture if e["event"] == "setup_changed"] == [
        {
            "event": "setup_changed",
            "log_level": "info",
            "setup_id": owned_setup["setup_id"],
            "change": what,
            "version": version,
            "part_id": owned_setup["part_id"],
            "account_id": str(account_id_of()),
        }
        for what in ("part_renamed", "mesh_size_set")
    ]
    assert "Housing" not in str(log_capture)


# --- Reading ----------------------------------------------------------------------------------


def test_req_ch_040_history_is_paged_newest_first(api: TestClient) -> None:
    setup_id = create_setup(api)
    for number in range(4):
        rename(api, setup_id, f"Name {number}")

    first = page(api, setup_id, limit=2)
    # A change in between neither repeats nor skips an entry (research R8).
    rename(api, setup_id, "Meanwhile")
    second = page(api, setup_id, limit=2, cursor=first["next_cursor"])
    third = page(api, setup_id, limit=2, cursor=second["next_cursor"])

    versions = [[e["version"] for e in p["entries"]] for p in (first, second, third)]
    assert versions == [[5, 4], [3, 2], [1]]
    assert first["next_cursor"] and second["next_cursor"] and third["next_cursor"] is None


@pytest.mark.parametrize(
    "params",
    [{"limit": 0}, {"limit": 201}, {"cursor": "x"}, {"after_version": 0}],
    ids=lambda p: next(iter(p)) + "=" + str(next(iter(p.values()))),
)
def test_req_ch_040_invalid_parameters_are_422(api: TestClient, params: dict[str, Any]) -> None:
    response = api.get(f"/api/v1/setups/{create_setup(api)}/history", params=params)
    assert response.status_code == 422
    assert response.json()["errors"][0]["field"] == f"query.{next(iter(params))}"


def test_req_ch_040_outsider_reads_the_same_entries(api: TestClient, client_as: ClientAs) -> None:
    setup_id = create_setup(api)
    rename(api, setup_id, "New")
    bert = client_as("bert@example.com", "Bert Example")
    mine, theirs = entries(api, setup_id), entries(bert, setup_id)
    assert [e.pop("changed_by_me") for e in mine] == [True, True]
    assert [e.pop("changed_by_me") for e in theirs] == [False, False]
    assert mine == theirs


def test_req_ch_042_entries_show_display_name_and_deactivated_mark_and_no_sign_in_name(
    api: TestClient, client_as: ClientAs
) -> None:
    setup_id = create_setup(api)
    bert = client_as("bert@example.com", "Bert Example")
    anna_id = str(account_id_of())
    assert newest(bert, setup_id)["changed_by_deactivated"] is False
    deactivate_account("anna@example.com")
    response = bert.get(f"/api/v1/setups/{setup_id}/history")
    [entry] = response.json()["entries"]
    assert (entry["changed_by"], entry["changed_by_deactivated"]) == ("Anna Example", True)
    assert "anna@example.com" not in response.text
    assert anna_id not in response.text


def test_req_ch_043_unknown_setup_is_not_found(api: TestClient) -> None:
    response = api.get(f"/api/v1/setups/{uuid.uuid4()}/history")
    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/problem+json")


def test_req_ch_080_entries_and_responses_hold_no_sign_in_name_or_file_content(
    api: TestClient, fixture_file: Files, run_jobs: RunJobs
) -> None:
    setup_id = imported(api, fixture_file, run_jobs)
    response = api.get(f"/api/v1/setups/{setup_id}/history")
    with session_scope() as s:
        stored = json.dumps([list(changes) for changes in s.scalars(select(SetupHistory.changes))])
    for body in (response.text, stored):
        assert "assembly.step" in body
        assert "anna@example.com" not in body
        assert "ISO-10303" not in body  # the first line of a STEP file
        assert str(account_id_of()) not in body


def test_req_ch_080_a_failed_read_is_logged_without_names(
    api: TestClient, log_capture: Log, monkeypatch: pytest.MonkeyPatch
) -> None:
    setup_id = create_setup(api, "Secret project")

    def broken(*_: object, **__: object) -> None:
        raise RuntimeError("database gone")

    monkeypatch.setattr(repo, "list_history", broken)
    log_capture.clear()
    assert api.get(f"/api/v1/setups/{setup_id}/history").status_code == 500
    [event] = [e for e in log_capture if e["event"] == "history_read_failed"]
    assert (event["log_level"], event["item_kind"], event["item_id"]) == (
        "error",
        "setup",
        setup_id,
    )
    assert "Secret project" not in str(event)


def test_req_ch_060_sc_004_first_page_of_1000_entries_uses_the_index(api: TestClient) -> None:
    setup_ids = [uuid.UUID(create_setup(api, f"Setup {n}")) for n in range(20)]
    with session_scope() as s:
        s.execute(
            text(
                "INSERT INTO setup_history (setup_id, version, kind, source, changes, created_at) "
                "SELECT setup.id, n, 'changed', 'request', '[{}]', now() "
                "FROM setup, generate_series(2, 1000) AS n ORDER BY n"
            )
        )
        s.execute(text("ANALYZE setup_history"))
        plan = "\n".join(
            s.scalars(
                text(
                    "EXPLAIN SELECT * FROM setup_history WHERE setup_id = :id "
                    "ORDER BY seq DESC LIMIT 51"
                ),
                {"id": setup_ids[0]},
            )
        )
        # Which of the two indexes ordered by ``seq`` is cheaper depends on the statistics.
        assert "Index Scan" in plan
        assert "Sort" not in plan
        assert "Seq Scan" not in plan
        started = time.perf_counter()
        assert len(repo.list_history(s, setup_ids[0], limit=51)) == 51
        assert time.perf_counter() - started < 0.5


# --- US2: since my version --------------------------------------------------------------------


def test_req_ch_041_after_version_returns_exactly_the_entries_with_a_higher_version(
    api: TestClient,
) -> None:
    setup_id = create_setup(api)
    for number in range(3):
        rename(api, setup_id, f"Name {number}")
    assert [e["version"] for e in entries(api, setup_id, after_version=2)] == [4, 3]
    assert entries(api, setup_id, after_version=4) == []
    first = page(api, setup_id, after_version=2, limit=1)
    second = page(api, setup_id, after_version=2, limit=1, cursor=first["next_cursor"])
    assert [e["version"] for e in second["entries"]] == [3]
    assert second["next_cursor"] is None


def _record_sharing(setup_id: str) -> None:
    """An entry that does not raise the version, as spec 011 PR 2 will write it."""
    with session_scope() as s:
        setup = repo.lock_setup(s, uuid.UUID(setup_id))
        assert setup is not None
        sharing = change("sharing", None, "shared", subject={"group": "Seals"})
        repo.record(setup, "shared", account_id_of(), "request", [sharing])


def test_req_ch_041_sharing_entry_at_the_named_version_is_not_returned(api: TestClient) -> None:
    setup_id = create_setup(api)
    _record_sharing(setup_id)
    assert (newest(api, setup_id)["kind"], newest(api, setup_id)["version"]) == ("shared", 1)
    assert entries(api, setup_id, after_version=1) == []
    rename(api, setup_id, "New")
    _record_sharing(setup_id)
    since = entries(api, setup_id, after_version=1)
    assert [(e["kind"], e["version"]) for e in since] == [("shared", 2), ("changed", 2)]


def test_req_ch_045_changes_since_counts_the_same_entries_as_after_version(
    api: TestClient,
) -> None:
    setup_id = create_setup(api)
    _record_sharing(setup_id)
    rename(api, setup_id, "B")
    _record_sharing(setup_id)
    rename(api, setup_id, "C")
    for version in (1, 2, 9):
        refused = api.patch(
            f"/api/v1/setups/{setup_id}",
            json={"name": "D"},
            headers={"If-Match": f'"{version}"'},
        )
        assert refused.status_code == 412
        expected = len(entries(api, setup_id, after_version=version))
        assert refused.json()["changes_since"] == expected
    assert [len(entries(api, setup_id, after_version=v)) for v in (1, 2, 9)] == [3, 1, 0]


@pytest.mark.parametrize("version", [99, 2**31, 10**18 - 1])
def test_req_gr_053_a_version_above_the_current_one_is_refused_with_412(
    api: TestClient, version: int
) -> None:
    """Also one that the version column cannot hold: ``If-Match`` takes up to 18 digits."""
    setup_id = create_setup(api)
    refused = api.patch(
        f"/api/v1/setups/{setup_id}", json={"name": "B"}, headers={"If-Match": f'"{version}"'}
    )
    assert (refused.status_code, refused.json()["changes_since"]) == (412, 0)


def test_req_ch_045_stale_version_answer_states_changes_since(
    api: TestClient, owned_setup: dict[str, str], owned_material: dict[str, str]
) -> None:
    setup_id = owned_setup["setup_id"]
    version = get_setup(api, setup_id)["version"]
    ok(api.patch(part_url(owned_setup), json={"name": "Housing"}))
    ok(api.patch(part_url(owned_setup), json={"name": "Seat"}))
    refused = api.delete(part_url(owned_setup) + "/fixation", headers={"If-Match": f'"{version}"'})
    assert (refused.status_code, refused.json()["changes_since"]) == (412, 2)

    # A material has no entries yet (PR B), so there is nothing to offer.
    material = f"/api/v1/materials/{owned_material['material_id']}"
    refused = api.delete(material, headers={"If-Match": '"5"'})
    assert (refused.status_code, refused.json()["changes_since"]) == (412, 0)


# --- US4: geometry ----------------------------------------------------------------------------


def test_req_ch_013_upload_entry_names_the_uploaded_file_and_not_a_changed_geometry(
    api: TestClient, fixture_file: Files, run_jobs: RunJobs
) -> None:
    setup_id = imported(api, fixture_file, run_jobs)
    before = get_setup(api, setup_id)
    assert upload(api, setup_id, fixture_file("open_surfaces.igs"), replace=True).status_code == 202
    entry = newest(api, setup_id)
    assert (entry["kind"], entry["source"], entry["version"]) == (
        "changed",
        "request",
        before["version"] + 1,
    )
    assert entry["changes"] == [shown("geometry.pending_file", None, "open_surfaces.igs")]
    assert get_setup(api, setup_id)["geometry"] == before["geometry"]

    run_jobs()  # it fails; the next upload replaces it
    assert upload(api, setup_id, fixture_file("assembly.iges"), replace=True).status_code == 202
    assert newest(api, setup_id)["changes"] == [
        shown("geometry.pending_file", "open_surfaces.igs", "assembly.iges")
    ]


def test_req_ch_013_upload_with_the_same_file_name_raises_the_version_and_writes_an_entry(
    api: TestClient, fixture_file: Files, run_jobs: RunJobs
) -> None:
    setup_id = create_setup(api)
    broken = fixture_file("open_surfaces.igs")
    assert upload(api, setup_id, broken).status_code == 202
    run_jobs()
    version = get_setup(api, setup_id)["version"]
    assert upload(api, setup_id, broken).status_code == 202
    entry = newest(api, setup_id)
    assert entry["version"] == version + 1
    assert entry["changes"] == [
        shown("geometry.pending_file", "open_surfaces.igs", "open_surfaces.igs")
    ]


def _queue_down_after(
    monkeypatch: pytest.MonkeyPatch, meanwhile: Callable[[], None] = lambda: None
) -> None:
    def down(*_: object, **__: object) -> None:
        meanwhile()
        raise jobs.QueueUnavailable("down")

    monkeypatch.setattr(jobs, "submit_job", down)


def test_req_ch_009_upload_taken_back_writes_a_second_entry_at_a_new_version(
    api: TestClient, fixture_file: Files, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The version of the upload may have been read, so it is not used again (REQ-GR-051)."""
    setup_id = create_setup(api)
    _queue_down_after(monkeypatch)
    assert upload(api, setup_id, fixture_file("assembly.step")).status_code == 503
    history = entries(api, setup_id)
    assert [e["version"] for e in history] == [3, 2, 1]
    assert history[0]["changes"] == [
        {
            "field": "geometry.upload_taken_back",
            "subject": {"file": "assembly.step"},
            "old": None,
            "new": None,
            "unit": None,
        }
    ]
    assert (history[0]["source"], history[0]["changed_by"]) == ("request", "Anna Example")
    assert history[1]["changes"] == [shown("geometry.pending_file", None, "assembly.step")]
    setup = get_setup(api, setup_id)
    assert (setup["version"], setup["geometry_import"]) == (3, None)


def test_req_ch_009_upload_taken_back_after_other_entries_keeps_them(
    api: TestClient, fixture_file: Files, monkeypatch: pytest.MonkeyPatch
) -> None:
    setup_id = create_setup(api)

    def in_between() -> None:
        _record_sharing(setup_id)
        rename(api, setup_id, "In between")

    _queue_down_after(monkeypatch, in_between)
    assert upload(api, setup_id, fixture_file("assembly.step")).status_code == 503
    assert [(e["kind"], e["version"]) for e in entries(api, setup_id)] == [
        ("changed", 4),
        ("changed", 3),
        ("shared", 2),
        ("changed", 2),
        ("created", 1),
    ]


def test_req_ch_014_import_entry_is_by_processing_for_the_uploader_with_files_and_part_counts(
    api: TestClient, fixture_file: Files, run_jobs: RunJobs
) -> None:
    setup_id = imported(api, fixture_file, run_jobs)
    entry = newest(api, setup_id)
    count = len(get_setup(api, setup_id)["parts"])
    assert (entry["kind"], entry["source"]) == ("geometry_imported", "processing")
    assert (entry["changed_by"], entry["changed_by_me"]) == ("Anna Example", True)
    assert entry["version"] == get_setup(api, setup_id)["version"] == 3
    assert entry["changes"] == [
        shown("geometry.file", None, "assembly.step"),
        shown("geometry.parts", 0, count),
    ]


def test_req_ch_014_import_of_a_file_with_equal_name_and_part_count_writes_an_entry(
    api: TestClient, fixture_file: Files, run_jobs: RunJobs
) -> None:
    setup_id = imported(api, fixture_file, run_jobs)
    count = len(get_setup(api, setup_id)["parts"])
    assert upload(api, setup_id, fixture_file("assembly.step"), replace=True).status_code == 202
    run_jobs()
    assert newest(api, setup_id)["changes"] == [
        shown("geometry.file", "assembly.step", "assembly.step"),
        shown("geometry.parts", count, count),
    ]


def test_req_ch_014_import_entry_counts_removed_inputs_and_lists_no_parts(
    api: TestClient, owned_setup: dict[str, str], fixture_file: Files, run_jobs: RunJobs
) -> None:
    setup_id = owned_setup["setup_id"]
    count = len(get_setup(api, setup_id)["parts"])
    assert upload(api, setup_id, fixture_file("assembly.iges"), replace=True).status_code == 202
    run_jobs()
    after = len(get_setup(api, setup_id)["parts"])
    assert newest(api, setup_id)["changes"] == [
        shown("geometry.file", "assembly.step", "assembly.iges"),
        shown("geometry.parts", count, after),
        shown("geometry.removed_assignments", 3, 0),
        shown("geometry.removed_fixations", 1, 0),
        shown("geometry.removed_movements", 1, 0),
        shown("geometry.removed_forces", 1, 0),
        shown("geometry.removed_contacts", 1, 0),
    ]


def test_req_ch_015_failed_import_writes_one_entry_without_a_new_version(
    api: TestClient, fixture_file: Files, run_jobs: RunJobs
) -> None:
    setup_id = create_setup(api)
    assert upload(api, setup_id, fixture_file("open_surfaces.igs")).status_code == 202
    before = get_setup(api, setup_id)
    [job_id] = run_jobs()
    assert job_status(job_id) == "failed"
    after = get_setup(api, setup_id)
    history = entries(api, setup_id)
    assert len(history) == 3
    assert (history[0]["kind"], history[0]["source"], history[0]["version"]) == (
        "geometry_import_failed",
        "processing",
        before["version"],
    )
    assert history[0]["changed_by"] == "Anna Example"
    assert history[0]["changes"] == [
        shown("geometry.import_failed", None, None, file="open_surfaces.igs")
    ]
    fields = ("version", "last_changed_at", "last_changed_by")
    assert [after[f] for f in fields] == [before[f] for f in fields]


def test_req_ch_015_failure_while_writing_the_parts_writes_one_entry(
    api: TestClient, fixture_file: Files, run_jobs: RunJobs, monkeypatch: pytest.MonkeyPatch
) -> None:
    setup_id = create_setup(api)
    assert upload(api, setup_id, fixture_file("assembly.step")).status_code == 202

    def broken(*_: object, **__: object) -> None:
        raise RuntimeError("no parts")

    monkeypatch.setattr(import_job, "initial_part_names", broken)
    [job_id] = run_jobs()
    assert job_status(job_id) == "failed"
    assert [e["kind"] for e in entries(api, setup_id)] == [
        "geometry_import_failed",
        "changed",
        "created",
    ]


def test_req_ch_015_lost_worker_and_time_limit_write_no_entry(
    api: TestClient, fixture_file: Files, run_jobs: RunJobs, monkeypatch: pytest.MonkeyPatch
) -> None:
    from celery.exceptions import SoftTimeLimitExceeded

    lost = create_setup(api)
    assert upload(api, lost, fixture_file("assembly.step")).status_code == 202
    with session_scope() as s:
        s.execute(
            update(Job).values(
                status="failed",
                error_code="worker_lost",
                error_message="lost",
                finished_at=datetime.now(UTC),
            )
        )
    assert get_setup(api, lost)["geometry_import"]["status"] == "failed"

    limited = create_setup(api)
    assert upload(api, limited, fixture_file("assembly.step")).status_code == 202

    def slow(*_: object, **__: object) -> None:
        raise SoftTimeLimitExceeded

    monkeypatch.setattr(import_job.geometry, "process_geometry", slow)
    [job_id] = run_jobs()
    assert job_status(job_id) == "failed"
    for setup_id in (lost, limited):
        assert [e["kind"] for e in entries(api, setup_id)] == ["changed", "created"]


def test_req_ch_015_a_failed_import_of_a_replaced_upload_writes_no_entry(
    api: TestClient, fixture_file: Files, run_jobs: RunJobs
) -> None:
    """The setup no longer waits for that file, so nothing of it failed."""
    setup_id = create_setup(api)
    assert upload(api, setup_id, fixture_file("open_surfaces.igs")).status_code == 202
    with session_scope() as s:
        setup = s.get_one(Setup, uuid.UUID(setup_id))
        setup.pending_geometry_id = None
    run_jobs()
    assert [e["kind"] for e in entries(api, setup_id)] == ["changed", "created"]


def test_req_ch_017_removing_a_failed_upload_writes_one_entry_and_nothing_without_one(
    api: TestClient, fixture_file: Files, run_jobs: RunJobs
) -> None:
    setup_id = create_setup(api)
    url = f"/api/v1/setups/{setup_id}/geometry-import"
    ok(api.delete(url))
    assert len(entries(api, setup_id)) == 1
    assert upload(api, setup_id, fixture_file("open_surfaces.igs")).status_code == 202
    run_jobs()
    ok(api.delete(url))
    entry = newest(api, setup_id)
    assert (entry["kind"], entry["source"]) == ("changed", "request")
    assert entry["changes"] == [shown("geometry.pending_file", "open_surfaces.igs", None)]
    before = entries(api, setup_id)
    ok(api.delete(url))
    assert entries(api, setup_id) == before


def test_req_ch_016_mesh_and_run_operations_write_no_entry(
    api: TestClient, owned_setup: dict[str, str], run_jobs: RunJobs
) -> None:
    """``main`` has no run operations yet (spec 010); they add their line here."""
    setup_id = owned_setup["setup_id"]
    before = entries(api, setup_id)
    url = f"/api/v1/setups/{setup_id}/mesh"
    assert api.post(url).status_code == 202
    run_jobs()
    assert api.delete(f"{url}/failure").status_code == 204
    assert api.delete(url).status_code == 204
    assert entries(api, setup_id) == before


def test_req_ch_042_account_summaries_are_read_in_one_query(
    api: TestClient, client_as: ClientAs
) -> None:
    client_as("bert@example.com", "Bert Example")
    ids = [account_id_of(), account_id_of("bert@example.com")]
    labels = identity.account_summaries([*ids, uuid.uuid4()])
    assert {i: (a.display_name, a.is_active) for i, a in labels.items()} == {
        ids[0]: ("Anna Example", True),
        ids[1]: ("Bert Example", True),
    }
    assert identity.account_summaries([]) == {}


def test_req_ch_001_every_version_has_exactly_one_entry(
    api: TestClient, owned_setup: dict[str, str]
) -> None:
    """The versions of the entries that raise it have no gap and no repetition."""
    setup_id = uuid.UUID(owned_setup["setup_id"])
    with session_scope() as s:
        rows = s.scalars(
            select(SetupHistory.version)
            .where(SetupHistory.setup_id == setup_id)
            .order_by(SetupHistory.seq)
        ).all()
        total = s.scalar(select(func.count()).select_from(SetupHistory))
    assert rows == list(range(1, len(rows) + 1))
    assert total == len(rows)
    assert service.get_setup(setup_id, viewer=account_id_of()).version == rows[-1]
