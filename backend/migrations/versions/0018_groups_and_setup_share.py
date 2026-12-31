"""create groups, their members and the sharings of setups

Revision ID: 0018
Revises: 0017
Create Date: 2026-12-31

A setup can be shared with groups of accounts, whose members may change it (spec 011,
REQ-GR-001, REQ-GR-020, data-model.md). Deleting a group or a setup deletes its sharings.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0018"
down_revision: str | None = "0017"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _now(name: str) -> sa.Column[sa.DateTime]:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now())


def upgrade() -> None:
    op.create_table(
        "account_group",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("name", sa.Text(), nullable=False),
        _now("created_at"),
        sa.CheckConstraint(
            "name = btrim(name) AND char_length(name) BETWEEN 1 AND 80",
            name="ck_account_group_name",
        ),
    )
    op.create_index("uq_account_group_name", "account_group", [sa.text("lower(name)")], unique=True)
    op.create_table(
        "group_member",
        sa.Column(
            "group_id",
            sa.Uuid(),
            sa.ForeignKey("account_group.id", ondelete="CASCADE", name="fk_group_member_group"),
            primary_key=True,
        ),
        sa.Column(
            "account_id",
            sa.Uuid(),
            sa.ForeignKey("account.id", ondelete="RESTRICT", name="fk_group_member_account"),
            primary_key=True,
        ),
        sa.Column("manager", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        _now("added_at"),
    )
    op.create_index("ix_group_member_account_id", "group_member", ["account_id"])
    op.create_table(
        "setup_share",
        sa.Column(
            "setup_id",
            sa.Uuid(),
            sa.ForeignKey("setup.id", ondelete="CASCADE", name="fk_setup_share_setup"),
            primary_key=True,
        ),
        sa.Column(
            "group_id",
            sa.Uuid(),
            sa.ForeignKey("account_group.id", ondelete="CASCADE", name="fk_setup_share_group"),
            primary_key=True,
        ),
        _now("shared_at"),
    )
    op.create_index("ix_setup_share_group_id", "setup_share", ["group_id"])


def downgrade() -> None:
    op.drop_table("setup_share")
    op.drop_table("group_member")
    op.drop_table("account_group")
