"""allow the solver error codes on jobs

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-23

A job whose solver stalled or was killed from outside fails with its own code (spec 008,
REQ-SR-037). The downgrade turns both codes into ``job_error``, so the old check holds.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0013"
down_revision: str | None = "0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NAME = "ck_job_error_code"
OLD = "error_code IS NULL OR error_code IN ('job_error','timeout','worker_lost')"
NEW = (
    "error_code IS NULL OR error_code IN "
    "('job_error','timeout','worker_lost','solver_stalled','solver_killed')"
)


def upgrade() -> None:
    op.drop_constraint(NAME, "job", type_="check")
    op.create_check_constraint(NAME, "job", NEW)


def downgrade() -> None:
    op.get_bind().execute(
        sa.text(
            "UPDATE job SET error_code = 'job_error' "
            "WHERE error_code IN ('solver_stalled', 'solver_killed')"
        )
    )
    op.drop_constraint(NAME, "job", type_="check")
    op.create_check_constraint(NAME, "job", OLD)
