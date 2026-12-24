"""setup mesh and setup mesh part tables (spec 009)

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-18

At most one mesh per setup (REQ-ME-010). The stored mesh and a generation in progress
are separate. Statistics live in the part rows; binaries are on disk under STORAGE_DIR.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0013"
down_revision: str | None = "0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "setup_mesh",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("setup_id", sa.Uuid(), nullable=False),
        sa.Column("generation_id", sa.Uuid(), nullable=True),
        sa.Column("kind", sa.Text(), nullable=True),
        sa.Column("sector_angle_deg", sa.Float(), nullable=True),
        sa.Column("axis", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("cut_plane_nodes", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("generated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("total_elements", sa.Integer(), nullable=True),
        sa.Column("total_nodes", sa.Integer(), nullable=True),
        sa.Column("input_fingerprint", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("pending_generation_id", sa.Uuid(), nullable=True),
        sa.Column("pending_job_id", sa.Uuid(), nullable=True),
        sa.Column("pending_fingerprint", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("failure_detail", sa.Text(), nullable=True),
        sa.Column(
            "failure_dismissed",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column(
            "preview_available",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.ForeignKeyConstraint(
            ["setup_id"],
            ["setup.id"],
            name="fk_setup_mesh_setup",
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint("setup_id", name="uq_setup_mesh_setup"),
        sa.CheckConstraint(
            "kind IS NULL OR kind IN ('sector')",
            name="ck_setup_mesh_kind",
        ),
    )
    op.create_table(
        "setup_mesh_part",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("setup_mesh_id", sa.Uuid(), nullable=False),
        sa.Column("setup_part_id", sa.Uuid(), nullable=False),
        sa.Column("max_mesh_size_mm", sa.Float(), nullable=False),
        sa.Column("element_count", sa.Integer(), nullable=False),
        sa.Column("node_count", sa.Integer(), nullable=False),
        sa.Column("element_types", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("quality_min", sa.Float(), nullable=False),
        sa.Column("quality_mean", sa.Float(), nullable=False),
        sa.Column("quality_below_threshold", sa.Integer(), nullable=False),
        sa.Column("storage_key", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(
            ["setup_mesh_id"],
            ["setup_mesh.id"],
            name="fk_setup_mesh_part_mesh",
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint(
            "setup_mesh_id",
            "setup_part_id",
            name="uq_setup_mesh_part",
        ),
        sa.CheckConstraint("element_count >= 0", name="ck_setup_mesh_part_elements"),
        sa.CheckConstraint("node_count >= 0", name="ck_setup_mesh_part_nodes"),
        sa.CheckConstraint(
            "quality_min >= 0 AND quality_min <= 1 AND quality_mean >= 0 AND quality_mean <= 1",
            name="ck_setup_mesh_part_quality",
        ),
        sa.CheckConstraint(
            "quality_below_threshold >= 0",
            name="ck_setup_mesh_part_below",
        ),
    )


def downgrade() -> None:
    op.drop_table("setup_mesh_part")
    op.drop_table("setup_mesh")
