"""refuse a mesh size below 0.01 mm

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-16

A maximum mesh size must be at least 0.01 mm (REQ-SI-072, issue 56). Smaller values that were
stored before are raised to 0.01 mm; the downgrade does not bring them back.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0011"
down_revision: str | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OLD = "ck_setup_part_mesh_size_positive"
NEW = "ck_setup_part_mesh_size_minimum"


def upgrade() -> None:
    op.execute("UPDATE setup_part SET max_mesh_size_mm = 0.01 WHERE max_mesh_size_mm < 0.01")
    op.drop_constraint(OLD, "setup_part", type_="check")
    op.create_check_constraint(NEW, "setup_part", "max_mesh_size_mm >= 0.01")


def downgrade() -> None:
    op.drop_constraint(NEW, "setup_part", type_="check")
    op.create_check_constraint(OLD, "setup_part", "max_mesh_size_mm > 0")
