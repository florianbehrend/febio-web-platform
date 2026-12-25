"""store revolution analysis on geometry (spec 009)

Revision ID: 0014
Revises: 0013
Create Date: 2026-12-18

Filled after import take-over by geometry_revolution_analysis so request handlers never
open the CAD file (REQ-ME-016). Null analysis means not ready.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0014"
down_revision: str | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("geometry", sa.Column("analysis_job_id", sa.Uuid(), nullable=True))
    op.add_column("geometry", sa.Column("analysis_failure_detail", sa.Text(), nullable=True))
    op.add_column("geometry_body", sa.Column("is_revolution", sa.Boolean(), nullable=True))
    op.add_column("geometry_body", sa.Column("axis_name", sa.Text(), nullable=True))
    op.add_column("geometry_body", sa.Column("axis_origin_x", sa.Float(), nullable=True))
    op.add_column("geometry_body", sa.Column("axis_origin_y", sa.Float(), nullable=True))
    op.add_column("geometry_body", sa.Column("axis_origin_z", sa.Float(), nullable=True))
    op.add_column("geometry_body", sa.Column("section_area_mm2", sa.Float(), nullable=True))
    op.add_column("geometry_body", sa.Column("section_touches_axis", sa.Boolean(), nullable=True))
    op.create_check_constraint(
        "ck_geometry_body_axis_name",
        "geometry_body",
        "axis_name IS NULL OR axis_name IN ('x', 'y', 'z')",
    )


def downgrade() -> None:
    op.drop_constraint("ck_geometry_body_axis_name", "geometry_body", type_="check")
    op.drop_column("geometry_body", "section_touches_axis")
    op.drop_column("geometry_body", "section_area_mm2")
    op.drop_column("geometry_body", "axis_origin_z")
    op.drop_column("geometry_body", "axis_origin_y")
    op.drop_column("geometry_body", "axis_origin_x")
    op.drop_column("geometry_body", "axis_name")
    op.drop_column("geometry_body", "is_revolution")
    op.drop_column("geometry", "analysis_failure_detail")
    op.drop_column("geometry", "analysis_job_id")
