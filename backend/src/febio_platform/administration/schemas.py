"""Public schemas of the administration module
(specs/013-administrator-role/contracts/rest-api.md).

No answer has a password, hash or session secret field (REQ-AD-010, REQ-AD-066). Passwords
come only in request bodies, typed as secrets (REQ-AD-016).
"""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, SecretStr


class AdminAccountView(BaseModel):
    """An account as an administrator sees it (REQ-AD-010).

    Sign-in names appear only here, in answers to administrators (REQ-AD-070).
    """

    account_id: UUID
    sign_in_name: str = Field(examples=["dan@example.com"])
    display_name: str = Field(examples=["Dan Example"])
    is_active: bool
    is_administrator: bool
    must_change_password: bool
    temporary_password_expires_at: datetime | None = Field(
        description=(
            "When the temporary password stops signing in; null without a temporary "
            "password (REQ-AD-023)."
        )
    )
    created_at: datetime
    last_sign_in_at: datetime | None


class AdminCreateAccountRequest(BaseModel):
    """Body of ``adminCreateAccount`` (REQ-AD-011). Field errors never echo the values."""

    model_config = ConfigDict(extra="forbid")

    sign_in_name: str = Field(
        min_length=1,
        max_length=254,
        description="Stored trimmed and lower-cased; must be unique (REQ-AU-004).",
        examples=["dan@example.com"],
    )
    display_name: str = Field(min_length=1, max_length=100, examples=["Dan Example"])
    temporary_password: SecretStr = Field(
        min_length=1,
        max_length=1024,
        description=(
            "Must meet the password rules (REQ-AU-052). The account must change it at the "
            "first sign-in (REQ-AD-020). Never returned (REQ-AD-016)."
        ),
    )


class AdminTemporaryPasswordRequest(BaseModel):
    """Body of ``adminSetTemporaryPassword`` (REQ-AD-012)."""

    model_config = ConfigDict(extra="forbid")

    temporary_password: SecretStr = Field(
        min_length=1,
        max_length=1024,
        description="Must meet the password rules (REQ-AU-052). Never returned (REQ-AD-016).",
    )


class RecordEntryView(BaseModel):
    """One entry of the administration record (REQ-AD-060, REQ-AD-061)."""

    entry_id: int
    created_at: datetime
    actor_kind: str = Field(description="`administrator` or `server_command` (REQ-AD-065).")
    actor_name: str | None = Field(
        description="Display name at the time; null for a server command."
    )
    action: str = Field(examples=["account_deactivated"])
    target_kind: str = Field(examples=["account"])
    target_name: str | None = Field(description="Name at the time of the action (REQ-AD-061).")
    details: dict[str, Any] = Field(
        description="Numbers and second names of the action, for example `sessions_ended`."
    )
    outcome: str = Field(description="`done` or `refused`.")
    reason: str | None = Field(
        description="Reason code of a refused action; null for `done`.",
        examples=["last_administrator"],
    )


class RecordPage(BaseModel):
    """One page of the administration record, newest first (REQ-AD-062)."""

    entries: list[RecordEntryView]
    next_cursor: str | None = Field(
        description="Pass it as `cursor` for the next, older page; null on the last page."
    )
