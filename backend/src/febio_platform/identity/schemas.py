"""Public schemas of the identity module (data-model.md, contracts/openapi.yaml).

None of them has a password, hash or session secret field in a response (REQ-AU-064).
"""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class CurrentAccount(BaseModel):
    """The signed-in account of a protected request (``request.state.account``)."""

    model_config = ConfigDict(frozen=True)

    account_id: UUID
    sign_in_name: str
    display_name: str
    session_id: UUID


class AccountRecord(BaseModel):
    """An account as shown by the account commands (REQ-AU-054). No password data."""

    sign_in_name: str
    display_name: str
    is_active: bool
    created_at: datetime
    last_sign_in_at: datetime | None
