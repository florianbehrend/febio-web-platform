"""US4 accounts are created only by the administrator, never through the API (REQ-AU-055)."""

from typing import Any

import yaml

from tests.conftest import REPO_ROOT, openapi_schema

SPEC_001 = REPO_ROOT / "specs/001-backend-foundation/contracts/openapi.yaml"
AUTH_OPERATIONS = {"signIn", "getSession", "signOut", "changePassword"}


def _operation_ids(schema: dict[str, Any]) -> set[str]:
    return {
        operation["operationId"]
        for item in schema["paths"].values()
        for operation in item.values()
        if isinstance(operation, dict) and "operationId" in operation
    }


def test_req_au_055_no_operation_creates_accounts() -> None:
    spec_001: dict[str, Any] = yaml.safe_load(SPEC_001.read_text(encoding="utf-8"))
    assert _operation_ids(openapi_schema()) == _operation_ids(spec_001) | AUTH_OPERATIONS
