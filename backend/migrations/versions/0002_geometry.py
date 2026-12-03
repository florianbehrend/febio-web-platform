"""create geometry tables

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-03

Geometry and geometry body from specs/003-simulation-input-setup/data-model.md
(REQ-SI-015, REQ-SI-019, REQ-SI-020).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "geometry",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("original_filename", sa.Text(), nullable=False),
        sa.Column("format", sa.Text(), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("sha256", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("job_id", sa.Uuid(), nullable=True),
        sa.Column(
            "uploaded_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("format IN ('step','iges')", name="ck_geometry_format"),
        sa.CheckConstraint("status IN ('processing','ready','failed')", name="ck_geometry_status"),
        sa.CheckConstraint("size_bytes > 0", name="ck_geometry_size_positive"),
        sa.PrimaryKeyConstraint("id", name="pk_geometry"),
    )
    op.create_table(
        "geometry_body",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("geometry_id", sa.Uuid(), nullable=False),
        sa.Column("index", sa.Integer(), nullable=False),
        sa.Column("source_name", sa.Text(), nullable=True),
        sa.Column("bbox_min_x", sa.Float(), nullable=False),
        sa.Column("bbox_min_y", sa.Float(), nullable=False),
        sa.Column("bbox_min_z", sa.Float(), nullable=False),
        sa.Column("bbox_max_x", sa.Float(), nullable=False),
        sa.Column("bbox_max_y", sa.Float(), nullable=False),
        sa.Column("bbox_max_z", sa.Float(), nullable=False),
        sa.Column("volume_mm3", sa.Float(), nullable=False),
        sa.CheckConstraint("volume_mm3 > 0", name="ck_geometry_body_volume_positive"),
        sa.ForeignKeyConstraint(
            ["geometry_id"], ["geometry.id"], name="fk_geometry_body_geometry", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_geometry_body"),
        sa.UniqueConstraint("geometry_id", "index", name="uq_geometry_body_index"),
    )


def downgrade() -> None:
    op.drop_table("geometry_body")
    op.drop_table("geometry")
