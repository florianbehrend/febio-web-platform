"""keep a history of the changes of every user material

Revision ID: 0019
Revises: 0018
Create Date: 2026-12-31

As ``setup_history`` (0018): one entry per change, deleted with the material (spec 014,
REQ-CH-011, REQ-CH-061). Each existing user material gets one entry "history starts here" at its
current version, without an account (REQ-CH-030, research R7); predefined materials get none
(REQ-CH-044).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0019"
down_revision: str | None = "0018"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "material_history",
        sa.Column("seq", sa.BigInteger(), sa.Identity(always=True), primary_key=True),
        sa.Column(
            "material_id",
            sa.Uuid(),
            sa.ForeignKey("material.id", ondelete="CASCADE", name="fk_material_history_material"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column(
            "account_id",
            sa.Uuid(),
            sa.ForeignKey("account.id", ondelete="RESTRICT", name="fk_material_history_account"),
            nullable=True,
        ),
        sa.Column(
            "changes",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("version >= 1", name="ck_material_history_version_positive"),
        sa.CheckConstraint(
            "kind IN ('created', 'duplicated', 'copied', 'changed', 'geometry_imported', "
            "'geometry_import_failed', 'owner_transferred', 'shared', 'unshared', 'baseline')",
            name="ck_material_history_kind",
        ),
        sa.CheckConstraint(
            "source IN ('request', 'processing', 'administrator', 'system')",
            name="ck_material_history_source",
        ),
        sa.CheckConstraint(
            "source <> 'system' OR account_id IS NULL", name="ck_material_history_system_account"
        ),
    )
    op.create_index(
        "ix_material_history_material_id_seq",
        "material_history",
        ["material_id", sa.text("seq DESC")],
    )
    op.execute(
        "INSERT INTO material_history (material_id, version, kind, source, created_at) "
        "SELECT id, version, 'baseline', 'system', now() FROM material WHERE NOT predefined "
        "ORDER BY created_at, id"
    )


def downgrade() -> None:
    op.drop_table("material_history")
