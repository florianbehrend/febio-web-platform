"""US4 accounts are created only by the administrator, never through the API (REQ-AU-055)."""

from typing import Any

import yaml

from tests.conftest import REPO_ROOT, openapi_schema

SPEC_001 = REPO_ROOT / "specs/001-backend-foundation/contracts/openapi.yaml"
#: Simulation input setup (spec 003); its routes are added story by story, so the API offers
#: a subset of these operations.
SPEC_003 = REPO_ROOT / "specs/003-simulation-input-setup/contracts/openapi.yaml"
SPEC_009 = REPO_ROOT / "specs/009-mesh-generation/contracts/openapi.yaml"
AUTH_OPERATIONS = {"signIn", "getSession", "signOut", "changePassword"}


def _operation_ids(schema: dict[str, Any]) -> set[str]:
    return {
        operation["operationId"]
        for item in schema["paths"].values()
        for operation in item.values()
        if isinstance(operation, dict) and "operationId" in operation
    }


def _design(path: Any) -> dict[str, Any]:
    data: dict[str, Any] = yaml.safe_load(path.read_text(encoding="utf-8"))
    return data


def test_req_au_055_no_operation_creates_accounts() -> None:
    offered = _operation_ids(openapi_schema())
    assert _operation_ids(_design(SPEC_001)) | AUTH_OPERATIONS <= offered
    assert offered <= (
        _operation_ids(_design(SPEC_001))
        | _operation_ids(_design(SPEC_003))
        | _operation_ids(_design(SPEC_009))
        | AUTH_OPERATIONS
    )
