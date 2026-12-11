"""give user materials an owner

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-11

Each user material gets the account that may change it (spec 006, REQ-OW-001, research R1).
``NULL`` means "no owner": materials that exist before this revision keep ``NULL`` until the
administrator transfers them (REQ-OW-006), so this revision writes no data. Predefined
materials never get an owner; a check enforces it (REQ-OW-005).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0010"
down_revision: str | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("material", sa.Column("owner_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        "fk_material_owner", "material", "account", ["owner_id"], ["id"], ondelete="RESTRICT"
    )
    op.create_index("ix_material_owner_id", "material", ["owner_id"])
    op.create_check_constraint(
        "ck_material_predefined_has_no_owner",
        "material",
        "NOT (predefined AND owner_id IS NOT NULL)",
    )


def downgrade() -> None:
    op.drop_constraint("ck_material_predefined_has_no_owner", "material", type_="check")
    op.drop_index("ix_material_owner_id", table_name="material")
    op.drop_constraint("fk_material_owner", "material", type_="foreignkey")
    op.drop_column("material", "owner_id")
