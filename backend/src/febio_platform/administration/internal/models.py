"""ORM model of ``administration_record`` (specs/013-administrator-role/data-model.md).

Owned by the administration module; no other module reads this table. Entries are only
inserted: there is no update or delete path (REQ-AD-063).
"""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Text,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from febio_platform.core.db import Base

ACTOR_KINDS = ("administrator", "server_command")

#: Every action of spec 013. Pull requests 2 and 3 use the codes for ownership and groups;
#: the migration of pull request 1 already allows them (data-model.md, "Migrations").
ACTIONS = (
    "account_created",
    "temporary_password_set",
    "password_set_by_command",
    "account_deactivated",
    "account_reactivated",
    "administrator_granted",
    "administrator_revoked",
    "ownership_transferred",
    "group_manager_named",
    "group_deleted",
    "item_shared",
    "item_unshared",
)

TARGET_KINDS = ("account", "setup", "material", "group", "items")

OUTCOMES = ("done", "refused")

#: Reason codes of a refused action (data-model.md).
REASONS = (
    "last_administrator",
    "own_account",
    "not_found",
    "target_deactivated",
    "duplicate_sign_in_name",
    "password_rule",
    "predefined_material",
    "has_active_manager",
    "not_a_member",
    "owner_active",
    "own_group",
    "not_shareable",
)


def _one_of(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN (" + ",".join(f"'{value}'" for value in values) + ")"


class AdministrationRecord(Base):
    """One action of an administrator or of a server command, done or refused."""

    __tablename__ = "administration_record"

    #: Order of the record and paging cursor.
    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    actor_kind: Mapped[str] = mapped_column(Text, nullable=False)
    #: Null for a server command. No ``ON DELETE``: accounts are deactivated, never deleted.
    actor_account_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("account.id", name="fk_administration_record_actor"), nullable=True
    )
    #: Display name at the time of the action (REQ-AD-061).
    actor_name: Mapped[str | None] = mapped_column(Text, nullable=True)
    action: Mapped[str] = mapped_column(Text, nullable=False)
    target_kind: Mapped[str] = mapped_column(Text, nullable=False)
    #: Null for several items and when a refused request named nothing that exists.
    target_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    #: Name at the time of the action (REQ-AD-061).
    target_name: Mapped[str | None] = mapped_column(Text, nullable=True)
    #: Numbers and second names; never a password (REQ-AD-066).
    details: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    outcome: Mapped[str] = mapped_column(Text, nullable=False)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (
        CheckConstraint(
            _one_of("actor_kind", ACTOR_KINDS), name="ck_administration_record_actor_kind"
        ),
        CheckConstraint(
            "(actor_kind = 'server_command') = (actor_account_id IS NULL)",
            name="ck_administration_record_actor_account",
        ),
        CheckConstraint(_one_of("action", ACTIONS), name="ck_administration_record_action"),
        CheckConstraint(
            _one_of("target_kind", TARGET_KINDS), name="ck_administration_record_target_kind"
        ),
        CheckConstraint(
            "target_name IS NULL OR char_length(target_name) BETWEEN 1 AND 200",
            name="ck_administration_record_target_name_length",
        ),
        CheckConstraint(_one_of("outcome", OUTCOMES), name="ck_administration_record_outcome"),
        CheckConstraint(
            "(outcome = 'refused') = (reason IS NOT NULL)",
            name="ck_administration_record_reason",
        ),
    )
