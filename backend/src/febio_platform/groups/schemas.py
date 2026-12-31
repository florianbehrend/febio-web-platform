"""Public schemas of the groups module (spec 011, contracts/rest-api.md)."""

import unicodedata
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

MAX_GROUP_NAME_LENGTH = 80


class GroupNameInput(BaseModel):
    """Name of a group: 1 to 80 characters after trimming (REQ-GR-002)."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(examples=["O-ring team"])

    @field_validator("name")
    @classmethod
    def _check_name(cls, value: str) -> str:
        name = value.strip()
        if not name:
            raise ValueError("The name must not be empty.")
        if len(name) > MAX_GROUP_NAME_LENGTH:
            raise ValueError(f"The name must have at most {MAX_GROUP_NAME_LENGTH} characters.")
        if any(unicodedata.category(character) == "Cc" for character in name):
            raise ValueError("The name must not contain control characters.")
        return name


class GroupManagerInput(BaseModel):
    """Whether a member is a manager of the group (REQ-GR-004)."""

    model_config = ConfigDict(extra="forbid")

    manager: bool


class GroupRef(BaseModel):
    """A group as items name it (REQ-GR-060)."""

    model_config = ConfigDict(frozen=True)

    id: UUID
    name: str = Field(examples=["O-ring team"])


class GroupMember(BaseModel):
    """One member of a group (REQ-GR-010). Never with a sign-in name (REQ-GR-110)."""

    account_id: UUID
    display_name: str = Field(examples=["Bert Schmidt"])
    me: bool = Field(description="Whether this is the signed-in account, which may leave.")
    manager: bool
    active: bool = Field(
        description="False for a deactivated account, which stays a member (REQ-GR-012)."
    )


class GroupSummary(BaseModel):
    """One row of the list of groups (REQ-GR-010, REQ-GR-077)."""

    id: UUID
    name: str = Field(examples=["O-ring team"])
    member_count: int = Field(ge=0)
    i_am_member: bool = Field(description="Whether the signed-in account is a member.")
    i_am_manager: bool = Field(description="Whether the signed-in account may change the group.")


class GroupDetail(GroupSummary):
    """A group with its members by display name (REQ-GR-010, REQ-GR-078)."""

    members: list[GroupMember]
