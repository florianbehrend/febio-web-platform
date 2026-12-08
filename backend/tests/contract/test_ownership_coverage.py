"""US3 every operation that changes a setup or material is checked (REQ-OW-061, spec 006).

No database: the generated OpenAPI description is compared with ``tests/ownership_requests.py``
and with the design contract. ``tests/integration/test_ownership_enforced.py`` then proves that
each owner-only operation refuses a non-owner (REQ-OW-060).
"""

import re
from typing import Any

import pytest
import yaml
from fastapi import APIRouter, FastAPI

from febio_platform import identity
from febio_platform.app.main import create_app
from tests.conftest import REPO_ROOT, make_settings
from tests.ownership_requests import OPEN_TO_EVERY_USER, OWNER_ONLY_REQUESTS, PENDING_PR_2

DESIGN_PATH = REPO_ROOT / "specs/006-resource-ownership/contracts/openapi.yaml"
PREFIXES = ("/api/v1/setups", "/api/v1/materials")


def write_operations(schema: dict[str, Any]) -> dict[str, tuple[str, dict[str, Any]]]:
    """Every operation under the setup or material paths whose method is not GET (REQ-OW-061)."""
    return {
        operation["operationId"]: (path, operation)
        for path, item in schema["paths"].items()
        if path.startswith(PREFIXES)
        for method, operation in item.items()
        if method in {"post", "put", "patch", "delete"}
    }


def unlisted(schema: dict[str, Any]) -> list[str]:
    """The write operations that are neither open, nor checked, nor pending; sorted."""
    known = OPEN_TO_EVERY_USER | OWNER_ONLY_REQUESTS.keys() | PENDING_PR_2
    return sorted(set(write_operations(schema)) - known)


@pytest.fixture(scope="module")
def generated() -> dict[str, Any]:
    schema: dict[str, Any] = create_app(make_settings()).openapi()
    return schema


def test_req_ow_061_every_write_operation_is_open_or_owner_only(
    generated: dict[str, Any], capsys: pytest.CaptureFixture[str]
) -> None:
    missing = unlisted(generated)
    assert not missing, (
        "These operations change a setup or material but are neither in OPEN_TO_EVERY_USER nor "
        f"in OWNER_ONLY_REQUESTS (tests/ownership_requests.py): {', '.join(missing)}"
    )
    with capsys.disabled():
        print(f"\nREQ-OW-061: owner-only operations checked: {len(OWNER_ONLY_REQUESTS)}")
        if PENDING_PR_2:
            print(f"REQ-OW-061: pending PR 2 of spec 006: {', '.join(sorted(PENDING_PR_2))}")


def test_req_ow_061_listed_operations_exist(generated: dict[str, Any]) -> None:
    """A stale entry would make the check look complete while it checks nothing."""
    listed = OPEN_TO_EVERY_USER | OWNER_ONLY_REQUESTS.keys() | PENDING_PR_2
    assert listed <= set(write_operations(generated))
    assert not OWNER_ONLY_REQUESTS.keys() & (OPEN_TO_EVERY_USER | PENDING_PR_2)


def test_req_ow_061_an_unlisted_operation_fails_the_check() -> None:
    app: FastAPI = create_app(make_settings())
    forgotten = APIRouter(prefix="/api/v1/setups")

    @forgotten.patch("/{setup_id}/x", operation_id="forgottenSetupChange")
    def forgotten_change(setup_id: str) -> None:
        return None

    identity.include_protected(app, forgotten)
    app.openapi_schema = None

    assert unlisted(app.openapi()) == ["forgottenSetupChange"]


def test_req_ow_061_owner_only_operations_document_403(generated: dict[str, Any]) -> None:
    operations = write_operations(generated)
    for operation_id in OWNER_ONLY_REQUESTS:
        _, operation = operations[operation_id]
        response = operation["responses"].get("403")
        assert response is not None, f"{operation_id} does not document 403 (REQ-OW-021)"
        schema = response["content"]["application/problem+json"]["schema"]
        assert schema == {"$ref": "#/components/schemas/Problem"}, operation_id
    for operation_id in OPEN_TO_EVERY_USER & operations.keys():
        assert "403" not in operations[operation_id][1]["responses"], operation_id


def test_req_ow_061_owner_only_requests_match_their_operations(
    generated: dict[str, Any],
) -> None:
    """Each request's method and path template are the operation's own."""
    for operation_id, request in OWNER_ONLY_REQUESTS.items():
        path = re.sub(r"\{(other|third)_part_id\}", "{part_id}", request.path)
        item = generated["paths"].get(path)
        assert item is not None, (operation_id, request.path)
        assert item[request.method.lower()]["operationId"] == operation_id


def test_req_ow_061_lists_match_design_contract() -> None:
    design = yaml.safe_load(DESIGN_PATH.read_text(encoding="utf-8"))
    assert set(design["x-open-to-every-user"]) == OPEN_TO_EVERY_USER
    assert set(design["x-owner-only-operations"]["setups"]) == set(OWNER_ONLY_REQUESTS)
    assert set(design["x-owner-only-operations"]["materials"]) == PENDING_PR_2
