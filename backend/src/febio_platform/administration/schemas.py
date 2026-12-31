"""Public schemas of the administration module
(specs/013-administrator-role/contracts/rest-api.md).

No answer has a password, hash or session secret field (REQ-AD-010, REQ-AD-066). Passwords
come only in request bodies, typed as secrets (REQ-AD-016).
"""

from datetime import datetime
from typing import Annotated, Any, Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, SecretStr, model_validator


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


class ItemSource(BaseModel):
    """One setup or material whose owner is deactivated or missing (REQ-AD-030)."""

    model_config = ConfigDict(extra="forbid")

    kind: Literal["item"]
    item_kind: Literal["setup", "material"]
    item_id: UUID


class AccountSource(BaseModel):
    """Every item of one deactivated account (REQ-AD-030)."""

    model_config = ConfigDict(extra="forbid")

    kind: Literal["account"]
    account_id: UUID


class NoOwnerSource(BaseModel):
    """Every item without an owner; never a predefined material (REQ-OW-043)."""

    model_config = ConfigDict(extra="forbid")

    kind: Literal["no_owner"]


class TransferSelection(BaseModel):
    """What an administrator transfers and to whom; the body of the preview and of the
    transfer (REQ-AD-030, REQ-AD-031)."""

    model_config = ConfigDict(extra="forbid")

    source: Annotated[ItemSource | AccountSource | NoOwnerSource, Field(discriminator="kind")]
    only: Literal["setups", "materials"] | None = Field(
        default=None,
        description="Limits a source of the kind `account` or `no_owner`; not allowed for `item`.",
    )
    to_account_id: UUID = Field(
        description="The new owner: an active account, not the caller's own (REQ-AD-035)."
    )

    @model_validator(mode="after")
    def _only_for_several_items(self) -> Self:
        if self.only is not None and isinstance(self.source, ItemSource):
            raise ValueError("`only` cannot be used with a single item.")
        return self


class TransferCounts(BaseModel):
    """How many setups and materials a transfer contains or moved (REQ-AD-031)."""

    setups: int
    materials: int


class DeactivatedOwner(BaseModel):
    """A deactivated account that owns items (REQ-AD-033)."""

    account_id: UUID
    display_name: str
    setups: int
    materials: int


class OwnershipOverview(BaseModel):
    """The items without an active owner (REQ-AD-033)."""

    deactivated_owners: list[DeactivatedOwner]
    without_owner: TransferCounts
