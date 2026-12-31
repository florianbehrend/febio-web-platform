"""Every operation under ``/api/v1/admin`` and a request that succeeds for an administrator
(spec 013, research R14).

Shared by the coverage contract test (REQ-AD-091, no database) and the refusal integration
test (REQ-AD-090). A new operation under ``/api/v1/admin`` needs an entry here; the contract
test fails and names it otherwise.

Path placeholders are filled by the integration test: ``account_id`` is another active account
that is not an administrator; the same placeholder in a body is filled too.
"""

from dataclasses import dataclass, field
from typing import Any

ADMIN_PREFIX = "/api/v1/admin"

#: A password that meets the rules; the redaction tests search all output for it.
ADMIN_TEMPORARY_PASSWORD = "temporary-pw-for-dan-2026"


@dataclass(frozen=True)
class AdminRequest:
    """A request that an administrator may send and that succeeds for an administrator."""

    method: str
    path: str
    json: dict[str, Any] | None = None
    params: dict[str, str] = field(default_factory=dict)
    #: Whether the operation changes data, so that it writes a record entry (research R12).
    changes_data: bool = True

    def url(self, ids: dict[str, str]) -> str:
        return self.path.format(**ids)

    def body(self, ids: dict[str, str]) -> dict[str, Any] | None:
        """The body with ``{account_id}`` filled in its top-level values."""
        if self.json is None:
            return None
        return {
            key: value.format(**ids) if isinstance(value, str) else value
            for key, value in self.json.items()
        }


_ACCOUNTS = ADMIN_PREFIX + "/accounts"
_ACCOUNT = _ACCOUNTS + "/{account_id}"
_OWNERSHIP = ADMIN_PREFIX + "/ownership"
#: Every item without an owner to the other account; succeeds also when there is none.
_TRANSFER: dict[str, Any] = {
    "source": {"kind": "no_owner"},
    "only": None,
    "to_account_id": "{account_id}",
}

ADMIN_REQUESTS: dict[str, AdminRequest] = {
    "adminListAccounts": AdminRequest("GET", _ACCOUNTS, changes_data=False),
    "adminCreateAccount": AdminRequest(
        "POST",
        _ACCOUNTS,
        json={
            "sign_in_name": "dan@example.com",
            "display_name": "Dan Example",
            "temporary_password": ADMIN_TEMPORARY_PASSWORD,
        },
    ),
    "adminSetTemporaryPassword": AdminRequest(
        "PUT",
        _ACCOUNT + "/temporary-password",
        json={"temporary_password": ADMIN_TEMPORARY_PASSWORD},
    ),
    "adminDeactivateAccount": AdminRequest("POST", _ACCOUNT + "/deactivate"),
    "adminReactivateAccount": AdminRequest("POST", _ACCOUNT + "/reactivate"),
    "adminGrantAdministrator": AdminRequest("PUT", _ACCOUNT + "/administrator"),
    "adminRevokeAdministrator": AdminRequest("DELETE", _ACCOUNT + "/administrator"),
    "adminOwnershipOverview": AdminRequest("GET", _OWNERSHIP, changes_data=False),
    "adminPreviewTransfer": AdminRequest(
        "POST", _OWNERSHIP + "/transfers/preview", json=_TRANSFER, changes_data=False
    ),
    "adminTransferOwnership": AdminRequest("POST", _OWNERSHIP + "/transfers", json=_TRANSFER),
    "adminListRecord": AdminRequest(
        "GET", ADMIN_PREFIX + "/record", params={"limit": "10"}, changes_data=False
    ),
}
