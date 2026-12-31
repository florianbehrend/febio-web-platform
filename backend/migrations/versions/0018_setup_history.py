"""keep a history of the changes of every setup

Revision ID: 0018
Revises: 0017
Create Date: 2026-12-31

One entry per change, written with the change and deleted with the setup (spec 014, REQ-CH-001,
REQ-CH-061). What happened to existing setups before is not known: each gets one entry "history
starts here" at its current version, without an account (REQ-CH-030, research R7).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0018"
down_revision: str | None = "0017"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "setup_history",
        sa.Column("seq", sa.BigInteger(), sa.Identity(always=True), primary_key=True),
        sa.Column(
            "setup_id",
            sa.Uuid(),
            sa.ForeignKey("setup.id", ondelete="CASCADE", name="fk_setup_history_setup"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column(
            "account_id",
            sa.Uuid(),
            sa.ForeignKey("account.id", ondelete="RESTRICT", name="fk_setup_history_account"),
            nullable=True,
        ),
        sa.Column(
            "changes",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("version >= 1", name="ck_setup_history_version_positive"),
        sa.CheckConstraint(
            "kind IN ('created', 'duplicated', 'copied', 'changed', 'geometry_imported', "
            "'geometry_import_failed', 'owner_transferred', 'shared', 'unshared', 'baseline')",
            name="ck_setup_history_kind",
        ),
        sa.CheckConstraint(
            "source IN ('request', 'processing', 'administrator', 'system')",
            name="ck_setup_history_source",
        ),
        sa.CheckConstraint(
            "source <> 'system' OR account_id IS NULL", name="ck_setup_history_system_account"
        ),
    )
    op.create_index(
        "ix_setup_history_setup_id_seq", "setup_history", ["setup_id", sa.text("seq DESC")]
    )
    op.execute(
        "INSERT INTO setup_history (setup_id, version, kind, source, created_at) "
        "SELECT id, version, 'baseline', 'system', now() FROM setup ORDER BY created_at, id"
    )


def downgrade() -> None:
    op.drop_table("setup_history")
