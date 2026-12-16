"""allow the Yeoh material model

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-16

The check on ``material.model`` lists the known models; this revision adds ``yeoh``
(spec 003, REQ-SI-044). The parameters live in the ``parameters`` JSON column, so no column
changes. Going back is refused while a Yeoh material exists: the old check would reject it.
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
    yeoh = op.get_bind().execute(sa.text("SELECT count(*) FROM material WHERE model = 'yeoh'"))
    if yeoh.scalar_one():
        raise RuntimeError("Delete or convert the Yeoh materials before downgrading below 0011.")
    op.drop_constraint("ck_material_model", "material", type_="check")
    op.create_check_constraint("ck_material_model", "material", _BEFORE)
