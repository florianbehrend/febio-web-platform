"""simulation run and attempt tables (spec 010)

Revision ID: 0016
Revises: 0015
Create Date: 2026-12-29

A run of a setup and its attempts (data-model.md). The run state is derived from the
attempts and their jobs, so it is not a column. No unique index on the fingerprint: the
start service refuses duplicates under the setup row lock (REQ-RN-024, REQ-RN-037).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0016"
down_revision: str | None = "0015"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OUTCOMES = (
    "'normal', 'ended_early', 'solver_stalled', 'timeout', 'solver_killed', 'worker_lost', "
    "'cancelled', 'prepare_failed'"
)


def upgrade() -> None:
    op.create_table(
        "simulation_run",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("setup_id", sa.Uuid(), nullable=False),
        sa.Column("started_by", sa.Uuid(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column("snapshot_fingerprint", sa.String(64), nullable=False),
        sa.Column("model_kind", sa.Text(), nullable=False),
        sa.Column("sector_angle_deg", sa.Float(), nullable=True),
        sa.Column("has_tetrahedra", sa.Boolean(), nullable=False),
        sa.Column("settings_origin", sa.Text(), nullable=False),
        sa.Column("settings", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "marks",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column("rerun_of", sa.Uuid(), nullable=True),
        sa.Column("cancel_requested_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("storage_key", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(
            ["setup_id"], ["setup.id"], name="fk_simulation_run_setup", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["rerun_of"],
            ["simulation_run.id"],
            name="fk_simulation_run_rerun_of",
            ondelete="SET NULL",
        ),
        sa.CheckConstraint(
            "model_kind IN ('sector', 'full3d')", name="ck_simulation_run_model_kind"
        ),
        sa.CheckConstraint(
            "settings_origin IN ('default', 'sharp_corner', 'user')",
            name="ck_simulation_run_settings_origin",
        ),
    )
    op.create_index(
        "ix_simulation_run_setup_fingerprint", "simulation_run", ["setup_id", "fingerprint"]
    )
    op.create_index(
        "ix_simulation_run_setup_started",
        "simulation_run",
        ["setup_id", sa.text("started_at DESC")],
    )
    op.create_table(
        "simulation_attempt",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("number", sa.SmallInteger(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("repeat_of", sa.Uuid(), nullable=True),
        sa.Column("job_id", sa.Uuid(), nullable=False),
        sa.Column("settings", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("outcome", sa.Text(), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("travel_reached_mm", sa.Float(), nullable=True),
        sa.Column("total_travel_mm", sa.Float(), nullable=True),
        sa.Column("sim_time_reached", sa.Float(), nullable=True),
        sa.Column("run_time_s", sa.Float(), nullable=True),
        sa.Column("nodes", sa.Integer(), nullable=True),
        sa.Column("elements", sa.Integer(), nullable=True),
        sa.Column("contact_pairs", sa.Integer(), nullable=True),
        sa.Column("time_steps", sa.Integer(), nullable=True),
        sa.Column("max_penetration_mm", sa.Float(), nullable=True),
        sa.Column("log_excerpt", sa.Text(), nullable=True),
        sa.Column("files_bytes", sa.BigInteger(), nullable=True),
        sa.Column("force_scale", sa.Float(), nullable=True),
        sa.Column("step2_start_time", sa.Float(), nullable=True),
        sa.Column("rigid_part_names", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column(
            "automatic_changes",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["run_id"], ["simulation_run.id"], name="fk_simulation_attempt_run", ondelete="CASCADE"
        ),
        sa.UniqueConstraint("run_id", "number", name="uq_simulation_attempt_run_number"),
        sa.CheckConstraint(
            "kind IN ('first', 'retry', 'repeat')", name="ck_simulation_attempt_kind"
        ),
        sa.CheckConstraint(
            f"outcome IS NULL OR outcome IN ({OUTCOMES})", name="ck_simulation_attempt_outcome"
        ),
        sa.CheckConstraint("number >= 1", name="ck_simulation_attempt_number"),
    )


def downgrade() -> None:
    op.drop_table("simulation_attempt")
    op.drop_index("ix_simulation_run_setup_started", table_name="simulation_run")
    op.drop_index("ix_simulation_run_setup_fingerprint", table_name="simulation_run")
    op.drop_table("simulation_run")
