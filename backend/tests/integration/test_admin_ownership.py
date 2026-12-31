"""US3 an administrator transfers ownership in the app (spec 013, REQ-AD-030 to REQ-AD-036,
REQ-AD-050, REQ-AD-065, REQ-AD-068; contracts/rest-api.md).

Carla is the administrator, Anna and Bert are users. Sharings (REQ-AD-034, REQ-GR-025) come
with spec 011; the test of the kept sharings is task T045a of spec 013 (PR 3).
"""

import threading
import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from febio_platform import simulation_setup
from febio_platform.app import ownership
from febio_platform.core.db import session_scope
from febio_platform.materials import STEEL_ID
from febio_platform.materials.internal.models import Material
from febio_platform.simulation_setup.internal.models import Setup
from tests.integration.administration_helpers import (
    Log,
    account_url,
    assert_refused,
    entry_facts,
    events,
    record_entries,
)
from tests.integration.conftest import (
    ADMIN_API,
    CARLA,
    TEST_SIGN_IN_NAME,
    ClientAs,
    account_id_of,
    deactivate_account,
    signed_in_as,
)
from tests.integration.geometry_helpers import create_setup

pytestmark = pytest.mark.integration

BERT = "bert@example.com"
OWNERSHIP = ADMIN_API + "/ownership"
TRANSFERS = OWNERSHIP + "/transfers"
PREVIEW = TRANSFERS + "/preview"
SETUPS = "/api/v1/setups"
MATERIALS = "/api/v1/materials"
UNKNOWN_ID = "00000000-0000-4000-8000-000000000000"


def create_material(client: TestClient, name: str = "NBR 70") -> str:
    response = client.post(
        MATERIALS,
        json={
            "name": name,
            "model": "neo_hooke",
            "density_kg_m3": 1250,
            "parameters": {"c10_mpa": 0.92, "bulk_modulus_mpa": 183.0},
        },
    )
    assert response.status_code == 201, response.text
    material_id: str = response.json()["material_id"]
    return material_id


def without_owner(setup_id: str) -> None:
    with session_scope() as session:
        session.execute(update(Setup).where(Setup.id == uuid.UUID(setup_id)).values(owner_id=None))


def owners() -> dict[str, uuid.UUID | None]:
    """The owner of every setup and user material, by item ID."""
    with session_scope() as session:
        setups = session.execute(select(Setup.id, Setup.owner_id))
        materials = session.execute(
            select(Material.id, Material.owner_id).where(Material.predefined.is_(False))
        )
        return {str(item): owner for item, owner in [*setups, *materials]}


def of_account(sign_in_name: str, only: str | None = None, to: str = BERT) -> dict[str, Any]:
    return {
        "source": {"kind": "account", "account_id": str(account_id_of(sign_in_name))},
        "only": only,
        "to_account_id": str(account_id_of(to)),
    }


def of_item(item_kind: str, item_id: str, to: str = BERT) -> dict[str, Any]:
    return {
        "source": {"kind": "item", "item_kind": item_kind, "item_id": item_id},
        "only": None,
        "to_account_id": str(account_id_of(to)),
    }


def of_no_owner(only: str | None = None, to: str = BERT) -> dict[str, Any]:
    return {"source": {"kind": "no_owner"}, "only": only, "to_account_id": str(account_id_of(to))}


@pytest.fixture
def bert(client_as: ClientAs) -> TestClient:
    return client_as(BERT, "Bert Example")


def test_req_ad_033_overview_lists_deactivated_owners_and_items_without_owner(
    api: TestClient, bert: TestClient, admin_api: TestClient
) -> None:
    create_setup(api, "Anna 1")
    create_setup(api, "Anna 2")
    create_material(api)
    create_setup(bert, "Bert's, active")
    without_owner(create_setup(bert, "Old"))
    before = owners()

    active = admin_api.get(OWNERSHIP)
    assert active.status_code == 200, active.text
    assert active.json() == {
        "deactivated_owners": [],
        "without_owner": {"setups": 1, "materials": 0},
    }

    deactivate_account(TEST_SIGN_IN_NAME)
    overview = admin_api.get(OWNERSHIP).json()

    assert overview["deactivated_owners"] == [
        {
            "account_id": str(account_id_of(TEST_SIGN_IN_NAME)),
            "display_name": "Anna Example",
            "setups": 2,
            "materials": 1,
        }
    ]
    # Predefined materials have no owner and are not counted (REQ-AD-033, REQ-OW-043).
    assert overview["without_owner"] == {"setups": 1, "materials": 0}
    assert owners() == before
    assert record_entries() == []  # a read (REQ-AD-068)


def test_req_ad_031_preview_states_the_numbers_and_changes_nothing(
    api: TestClient, bert: TestClient, admin_api: TestClient
) -> None:
    create_setup(api, "Anna 1")
    create_setup(api, "Anna 2")
    create_material(api)
    deactivate_account(TEST_SIGN_IN_NAME)
    before = owners()

    preview = admin_api.post(PREVIEW, json=of_account(TEST_SIGN_IN_NAME))
    assert preview.status_code == 200, preview.text
    assert preview.json() == {"setups": 2, "materials": 1}
    assert owners() == before
    assert record_entries() == []

    moved = admin_api.post(TRANSFERS, json=of_account(TEST_SIGN_IN_NAME))
    assert moved.status_code == 200, moved.text
    assert moved.json() == {"setups": 2, "materials": 1}  # reported afterwards (REQ-OW-041)


def test_req_ad_030_transfer_of_one_item_of_a_deactivated_account_and_of_items_without_owner(
    api: TestClient, bert: TestClient, admin_api: TestClient, log_capture: Log
) -> None:
    kept = create_setup(api, "Kept")
    moved = create_setup(api, "Moved")
    material = create_material(api)
    old = create_setup(bert, "Old")
    without_owner(old)
    deactivate_account(TEST_SIGN_IN_NAME)
    anna, bert_id = account_id_of(TEST_SIGN_IN_NAME), account_id_of(BERT)
    log_capture.clear()

    one = admin_api.post(TRANSFERS, json=of_item("setup", moved))
    assert (one.status_code, one.json()) == (200, {"setups": 1, "materials": 0}), one.text
    one_material = admin_api.post(TRANSFERS, json=of_item("material", material))
    assert one_material.json() == {"setups": 0, "materials": 1}, one_material.text
    rest = admin_api.post(TRANSFERS, json=of_no_owner())
    assert (rest.status_code, rest.json()) == (200, {"setups": 1, "materials": 0}), rest.text

    assert owners() == {kept: anna, moved: bert_id, material: bert_id, old: bert_id}
    # The new owner can change the item (REQ-OW-040).
    assert bert.patch(f"{SETUPS}/{moved}", json={"name": "Bert's now"}).status_code == 200

    entries = record_entries()
    assert [entry_facts(entry) for entry in entries] == [
        ("ownership_transferred", "administrator", "Moved", "done", None),
        ("ownership_transferred", "administrator", "NBR 70", "done", None),
        ("ownership_transferred", "administrator", None, "done", None),
    ]
    assert [(entry.target_kind, entry.target_id) for entry in entries] == [
        ("setup", uuid.UUID(moved)),
        ("material", uuid.UUID(material)),
        ("items", None),
    ]
    assert entries[0].details == {
        "source": "item",
        "from_name": "Anna Example",
        "to_name": "Bert Example",
        "setups": 1,
        "materials": 0,
    }
    assert entries[2].details == {
        "source": "no_owner",
        "from_name": None,
        "to_name": "Bert Example",
        "setups": 1,
        "materials": 0,
    }
    # The log event carries identifiers and numbers, never a name (REQ-AD-064).
    logged = events(log_capture, "administration_action")
    assert [(e["action"], e["outcome"], e["setups"], e["materials"]) for e in logged] == [
        ("ownership_transferred", "done", 1, 0),
        ("ownership_transferred", "done", 0, 1),
        ("ownership_transferred", "done", 1, 0),
    ]
    assert "Example" not in str(logged) and "Moved" not in str(logged)


def test_req_ad_030_item_and_account_with_an_active_owner_are_refused_also_in_the_preview(
    api: TestClient, bert: TestClient, admin_api: TestClient
) -> None:
    setup = create_setup(api, "Anna's")
    material = create_material(api)
    before = owners()

    for body in (
        of_item("setup", setup),
        of_item("material", material),
        of_account(TEST_SIGN_IN_NAME),
    ):
        for url in (PREVIEW, TRANSFERS):
            problem = assert_refused(admin_api.post(url, json=body), 409, "Owner is active")
            assert "active" in problem["detail"]

    assert owners() == before
    # Three refused transfers; the refused previews write nothing (REQ-AD-068).
    assert [entry_facts(entry)[3:] for entry in record_entries()] == [
        ("refused", "owner_active")
    ] * 3


def test_req_ad_030_administrator_cannot_move_an_active_users_item_to_themself(
    api: TestClient, admin_api: TestClient
) -> None:
    setup = create_setup(api, "Anna's")
    before = owners()

    response = admin_api.post(TRANSFERS, json=of_item("setup", setup, to=CARLA))

    assert response.status_code == 409, response.text
    assert owners() == before
    assert admin_api.patch(f"{SETUPS}/{setup}", json={"name": "Carla's"}).status_code == 403


def test_req_ad_035_transfer_to_the_acting_administrator_is_refused_also_after_deactivating_the_owner(  # noqa: E501
    api: TestClient, admin_api: TestClient
) -> None:
    setup = create_setup(api, "Anna's")
    create_material(api)
    without_owner(create_setup(api, "Old"))
    assert admin_api.post(account_url(account_id_of(), "deactivate")).status_code == 200
    before = owners()

    for body in (
        of_item("setup", setup, to=CARLA),
        of_account(TEST_SIGN_IN_NAME, to=CARLA),
        of_no_owner(to=CARLA),
    ):
        assert_refused(admin_api.post(PREVIEW, json=body), 409, "Own account")
        assert_refused(admin_api.post(TRANSFERS, json=body), 409, "Own account")

    assert owners() == before
    refused = [entry for entry in record_entries() if entry.action == "ownership_transferred"]
    assert [(entry.outcome, entry.reason) for entry in refused] == [("refused", "own_account")] * 3


def test_req_ad_030_reactivation_of_the_owner_waits_for_a_running_transfer(
    api: TestClient,
    bert: TestClient,
    admin_api: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    setup = create_setup(api, "Anna's")
    deactivate_account(TEST_SIGN_IN_NAME)
    anna = account_id_of(TEST_SIGN_IN_NAME)
    second_admin = signed_in_as(CARLA)
    in_transfer, release = threading.Event(), threading.Event()
    transfer_setups = simulation_setup.transfer_setups

    def held(**kwargs: Any) -> int:
        # Inside the transfer's transaction, after its checks.
        in_transfer.set()
        assert release.wait(timeout=30)
        return transfer_setups(**kwargs)

    monkeypatch.setattr(simulation_setup, "transfer_setups", held)
    results: dict[str, Any] = {}
    reactivated = threading.Event()

    def transfer() -> None:
        results["transfer"] = admin_api.post(TRANSFERS, json=of_account(TEST_SIGN_IN_NAME))

    def reactivate() -> None:
        results["reactivate"] = second_admin.post(account_url(anna, "reactivate"))
        reactivated.set()

    threads = [threading.Thread(target=transfer), threading.Thread(target=reactivate)]
    threads[0].start()
    assert in_transfer.wait(timeout=30)
    threads[1].start()
    # The reactivation waits for the transfer: it has not answered while the transfer runs.
    assert not reactivated.wait(timeout=1.0)
    release.set()
    for thread in threads:
        thread.join(timeout=60)
    assert all(not thread.is_alive() for thread in threads)

    assert results["transfer"].status_code == 200, results["transfer"].text
    assert results["reactivate"].status_code == 200, results["reactivate"].text
    assert owners() == {setup: account_id_of(BERT)}
    # Afterwards the owner is active, and a second transfer of her items is refused.
    again = admin_api.post(TRANSFERS, json=of_account(TEST_SIGN_IN_NAME))
    assert_refused(again, 409, "Owner is active")


def test_req_ad_036_setup_and_material_views_state_whether_the_owner_is_active(
    api: TestClient, bert: TestClient, admin_api: TestClient
) -> None:
    annas = create_setup(api, "Anna's")
    berts = create_setup(bert, "Bert's")
    old = create_setup(bert, "Old")
    without_owner(old)
    material = create_material(api)
    deactivate_account(TEST_SIGN_IN_NAME)

    # Every user who may read the item gets it, not only an administrator.
    for client in (bert, admin_api):
        listed = {setup["setup_id"]: setup for setup in client.get(SETUPS).json()}
        assert {key: listed[key]["owner_is_active"] for key in (annas, berts, old)} == {
            annas: False,
            berts: True,
            old: None,
        }
        assert client.get(f"{SETUPS}/{annas}").json()["owner_is_active"] is False
        assert client.get(f"{SETUPS}/{berts}").json()["owner_is_active"] is True
        assert client.get(f"{SETUPS}/{old}").json()["owner_is_active"] is None
        materials = {m["material_id"]: m for m in client.get(MATERIALS).json()}
        assert materials[material]["owner_is_active"] is False
        assert materials[str(STEEL_ID)]["owner_is_active"] is None  # predefined
        assert client.get(f"{MATERIALS}/{material}").json()["owner_is_active"] is False


def test_req_ad_068_refused_preview_writes_no_record_entry(
    api: TestClient, bert: TestClient, admin_api: TestClient, log_capture: Log
) -> None:
    setup = create_setup(api, "Anna's")
    log_capture.clear()

    assert_refused(admin_api.post(PREVIEW, json=of_item("setup", setup)), 409, "Owner is active")
    assert_refused(
        admin_api.post(PREVIEW, json=of_item("setup", UNKNOWN_ID)), 404, "Item not found"
    )

    assert record_entries() == []
    assert events(log_capture, "administration_action") == []


def test_req_ad_030_transfer_can_be_limited_to_setups_or_materials(
    api: TestClient, bert: TestClient, admin_api: TestClient
) -> None:
    setup = create_setup(api, "Anna's")
    material = create_material(api)
    old = create_setup(bert, "Old")
    without_owner(old)
    deactivate_account(TEST_SIGN_IN_NAME)
    anna, bert_id = account_id_of(TEST_SIGN_IN_NAME), account_id_of(BERT)

    body = of_account(TEST_SIGN_IN_NAME, only="materials")
    assert admin_api.post(PREVIEW, json=body).json() == {"setups": 0, "materials": 1}
    assert admin_api.post(TRANSFERS, json=body).json() == {"setups": 0, "materials": 1}
    assert owners() == {setup: anna, material: bert_id, old: None}

    assert admin_api.post(TRANSFERS, json=of_no_owner(only="materials")).json() == {
        "setups": 0,
        "materials": 0,
    }
    assert admin_api.post(TRANSFERS, json=of_no_owner(only="setups")).json() == {
        "setups": 1,
        "materials": 0,
    }
    assert admin_api.post(TRANSFERS, json=of_account(TEST_SIGN_IN_NAME, only="setups")).json() == {
        "setups": 1,
        "materials": 0,
    }
    assert owners() == {setup: bert_id, material: bert_id, old: bert_id}

    # One item is one item: "only" does not apply to it.
    limited = of_item("setup", setup) | {"only": "setups"}
    assert admin_api.post(TRANSFERS, json=limited).status_code == 422


def test_req_ad_032_deactivated_target_unknown_source_and_predefined_material_are_refused(
    api: TestClient, bert: TestClient, admin_api: TestClient
) -> None:
    setup = create_setup(api, "Anna's")
    material = create_material(api)
    deactivate_account(TEST_SIGN_IN_NAME)
    deactivate_account(BERT)
    before = owners()
    carla_only = {"to_account_id": UNKNOWN_ID}

    cases: list[tuple[dict[str, Any], int, str, str]] = [
        (of_account(TEST_SIGN_IN_NAME), 409, "Account deactivated", "target_deactivated"),
        (of_item("setup", setup) | carla_only, 404, "Account not found", "not_found"),
    ]
    for body, status, title, reason in cases:
        assert_refused(admin_api.post(PREVIEW, json=body), status, title)
        assert_refused(admin_api.post(TRANSFERS, json=body), status, title)
        assert record_entries()[-1].reason == reason

    # With an active target, the source decides.
    admin_api.post(account_url(account_id_of(BERT), "reactivate"))
    unknown_account = of_account(BERT) | {"source": {"kind": "account", "account_id": UNKNOWN_ID}}
    for body, status, title, reason in [
        (unknown_account, 404, "Account not found", "not_found"),
        (of_item("setup", UNKNOWN_ID), 404, "Item not found", "not_found"),
        # A material's ID sent as a setup names no setup.
        (of_item("setup", material), 404, "Item not found", "not_found"),
        (of_item("material", str(STEEL_ID)), 409, "Predefined material", "predefined_material"),
    ]:
        assert_refused(admin_api.post(PREVIEW, json=body), status, title)
        assert_refused(admin_api.post(TRANSFERS, json=body), status, title)
        last = record_entries()[-1]
        assert (last.action, last.outcome, last.reason) == (
            "ownership_transferred",
            "refused",
            reason,
        )

    assert owners() == before


def test_req_ad_034_transfer_moves_all_or_nothing(
    api: TestClient,
    bert: TestClient,
    admin_api: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    create_setup(api, "Anna 1")
    create_setup(api, "Anna 2")
    create_material(api)
    deactivate_account(TEST_SIGN_IN_NAME)
    before = owners()

    def broken(**kwargs: Any) -> int:
        raise RuntimeError("the database failed after the setups were moved")

    # The setups are moved first; a failure afterwards takes them back.
    monkeypatch.setattr("febio_platform.materials.transfer_materials", broken)
    response = admin_api.post(TRANSFERS, json=of_account(TEST_SIGN_IN_NAME))

    assert response.status_code == 500
    assert owners() == before
    assert [entry.outcome for entry in record_entries()] == []  # nothing happened


def test_req_ad_069_transfer_that_moves_nothing_writes_no_entry_and_logs_unchanged(
    api: TestClient, bert: TestClient, admin_api: TestClient, log_capture: Log
) -> None:
    create_setup(api, "Anna's")
    deactivate_account(TEST_SIGN_IN_NAME)
    before = owners()
    log_capture.clear()

    for body in (of_account(TEST_SIGN_IN_NAME, only="materials"), of_no_owner()):
        response = admin_api.post(TRANSFERS, json=body)
        assert response.status_code == 200, response.text
        assert response.json() == {"setups": 0, "materials": 0}

    assert owners() == before
    assert record_entries() == []
    logged = events(log_capture, "administration_action")
    assert [(e["action"], e["outcome"], e["log_level"]) for e in logged] == [
        ("ownership_transferred", "unchanged", "info")
    ] * 2


def test_req_ad_050_administrator_outsider_cannot_change_or_delete_another_users_item(
    api: TestClient, admin_api: TestClient
) -> None:
    setup = create_setup(api, "Anna's")
    material = create_material(api)
    before = owners()

    def refused_everywhere() -> None:
        assert admin_api.patch(f"{SETUPS}/{setup}", json={"name": "Carla's"}).status_code == 403
        assert admin_api.delete(f"{SETUPS}/{setup}").status_code == 403
        assert admin_api.delete(f"{MATERIALS}/{material}").status_code == 403

    refused_everywhere()
    # Not even when the owner is deactivated: the role moves ownership, it does not edit.
    deactivate_account(TEST_SIGN_IN_NAME)
    refused_everywhere()

    assert owners() == before
    assert admin_api.get(f"{SETUPS}/{setup}").json()["name"] == "Anna's"


def test_req_ad_065_transfer_command_writes_a_record_entry(
    api: TestClient, bert: TestClient, capsys: pytest.CaptureFixture[str]
) -> None:
    create_setup(api, "Anna 1")
    create_material(api)

    assert ownership.main(["transfer", "--to", BERT, "--from", TEST_SIGN_IN_NAME]) == 0
    # A refused command changes nothing and writes no entry.
    assert ownership.main(["transfer", "--to", "nobody@example.com", "--unowned"]) == 1

    (entry,) = record_entries()
    assert entry_facts(entry) == (
        "ownership_transferred",
        "server_command",
        "Anna Example",
        "done",
        None,
    )
    assert (entry.actor_account_id, entry.target_kind, entry.target_id) == (None, "items", None)
    assert entry.details == {
        "source": "account",
        "from_name": "Anna Example",
        "to_name": "Bert Example",
        "setups": 1,
        "materials": 1,
    }


def test_req_ad_069_transfer_command_that_moves_nothing_writes_no_entry_and_logs_unchanged(
    api: TestClient, bert: TestClient, capsys: pytest.CaptureFixture[str]
) -> None:
    create_setup(api, "Anna's")
    capsys.readouterr()

    assert ownership.main(["transfer", "--to", BERT, "--unowned"]) == 0

    captured = capsys.readouterr()
    assert captured.out == "Transferred 0 materials and 0 setups to Bert Example.\n"
    assert '"outcome": "unchanged"' in captured.err
    assert record_entries() == []


def test_req_ad_064_transfer_log_names_both_accounts_by_their_ids(
    api: TestClient, bert: TestClient, admin_api: TestClient, log_capture: Log
) -> None:
    create_setup(api, "Anna's")
    without_owner(create_setup(bert, "Old"))
    deactivate_account(TEST_SIGN_IN_NAME)
    log_capture.clear()

    assert admin_api.post(TRANSFERS, json=of_account(TEST_SIGN_IN_NAME)).status_code == 200
    assert admin_api.post(TRANSFERS, json=of_no_owner()).status_code == 200

    from_account, from_nobody = events(log_capture, "administration_action")
    assert from_account["source_account_id"] == str(account_id_of(TEST_SIGN_IN_NAME))
    assert from_account["to_account_id"] == str(account_id_of(BERT))
    assert from_nobody["to_account_id"] == str(account_id_of(BERT))
    assert "source_account_id" not in from_nobody
    assert "Anna" not in str(from_account) and "Bert" not in str(from_account)


def test_req_ad_032_unknown_source_account_has_its_own_message(
    bert: TestClient, admin_api: TestClient
) -> None:
    unknown_source = of_account(BERT) | {"source": {"kind": "account", "account_id": UNKNOWN_ID}}
    unknown_target = of_no_owner() | {"to_account_id": UNKNOWN_ID}

    for path in (PREVIEW, TRANSFERS):
        source = assert_refused(admin_api.post(path, json=unknown_source), 404, "Account not found")
        target = assert_refused(admin_api.post(path, json=unknown_target), 404, "Account not found")
        assert source["detail"] == "The account whose items you chose does not exist."
        assert target["detail"] == "This account does not exist."


def test_req_ad_068_preview_takes_no_row_locks(
    api: TestClient, bert: TestClient, admin_api: TestClient
) -> None:
    """A preview changes nothing, so it must not wait for an edit of the item or a change of
    an account, nor hold one up (contracts/rest-api.md)."""
    setup = create_setup(api, "Anna's")
    material = create_material(api)
    deactivate_account(TEST_SIGN_IN_NAME)
    from febio_platform.identity.internal.models import Account

    for body in (of_item("setup", setup), of_item("material", material)):
        with session_scope() as session:
            # Hold the locks an edit of the item and a change of both accounts take.
            for model, item in ((Setup, setup), (Material, material)):
                session.execute(
                    select(model.id).where(model.id == uuid.UUID(item)).with_for_update()
                )
            session.execute(
                select(Account.id)
                .where(Account.id.in_([account_id_of(TEST_SIGN_IN_NAME), account_id_of(BERT)]))
                .with_for_update(key_share=True)
            )
            answers: list[Any] = []
            thread = threading.Thread(
                target=_append_answer, args=(answers, admin_api, PREVIEW, body)
            )
            thread.start()
            thread.join(timeout=5)
            assert not thread.is_alive(), "the preview waited for a row lock"
        thread.join(timeout=30)
        assert answers[0].status_code == 200, answers[0].text


def _append_answer(answers: list[Any], client: TestClient, path: str, body: Any) -> None:
    answers.append(client.post(path, json=body))
