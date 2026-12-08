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


class AccountRef(BaseModel):
    """An account found by sign-in name, for the ownership transfer (spec 006, REQ-OW-042).

    Carries no sign-in name and no display name (REQ-OW-050, REQ-OW-052).
    """

    model_config = ConfigDict(frozen=True)

    account_id: UUID
    is_active: bool
