"""ORM models of the groups module (spec 011, data-model.md)."""

import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Text,
    Uuid,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from febio_platform.core.db import Base

#: The unique index behind "a group with that name already exists" (REQ-GR-003).
NAME_INDEX = "uq_account_group_name"


class AccountGroup(Base):
    """A named set of accounts. ``group`` is an SQL keyword, hence the name."""

    __tablename__ = "account_group"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    __table_args__ = (
        CheckConstraint(
            "name = btrim(name) AND char_length(name) BETWEEN 1 AND 80",
            name="ck_account_group_name",
        ),
        Index(NAME_INDEX, text("lower(name)"), unique=True),
    )


class GroupMembership(Base):
    """An account's place in a group, as a plain member or a manager.

    At least one member per group is a manager, checked under the lock of the group's row
    (REQ-GR-007, research R9).
    """

    __tablename__ = "group_member"

    group_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("account_group.id", ondelete="CASCADE", name="fk_group_member_group"),
        primary_key=True,
    )
    #: A foreign key to identity's table by name, as for the owner of an item (spec 006).
    account_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("account.id", ondelete="RESTRICT", name="fk_group_member_account"),
        primary_key=True,
    )
    manager: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    added_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    __table_args__ = (Index("ix_group_member_account_id", "account_id"),)
