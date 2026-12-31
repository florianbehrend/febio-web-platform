"""The ownership fields of the generated API match the design contract (REQ-OW-013, REQ-OW-014,
REQ-OW-050; specs/006-resource-ownership/contracts/openapi.yaml, ``OwnershipFields``)."""

from typing import Any

import pytest
import yaml

from febio_platform.app.main import create_app
from tests.conftest import REPO_ROOT, make_settings
from tests.ownership_requests import OWNER_ONLY_REQUESTS

DESIGN_PATH = REPO_ROOT / "specs/006-resource-ownership/contracts/openapi.yaml"
#: Schemas that carry the ownership fields (REQ-OW-013, REQ-OW-014).
OWNED_SCHEMAS = ("SetupSummary", "SetupDetail", "MaterialView")


@pytest.fixture(scope="module")
def design() -> dict[str, Any]:
    data: dict[str, Any] = yaml.safe_load(DESIGN_PATH.read_text(encoding="utf-8"))
    fields: dict[str, Any] = data["components"]["schemas"]["OwnershipFields"]
    return fields


@pytest.fixture(scope="module")
def generated() -> dict[str, Any]:
    schemas: dict[str, Any] = create_app(make_settings()).openapi()["components"]["schemas"]
    return schemas


@pytest.mark.parametrize("name", OWNED_SCHEMAS)
def test_req_ow_013_014_generated_schemas_have_ownership_fields(
    name: str, design: dict[str, Any], generated: dict[str, Any]
) -> None:
    schema = generated[name]
    assert set(design["required"]) <= set(schema["required"])
    owner = schema["properties"]["owner_display_name"]
    assert {variant["type"] for variant in owner["anyOf"]} == {"string", "null"}
    assert schema["properties"]["may_change"]["type"] == "boolean"


@pytest.mark.parametrize("name", OWNED_SCHEMAS)
def test_req_ow_050_no_owner_id_or_sign_in_name_is_returned(
    name: str, generated: dict[str, Any]
) -> None:
    properties = set(generated[name]["properties"])
    assert not properties & {"owner_id", "owner", "owner_sign_in_name", "sign_in_name"}


def test_req_gr_052_item_writes_document_412_and_428() -> None:
    """Spec 011: the answers of the version check are part of the API (contracts/rest-api.md)."""
    paths = create_app(make_settings()).openapi()["paths"]
    operations = {
        operation["operationId"]: operation
        for item in paths.values()
        for operation in item.values()
    }
    for operation_id, request in OWNER_ONLY_REQUESTS.items():
        responses = operations[operation_id]["responses"]
        documented = {status for status in ("400", "412", "428") if status in responses}
        expected = {"400", "412", "428"} if request.needs_version else set()
        assert documented == expected, operation_id
        if request.needs_version:
            schema = responses["412"]["content"]["application/problem+json"]["schema"]
            assert schema == {"$ref": "#/components/schemas/PreconditionFailedProblem"}


@pytest.mark.parametrize("name", OWNED_SCHEMAS)
def test_req_gr_050_items_carry_version_and_last_change(
    name: str, generated: dict[str, Any]
) -> None:
    schema = generated[name]
    assert {"version", "last_changed_by", "last_changed_by_me", "last_changed_at"} <= set(
        schema["required"]
    )
    assert schema["properties"]["version"]["type"] == "integer"
    changed_by = schema["properties"]["last_changed_by"]
    assert {variant["type"] for variant in changed_by["anyOf"]} == {"string", "null"}
    assert schema["properties"]["last_changed_at"]["format"] == "date-time"
