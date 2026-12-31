"""administrator role, temporary passwords and the administration record (spec 013)

Revision ID: 0016
Revises: 0015
Create Date: 2026-12-30

``account`` gains the role (REQ-AD-001) and the state of a password set by an administrator
(REQ-AD-020, REQ-AD-023). ``administration_record`` keeps what administrators and server
commands did (REQ-AD-060, REQ-AD-065). Existing accounts are not administrators: the first
one is named with ``accounts grant-admin`` (REQ-AD-002).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0016"
down_revision: str | None = "0015"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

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


def _one_of(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN (" + ",".join(f"'{value}'" for value in values) + ")"


def upgrade() -> None:
    op.add_column(
        "account",
        sa.Column("is_administrator", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "account",
        sa.Column("must_change_password", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "account",
        sa.Column("temporary_password_set_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_check_constraint(
        "ck_account_administrator_active", "account", "NOT is_administrator OR is_active"
    )
    op.create_check_constraint(
        "ck_account_temporary_password_consistent",
        "account",
        "must_change_password = (temporary_password_set_at IS NOT NULL)",
    )
    op.create_table(
        "administration_record",
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("actor_kind", sa.Text(), nullable=False),
        sa.Column(
            "actor_account_id",
            sa.Uuid(),
            sa.ForeignKey("account.id", name="fk_administration_record_actor"),
            nullable=True,
        ),
        sa.Column("actor_name", sa.Text(), nullable=True),
        sa.Column("action", sa.Text(), nullable=False),
        sa.Column("target_kind", sa.Text(), nullable=False),
        sa.Column("target_id", sa.Uuid(), nullable=True),
        sa.Column("target_name", sa.Text(), nullable=True),
        sa.Column(
            "details",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column("outcome", sa.Text(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.CheckConstraint(
            "actor_kind IN ('administrator','server_command')",
            name="ck_administration_record_actor_kind",
        ),
        sa.CheckConstraint(
            "(actor_kind = 'server_command') = (actor_account_id IS NULL)",
            name="ck_administration_record_actor_account",
        ),
        sa.CheckConstraint(_one_of("action", ACTIONS), name="ck_administration_record_action"),
        sa.CheckConstraint(
            _one_of("target_kind", TARGET_KINDS), name="ck_administration_record_target_kind"
        ),
        sa.CheckConstraint(
            "target_name IS NULL OR char_length(target_name) BETWEEN 1 AND 200",
            name="ck_administration_record_target_name_length",
        ),
        sa.CheckConstraint(
            "outcome IN ('done','refused')", name="ck_administration_record_outcome"
        ),
        sa.CheckConstraint(
            "(outcome = 'refused') = (reason IS NOT NULL)",
            name="ck_administration_record_reason",
        ),
    )


def downgrade() -> None:
    op.drop_table("administration_record")
    op.drop_constraint("ck_account_temporary_password_consistent", "account", type_="check")
    op.drop_constraint("ck_account_administrator_active", "account", type_="check")
    op.drop_column("account", "temporary_password_set_at")
    op.drop_column("account", "must_change_password")
    op.drop_column("account", "is_administrator")
