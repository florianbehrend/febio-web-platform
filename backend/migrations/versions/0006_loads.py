"""create the tables for fixations, prescribed movements and forces

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-03

The loads of a part from specs/003-simulation-input-setup/data-model.md (REQ-SI-050 to
REQ-SI-059). The part is the primary key of each table, so a part has at most one fixation,
one movement and one force; the rows go with the part.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _finite(*columns: str) -> str:
    """A check that refuses NaN and infinity: PostgreSQL sorts NaN above infinity."""
    return " AND ".join(f"{c} > '-Infinity' AND {c} < 'Infinity'" for c in columns)


def upgrade() -> None:
    op.create_table(
        "fixation",
        sa.Column("part_id", sa.Uuid(), nullable=False),
        sa.Column("fix_x", sa.Boolean(), nullable=False),
        sa.Column("fix_y", sa.Boolean(), nullable=False),
        sa.Column("fix_z", sa.Boolean(), nullable=False),
        sa.CheckConstraint("fix_x OR fix_y OR fix_z", name="ck_fixation_any_direction"),
        sa.ForeignKeyConstraint(
            ["part_id"], ["setup_part.id"], name="fk_fixation_part", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("part_id", name="pk_fixation"),
    )
    op.create_table(
        "prescribed_movement",
        sa.Column("part_id", sa.Uuid(), nullable=False),
        sa.Column("dx_mm", sa.Float(), nullable=False),
        sa.Column("dy_mm", sa.Float(), nullable=False),
        sa.Column("dz_mm", sa.Float(), nullable=False),
        sa.CheckConstraint(
            "dx_mm <> 0 OR dy_mm <> 0 OR dz_mm <> 0", name="ck_prescribed_movement_not_zero"
        ),
        sa.CheckConstraint(
            _finite("dx_mm", "dy_mm", "dz_mm"), name="ck_prescribed_movement_finite"
        ),
        sa.ForeignKeyConstraint(
            ["part_id"], ["setup_part.id"], name="fk_prescribed_movement_part", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("part_id", name="pk_prescribed_movement"),
    )
    op.create_table(
        "force",
        sa.Column("part_id", sa.Uuid(), nullable=False),
        sa.Column("fx_n", sa.Float(), nullable=False),
        sa.Column("fy_n", sa.Float(), nullable=False),
        sa.Column("fz_n", sa.Float(), nullable=False),
        sa.CheckConstraint("fx_n <> 0 OR fy_n <> 0 OR fz_n <> 0", name="ck_force_not_zero"),
        sa.CheckConstraint(_finite("fx_n", "fy_n", "fz_n"), name="ck_force_finite"),
        sa.ForeignKeyConstraint(
            ["part_id"], ["setup_part.id"], name="fk_force_part", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("part_id", name="pk_force"),
    )


def downgrade() -> None:
    op.drop_table("force")
    op.drop_table("prescribed_movement")
    op.drop_table("fixation")
