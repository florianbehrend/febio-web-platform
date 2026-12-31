"""allow the outcome platform_error on simulation attempts

Revision ID: 0018
Revises: 0017
Create Date: 2026-12-30

An attempt ended by an error in the platform, other than an input that cannot be prepared,
has its own outcome (spec 010, REQ-RN-039). ``total_time_s`` stores the model time so an
incomplete force-only run can name the share reached (REQ-RN-047). The downgrade turns
``platform_error`` into ``ended_early``, so the old check holds and the run keeps offering
to change settings.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0018"
down_revision: str | None = "0017"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NAME = "ck_simulation_attempt_outcome"
OLD = (
    "outcome IS NULL OR outcome IN ('normal', 'ended_early', 'solver_stalled', 'timeout', "
    "'solver_killed', 'worker_lost', 'cancelled', 'prepare_failed')"
)
NEW = (
    "outcome IS NULL OR outcome IN ('normal', 'ended_early', 'solver_stalled', 'timeout', "
    "'solver_killed', 'worker_lost', 'cancelled', 'prepare_failed', 'platform_error')"
)


def upgrade() -> None:
    op.add_column("simulation_attempt", sa.Column("total_time_s", sa.Float(), nullable=True))
    op.drop_constraint(NAME, "simulation_attempt", type_="check")
    op.create_check_constraint(NAME, "simulation_attempt", NEW)


def downgrade() -> None:
    op.get_bind().execute(
        sa.text(
            "UPDATE simulation_attempt SET outcome = 'ended_early' WHERE outcome = 'platform_error'"
        )
    )
    op.drop_constraint(NAME, "simulation_attempt", type_="check")
    op.create_check_constraint(NAME, "simulation_attempt", OLD)
    op.drop_column("simulation_attempt", "total_time_s")
