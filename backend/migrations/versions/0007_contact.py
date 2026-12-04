"""create the contact table

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-03

Contacts between two parts of a setup from specs/003-simulation-input-setup/data-model.md
(REQ-SI-060 to REQ-SI-064). A pair is stored smaller part ID first, so the unique
constraint refuses the same pair in either order (REQ-SI-061, REQ-SI-096).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "contact",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("setup_id", sa.Uuid(), nullable=False),
        sa.Column("part_a_id", sa.Uuid(), nullable=False),
        sa.Column("part_b_id", sa.Uuid(), nullable=False),
        sa.Column("friction_coefficient", sa.Float(), nullable=False),
        sa.CheckConstraint("part_a_id <> part_b_id", name="ck_contact_two_parts"),
        sa.CheckConstraint("part_a_id < part_b_id", name="ck_contact_part_order"),
        sa.CheckConstraint("friction_coefficient >= 0", name="ck_contact_friction_not_negative"),
        # PostgreSQL sorts NaN above infinity, so this refuses both.
        sa.CheckConstraint(
            "friction_coefficient > '-Infinity' AND friction_coefficient < 'Infinity'",
            name="ck_contact_friction_finite",
        ),
        sa.ForeignKeyConstraint(
            ["setup_id"], ["setup.id"], name="fk_contact_setup", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["part_a_id"], ["setup_part.id"], name="fk_contact_part_a", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["part_b_id"], ["setup_part.id"], name="fk_contact_part_b", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_contact"),
        sa.UniqueConstraint("setup_id", "part_a_id", "part_b_id", name="uq_contact_pair"),
    )
    op.create_index("ix_contact_part_b_id", "contact", ["part_b_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_contact_part_b_id", table_name="contact")
    op.drop_table("contact")
