"""allow the Yeoh material model

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-16

The check on ``material.model`` lists the known models; this revision adds ``yeoh``
(spec 003, REQ-SI-044). The parameters live in the ``parameters`` JSON column, so no column
changes. Going back is refused while a Yeoh material exists, because the old check would
reject it, and while a part holds a copy of one (``setup_part.material_snapshot``,
REQ-SI-038), because the code before this revision cannot read such a copy.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0011"
down_revision: str | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_BEFORE = "model IN ('linear_elastic', 'neo_hooke', 'mooney_rivlin')"
_AFTER = "model IN ('linear_elastic', 'neo_hooke', 'mooney_rivlin', 'yeoh')"


def upgrade() -> None:
    op.drop_constraint("ck_material_model", "material", type_="check")
    op.create_check_constraint("ck_material_model", "material", _AFTER)


def downgrade() -> None:
    bind = op.get_bind()
    materials = bind.execute(
        sa.text("SELECT count(*) FROM material WHERE model = 'yeoh'")
    ).scalar_one()
    parts = bind.execute(
        sa.text("SELECT count(*) FROM setup_part WHERE material_snapshot->>'model' = 'yeoh'")
    ).scalar_one()
    if materials or parts:
        raise RuntimeError(
            f"{materials} Yeoh materials in the library and {parts} part(s) with a copy of one. "
            "Delete or convert these materials and give these parts another material before "
            "downgrading below 0011."
        )
    op.drop_constraint("ck_material_model", "material", type_="check")
    op.create_check_constraint("ck_material_model", "material", _BEFORE)
