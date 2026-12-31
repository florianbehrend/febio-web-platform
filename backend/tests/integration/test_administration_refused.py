"""Every operation of the administration is refused to everyone else (spec 013, REQ-AD-090,
REQ-AD-093).

The operations and their requests come from ``tests/administration_requests.py``; the contract
test ``tests/contract/test_administration_coverage.py`` makes sure that list is complete
(REQ-AD-091). Carla is the administrator, Anna a plain user, Dan must change his password.
"""

import re
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import update

from febio_platform import identity
from febio_platform.core.db import session_scope
from febio_platform.simulation_setup.internal.models import Setup
from tests.administration_requests import (
    ADMIN_REQUESTS,
    ADMIN_TEMPORARY_PASSWORD,
    AdminRequest,
)
from tests.conftest import openapi_schema
from tests.integration.administration_helpers import (
    account_rows,
    assert_refused,
    record_entries,
)
from tests.integration.conftest import (
    TEST_SIGN_IN_NAME,
    MakeAccount,
    account_id_of,
    make_temporary_account,
    signed_in_as,
)
from tests.integration.geometry_helpers import create_setup

pytestmark = pytest.mark.integration

DAN = "dan2@example.com"
METHODS = ("get", "post", "put", "patch", "delete")
PLACEHOLDER_ID = "00000000-0000-4000-8000-000000000000"


def send(client: TestClient, request: AdminRequest, ids: dict[str, str]) -> Any:
    return client.request(
        request.method, request.url(ids), params=request.params, json=request.body(ids)
    )


@pytest.mark.parametrize("operation_id", sorted(ADMIN_REQUESTS))
def test_req_ad_090_every_admin_operation_refuses_a_plain_user_and_a_user_who_must_change(
    operation_id: str, admin_api: TestClient, make_account: MakeAccount
) -> None:
    make_account()
    make_temporary_account(DAN, ADMIN_TEMPORARY_PASSWORD)
    request = ADMIN_REQUESTS[operation_id]
    # The target is another active account, so the request would succeed for Carla.
    ids = {"account_id": str(account_id_of(TEST_SIGN_IN_NAME))}
    anna, dan = signed_in_as(TEST_SIGN_IN_NAME), signed_in_as(DAN)
    before = account_rows()

    plain = assert_refused(send(anna, request, ids), 403, "Not allowed")
    marked = assert_refused(send(dan, request, ids), 403, "Password change required")

    assert plain["code"] == "not_administrator"
    assert marked["code"] == "password_change_required"
    assert account_rows() == before
    assert record_entries() == []  # REQ-AD-068 and rest-api.md: no entry for a 403


def test_req_ad_090_the_requests_of_the_table_succeed_for_an_administrator(
    admin_api: TestClient, make_account: MakeAccount
) -> None:
    """Otherwise a refusal above could come from a broken request, not from the role."""
    make_account()
    ids = {"account_id": str(account_id_of(TEST_SIGN_IN_NAME))}
    # The transfer of the table moves the items without an owner; one that moves nothing
    # writes no entry (REQ-AD-069).
    create_setup(admin_api, "Old")
    with session_scope() as session:
        session.execute(update(Setup).values(owner_id=None))
    order = [
        "adminListAccounts",
        "adminCreateAccount",
        "adminSetTemporaryPassword",
        "adminGrantAdministrator",
        "adminRevokeAdministrator",
        "adminDeactivateAccount",
        "adminReactivateAccount",
        "adminOwnershipOverview",
        "adminPreviewTransfer",
        "adminTransferOwnership",
        "adminListRecord",
    ]
    assert sorted(order) == sorted(ADMIN_REQUESTS)

    for operation_id in order:
        response = send(admin_api, ADMIN_REQUESTS[operation_id], ids)
        assert response.status_code in (200, 201), (operation_id, response.text)

    changing = [name for name in order if ADMIN_REQUESTS[name].changes_data]
    assert len(record_entries()) == len(changing)  # one entry each, none for the reads


def protected_operations() -> list[tuple[str, str, str]]:
    """``(operation id, method, path)`` of every operation that needs a session."""
    schema = openapi_schema()
    return sorted(
        (operation["operationId"], method.upper(), path)
        for path, item in schema["paths"].items()
        for method, operation in item.items()
        if method in METHODS and operation["operationId"] not in identity.PUBLIC_OPERATION_IDS
    )


def test_req_ad_093_every_protected_operation_refuses_a_user_who_must_change_the_password(
    clean_db: None, capsys: pytest.CaptureFixture[str]
) -> None:
    make_temporary_account(DAN, ADMIN_TEMPORARY_PASSWORD)
    dan = signed_in_as(DAN)
    operations = protected_operations()
    assert len(operations) > 40  # the walk really covers the API
    allowed = []

    for operation_id, method, path in operations:
        url = re.sub(r"\{[^}]+\}", PLACEHOLDER_ID, path)
        if operation_id in identity.PASSWORD_CHANGE_OPERATION_IDS:
            allowed.append(operation_id)
            continue
        response = dan.request(method, url)
        assert response.status_code == 403, (operation_id, response.status_code, response.text)
        assert response.json().get("code") == "password_change_required", operation_id

    assert sorted(allowed) == sorted(identity.PASSWORD_CHANGE_OPERATION_IDS)
    # The three exceptions answer; the password change itself is checked in
    # test_temporary_password.py.
    assert dan.get("/api/v1/auth/session").status_code == 200
    assert dan.post("/api/v1/auth/password", json={}).status_code == 422
    assert dan.delete("/api/v1/auth/session").status_code == 204
    with capsys.disabled():
        print(f"\nREQ-AD-093: protected operations walked: {len(operations) - len(allowed)}")
