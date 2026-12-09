"""The ownership fields of the generated API match the design contract (REQ-OW-013, REQ-OW-014,
REQ-OW-050; specs/006-resource-ownership/contracts/openapi.yaml, ``OwnershipFields``)."""

from typing import Any

import pytest
import yaml

from febio_platform.app.main import create_app
from tests.conftest import REPO_ROOT, make_settings

DESIGN_PATH = REPO_ROOT / "specs/006-resource-ownership/contracts/openapi.yaml"
#: Schemas that carry the ownership fields; ``MaterialView`` joins with PR 2 of spec 006.
OWNED_SCHEMAS = ("SetupSummary", "SetupDetail")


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
