"""store revolution analysis on geometry (spec 009)

Revision ID: 0014
Revises: 0013
Create Date: 2026-12-18

Computed during geometry import so request handlers never open the CAD file to choose
sector vs full-3D meshing (REQ-ME-013).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0014"
down_revision: str | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("geometry", sa.Column("revolution_axis", sa.Text(), nullable=True))
    op.add_column("geometry", sa.Column("revolution_origin_x", sa.Float(), nullable=True))
    op.add_column("geometry", sa.Column("revolution_origin_y", sa.Float(), nullable=True))
    op.add_column("geometry", sa.Column("revolution_origin_z", sa.Float(), nullable=True))
    op.create_check_constraint(
        "ck_geometry_revolution_axis",
        "geometry",
        "revolution_axis IS NULL OR revolution_axis IN ('x', 'y', 'z')",
    )


def downgrade() -> None:
    op.drop_constraint("ck_geometry_revolution_axis", "geometry", type_="check")
    op.drop_column("geometry", "revolution_origin_z")
    op.drop_column("geometry", "revolution_origin_y")
    op.drop_column("geometry", "revolution_origin_x")
    op.drop_column("geometry", "revolution_axis")
