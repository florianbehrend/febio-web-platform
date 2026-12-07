"""give setups an owner

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-07

Each setup gets the account that may change it (spec 006, REQ-OW-002, research R1).
``NULL`` means "no owner": setups that exist before this revision keep ``NULL`` until the
administrator transfers them (REQ-OW-006), so this revision writes no data.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("setup", sa.Column("owner_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        "fk_setup_owner", "setup", "account", ["owner_id"], ["id"], ondelete="RESTRICT"
    )
    op.create_index("ix_setup_owner_id", "setup", ["owner_id"])


def downgrade() -> None:
    op.drop_index("ix_setup_owner_id", table_name="setup")
    op.drop_constraint("fk_setup_owner", "setup", type_="foreignkey")
    op.drop_column("setup", "owner_id")
