"""refuse a mesh size below 0.01 mm

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-16

A maximum mesh size must be at least 0.01 mm (REQ-SI-072, issue 56). Smaller values that were
stored before are raised to 0.01 mm, and the number of raised sizes is logged; the downgrade
does not bring them back.
"""

from collections.abc import Sequence

import sqlalchemy as sa
import structlog
from alembic import op

revision: str = "0012"
down_revision: str | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OLD = "ck_setup_part_mesh_size_positive"
NEW = "ck_setup_part_mesh_size_minimum"

log = structlog.get_logger("febio_platform.migrations")


def upgrade() -> None:
    raised = op.get_bind().execute(
        sa.text("UPDATE setup_part SET max_mesh_size_mm = 0.01 WHERE max_mesh_size_mm < 0.01")
    )
    log.info("mesh_sizes_raised_to_minimum", count=raised.rowcount, minimum_mm=0.01)
    op.drop_constraint(OLD, "setup_part", type_="check")
    op.create_check_constraint(NEW, "setup_part", "max_mesh_size_mm >= 0.01")


def downgrade() -> None:
    op.drop_constraint(NEW, "setup_part", type_="check")
    op.create_check_constraint(OLD, "setup_part", "max_mesh_size_mm > 0")
