"""US4 ownership transfer command against the real database (spec 006, REQ-OW-040 to
REQ-OW-042, REQ-OW-052; contracts/ownership-cli.md).
"""

import json
import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from febio_platform import identity, simulation_setup
from febio_platform.app import ownership
from febio_platform.core.db import session_scope
from febio_platform.core.ownership import OwnerSource
from febio_platform.materials import RUBBER_50_SHORE_A_ID, STEEL_ID
from febio_platform.materials.internal.models import Material
from febio_platform.simulation_setup.internal.models import Setup
from tests.integration.conftest import (
    TEST_SIGN_IN_NAME,
    ClientAs,
    deactivate_account,
)
from tests.integration.geometry_helpers import create_setup

pytestmark = pytest.mark.integration

BERT = "bert@example.com"


def _transfer(*argv: str) -> int:
    return ownership.main(["transfer", *argv])


def _owners() -> dict[str, uuid.UUID | None]:
    with session_scope() as s:
        return {str(i): owner for i, owner in s.execute(select(Setup.id, Setup.owner_id))}


def _account_id(sign_in_name: str) -> uuid.UUID:
    return identity.find_account(sign_in_name).account_id


def _without_owner(setup_id: str) -> None:
    with session_scope() as s:
        s.execute(update(Setup).where(Setup.id == uuid.UUID(setup_id)).values(owner_id=None))


def _messages(stderr: str) -> str:
    return "".join(line for line in stderr.splitlines(keepends=True) if not line.startswith("{"))


def _events(stderr: str) -> list[dict[str, Any]]:
    events = [json.loads(line) for line in stderr.splitlines() if line.startswith("{")]
    return [e for e in events if e["event"] == "ownership_transferred"]


def test_req_ow_040_unowned_setups_to_anna(
    api: TestClient, capsys: pytest.CaptureFixture[str]
) -> None:
    old = create_setup(api, "From before spec 006")
    mine = create_setup(api, "Mine")
    _without_owner(old)
    anna = _account_id(TEST_SIGN_IN_NAME)

    capsys.readouterr()
    assert _transfer("--to", TEST_SIGN_IN_NAME, "--unowned") == 0

    assert _owners() == {old: anna, mine: anna}
    out = capsys.readouterr().out
    assert out == "Transferred 0 materials and 1 setup to Anna Example.\n"


def test_req_ow_040_all_setups_of_a_deactivated_account_to_bert(
    api: TestClient, client_as: ClientAs, capsys: pytest.CaptureFixture[str]
) -> None:
    client_as(BERT, "Bert")
    first, second = create_setup(api, "First"), create_setup(api, "Second")
    deactivate_account(TEST_SIGN_IN_NAME)
    bert = _account_id(BERT)

    capsys.readouterr()
    assert _transfer("--to", BERT, "--from", TEST_SIGN_IN_NAME, "--only", "setups") == 0

    assert _owners() == {first: bert, second: bert}
    assert capsys.readouterr().out == "Transferred 0 materials and 2 setups to Bert.\n"


def test_req_ow_040_single_setup_moves_alone(api: TestClient, client_as: ClientAs) -> None:
    client_as(BERT, "Bert")
    moved, kept = create_setup(api, "Moved"), create_setup(api, "Kept")

    assert _transfer("--to", BERT, "--item", moved) == 0

    assert _owners() == {moved: _account_id(BERT), kept: _account_id(TEST_SIGN_IN_NAME)}


def test_req_ow_041_reports_counts(
    api: TestClient, client_as: ClientAs, capsys: pytest.CaptureFixture[str]
) -> None:
    bert_client = client_as(BERT, "Bert")
    for name in ("A", "B", "C"):
        create_setup(api, name)
    create_setup(bert_client, "Bert's own")

    capsys.readouterr()
    assert _transfer("--to", BERT, "--from", TEST_SIGN_IN_NAME) == 0
    assert capsys.readouterr().out == "Transferred 0 materials and 3 setups to Bert.\n"
    # Items that already belong to the target count, and stay unchanged.
    assert _transfer("--to", BERT, "--from", BERT) == 0
    assert capsys.readouterr().out == "Transferred 0 materials and 4 setups to Bert.\n"


@pytest.mark.parametrize(
    ("to", "message"),
    [
        ("nobody@example.com", "No account with this sign-in name: nobody@example.com."),
        (
            BERT,
            f"The account {BERT} is deactivated. Reactivate it or choose another account.",
        ),
    ],
    ids=["missing", "deactivated"],
)
def test_req_ow_042_target_missing_or_deactivated_changes_nothing(
    api: TestClient,
    client_as: ClientAs,
    capsys: pytest.CaptureFixture[str],
    to: str,
    message: str,
) -> None:
    client_as(BERT, "Bert")
    deactivate_account(BERT)
    setup_id = create_setup(api, "Stays")
    _without_owner(setup_id)
    capsys.readouterr()

    assert _transfer("--to", to, "--unowned") == 1

    assert _owners() == {setup_id: None}
    assert _messages(capsys.readouterr().err) == f"{message} Nothing was changed.\n"


def test_req_ow_042_unknown_item_changes_nothing(
    api: TestClient, client_as: ClientAs, capsys: pytest.CaptureFixture[str]
) -> None:
    client_as(BERT, "Bert")
    setup_id = create_setup(api, "Stays")
    unknown = uuid.uuid4()
    before = _owners()

    assert _transfer("--to", BERT, "--item", str(unknown)) == 1

    assert _owners() == before
    expected = f"No setup or material has the ID {unknown}. Nothing was changed.\n"
    assert _messages(capsys.readouterr().err) == expected
    assert setup_id in before


def test_req_ow_042_failure_after_first_update_rolls_back_everything(
    api: TestClient, client_as: ClientAs, monkeypatch: pytest.MonkeyPatch
) -> None:
    client_as(BERT, "Bert")
    for name in ("A", "B"):
        create_setup(api, name)
    before = _owners()
    real = simulation_setup.transfer_setups

    def update_then_fail(*, session: Session, to: uuid.UUID, source: OwnerSource) -> int:
        assert real(session=session, to=to, source=source) == 2
        raise RuntimeError("the next module's update failed")

    monkeypatch.setattr(ownership.simulation_setup, "transfer_setups", update_then_fail)
    with pytest.raises(RuntimeError):
        _transfer("--to", BERT, "--from", TEST_SIGN_IN_NAME)

    assert _owners() == before


def test_req_ow_052_one_event_with_ids_and_counts_and_no_names(
    api: TestClient, client_as: ClientAs, capsys: pytest.CaptureFixture[str]
) -> None:
    client_as(BERT, "Bert")
    create_setup(api, "A")
    capsys.readouterr()

    assert _transfer("--to", BERT, "--from", TEST_SIGN_IN_NAME) == 0

    err = capsys.readouterr().err
    (event,) = _events(err)
    assert {k: event[k] for k in ("source", "target_account_id", "only", "materials")} == {
        "source": f"account:{_account_id(TEST_SIGN_IN_NAME)}",
        "target_account_id": str(_account_id(BERT)),
        "only": "all",
        "materials": 0,
    }
    assert (event["setups"], event["outcome"], event["level"]) == (1, "ok", "info")
    for name in (TEST_SIGN_IN_NAME, BERT, "Anna Example", "Bert"):
        assert name not in json.dumps(event)


def test_req_ow_040_after_transfer_new_owner_may_change_and_old_may_not(
    api: TestClient, client_as: ClientAs
) -> None:
    bert_client = client_as(BERT, "Bert")
    setup_id = create_setup(api, "Handed over")

    assert _transfer("--to", BERT, "--item", setup_id) == 0

    url = f"/api/v1/setups/{setup_id}"
    assert api.patch(url, json={"name": "Anna again"}).status_code == 403
    assert bert_client.patch(url, json={"name": "Bert's now"}).status_code == 200
    detail = bert_client.get(url).json()
    assert (detail["owner_display_name"], detail["may_change"]) == ("Bert", True)
    assert api.get(url).json()["may_change"] is False


def _material_owners() -> dict[str, uuid.UUID | None]:
    """Owners of every material, predefined ones included."""
    with session_scope() as s:
        return {str(i): owner for i, owner in s.execute(select(Material.id, Material.owner_id))}


def _create_material(client: TestClient, name: str) -> str:
    response = client.post(
        "/api/v1/materials",
        json={
            "name": name,
            "model": "linear_elastic",
            "density_kg_m3": 2700,
            "parameters": {"youngs_modulus_mpa": 70000, "poissons_ratio": 0.33},
        },
    )
    assert response.status_code == 201, response.text
    material_id: str = response.json()["material_id"]
    return material_id


def _material_without_owner(material_id: str) -> None:
    with session_scope() as s:
        s.execute(
            update(Material).where(Material.id == uuid.UUID(material_id)).values(owner_id=None)
        )


PREDEFINED = {str(STEEL_ID): None, str(RUBBER_50_SHORE_A_ID): None}


def test_req_ow_041_both_kinds_are_moved_and_counted(
    api: TestClient, client_as: ClientAs, capsys: pytest.CaptureFixture[str]
) -> None:
    client_as(BERT, "Bert")
    setup_id = create_setup(api, "A")
    first, second = _create_material(api, "Al 1"), _create_material(api, "Al 2")
    bert = _account_id(BERT)
    capsys.readouterr()

    assert _transfer("--to", BERT, "--from", TEST_SIGN_IN_NAME) == 0

    assert capsys.readouterr().out == "Transferred 2 materials and 1 setup to Bert.\n"
    assert _owners() == {setup_id: bert}
    assert _material_owners() == {**PREDEFINED, first: bert, second: bert}


def test_req_ow_040_only_materials_moves_no_setup(
    api: TestClient, client_as: ClientAs, capsys: pytest.CaptureFixture[str]
) -> None:
    client_as(BERT, "Bert")
    setup_id = create_setup(api, "Stays with Anna")
    material_id = _create_material(api, "Al")
    capsys.readouterr()

    assert _transfer("--to", BERT, "--from", TEST_SIGN_IN_NAME, "--only", "materials") == 0

    assert capsys.readouterr().out == "Transferred 1 material and 0 setups to Bert.\n"
    assert _owners() == {setup_id: _account_id(TEST_SIGN_IN_NAME)}
    assert _material_owners()[material_id] == _account_id(BERT)


def test_req_ow_040_limited_to_setups_moves_no_material(
    api: TestClient, client_as: ClientAs, capsys: pytest.CaptureFixture[str]
) -> None:
    """Acceptance scenario 4.4."""
    client_as(BERT, "Bert")
    setup_id = create_setup(api, "Moves")
    material_id = _create_material(api, "Stays with Anna")
    capsys.readouterr()

    assert _transfer("--to", BERT, "--from", TEST_SIGN_IN_NAME, "--only", "setups") == 0

    assert capsys.readouterr().out == "Transferred 0 materials and 1 setup to Bert.\n"
    assert _owners() == {setup_id: _account_id(BERT)}
    assert _material_owners()[material_id] == _account_id(TEST_SIGN_IN_NAME)


def test_req_ow_043_unowned_never_includes_predefined(
    api: TestClient, capsys: pytest.CaptureFixture[str]
) -> None:
    old = _create_material(api, "From before spec 006")
    _material_without_owner(old)
    capsys.readouterr()

    assert _transfer("--to", TEST_SIGN_IN_NAME, "--unowned") == 0

    assert capsys.readouterr().out == "Transferred 1 material and 0 setups to Anna Example.\n"
    assert _material_owners() == {**PREDEFINED, old: _account_id(TEST_SIGN_IN_NAME)}


@pytest.mark.parametrize("material_id", [STEEL_ID, RUBBER_50_SHORE_A_ID])
def test_req_ow_043_predefined_material_by_id_changes_nothing(
    api: TestClient, capsys: pytest.CaptureFixture[str], material_id: uuid.UUID
) -> None:
    old = _create_material(api, "From before spec 006")
    _material_without_owner(old)
    before = _material_owners()
    predefined_name = api.get(f"/api/v1/materials/{material_id}").json()["name"]
    capsys.readouterr()

    assert _transfer("--to", TEST_SIGN_IN_NAME, "--item", str(material_id)) == 1

    assert _material_owners() == before
    err = capsys.readouterr().err
    assert _messages(err) == (
        f"{predefined_name} is a predefined material and cannot have an owner. "
        "Nothing was changed.\n"
    )
    (event,) = _events(err)
    assert (event["outcome"], event["materials"], event["setups"]) == ("item_predefined", 0, 0)


def test_req_ow_040_single_material_moves_alone(api: TestClient, client_as: ClientAs) -> None:
    client_as(BERT, "Bert")
    moved, kept = _create_material(api, "Moved"), _create_material(api, "Kept")
    setup_id = create_setup(api, "Kept too")

    assert _transfer("--to", BERT, "--item", moved) == 0

    owners = _material_owners()
    assert (owners[moved], owners[kept]) == (_account_id(BERT), _account_id(TEST_SIGN_IN_NAME))
    assert _owners() == {setup_id: _account_id(TEST_SIGN_IN_NAME)}
    url = f"/api/v1/materials/{moved}"
    assert api.delete(url).status_code == 403
    assert api.get(url).json()["owner_display_name"] == "Bert"
