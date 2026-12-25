"""ORM models for a setup's finite-element mesh (spec 009 data-model.md)."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    Text,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from febio_platform.core.db import Base


class SetupMesh(Base):
    """At most one mesh per setup (REQ-ME-010). API state is derived, not stored as ``state``."""

    __tablename__ = "setup_mesh"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    setup_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("setup.id", ondelete="CASCADE", name="fk_setup_mesh_setup"),
        nullable=False,
    )
    generation_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    kind: Mapped[str | None] = mapped_column(Text, nullable=True)
    sector_angle_deg: Mapped[float | None] = mapped_column(Float, nullable=True)
    axis: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    cut_plane_nodes: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    generated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    total_elements: Mapped[int | None] = mapped_column(Integer, nullable=True)
    total_nodes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    input_fingerprint: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    pending_generation_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    pending_job_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    pending_fingerprint: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    failure_detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    failure_dismissed: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false"), default=False
    )
    preview_available: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false"), default=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    __table_args__ = (
        UniqueConstraint("setup_id", name="uq_setup_mesh_setup"),
        CheckConstraint(
            "kind IS NULL OR kind IN ('sector')",
            name="ck_setup_mesh_kind",
        ),
    )


class SetupMeshPart(Base):
    """Statistics and storage key for one part of a setup mesh (REQ-ME-030)."""

    __tablename__ = "setup_mesh_part"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    setup_mesh_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("setup_mesh.id", ondelete="CASCADE", name="fk_setup_mesh_part_mesh"),
        nullable=False,
    )
    setup_part_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    max_mesh_size_mm: Mapped[float] = mapped_column(Float, nullable=False)
    element_count: Mapped[int] = mapped_column(Integer, nullable=False)
    node_count: Mapped[int] = mapped_column(Integer, nullable=False)
    element_types: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    quality_min: Mapped[float] = mapped_column(Float, nullable=False)
    quality_mean: Mapped[float] = mapped_column(Float, nullable=False)
    quality_below_threshold: Mapped[int] = mapped_column(Integer, nullable=False)
    storage_key: Mapped[str] = mapped_column(Text, nullable=False)

    __table_args__ = (
        UniqueConstraint("setup_mesh_id", "setup_part_id", name="uq_setup_mesh_part"),
        CheckConstraint("element_count >= 0", name="ck_setup_mesh_part_elements"),
        CheckConstraint("node_count >= 0", name="ck_setup_mesh_part_nodes"),
        CheckConstraint(
            "quality_min >= 0 AND quality_min <= 1 AND quality_mean >= 0 AND quality_mean <= 1",
            name="ck_setup_mesh_part_quality",
        ),
        CheckConstraint("quality_below_threshold >= 0", name="ck_setup_mesh_part_below"),
    )
