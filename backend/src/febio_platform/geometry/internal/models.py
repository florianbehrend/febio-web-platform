"""ORM models of the geometry module (spec 003 data-model.md)."""

import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from febio_platform.core.db import Base


class Geometry(Base):
    """One uploaded CAD file. Its storage folder is named by ``id``."""

    __tablename__ = "geometry"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    original_filename: Mapped[str] = mapped_column(Text, nullable=False)
    format: Mapped[str] = mapped_column(Text, nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    sha256: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    #: The import job (table ``job`` of the jobs module); an ID, not a foreign key.
    job_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    uploaded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    #: One active or last revolution-analysis job (spec 009, REQ-ME-016).
    analysis_job_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    analysis_failure_detail: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (
        CheckConstraint("format IN ('step','iges')", name="ck_geometry_format"),
        CheckConstraint("status IN ('processing','ready','failed')", name="ck_geometry_status"),
        CheckConstraint("size_bytes > 0", name="ck_geometry_size_positive"),
    )


class GeometryBody(Base):
    """One solid found in a geometry. ``id`` is also the node name in the preview file."""

    __tablename__ = "geometry_body"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    geometry_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("geometry.id", ondelete="CASCADE", name="fk_geometry_body_geometry"),
        nullable=False,
    )
    index: Mapped[int] = mapped_column(Integer, nullable=False)
    source_name: Mapped[str | None] = mapped_column(Text, nullable=True)
    bbox_min_x: Mapped[float] = mapped_column(Float, nullable=False)
    bbox_min_y: Mapped[float] = mapped_column(Float, nullable=False)
    bbox_min_z: Mapped[float] = mapped_column(Float, nullable=False)
    bbox_max_x: Mapped[float] = mapped_column(Float, nullable=False)
    bbox_max_y: Mapped[float] = mapped_column(Float, nullable=False)
    bbox_max_z: Mapped[float] = mapped_column(Float, nullable=False)
    volume_mm3: Mapped[float] = mapped_column(Float, nullable=False)
    is_revolution: Mapped[bool | None] = mapped_column(nullable=True)
    axis_name: Mapped[str | None] = mapped_column(Text, nullable=True)
    axis_origin_x: Mapped[float | None] = mapped_column(Float, nullable=True)
    axis_origin_y: Mapped[float | None] = mapped_column(Float, nullable=True)
    axis_origin_z: Mapped[float | None] = mapped_column(Float, nullable=True)
    section_area_mm2: Mapped[float | None] = mapped_column(Float, nullable=True)
    section_touches_axis: Mapped[bool | None] = mapped_column(nullable=True)

    __table_args__ = (
        UniqueConstraint("geometry_id", "index", name="uq_geometry_body_index"),
        CheckConstraint("volume_mm3 > 0", name="ck_geometry_body_volume_positive"),
        CheckConstraint(
            "axis_name IS NULL OR axis_name IN ('x', 'y', 'z')",
            name="ck_geometry_body_axis_name",
        ),
    )
