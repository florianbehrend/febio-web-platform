"""Every operation under ``/api/v1/admin`` and a request that succeeds for an administrator
(spec 013, research R14).

Shared by the coverage contract test (REQ-AD-091, no database) and the refusal integration
test (REQ-AD-090). A new operation under ``/api/v1/admin`` needs an entry here; the contract
test fails and names it otherwise.

Path placeholders are filled by the integration test: ``account_id`` is another active account
that is not an administrator.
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


_ACCOUNTS = ADMIN_PREFIX + "/accounts"
_ACCOUNT = _ACCOUNTS + "/{account_id}"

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
    "adminListRecord": AdminRequest(
        "GET", ADMIN_PREFIX + "/record", params={"limit": "10"}, changes_data=False
    ),
}
