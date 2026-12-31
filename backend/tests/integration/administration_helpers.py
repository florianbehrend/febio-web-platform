"""Helpers for the integration tests of spec 013 (administrator role)."""

from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import select

from febio_platform.administration.internal.models import AdministrationRecord
from febio_platform.core.db import session_scope
from febio_platform.identity.internal.models import Account
from tests.integration.conftest import ADMIN_API

PROBLEM = "application/problem+json"
ACCOUNTS = ADMIN_API + "/accounts"
RECORD = ADMIN_API + "/record"

Log = list[dict[str, object]]


def account_url(account_id: object, action: str = "") -> str:
    return f"{ACCOUNTS}/{account_id}" + (f"/{action}" if action else "")


def record_entries() -> list[AdministrationRecord]:
    """Every entry of the administration record, oldest first."""
    with session_scope() as session:
        return list(session.scalars(select(AdministrationRecord).order_by(AdministrationRecord.id)))


def entry_facts(entry: AdministrationRecord) -> tuple[str, str, str | None, str, str | None]:
    return (entry.action, entry.actor_kind, entry.target_name, entry.outcome, entry.reason)


def account_rows() -> dict[str, tuple[Any, ...]]:
    """Everything of every account that an operation of this feature could change."""
    with session_scope() as session:
        return {
            row.sign_in_name: (
                row.display_name,
                row.password_hash,
                row.is_active,
                row.is_administrator,
                row.must_change_password,
                row.temporary_password_set_at,
            )
            for row in session.scalars(select(Account))
        }


def listed(client: TestClient) -> dict[str, dict[str, Any]]:
    """The accounts as ``adminListAccounts`` shows them, by sign-in name."""
    response = client.get(ACCOUNTS)
    assert response.status_code == 200, response.text
    return {account["sign_in_name"]: account for account in response.json()}


def events(log: Log, name: str) -> Log:
    return [entry for entry in log if entry["event"] == name]


def assert_refused(response: Any, status: int, title: str) -> dict[str, Any]:
    assert response.status_code == status, response.text
    assert response.headers["content-type"].startswith(PROBLEM)
    problem: dict[str, Any] = response.json()
    assert problem["title"] == title
    return problem
