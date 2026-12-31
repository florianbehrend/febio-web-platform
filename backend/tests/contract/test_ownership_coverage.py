"""US3 every operation that changes a setup or material is checked (REQ-OW-061, spec 006).

No database: the generated OpenAPI description is compared with ``tests/ownership_requests.py``
and with the design contract. ``tests/integration/test_ownership_enforced.py`` then proves that
each of them gives every caller the declared answer (REQ-GR-120, REQ-GR-121).
"""

import re
from typing import Any

import pytest
import yaml
from fastapi import APIRouter, FastAPI

from febio_platform import identity
from febio_platform.app.main import create_app
from tests.conftest import REPO_ROOT, make_settings
from tests.ownership_requests import (
    GROUP_WRITE_REQUESTS,
    ITEM_WRITE_REQUESTS,
    OPEN_TO_EVERY_USER,
    Caller,
    GroupCaller,
    item_writes,
)

DESIGN_PATH = REPO_ROOT / "specs/006-resource-ownership/contracts/openapi.yaml"
PREFIXES = ("/api/v1/setups", "/api/v1/materials", "/api/v1/groups")


def write_operations(schema: dict[str, Any]) -> dict[str, tuple[str, dict[str, Any]]]:
    """Every operation under the setup, material or group paths that is not a GET (REQ-OW-061)."""
    return {
        operation["operationId"]: (path, operation)
        for path, item in schema["paths"].items()
        if path.startswith(PREFIXES)
        for method, operation in item.items()
        if method in {"post", "put", "patch", "delete"}
    }


def unlisted(schema: dict[str, Any]) -> list[str]:
    """The write operations that are neither open nor checked; sorted."""
    known = OPEN_TO_EVERY_USER | ITEM_WRITE_REQUESTS.keys() | GROUP_WRITE_REQUESTS.keys()
    return sorted(set(write_operations(schema)) - known)


@pytest.fixture(scope="module")
def generated() -> dict[str, Any]:
    schema: dict[str, Any] = create_app(make_settings()).openapi()
    return schema


def test_req_gr_122_every_write_under_setups_materials_and_groups_is_declared(
    generated: dict[str, Any], capsys: pytest.CaptureFixture[str]
) -> None:
    missing = unlisted(generated)
    assert not missing, (
        "These operations change a setup, material or group but are not declared in "
        "ITEM_WRITE_REQUESTS or GROUP_WRITE_REQUESTS (tests/ownership_requests.py): "
        f"{', '.join(missing)}"
    )
    with capsys.disabled():
        checked = len(ITEM_WRITE_REQUESTS) + len(GROUP_WRITE_REQUESTS)
        print(f"\nREQ-GR-122: write operations checked: {checked}")


def test_req_ow_061_listed_operations_exist(generated: dict[str, Any]) -> None:
    """A stale entry would make the check look complete while it checks nothing."""
    listed = OPEN_TO_EVERY_USER | ITEM_WRITE_REQUESTS.keys() | GROUP_WRITE_REQUESTS.keys()
    assert listed <= set(write_operations(generated))
    assert not ITEM_WRITE_REQUESTS.keys() & OPEN_TO_EVERY_USER


def test_req_ow_061_an_unlisted_operation_fails_the_check() -> None:
    app: FastAPI = create_app(make_settings())
    forgotten = APIRouter(prefix="/api/v1/setups")

    @forgotten.patch("/{setup_id}/x", operation_id="forgottenSetupChange")
    def forgotten_change(setup_id: str) -> None:
        return None

    identity.include_protected(app, forgotten)
    app.openapi_schema = None

    assert unlisted(app.openapi()) == ["forgottenSetupChange"]


def test_req_gr_122_create_group_is_on_the_open_list(generated: dict[str, Any]) -> None:
    assert "createGroup" in write_operations(generated)
    assert "createGroup" in OPEN_TO_EVERY_USER


def test_req_gr_122_an_undeclared_group_operation_fails_the_check() -> None:
    app: FastAPI = create_app(make_settings())
    forgotten = APIRouter(prefix="/api/v1/groups")

    @forgotten.put("/{group_id}/x", operation_id="forgottenGroupChange")
    def forgotten_change(group_id: str) -> None:
        return None

    identity.include_protected(app, forgotten)
    app.openapi_schema = None

    assert unlisted(app.openapi()) == ["forgottenGroupChange"]


def test_req_gr_120_121_every_entry_declares_an_answer_for_each_caller() -> None:
    for operation_id in item_writes("setup"):
        assert ITEM_WRITE_REQUESTS[operation_id].expect.keys() == set(Caller), operation_id
    # Members of materials come with their sharing (spec 011, PR 3).
    for operation_id in item_writes("material"):
        declared = ITEM_WRITE_REQUESTS[operation_id].expect.keys()
        assert declared == {Caller.OWNER, Caller.OUTSIDER}, operation_id
    for operation_id, request in GROUP_WRITE_REQUESTS.items():
        assert request.expect.keys() == set(GroupCaller), operation_id


def test_req_ow_061_checked_operations_document_403(generated: dict[str, Any]) -> None:
    operations = write_operations(generated)
    for operation_id in [*ITEM_WRITE_REQUESTS, *GROUP_WRITE_REQUESTS]:
        _, operation = operations[operation_id]
        response = operation["responses"].get("403")
        assert response is not None, f"{operation_id} does not document 403 (REQ-OW-021)"
        schema = response["content"]["application/problem+json"]["schema"]
        assert schema == {"$ref": "#/components/schemas/Problem"}, operation_id
    for operation_id in OPEN_TO_EVERY_USER & operations.keys():
        assert "403" not in operations[operation_id][1]["responses"], operation_id


def test_req_ow_061_requests_match_their_operations(
    generated: dict[str, Any],
) -> None:
    """Each request's method and path template are the operation's own."""
    requests = {**ITEM_WRITE_REQUESTS, **GROUP_WRITE_REQUESTS}
    for operation_id, request in requests.items():
        path = re.sub(r"\{(other|third)_part_id\}", "{part_id}", request.path)
        path = re.sub(r"\{(new_)?member_id\}", "{account_id}", path)
        item = generated["paths"].get(path)
        assert item is not None, (operation_id, request.path)
        assert item[request.method.lower()]["operationId"] == operation_id


def test_req_ow_061_lists_match_design_contract() -> None:
    design = yaml.safe_load(DESIGN_PATH.read_text(encoding="utf-8"))
    assert set(design["x-open-to-every-user"]) == OPEN_TO_EVERY_USER
    assert sorted(design["x-owner-only-operations"]["setups"]) == item_writes("setup")
    assert sorted(design["x-owner-only-operations"]["materials"]) == item_writes("material")
    assert len(item_writes("setup")) + len(item_writes("material")) == len(ITEM_WRITE_REQUESTS)
