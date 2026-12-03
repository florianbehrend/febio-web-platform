"""create setup tables

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-03

Setup and setup part from specs/003-simulation-input-setup/data-model.md (REQ-SI-001,
REQ-SI-021 to REQ-SI-023, REQ-SI-096). The two foreign keys from ``setup`` to ``geometry``
make the database refuse to delete a geometry a setup still uses.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "setup",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("geometry_id", sa.Uuid(), nullable=True),
        sa.Column("pending_geometry_id", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("char_length(name) BETWEEN 1 AND 100", name="ck_setup_name_length"),
        sa.ForeignKeyConstraint(
            ["geometry_id"], ["geometry.id"], name="fk_setup_geometry", ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["pending_geometry_id"],
            ["geometry.id"],
            name="fk_setup_pending_geometry",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_setup"),
    )
    op.create_index("ix_setup_geometry_id", "setup", ["geometry_id"], unique=False)
    op.create_index("ix_setup_pending_geometry_id", "setup", ["pending_geometry_id"], unique=False)
    op.create_table(
        "setup_part",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("setup_id", sa.Uuid(), nullable=False),
        sa.Column("body_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("max_mesh_size_mm", sa.Float(), nullable=False),
        sa.Column("material_snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("material_source_id", sa.Uuid(), nullable=True),
        sa.Column("material_source_version", sa.Integer(), nullable=True),
        sa.CheckConstraint("char_length(name) BETWEEN 1 AND 100", name="ck_setup_part_name_length"),
        sa.CheckConstraint("max_mesh_size_mm > 0", name="ck_setup_part_mesh_size_positive"),
        sa.ForeignKeyConstraint(
            ["setup_id"], ["setup.id"], name="fk_setup_part_setup", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_setup_part"),
        sa.UniqueConstraint("setup_id", "body_id", name="uq_setup_part_body"),
    )
    op.create_index(
        "uq_setup_part_name", "setup_part", ["setup_id", sa.text("lower(name)")], unique=True
    )


def downgrade() -> None:
    op.drop_index("uq_setup_part_name", table_name="setup_part")
    op.drop_table("setup_part")
    op.drop_index("ix_setup_pending_geometry_id", table_name="setup")
    op.drop_index("ix_setup_geometry_id", table_name="setup")
    op.drop_table("setup")
