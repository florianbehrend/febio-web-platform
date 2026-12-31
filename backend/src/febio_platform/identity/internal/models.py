"""ORM models for ``account``, ``user_session`` and ``sign_in_failure`` (data-model.md).

Owned by the identity module; no other module reads these tables.
"""

import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    LargeBinary,
    Text,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from febio_platform.core.db import Base

END_REASONS = (
    "signed_out",
    "idle_timeout",
    "max_lifetime",
    "account_deactivated",
    "password_set",
    "password_changed",
)


def _now_column() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class Account(Base):
    """A person who may sign in."""

    __tablename__ = "account"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    sign_in_name: Mapped[str] = mapped_column(Text, nullable=False)
    display_name: Mapped[str] = mapped_column(Text, nullable=False)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    created_at: Mapped[datetime] = _now_column()
    updated_at: Mapped[datetime] = _now_column()
    password_changed_at: Mapped[datetime] = _now_column()
    last_sign_in_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    #: Spec 013: the administrator role (REQ-AD-001) and a password set by an administrator
    #: in the app, which must be changed (REQ-AD-020, REQ-AD-023).
    is_administrator: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    must_change_password: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    temporary_password_set_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    __table_args__ = (
        UniqueConstraint("sign_in_name", name="uq_account_sign_in_name"),
        CheckConstraint(
            "sign_in_name = lower(btrim(sign_in_name))", name="ck_account_sign_in_name_normalised"
        ),
        CheckConstraint(
            "char_length(sign_in_name) BETWEEN 3 AND 254", name="ck_account_sign_in_name_length"
        ),
        CheckConstraint(
            "char_length(display_name) BETWEEN 1 AND 100", name="ck_account_display_name_length"
        ),
        # A deactivated account is never an administrator (REQ-AD-005).
        CheckConstraint(
            "NOT is_administrator OR is_active", name="ck_account_administrator_active"
        ),
        CheckConstraint(
            "must_change_password = (temporary_password_set_at IS NOT NULL)",
            name="ck_account_temporary_password_consistent",
        ),
    )


class UserSession(Base):
    """Proof that a user signed in on one browser. Only the secret's SHA-256 is stored."""

    __tablename__ = "user_session"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    account_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("account.id", ondelete="CASCADE"), nullable=False
    )
    token_hash: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    created_at: Mapped[datetime] = _now_column()
    last_seen_at: Mapped[datetime] = _now_column()
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    end_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (
        UniqueConstraint("token_hash", name="uq_user_session_token_hash"),
        CheckConstraint("octet_length(token_hash) = 32", name="ck_user_session_token_hash_length"),
        CheckConstraint(
            "end_reason IS NULL OR end_reason IN ("
            + ",".join(f"'{reason}'" for reason in END_REASONS)
            + ")",
            name="ck_user_session_end_reason",
        ),
        CheckConstraint(
            "(ended_at IS NULL) = (end_reason IS NULL)", name="ck_user_session_ended_consistent"
        ),
        Index(
            "ix_user_session_open_by_account",
            "account_id",
            postgresql_where=text("ended_at IS NULL"),
        ),
    )


class SignInFailure(Base):
    """One failed sign-in, counted by the rate limiter. Stores a hash, never the name."""

    __tablename__ = "sign_in_failure"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    name_key: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    client_address: Mapped[str] = mapped_column(Text, nullable=False)
    attempted_at: Mapped[datetime] = _now_column()

    __table_args__ = (
        Index("ix_sign_in_failure_name_key_time", "name_key", "attempted_at"),
        Index("ix_sign_in_failure_address_time", "client_address", "attempted_at"),
        Index("ix_sign_in_failure_time", "attempted_at"),
    )
