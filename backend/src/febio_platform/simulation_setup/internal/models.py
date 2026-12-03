"""ORM models of the simulation_setup module (spec 003 data-model.md)."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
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


class Setup(Base):
    """One simulation setup.

    ``geometry_id`` and ``pending_geometry_id`` are the only database-level links between two
    modules: foreign keys to the geometry module's table, declared by table name, so that the
    database refuses to delete a geometry a setup still uses (data-model.md, "Concurrency
    and consistency").
    """

    __tablename__ = "setup"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    geometry_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("geometry.id", ondelete="RESTRICT", name="fk_setup_geometry"),
        nullable=True,
    )
    pending_geometry_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("geometry.id", ondelete="RESTRICT", name="fk_setup_pending_geometry"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    __table_args__ = (
        CheckConstraint("char_length(name) BETWEEN 1 AND 100", name="ck_setup_name_length"),
        Index("ix_setup_geometry_id", "geometry_id"),
        Index("ix_setup_pending_geometry_id", "pending_geometry_id"),
    )


class SetupPart(Base):
    """One part of a setup: a body of its geometry plus what the designer entered for it."""

    __tablename__ = "setup_part"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    setup_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("setup.id", ondelete="CASCADE", name="fk_setup_part_setup"),
        nullable=False,
    )
    #: The geometry body this part represents (table ``geometry_body``); an ID only.
    body_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    max_mesh_size_mm: Mapped[float] = mapped_column(Float, nullable=False)
    material_snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    #: Library material the snapshot came from. Not a foreign key: it may be deleted.
    material_source_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    material_source_version: Mapped[int | None] = mapped_column(Integer, nullable=True)

    __table_args__ = (
        UniqueConstraint("setup_id", "body_id", name="uq_setup_part_body"),
        CheckConstraint("char_length(name) BETWEEN 1 AND 100", name="ck_setup_part_name_length"),
        CheckConstraint("max_mesh_size_mm > 0", name="ck_setup_part_mesh_size_positive"),
        Index("uq_setup_part_name", "setup_id", text("lower(name)"), unique=True),
    )
