"""create identity tables

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-02

account, user_session and sign_in_failure from specs/004-user-auth/data-model.md
(REQ-AU-001, REQ-AU-020 to REQ-AU-026, REQ-AU-040).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_OPEN = sa.text("ended_at IS NULL")


def _now(name: str) -> sa.Column[sa.DateTime]:
    return sa.Column(
        name, sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
    )


def upgrade() -> None:
    op.create_table(
        "account",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("sign_in_name", sa.Text(), nullable=False),
        sa.Column("display_name", sa.Text(), nullable=False),
        sa.Column("password_hash", sa.Text(), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        _now("created_at"),
        _now("updated_at"),
        _now("password_changed_at"),
        sa.Column("last_sign_in_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "sign_in_name = lower(btrim(sign_in_name))", name="ck_account_sign_in_name_normalised"
        ),
        sa.CheckConstraint(
            "char_length(sign_in_name) BETWEEN 3 AND 254", name="ck_account_sign_in_name_length"
        ),
        sa.CheckConstraint(
            "char_length(display_name) BETWEEN 1 AND 100", name="ck_account_display_name_length"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_account"),
        sa.UniqueConstraint("sign_in_name", name="uq_account_sign_in_name"),
    )
    op.create_table(
        "user_session",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("token_hash", sa.LargeBinary(), nullable=False),
        _now("created_at"),
        _now("last_seen_at"),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("end_reason", sa.Text(), nullable=True),
        sa.CheckConstraint(
            "octet_length(token_hash) = 32", name="ck_user_session_token_hash_length"
        ),
        sa.CheckConstraint(
            "end_reason IS NULL OR end_reason IN ('signed_out','idle_timeout','max_lifetime',"
            "'account_deactivated','password_set','password_changed')",
            name="ck_user_session_end_reason",
        ),
        sa.CheckConstraint(
            "(ended_at IS NULL) = (end_reason IS NULL)", name="ck_user_session_ended_consistent"
        ),
        sa.ForeignKeyConstraint(
            ["account_id"],
            ["account.id"],
            name="fk_user_session_account_id_account",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_user_session"),
        sa.UniqueConstraint("token_hash", name="uq_user_session_token_hash"),
    )
    op.create_index(
        "ix_user_session_open_by_account",
        "user_session",
        ["account_id"],
        unique=False,
        postgresql_where=_OPEN,
    )
    op.create_table(
        "sign_in_failure",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("name_key", sa.LargeBinary(), nullable=False),
        sa.Column("client_address", sa.Text(), nullable=False),
        _now("attempted_at"),
        sa.PrimaryKeyConstraint("id", name="pk_sign_in_failure"),
    )
    op.create_index(
        "ix_sign_in_failure_name_key_time", "sign_in_failure", ["name_key", "attempted_at"]
    )
    op.create_index(
        "ix_sign_in_failure_address_time", "sign_in_failure", ["client_address", "attempted_at"]
    )
    op.create_index("ix_sign_in_failure_time", "sign_in_failure", ["attempted_at"])


def downgrade() -> None:
    op.drop_index("ix_sign_in_failure_time", table_name="sign_in_failure")
    op.drop_index("ix_sign_in_failure_address_time", table_name="sign_in_failure")
    op.drop_index("ix_sign_in_failure_name_key_time", table_name="sign_in_failure")
    op.drop_table("sign_in_failure")
    op.drop_index(
        "ix_user_session_open_by_account", table_name="user_session", postgresql_where=_OPEN
    )
    op.drop_table("user_session")
    op.drop_table("account")
