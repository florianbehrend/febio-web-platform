"""create the material table with the predefined materials

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-03

The material library from specs/003-simulation-input-setup/data-model.md (REQ-SI-030). The
two predefined materials are inserted here with fixed IDs (REQ-SI-031, REQ-SI-032): steel as
on the project partner's slides, with Poisson's ratio 0.3 as assumed in the spec, and a rubber of
50 Shore A with the coefficients of the hardness estimate (research R12). The values are
written out, so this revision stays the same if the code of the estimate ever changes.
"""

import uuid
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# The same IDs as febio_platform.materials.STEEL_ID and RUBBER_50_SHORE_A_ID.
STEEL_ID = uuid.UUID("00000000-0000-4000-8000-000000000001")
RUBBER_50_SHORE_A_ID = uuid.UUID("00000000-0000-4000-8000-000000000002")


def upgrade() -> None:
    material = op.create_table(
        "material",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("model", sa.Text(), nullable=False),
        sa.Column("density_kg_m3", sa.Float(), nullable=False),
        sa.Column("parameters", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("predefined", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("estimated_from_shore_a", sa.Float(), nullable=True),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("char_length(name) BETWEEN 1 AND 100", name="ck_material_name_length"),
        sa.CheckConstraint(
            "model IN ('linear_elastic', 'neo_hooke', 'mooney_rivlin')", name="ck_material_model"
        ),
        sa.CheckConstraint("density_kg_m3 > 0", name="ck_material_density_positive"),
        sa.CheckConstraint("version >= 1", name="ck_material_version_positive"),
        sa.PrimaryKeyConstraint("id", name="pk_material"),
    )
    op.create_index("uq_material_name", "material", [sa.text("lower(name)")], unique=True)
    op.bulk_insert(
        material,
        [
            {
                "id": STEEL_ID,
                "name": "Steel",
                "model": "linear_elastic",
                "density_kg_m3": 7850.0,
                "parameters": {"youngs_modulus_mpa": 210000.0, "poissons_ratio": 0.3},
                "predefined": True,
                "estimated_from_shore_a": None,
            },
            {
                "id": RUBBER_50_SHORE_A_ID,
                "name": "Rubber 50 Shore A",
                "model": "neo_hooke",
                "density_kg_m3": 1400.0,
                "parameters": {"c10_mpa": 0.409, "bulk_modulus_mpa": 81.6},
                "predefined": True,
                "estimated_from_shore_a": 50.0,
            },
        ],
    )


def downgrade() -> None:
    # Dropping the table removes the predefined materials and the user's own with it. The
    # copies that setups hold stay: they are data of the setup (REQ-SI-038).
    op.drop_index("uq_material_name", table_name="material")
    op.drop_table("material")
