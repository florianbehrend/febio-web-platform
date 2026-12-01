"""create job table

Revision ID: 0001
Revises:
Create Date: 2026-11-30

Job entity from specs/001-backend-foundation/data-model.md (REQ-BF-020, REQ-BF-021).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "job",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("job_type", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column(
            "params",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("result", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("error_code", sa.Text(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("max_runtime_seconds", sa.Integer(), nullable=False),
        sa.Column("request_id", sa.Text(), nullable=True),
        sa.Column("worker_id", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('queued','running','succeeded','failed')", name="ck_job_status"
        ),
        sa.CheckConstraint(
            "status <> 'succeeded' OR (result IS NOT NULL AND finished_at IS NOT NULL)",
            name="ck_job_succeeded_has_result",
        ),
        sa.CheckConstraint(
            "status <> 'failed' OR (error_code IS NOT NULL AND finished_at IS NOT NULL)",
            name="ck_job_failed_has_error",
        ),
        sa.CheckConstraint(
            "error_code IS NULL OR error_code IN ('job_error','timeout','worker_lost')",
            name="ck_job_error_code",
        ),
        sa.CheckConstraint("max_runtime_seconds > 0", name="ck_job_max_runtime_positive"),
        sa.PrimaryKeyConstraint("id", name="pk_job"),
    )
    op.create_index(
        "ix_job_running",
        "job",
        ["status"],
        unique=False,
        postgresql_where=sa.text("status = 'running'"),
    )


def downgrade() -> None:
    op.drop_index(
        "ix_job_running", table_name="job", postgresql_where=sa.text("status = 'running'")
    )
    op.drop_table("job")
