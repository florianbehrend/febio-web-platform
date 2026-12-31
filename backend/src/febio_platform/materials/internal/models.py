"""ORM model of the materials module (spec 003 data-model.md)."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    Text,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from febio_platform.core.db import Base

#: Fixed IDs of the predefined materials (migration 0005; REQ-SI-031, REQ-SI-032).
STEEL_ID = uuid.UUID("00000000-0000-4000-8000-000000000001")
RUBBER_50_SHORE_A_ID = uuid.UUID("00000000-0000-4000-8000-000000000002")


class Material(Base):
    """One material of the library. ``parameters`` holds the parameter set of ``model``."""

    __tablename__ = "material"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    model: Mapped[str] = mapped_column(Text, nullable=False)
    density_kg_m3: Mapped[float] = mapped_column(Float, nullable=False)
    parameters: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    predefined: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    estimated_from_shore_a: Mapped[float | None] = mapped_column(Float, nullable=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("1"))
    #: The account that may change the material; ``None`` for predefined materials and for
    #: materials from before spec 006 that were not transferred (REQ-OW-005, REQ-OW-006).
    owner_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("account.id", ondelete="RESTRICT", name="fk_material_owner"),
        nullable=True,
    )
    #: The account of the last change; ``None`` = not known, or a predefined material
    #: (spec 011, REQ-GR-061).
    last_changed_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("account.id", ondelete="RESTRICT", name="fk_material_last_changed_by"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    __table_args__ = (
        CheckConstraint("char_length(name) BETWEEN 1 AND 100", name="ck_material_name_length"),
        CheckConstraint(
            "model IN ('linear_elastic', 'neo_hooke', 'mooney_rivlin', 'yeoh')",
            name="ck_material_model",
        ),
        CheckConstraint("density_kg_m3 > 0", name="ck_material_density_positive"),
        CheckConstraint("version >= 1", name="ck_material_version_positive"),
        CheckConstraint(
            "NOT (predefined AND owner_id IS NOT NULL)", name="ck_material_predefined_has_no_owner"
        ),
        Index("uq_material_name", text("lower(name)"), unique=True),
        Index("ix_material_owner_id", "owner_id"),
    )
