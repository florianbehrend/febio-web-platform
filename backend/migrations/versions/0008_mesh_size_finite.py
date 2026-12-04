"""refuse a mesh size that is not a finite number

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-04

The maximum mesh size of a part can now be set by the user (REQ-SI-071, REQ-SI-072). The
API refuses NaN and infinity; this check makes the database refuse them too, as for
movements, forces and friction (specs/003-simulation-input-setup/data-model.md).
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

CONSTRAINT = "ck_setup_part_mesh_size_finite"


def upgrade() -> None:
    # PostgreSQL sorts NaN above infinity, so this refuses both.
    op.create_check_constraint(
        CONSTRAINT,
        "setup_part",
        "max_mesh_size_mm > '-Infinity' AND max_mesh_size_mm < 'Infinity'",
    )


def downgrade() -> None:
    op.drop_constraint(CONSTRAINT, "setup_part", type_="check")
