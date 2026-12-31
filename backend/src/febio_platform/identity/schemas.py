"""Public schemas of the identity module (data-model.md, contracts/openapi.yaml).

None of them has a password, hash or session secret field in a response (REQ-AU-064).
"""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, SecretStr


class SignInRequest(BaseModel):
    """Body of ``POST /api/v1/auth/session``. Field errors never echo the values (REQ-AU-010)."""

    model_config = ConfigDict(extra="forbid")

    sign_in_name: str = Field(
        min_length=1,
        max_length=254,
        description="Compared after trimming and lower-casing (REQ-AU-004).",
        examples=["anna@example.com"],
    )
    password: SecretStr = Field(min_length=1, max_length=1024)


class ChangePasswordRequest(BaseModel):
    """Body of ``POST /api/v1/auth/password`` (REQ-AU-028)."""

    model_config = ConfigDict(extra="forbid")

    current_password: SecretStr = Field(min_length=1, max_length=1024)
    new_password: SecretStr = Field(
        min_length=1,
        max_length=1024,
        description="Must meet the password rules (REQ-AU-052); checked by the server.",
    )


class AccountView(BaseModel):
    """The signed-in account as shown to the user (REQ-AU-015)."""

    sign_in_name: str = Field(examples=["anna@example.com"])
    display_name: str = Field(examples=["Anna Example"])


class SessionView(BaseModel):
    """The current session (sign-in response and ``GET /api/v1/auth/session``)."""

    account: AccountView
    expires_at: datetime = Field(
        description=(
            "Maximum lifetime end (REQ-AU-022). The idle timeout may end the session earlier."
        )
    )
    idle_timeout_seconds: int = Field(ge=1, examples=[28800])
    is_administrator: bool = Field(
        description="Whether the account has the administrator role (spec 013, REQ-AD-008).",
    )
    must_change_password: bool = Field(
        description=(
            "The password was set by an administrator. Until it is changed, every other "
            "protected operation answers 403 with the code password_change_required "
            "(REQ-AD-021)."
        ),
    )


class CurrentAccount(BaseModel):
    """The signed-in account of a protected request (``request.state.account``)."""

    model_config = ConfigDict(frozen=True)

    account_id: UUID
    sign_in_name: str
    display_name: str
    session_id: UUID
    #: Read from the account row at every request, never stored in the session (spec 013,
    #: research R3, REQ-AD-006).
    is_administrator: bool = False
    must_change_password: bool = False


class AccountRecord(BaseModel):
    """An account as shown by the account commands and to administrators (REQ-AU-054,
    REQ-AD-010). No password data."""

    model_config = ConfigDict(frozen=True)

    account_id: UUID
    sign_in_name: str
    display_name: str
    is_active: bool
    is_administrator: bool
    must_change_password: bool
    #: When the temporary password was set; ``None`` without one (REQ-AD-023).
    temporary_password_set_at: datetime | None
    created_at: datetime
    last_sign_in_at: datetime | None


class AccountChange(BaseModel):
    """What a change of an account did, for the caller's message, log and record entry."""

    model_config = ConfigDict(frozen=True)

    account: AccountRecord
    sessions_ended: int = 0
    #: A deactivation took the administrator role away (REQ-AD-005).
    role_removed: bool = False
    #: False when the account already was in the asked state: no record entry (REQ-AD-069).
    changed: bool = True


class AccountSummary(BaseModel):
    """What the views of items show of an owner (REQ-OW-013, REQ-AD-036). No sign-in name."""

    model_config = ConfigDict(frozen=True)

    display_name: str
    is_active: bool


class AccountRef(BaseModel):
    """An account found by sign-in name, for the ownership transfer (spec 006, REQ-OW-042).

    Carries no sign-in name and no display name (REQ-OW-050, REQ-OW-052).
    """

    model_config = ConfigDict(frozen=True)

    account_id: UUID
    is_active: bool


class AccountOption(BaseModel):
    """An active account to choose, e.g. as a member of a group (spec 011, REQ-GR-011).

    The identifier is opaque and may be shown; the sign-in name never is (REQ-GR-110).
    """

    model_config = ConfigDict(frozen=True)

    id: UUID
    display_name: str = Field(examples=["Anna Schmidt"])
