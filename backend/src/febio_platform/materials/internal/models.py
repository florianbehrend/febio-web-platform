"""ORM model of the materials module (spec 003 data-model.md)."""

import uuid
from datetime import datetime
from typing import Any, get_args

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Identity,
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
from febio_platform.core.history import Change, Kind, Source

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


def _one_of(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(value) for value in values)})"


class MaterialHistory(Base):
    """One change of a user material (spec 014, REQ-CH-001, REQ-CH-011). Written only by
    ``repository.touch`` and ``repository.record``, never changed, deleted with the material
    (REQ-CH-051, REQ-CH-061). Predefined materials have none (REQ-CH-044)."""

    __tablename__ = "material_history"

    #: The order of the entries and the paging cursor (research R8).
    seq: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    material_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("material.id", ondelete="CASCADE", name="fk_material_history_material"),
        nullable=False,
    )
    #: The material's version after the change; the current one for entries that do not raise it.
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    kind: Mapped[Kind] = mapped_column(Text, nullable=False)
    source: Mapped[Source] = mapped_column(Text, nullable=False)
    #: The account the change is recorded for; ``None`` for the system and server commands.
    account_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("account.id", ondelete="RESTRICT", name="fk_material_history_account"),
        nullable=True,
    )
    changes: Mapped[list[Change]] = mapped_column(
        JSONB, nullable=False, server_default=text("'[]'::jsonb")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    __table_args__ = (
        CheckConstraint("version >= 1", name="ck_material_history_version_positive"),
        CheckConstraint(_one_of("kind", get_args(Kind)), name="ck_material_history_kind"),
        CheckConstraint(_one_of("source", get_args(Source)), name="ck_material_history_source"),
        CheckConstraint(
            "source <> 'system' OR account_id IS NULL", name="ck_material_history_system_account"
        ),
        Index("ix_material_history_material_id_seq", "material_id", text("seq DESC")),
    )
