"""ORM models of runs and their attempts (spec 010 data-model.md).

The run's state is derived from its attempts and their jobs (research R7), never stored.
There is no unique index on the fingerprint: duplicates are refused by the start service
under the setup row lock (REQ-RN-024, REQ-RN-037).
"""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from febio_platform.core.db import Base

MODEL_KINDS = ("sector", "full3d")
SETTINGS_ORIGINS = ("default", "sharp_corner", "user")
ATTEMPT_KINDS = ("first", "retry", "repeat")
OUTCOMES = (
    "normal",
    "ended_early",
    "solver_stalled",
    "timeout",
    "solver_killed",
    "worker_lost",
    "cancelled",
    "prepare_failed",
    "platform_error",
)


def _one_of(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


class SimulationRun(Base):
    """One simulation of one setup (REQ-RN-031)."""

    __tablename__ = "simulation_run"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    setup_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("setup.id", ondelete="CASCADE", name="fk_simulation_run_setup"),
        nullable=False,
    )
    started_by: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    snapshot_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    model_kind: Mapped[str] = mapped_column(Text, nullable=False)
    sector_angle_deg: Mapped[float | None] = mapped_column(Float, nullable=True)
    has_tetrahedra: Mapped[bool] = mapped_column(Boolean, nullable=False)
    settings_origin: Mapped[str] = mapped_column(Text, nullable=False)
    settings: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    marks: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, nullable=False, server_default=text("'[]'::jsonb")
    )
    rerun_of: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("simulation_run.id", ondelete="SET NULL", name="fk_simulation_run_rerun_of"),
        nullable=True,
    )
    cancel_requested_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    storage_key: Mapped[str] = mapped_column(Text, nullable=False)

    __table_args__ = (
        CheckConstraint(_one_of("model_kind", MODEL_KINDS), name="ck_simulation_run_model_kind"),
        CheckConstraint(
            _one_of("settings_origin", SETTINGS_ORIGINS), name="ck_simulation_run_settings_origin"
        ),
        Index("ix_simulation_run_setup_fingerprint", "setup_id", "fingerprint"),
        Index("ix_simulation_run_setup_started", "setup_id", text("started_at DESC")),
    )


class SimulationAttempt(Base):
    """One solve of a run's input: first attempt, retry or repeat (REQ-RN-040, REQ-RN-048)."""

    __tablename__ = "simulation_attempt"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    run_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("simulation_run.id", ondelete="CASCADE", name="fk_simulation_attempt_run"),
        nullable=False,
    )
    number: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    repeat_of: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    job_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    settings: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    outcome: Mapped[str | None] = mapped_column(Text, nullable=True)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    travel_reached_mm: Mapped[float | None] = mapped_column(Float, nullable=True)
    total_travel_mm: Mapped[float | None] = mapped_column(Float, nullable=True)
    sim_time_reached: Mapped[float | None] = mapped_column(Float, nullable=True)
    total_time_s: Mapped[float | None] = mapped_column(Float, nullable=True)
    run_time_s: Mapped[float | None] = mapped_column(Float, nullable=True)
    nodes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    elements: Mapped[int | None] = mapped_column(Integer, nullable=True)
    contact_pairs: Mapped[int | None] = mapped_column(Integer, nullable=True)
    time_steps: Mapped[int | None] = mapped_column(Integer, nullable=True)
    max_penetration_mm: Mapped[float | None] = mapped_column(Float, nullable=True)
    log_excerpt: Mapped[str | None] = mapped_column(Text, nullable=True)
    files_bytes: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    force_scale: Mapped[float | None] = mapped_column(Float, nullable=True)
    #: Simulation time at which step 2 begins (REQ-RN-066); null until the model is built.
    step2_start_time: Mapped[float | None] = mapped_column(Float, nullable=True)
    #: ``{part_id: file name}`` of the reaction force files, from ``write_model``, for reading
    #: the output again later (REQ-RN-066); null until the input is written.
    reaction_files: Mapped[dict[str, str] | None] = mapped_column(JSONB, nullable=True)
    automatic_changes: Mapped[list[Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'[]'::jsonb")
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        UniqueConstraint("run_id", "number", name="uq_simulation_attempt_run_number"),
        CheckConstraint(_one_of("kind", ATTEMPT_KINDS), name="ck_simulation_attempt_kind"),
        CheckConstraint(
            f"outcome IS NULL OR {_one_of('outcome', OUTCOMES)}",
            name="ck_simulation_attempt_outcome",
        ),
        CheckConstraint("number >= 1", name="ck_simulation_attempt_number"),
    )
