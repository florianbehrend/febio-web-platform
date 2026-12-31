"""give setups a version and record who changed an item last

Revision ID: 0017
Revises: 0016
Create Date: 2026-12-31

Every change of a setup or material names the version it was made on, so that it never silently
overwrites someone else's change (spec 011, REQ-GR-050, REQ-GR-051, research R6). Materials
already have a version. Setups that exist start at version 1. Who changed an existing item last
is not known, so those columns stay ``NULL``.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0017"
down_revision: str | None = "0016"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "setup", sa.Column("version", sa.Integer(), nullable=False, server_default=sa.text("1"))
    )
    op.create_check_constraint("ck_setup_version_positive", "setup", "version >= 1")
    op.add_column("setup", sa.Column("last_change_source", sa.Text(), nullable=True))
    op.create_check_constraint(
        "ck_setup_last_change_source",
        "setup",
        "last_change_source IN ('request', 'processing')",
    )
    for table in ("setup", "material"):
        op.add_column(table, sa.Column("last_changed_by", sa.Uuid(), nullable=True))
        op.create_foreign_key(
            f"fk_{table}_last_changed_by",
            table,
            "account",
            ["last_changed_by"],
            ["id"],
            ondelete="RESTRICT",
        )


def downgrade() -> None:
    for table in ("material", "setup"):
        op.drop_constraint(f"fk_{table}_last_changed_by", table, type_="foreignkey")
        op.drop_column(table, "last_changed_by")
    op.drop_constraint("ck_setup_last_change_source", "setup", type_="check")
    op.drop_column("setup", "last_change_source")
    op.drop_constraint("ck_setup_version_positive", "setup", type_="check")
    op.drop_column("setup", "version")
