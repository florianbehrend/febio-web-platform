"""US3 the history of a user material (spec 014). Anna owns the materials; Bert is an outsider."""

import json
import uuid
from datetime import UTC, datetime
from typing import Any

import pytest
from alembic import command
from fastapi.testclient import TestClient
from sqlalchemy import inspect, select, text
from sqlalchemy.exc import IntegrityError

from febio_platform.core.db import get_engine, session_scope
from febio_platform.core.history import change
from febio_platform.materials import STEEL_ID
from febio_platform.materials.internal import repository as repo
from febio_platform.materials.internal.models import Material, MaterialHistory
from tests.integration.conftest import (
    ClientAs,
    account_id_of,
    alembic_config,
    deactivate_account,
)

pytestmark = pytest.mark.integration

URL = "/api/v1/materials"
Entry = dict[str, Any]

NBR: dict[str, Any] = {
    "name": "NBR 70",
    "model": "neo_hooke",
    "density_kg_m3": 1250,
    "parameters": {"c10_mpa": 0.92, "bulk_modulus_mpa": 183.0},
    "estimated_from_shore_a": 70,
}


def ok(response: Any) -> dict[str, Any]:
    assert response.is_success, response.text
    body: dict[str, Any] = response.json()
    return body


def create(api: TestClient, **over: Any) -> str:
    return str(ok(api.post(URL, json={**NBR, **over}))["material_id"])


def save(api: TestClient, material_id: str, **over: Any) -> dict[str, Any]:
    return ok(api.put(f"{URL}/{material_id}", json={**NBR, **over}))


def page(api: TestClient, material_id: object, **params: Any) -> dict[str, Any]:
    return ok(api.get(f"{URL}/{material_id}/history", params=params))


def entries(api: TestClient, material_id: object, **params: Any) -> list[Entry]:
    found: list[Entry] = page(api, material_id, **{"limit": 200, **params})["entries"]
    return found


def shown(
    field: str, old: Any, new: Any, unit: str | None = None, **subject: str
) -> dict[str, Any]:
    return {"field": field, "subject": subject, "old": old, "new": new, "unit": unit}


def parameter(name: str, old: float | None, new: float | None, unit: str | None) -> dict[str, Any]:
    return shown("material.parameter", old, new, unit, parameter=name)


# --- Entries ----------------------------------------------------------------------------------


def test_req_ch_001_change_writes_one_entry_with_account_time_and_version(
    api: TestClient,
) -> None:
    material_id = create(api)
    before = datetime.now(UTC)
    saved = save(api, material_id, name="NBR 75")

    first, created = entries(api, material_id)
    assert (first["version"], first["kind"], first["source"]) == (2, "changed", "request")
    assert (first["changed_by"], first["changed_by_me"]) == ("Anna Example", True)
    assert first["changed_at"] == saved["last_changed_at"]
    assert before <= datetime.fromisoformat(first["changed_at"]) <= datetime.now(UTC)
    assert (created["version"], created["kind"], created["changes"]) == (1, "created", [])


def test_req_ch_011_name_density_and_parameter_changes_write_entries_with_units(
    api: TestClient,
) -> None:
    material_id = create(api)
    save(api, material_id, name="NBR 75")
    save(api, material_id, name="NBR 75", density_kg_m3=1300.5)
    parameters = {"c10_mpa": 1.125, "bulk_modulus_mpa": 183.0}
    # The values no longer come from the hardness, so the screen leaves it out (REQ-SI-043).
    save(
        api,
        material_id,
        name="NBR 75",
        density_kg_m3=1300.5,
        parameters=parameters,
        estimated_from_shore_a=None,
    )

    assert [entry["changes"] for entry in entries(api, material_id)] == [
        [
            parameter("c10_mpa", 0.92, 1.125, "MPa"),
            shown("material.hardness", 70, None, "Shore A"),
        ],
        [shown("material.density", 1250, 1300.5, "kg/m3")],
        [shown("material.name", "NBR 70", "NBR 75")],
        [],
    ]


def test_req_ch_011_another_model_lists_the_parameters_that_go_and_come(api: TestClient) -> None:
    material_id = create(api, estimated_from_shore_a=None)
    ok(
        api.put(
            f"{URL}/{material_id}",
            json={
                "name": "NBR 70",
                "model": "linear_elastic",
                "density_kg_m3": 1250,
                "parameters": {"youngs_modulus_mpa": 5.5, "poissons_ratio": 0.49},
            },
        )
    )
    assert entries(api, material_id)[0]["changes"] == [
        shown("material.model", "neo_hooke", "linear_elastic"),
        parameter("c10_mpa", 0.92, None, "MPa"),
        parameter("bulk_modulus_mpa", 183.0, None, "MPa"),
        parameter("youngs_modulus_mpa", None, 5.5, "MPa"),
        parameter("poissons_ratio", None, 0.49, None),
    ]


def test_req_ch_005_one_save_with_several_values_writes_one_entry(api: TestClient) -> None:
    material_id = create(api)
    save(api, material_id, name="NBR 75", density_kg_m3=1300)
    first, _ = entries(api, material_id)
    assert [c["field"] for c in first["changes"]] == ["material.name", "material.density"]


def test_req_ch_006_unchanged_values_write_no_entry(api: TestClient) -> None:
    material_id = create(api)
    before = entries(api, material_id)
    assert save(api, material_id)["version"] == 1
    assert entries(api, material_id) == before


def test_req_ch_007_copied_material_starts_with_copied_from(api: TestClient) -> None:
    material_id = create(api)
    save(api, material_id, name="NBR 75")
    copy = ok(api.post(f"{URL}/{material_id}/copy"))
    [entry] = entries(api, copy["material_id"])
    assert (entry["version"], entry["kind"], entry["source"]) == (1, "copied", "request")
    assert entry["changes"] == [shown("material.source", None, "NBR 75")]
    assert entry["changed_by"] == "Anna Example"
    assert len(entries(api, material_id)) == 2  # the original's history is its own

    # A predefined material can be copied too; only the copy has a history.
    steel = ok(api.post(f"{URL}/{STEEL_ID}/copy"))
    [entry] = entries(api, steel["material_id"])
    assert entry["changes"] == [shown("material.source", None, "Steel")]


def test_req_ch_008_failed_change_leaves_no_entry_and_no_version(api: TestClient) -> None:
    material_id = create(api)
    before = entries(api, material_id)
    with pytest.raises(RuntimeError), session_scope() as s:
        material = repo.lock_material(s, uuid.UUID(material_id))
        assert material is not None
        changes = [change("material.name", "a", "b")]
        repo.touch(material, account_id_of(), "request", changes)
        raise RuntimeError("fails after the entry was written")
    assert ok(api.get(f"{URL}/{material_id}"))["version"] == 1
    assert entries(api, material_id) == before


def test_req_ch_001_a_change_without_a_description_is_refused(api: TestClient) -> None:
    material_id = create(api)
    for write in (
        lambda material: repo.touch(material, None, "request", []),
        lambda material: repo.record(material, "shared", None, "request", []),
    ):
        with pytest.raises(ValueError, match="changes"), session_scope() as s:
            write(repo.lock_material(s, uuid.UUID(material_id)))
    assert ok(api.get(f"{URL}/{material_id}"))["version"] == 1


def test_req_ch_009_refused_change_writes_no_entry(api: TestClient, client_as: ClientAs) -> None:
    material_id = create(api)
    create(api, name="Taken")
    before = entries(api, material_id)
    bert = client_as("bert@example.com", "Bert Example")
    url = f"{URL}/{material_id}"
    stale = {"If-Match": '"9"'}
    refused = [
        bert.put(url, json={**NBR, "name": "Bert's"}).status_code,
        api.put(url, json={**NBR, "name": "taken"}).status_code,
        api.put(url, json={**NBR, "density_kg_m3": 0}).status_code,
        api.put(url, json={**NBR, "name": "Late"}, headers=stale).status_code,
    ]
    assert refused == [403, 409, 422, 412]
    assert entries(api, material_id) == before


def test_req_ch_020_a_system_entry_never_names_an_account(api: TestClient) -> None:
    material_id = create(api)
    with (
        pytest.raises(IntegrityError, match="ck_material_history_system_account"),
        session_scope() as s,
    ):
        material = repo.lock_material(s, uuid.UUID(material_id))
        assert material is not None
        repo.record(material, "baseline", account_id_of(), "system", [])


# --- Existing materials and deletion ----------------------------------------------------------


def test_req_ch_030_migration_writes_one_baseline_entry_per_user_material(
    migrated_database: None, clean_db: None
) -> None:
    cfg = alembic_config()
    command.downgrade(cfg, "0018")
    get_engine().dispose()
    try:
        assert "material_history" not in inspect(get_engine()).get_table_names()
        with get_engine().begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO material (id, name, model, density_kg_m3, parameters, version) "
                    "VALUES (gen_random_uuid(), 'first', 'neo_hooke', 1, '{}', 1), "
                    "(gen_random_uuid(), 'second', 'neo_hooke', 1, '{}', 7)"
                )
            )
    finally:
        command.upgrade(cfg, "head")
        get_engine().dispose()

    with session_scope() as s:
        rows = s.execute(
            select(Material.name, MaterialHistory).join(
                Material, Material.id == MaterialHistory.material_id
            )
        ).all()
        found = [(name, r.version, r.kind, r.source, r.account_id, r.changes) for name, r in rows]
    # None for the predefined materials (REQ-CH-044).
    assert sorted(found) == [
        ("first", 1, "baseline", "system", None, []),
        ("second", 7, "baseline", "system", None, []),
    ]


def test_req_ch_061_deleting_a_material_deletes_its_history(api: TestClient) -> None:
    material_id, other_id = create(api), create(api, name="Other")
    save(api, material_id, name="New")
    assert api.delete(f"{URL}/{material_id}").status_code == 204
    with session_scope() as s:
        left = s.scalars(select(MaterialHistory.material_id)).all()
    assert [str(i) for i in left] == [other_id]
    assert api.get(f"{URL}/{material_id}/history").status_code == 404


# --- Reading ----------------------------------------------------------------------------------


def test_req_ch_044_predefined_material_has_no_history(api: TestClient) -> None:
    assert page(api, STEEL_ID) == {"entries": [], "next_cursor": None}


def test_req_ch_043_unknown_material_is_not_found(api: TestClient) -> None:
    response = api.get(f"{URL}/{uuid.uuid4()}/history")
    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/problem+json")


def test_req_ch_040_history_is_paged_newest_first(api: TestClient) -> None:
    material_id = create(api)
    for number in range(4):
        save(api, material_id, name=f"Name {number}")
    first = page(api, material_id, limit=2)
    save(api, material_id, name="Meanwhile")  # neither repeats nor skips an entry
    second = page(api, material_id, limit=2, cursor=first["next_cursor"])
    third = page(api, material_id, limit=2, cursor=second["next_cursor"])
    versions = [[e["version"] for e in p["entries"]] for p in (first, second, third)]
    assert versions == [[5, 4], [3, 2], [1]]
    assert third["next_cursor"] is None


@pytest.mark.parametrize(
    "params",
    [{"limit": 0}, {"limit": 201}, {"cursor": "x"}, {"after_version": 0}],
    ids=lambda p: next(iter(p)) + "=" + str(next(iter(p.values()))),
)
def test_req_ch_040_invalid_parameters_are_422(api: TestClient, params: dict[str, Any]) -> None:
    response = api.get(f"{URL}/{create(api)}/history", params=params)
    assert response.status_code == 422
    assert response.json()["errors"][0]["field"] == f"query.{next(iter(params))}"


def test_req_ch_040_outsider_reads_the_same_entries(api: TestClient, client_as: ClientAs) -> None:
    material_id = create(api)
    save(api, material_id, name="New")
    bert = client_as("bert@example.com", "Bert Example")
    mine, theirs = entries(api, material_id), entries(bert, material_id)
    assert [e.pop("changed_by_me") for e in mine] == [True, True]
    assert [e.pop("changed_by_me") for e in theirs] == [False, False]
    assert mine == theirs


def test_req_ch_042_entries_show_display_name_and_deactivated_mark_and_no_sign_in_name(
    api: TestClient, client_as: ClientAs
) -> None:
    material_id = create(api)
    bert = client_as("bert@example.com", "Bert Example")
    anna_id = str(account_id_of())
    deactivate_account("anna@example.com")
    response = bert.get(f"{URL}/{material_id}/history")
    [entry] = response.json()["entries"]
    assert (entry["changed_by"], entry["changed_by_deactivated"]) == ("Anna Example", True)
    with session_scope() as s:
        stored = json.dumps([list(c) for c in s.scalars(select(MaterialHistory.changes))])
    for body in (response.text, stored):
        assert "anna@example.com" not in body
        assert anna_id not in body


def test_req_ch_045_changes_since_counts_the_same_entries_as_after_version(
    api: TestClient,
) -> None:
    material_id = create(api)
    save(api, material_id, name="B")
    save(api, material_id, name="C")
    for version, expected in ((1, 2), (2, 1), (9, 0)):
        refused = api.put(
            f"{URL}/{material_id}",
            json={**NBR, "name": "D"},
            headers={"If-Match": f'"{version}"'},
        )
        assert (refused.status_code, refused.json()["changes_since"]) == (412, expected)
        assert len(entries(api, material_id, after_version=version)) == expected


def test_req_ch_080_a_failed_read_is_logged_without_names(
    api: TestClient, log_capture: list[dict[str, object]], monkeypatch: pytest.MonkeyPatch
) -> None:
    material_id = create(api, name="Secret compound")

    def broken(*_: object, **__: object) -> None:
        raise RuntimeError("database gone")

    monkeypatch.setattr(repo, "list_history", broken)
    log_capture.clear()
    assert api.get(f"{URL}/{material_id}/history").status_code == 500
    [event] = [e for e in log_capture if e["event"] == "history_read_failed"]
    assert (event["item_kind"], event["item_id"]) == ("material", material_id)
    assert "Secret compound" not in str(log_capture)
