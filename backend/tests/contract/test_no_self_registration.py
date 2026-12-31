"""US4 users cannot create accounts themselves (REQ-AU-055, REQ-AD-015).

Since spec 013 an administrator creates accounts in the app. The only operation that does so
is under ``/admin``; ``tests/contract/test_administration_coverage.py`` proves that every
operation there needs the administrator role and none is public.
"""

from typing import Any

import yaml

from tests.administration_requests import ADMIN_REQUESTS
from tests.conftest import REPO_ROOT, openapi_schema

SPEC_001 = REPO_ROOT / "specs/001-backend-foundation/contracts/openapi.yaml"
#: Simulation input setup (spec 003); its routes are added story by story, so the API offers
#: a subset of these operations.
SPEC_003 = REPO_ROOT / "specs/003-simulation-input-setup/contracts/openapi.yaml"
SPEC_009 = REPO_ROOT / "specs/009-mesh-generation/contracts/openapi.yaml"
AUTH_OPERATIONS = {"signIn", "getSession", "signOut", "changePassword"}
#: Groups and shared editing (spec 011): ``listAccounts`` only reads, and the group and sharing
#: operations use accounts that already exist.
GROUP_OPERATIONS = {
    "listAccounts",
    "listGroups",
    "getGroup",
    "createGroup",
    "renameGroup",
    "deleteGroup",
    "addGroupMember",
    "setGroupManager",
    "removeGroupMember",
    "shareSetup",
    "unshareSetup",
}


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
        | GROUP_OPERATIONS
        # Spec 013: administrator-only operations (REQ-AD-007).
        | ADMIN_REQUESTS.keys()
    )
