"""US1 a change never silently overwrites someone else's change (spec 011).

The operations come from ``tests/ownership_requests.py``. Anna owns the setup and the material.
"""

import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from febio_platform.app.main import create_app
from febio_platform.core.db import session_scope
from febio_platform.geometry.internal.models import Geometry
from febio_platform.materials import STEEL_ID
from febio_platform.materials.internal.models import Material
from febio_platform.simulation_setup.internal.models import Setup
from tests.conftest import make_settings
from tests.integration.conftest import ClientAs, account_id_of
from tests.integration.geometry_helpers import count, get_setup, stored_folders
from tests.integration.test_ownership_enforced import send
from tests.ownership_requests import (
    OPEN_TO_EVERY_USER,
    OWNER_ONLY_REQUESTS,
    needing_version,
)
from tests.versioned_client import without_version

pytestmark = pytest.mark.integration

PROBLEM = "application/problem+json"
Log = list[dict[str, object]]
VERSIONED = [
    pytest.param(kind, operation_id, id=operation_id)
    for kind in ("setup", "material")
    for operation_id in needing_version(kind)
]


@pytest.fixture
def ids(
    request: pytest.FixtureRequest,
) -> Callable[[str], dict[str, str]]:
    """The placeholders of a setup or material of Anna, built only when the test needs it."""

    def build(kind: str) -> dict[str, str]:
        built: dict[str, str] = request.getfixturevalue(f"owned_{kind}")
        return built

    return build


def item_url(kind: str, placeholders: dict[str, str]) -> str:
    return f"/api/v1/{kind}s/{placeholders[f'{kind}_id']}"


def rename(api: TestClient, kind: str, placeholders: dict[str, str], name: str) -> None:
    """A change by Anna that raises the item's version."""
    url = item_url(kind, placeholders)
    if kind == "setup":
        response = api.patch(url, json={"name": name})
    else:
        body = api.get(url).json()
        fields = ("model", "density_kg_m3", "parameters")
        response = api.put(url, json={"name": name, **{field: body[field] for field in fields}})
    assert response.status_code == 200, response.text


def events(log: Log, name: str) -> Log:
    return [entry for entry in log if entry["event"] == name]


@pytest.mark.parametrize(("kind", "operation_id"), VERSIONED)
def test_req_gr_052_every_item_write_without_if_match_is_428_and_changes_nothing(
    kind: str,
    operation_id: str,
    api: TestClient,
    ids: Callable[[str], dict[str, str]],
    fixture_file: Callable[[str], Path],
    storage_dir: Path,
) -> None:
    placeholders = ids(kind)
    before = api.get(item_url(kind, placeholders)).json()
    files_before = (count(Geometry), stored_folders(storage_dir))

    with without_version(api):
        response = send(api, OWNER_ONLY_REQUESTS[operation_id], placeholders, fixture_file)

    assert response.status_code == 428, response.text
    assert response.headers["content-type"].startswith(PROBLEM)
    assert response.json()["title"] == "Precondition Required"
    assert api.get(item_url(kind, placeholders)).json() == before
    assert (count(Geometry), stored_folders(storage_dir)) == files_before


@pytest.mark.parametrize(("kind", "operation_id"), VERSIONED)
def test_req_gr_053_every_item_write_with_an_old_version_is_412_and_changes_nothing(
    kind: str,
    operation_id: str,
    api: TestClient,
    ids: Callable[[str], dict[str, str]],
    fixture_file: Callable[[str], Path],
    storage_dir: Path,
) -> None:
    placeholders = ids(kind)
    old = api.get(item_url(kind, placeholders)).headers["ETag"]
    rename(api, kind, placeholders, "Changed in between")
    before = api.get(item_url(kind, placeholders)).json()
    files_before = (count(Geometry), stored_folders(storage_dir))

    response = send(
        api,
        OWNER_ONLY_REQUESTS[operation_id],
        placeholders,
        fixture_file,
        headers={"If-Match": old},
    )

    assert response.status_code == 412, response.text
    assert response.headers["content-type"].startswith(PROBLEM)
    assert response.json()["current_version"] == before["version"]
    assert api.get(item_url(kind, placeholders)).json() == before
    assert (count(Geometry), stored_folders(storage_dir)) == files_before


@pytest.mark.parametrize(("kind", "operation_id"), VERSIONED)
def test_req_gr_051_every_accepted_item_write_raises_the_version_and_returns_it(
    kind: str,
    operation_id: str,
    api: TestClient,
    ids: Callable[[str], dict[str, str]],
    fixture_file: Callable[[str], Path],
) -> None:
    placeholders = ids(kind)
    url = item_url(kind, placeholders)
    before = api.get(url).json()["version"]

    response = send(api, OWNER_ONLY_REQUESTS[operation_id], placeholders, fixture_file)

    assert response.is_success, response.text
    if operation_id in {"deleteSetup", "deleteMaterial"}:
        assert "ETag" not in response.headers  # the item is gone
        return
    # Without a failed upload there is nothing to dismiss, so no input changes.
    after = before if operation_id == "dismissGeometryImport" else before + 1
    assert response.headers["ETag"] == f'"{after}"'
    item = api.get(url).json()
    assert (item["version"], item["last_changed_by"]) == (after, "Anna Example")


def test_req_gr_123_every_write_operation_is_marked_for_the_version_check(
    migrated_database: None,
) -> None:
    """Fails for an operation in neither group, and for a mark that the API does not follow."""
    versioned = {
        operation_id for kind in ("setup", "material") for operation_id in needing_version(kind)
    }
    exempt = {
        operation_id
        for kind in ("setup", "material")
        for operation_id in needing_version(kind, needs_version=False)
    }
    assert exempt == {"startSetupMesh", "deleteSetupMesh", "dismissSetupMeshFailure"}
    reads_if_match = set()
    writes = set()
    for path, item in create_app(make_settings()).openapi()["paths"].items():
        for method, operation in item.items():
            if method == "get" or not path.startswith(("/api/v1/setups", "/api/v1/materials")):
                continue
            writes.add(operation["operationId"])
            if "if-match" in {p["name"].lower() for p in operation.get("parameters", [])}:
                reads_if_match.add(operation["operationId"])
    assert writes == versioned | exempt | OPEN_TO_EVERY_USER
    assert reads_if_match == versioned


def test_req_gr_050_setup_starts_at_version_1_and_is_returned_with_etag(api: TestClient) -> None:
    created = api.post("/api/v1/setups", json={"name": "O-ring demo"}).json()
    read = api.get(f"/api/v1/setups/{created['setup_id']}")
    [listed] = api.get("/api/v1/setups").json()

    assert created["version"] == read.json()["version"] == listed["version"] == 1
    assert read.headers["ETag"] == '"1"'


def test_req_gr_051_accepted_change_raises_version_and_records_last_changed_by(
    api: TestClient,
) -> None:
    created = api.post("/api/v1/setups", json={"name": "O-ring demo"}).json()
    assert created["last_changed_by"] == "Anna Example"
    assert created["last_changed_at"] == created["updated_at"]

    url = f"/api/v1/setups/{created['setup_id']}"
    renamed = api.patch(url, json={"name": "New"}, headers={"If-Match": '"1"'})

    assert renamed.status_code == 200, renamed.text
    assert renamed.headers["ETag"] == '"2"'
    body = renamed.json()
    assert (body["version"], body["last_changed_by"]) == (2, "Anna Example")
    assert body["last_changed_at"] == body["updated_at"] > created["last_changed_at"]
    [listed] = api.get("/api/v1/setups").json()
    fields = ("version", "last_changed_by", "last_changed_at")
    assert [listed[f] for f in fields] == [body[f] for f in fields]


@pytest.mark.parametrize("kind", ["setup", "material"])
def test_req_gr_061_a_read_says_whether_the_reader_made_the_last_change(
    kind: str,
    api: TestClient,
    ids: Callable[[str], dict[str, str]],
    client_as: ClientAs,
) -> None:
    """Not to be told from the display name: two accounts may have the same one."""
    url = item_url(kind, ids(kind))
    namesake = client_as("other.anna@example.com", "Anna Example")
    for reader, mine in ((api, True), (namesake, False)):
        item = reader.get(url).json()
        assert (item["last_changed_by"], item["last_changed_by_me"]) == ("Anna Example", mine)
        listed = [
            row
            for row in reader.get(url.rsplit("/", 1)[0]).json()
            if row[f"{kind}_id"] == item[f"{kind}_id"]
        ]
        assert [row["last_changed_by_me"] for row in listed] == [mine]


def test_req_gr_061_an_unknown_last_change_is_nobodys(api: TestClient) -> None:
    [steel] = [m for m in api.get("/api/v1/materials").json() if m["name"] == "Steel"]
    assert (steel["last_changed_by"], steel["last_changed_by_me"]) == (None, False)


def test_req_gr_051_a_change_by_part_answers_with_the_version_it_made(
    api: TestClient, owned_setup: dict[str, str]
) -> None:
    """Part, contact and delete answers have no version member, so the header tells it."""
    url = f"/api/v1/setups/{owned_setup['setup_id']}"
    version = get_setup(api, owned_setup["setup_id"])["version"]
    part = f"{url}/parts/{owned_setup['part_id']}"
    changes: list[Callable[[dict[str, str]], Any]] = [
        lambda h: api.patch(part, json={"name": "Seat"}, headers=h),
        lambda h: api.delete(f"{part}/fixation", headers=h),
        lambda h: api.delete(f"{url}/contacts/{owned_setup['contact_id']}", headers=h),
    ]
    for change in changes:
        response = change({"If-Match": f'"{version}"'})
        assert response.is_success, response.text
        version += 1
        assert response.headers["ETag"] == f'"{version}"'


@pytest.mark.parametrize("kind", ["setup", "material"])
def test_req_gr_053_refusal_names_the_last_change_and_whether_it_was_mine(
    kind: str, api: TestClient, ids: Callable[[str], dict[str, str]], client_as: ClientAs
) -> None:
    placeholders = ids(kind)
    url = item_url(kind, placeholders)
    old = api.get(url).headers["ETag"]
    rename(api, kind, placeholders, "Changed in another tab")
    current = api.get(url).json()

    mine = api.delete(url, headers={"If-Match": old}).json()
    assert mine["status"] == 412
    assert mine["current_version"] == current["version"]
    assert mine["last_changed_by"] == "Anna Example"
    assert mine["last_changed_at"] == current["last_changed_at"]
    assert mine["last_changed_by_me"] is True
    assert mine["last_change_source"] == "request"
    assert "anna@example.com" not in str(mine)

    # The setup now belongs to Bert; Anna made the last change.
    bert = client_as("bert@example.com", "Bert Example")
    model: type[Setup | Material] = Setup if kind == "setup" else Material
    with session_scope() as s:
        item = s.get_one(model, uuid.UUID(placeholders[f"{kind}_id"]))
        item.owner_id = account_id_of("bert@example.com")
    others = bert.delete(url, headers={"If-Match": old}).json()
    assert (others["last_changed_by"], others["last_changed_by_me"]) == ("Anna Example", False)


def test_req_gr_053_an_unknown_last_account_is_null(api: TestClient) -> None:
    """Items from before spec 011 do not say who changed them last."""
    setup_id = api.post("/api/v1/setups", json={"name": "Old"}).json()["setup_id"]
    with session_scope() as s:
        setup = s.get_one(Setup, uuid.UUID(setup_id))
        setup.last_changed_by = setup.last_change_source = None

    assert get_setup(api, setup_id)["last_changed_by"] is None
    refused = api.delete(f"/api/v1/setups/{setup_id}", headers={"If-Match": '"5"'})
    assert refused.status_code == 412
    body = refused.json()
    assert (body["last_changed_by"], body["last_changed_by_me"]) == (None, False)
    assert body["last_change_source"] == "request"


@pytest.mark.parametrize("if_match", [None, '"1"', '"999"', "*", 'W/"1"'])
@pytest.mark.parametrize("kind", ["setup", "material"])
def test_req_gr_055_outsider_without_if_match_gets_403_not_428(
    kind: str,
    if_match: str | None,
    api: TestClient,
    ids: Callable[[str], dict[str, str]],
    client_as: ClientAs,
) -> None:
    url = item_url(kind, ids(kind))
    bert = client_as("bert@example.com", "Bert Example")
    with without_version(bert):
        response = bert.delete(url, headers={"If-Match": if_match} if if_match else None)
    assert response.status_code == 403
    assert response.json()["detail"].startswith(f"Only the owner of this {kind} can change it.")


@pytest.mark.parametrize("if_match", [None, "*"])
@pytest.mark.parametrize(
    "path", ["", "/parts/{none}", "/parts/{none}/fixation", "/contacts/{none}"]
)
def test_req_gr_055_a_missing_item_is_404_whatever_version_is_named(
    path: str, if_match: str | None, api: TestClient, owned_setup: dict[str, str]
) -> None:
    headers = {"If-Match": if_match} if if_match else None
    none = str(uuid.uuid4())
    setup_id = owned_setup["setup_id"] if path else none
    with without_version(api):
        response = (
            api.delete(f"/api/v1/setups/{setup_id}{path.format(none=none)}", headers=headers)
            if path != "/parts/{none}"
            else api.patch(
                f"/api/v1/setups/{setup_id}/parts/{none}", json={"name": "x"}, headers=headers
            )
        )
    assert response.status_code == 404, response.text


@pytest.mark.parametrize("kind", ["setup", "material"])
def test_req_gr_052_malformed_if_match_is_400_and_changes_nothing(
    kind: str, api: TestClient, ids: Callable[[str], dict[str, str]]
) -> None:
    url = item_url(kind, ids(kind))
    before = api.get(url).json()
    response = api.delete(url, headers={"If-Match": "*"})
    assert response.status_code == 400
    assert response.headers["content-type"].startswith(PROBLEM)
    assert api.get(url).json() == before


def test_req_gr_054_mesh_operations_need_no_version_and_change_no_version_or_last_change(
    api: TestClient, owned_setup: dict[str, str], run_jobs: Callable[[], list[uuid.UUID]]
) -> None:
    setup_id = owned_setup["setup_id"]
    url = f"/api/v1/setups/{setup_id}/mesh"

    def last_change() -> tuple[Any, ...]:
        setup = get_setup(api, setup_id)
        fields = ("version", "last_changed_by", "last_changed_at", "updated_at")
        return tuple(setup[field] for field in fields)

    before = last_change()
    with without_version(api):
        started = api.post(url)
        assert started.status_code == 202, started.text
        assert last_change() == before
        run_jobs()
        assert api.get(url).json()["state"] == "ready"
        assert last_change() == before
        assert api.delete(f"{url}/failure").status_code == 204
        assert last_change() == before
        assert api.delete(url).status_code == 204
    assert last_change() == before


def test_req_gr_054_create_copy_and_duplicate_need_no_version(
    api: TestClient, owned_setup: dict[str, str]
) -> None:
    with without_version(api):
        copied = api.post(f"/api/v1/materials/{STEEL_ID}/copy")
        duplicated = api.post(f"/api/v1/setups/{owned_setup['setup_id']}/duplicate")
    for response in (copied, duplicated):
        assert response.status_code == 201, response.text
        # A copy starts its own versions; the caller made it.
        assert (response.json()["version"], response.json()["last_changed_by"]) == (
            1,
            "Anna Example",
        )


def test_req_gr_050_material_version_is_the_etag_and_two_changes_on_one_version_refuse_the_second(
    api: TestClient, owned_material: dict[str, str]
) -> None:
    url = item_url("material", owned_material)
    read = api.get(url)
    assert read.headers["ETag"] == f'"{read.json()["version"]}"' == '"1"'
    fields = ("name", "model", "density_kg_m3", "parameters")
    body = {field: read.json()[field] for field in fields}

    first = api.put(url, json={**body, "density_kg_m3": 1300}, headers={"If-Match": '"1"'})
    second = api.put(url, json={**body, "density_kg_m3": 1100}, headers={"If-Match": '"1"'})

    assert (first.status_code, first.headers["ETag"]) == (200, '"2"')
    assert second.status_code == 412
    assert api.get(url).json()["density_kg_m3"] == 1300


def test_req_gr_061_a_predefined_material_names_no_last_change_by(api: TestClient) -> None:
    steel = api.get(f"/api/v1/materials/{STEEL_ID}").json()
    assert steel["last_changed_by"] is None
    assert steel["last_changed_at"] == steel["updated_at"]


@pytest.mark.parametrize("kind", ["setup", "material"])
def test_req_gr_113_stale_change_writes_one_version_conflict_event_with_both_versions(
    kind: str, api: TestClient, ids: Callable[[str], dict[str, str]], log_capture: Log
) -> None:
    placeholders = ids(kind)
    current = api.get(item_url(kind, placeholders)).json()["version"]
    log_capture.clear()
    api.delete(item_url(kind, placeholders), headers={"If-Match": f'"{current + 1}"'})
    assert events(log_capture, "version_conflict") == [
        {
            "event": "version_conflict",
            "log_level": "info",
            "account_id": str(account_id_of()),
            "item_kind": kind,
            "item_id": placeholders[f"{kind}_id"],
            "expected_version": current + 1,
            "current_version": current,
        }
    ]


@pytest.mark.parametrize("kind", ["setup", "material"])
def test_req_gr_113_missing_version_writes_one_version_missing_event(
    kind: str, api: TestClient, ids: Callable[[str], dict[str, str]], log_capture: Log
) -> None:
    placeholders = ids(kind)
    log_capture.clear()
    with without_version(api):
        api.delete(item_url(kind, placeholders))
    assert events(log_capture, "version_missing") == [
        {
            "event": "version_missing",
            "log_level": "info",
            "account_id": str(account_id_of()),
            "item_kind": kind,
            "item_id": placeholders[f"{kind}_id"],
        }
    ]


def test_req_gr_051_changed_events_state_the_new_version(
    api: TestClient, owned_material: dict[str, str], log_capture: Log
) -> None:
    setup_id = api.post("/api/v1/setups", json={"name": "O-ring demo"}).json()["setup_id"]
    api.patch(f"/api/v1/setups/{setup_id}", json={"name": "New"})
    rename(api, "material", owned_material, "NBR 75")
    assert [entry["version"] for entry in events(log_capture, "setup_changed")] == [1, 2]
    assert [entry["version"] for entry in events(log_capture, "material_changed")][-1] == 2
