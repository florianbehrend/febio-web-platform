"""ORM models of the simulation_setup module (spec 003 data-model.md)."""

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
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from febio_platform.core.db import Base
from febio_platform.core.http_preconditions import ChangeSource
from febio_platform.simulation_setup.internal.mesh_defaults import MIN_MESH_SIZE_MM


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
    #: The account that owns the setup (spec 006, REQ-OW-002); ``None`` = no owner. Members of
    #: the groups it is shared with may change it too (:class:`SetupShare`).
    #: A foreign key to identity's table by name, like ``geometry_id`` (research R1).
    owner_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("account.id", ondelete="RESTRICT", name="fk_setup_owner"),
        nullable=True,
    )
    #: Raised by ``repository.touch`` with every change of an input (spec 011, REQ-GR-050).
    version: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, server_default=text("1")
    )
    #: The account of the last change; ``None`` = not known (changes before spec 011).
    last_changed_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("account.id", ondelete="RESTRICT", name="fk_setup_last_changed_by"),
        nullable=True,
    )
    #: ``request`` or ``processing``, e.g. a geometry import (REQ-GR-051).
    last_change_source: Mapped[ChangeSource | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    #: The time of the last change of an input; not changed by the mesh (REQ-GR-054, REQ-GR-061).
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    __table_args__ = (
        CheckConstraint("char_length(name) BETWEEN 1 AND 100", name="ck_setup_name_length"),
        CheckConstraint("version >= 1", name="ck_setup_version_positive"),
        CheckConstraint(
            "last_change_source IN ('request', 'processing')", name="ck_setup_last_change_source"
        ),
        Index("ix_setup_geometry_id", "geometry_id"),
        Index("ix_setup_pending_geometry_id", "pending_geometry_id"),
        Index("ix_setup_owner_id", "owner_id"),
    )


class SetupShare(Base):
    """A setup is shared with a group, whose members may change it (spec 011, REQ-GR-020).

    The foreign keys delete the sharings together with the setup or the group (REQ-GR-008,
    research R2). ``account_group`` is a table of the groups module, linked by name.
    """

    __tablename__ = "setup_share"

    setup_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("setup.id", ondelete="CASCADE", name="fk_setup_share_setup"),
        primary_key=True,
    )
    group_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("account_group.id", ondelete="CASCADE", name="fk_setup_share_group"),
        primary_key=True,
    )
    shared_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    __table_args__ = (Index("ix_setup_share_group_id", "group_id"),)


def _finite(*columns: str) -> str:
    """A check that refuses NaN and infinity: PostgreSQL sorts NaN above infinity."""
    return " AND ".join(f"{c} > '-Infinity' AND {c} < 'Infinity'" for c in columns)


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
        CheckConstraint(
            f"max_mesh_size_mm >= {MIN_MESH_SIZE_MM}", name="ck_setup_part_mesh_size_minimum"
        ),
        CheckConstraint(_finite("max_mesh_size_mm"), name="ck_setup_part_mesh_size_finite"),
        Index("uq_setup_part_name", "setup_id", text("lower(name)"), unique=True),
    )


def _part_key(constraint_name: str) -> Mapped[uuid.UUID]:
    """Primary key that is also the part: at most one row per part (REQ-SI-059)."""
    return mapped_column(
        Uuid,
        ForeignKey("setup_part.id", ondelete="CASCADE", name=constraint_name),
        primary_key=True,
    )


class Fixation(Base):
    """Directions in which a part cannot move (REQ-SI-050)."""

    __tablename__ = "fixation"

    part_id: Mapped[uuid.UUID] = _part_key("fk_fixation_part")
    fix_x: Mapped[bool] = mapped_column(Boolean, nullable=False)
    fix_y: Mapped[bool] = mapped_column(Boolean, nullable=False)
    fix_z: Mapped[bool] = mapped_column(Boolean, nullable=False)

    __table_args__ = (CheckConstraint("fix_x OR fix_y OR fix_z", name="ck_fixation_any_direction"),)


class PrescribedMovement(Base):
    """Translation of a whole part in mm (REQ-SI-051)."""

    __tablename__ = "prescribed_movement"

    part_id: Mapped[uuid.UUID] = _part_key("fk_prescribed_movement_part")
    dx_mm: Mapped[float] = mapped_column(Float, nullable=False)
    dy_mm: Mapped[float] = mapped_column(Float, nullable=False)
    dz_mm: Mapped[float] = mapped_column(Float, nullable=False)

    __table_args__ = (
        CheckConstraint(
            "dx_mm <> 0 OR dy_mm <> 0 OR dz_mm <> 0", name="ck_prescribed_movement_not_zero"
        ),
        CheckConstraint(_finite("dx_mm", "dy_mm", "dz_mm"), name="ck_prescribed_movement_finite"),
    )


class Force(Base):
    """Force on a part in N (REQ-SI-052)."""

    __tablename__ = "force"

    part_id: Mapped[uuid.UUID] = _part_key("fk_force_part")
    fx_n: Mapped[float] = mapped_column(Float, nullable=False)
    fy_n: Mapped[float] = mapped_column(Float, nullable=False)
    fz_n: Mapped[float] = mapped_column(Float, nullable=False)

    __table_args__ = (
        CheckConstraint("fx_n <> 0 OR fy_n <> 0 OR fz_n <> 0", name="ck_force_not_zero"),
        CheckConstraint(_finite("fx_n", "fy_n", "fz_n"), name="ck_force_finite"),
    )


class Contact(Base):
    """A contact between two parts of a setup, stored smaller part ID first (REQ-SI-060)."""

    __tablename__ = "contact"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    setup_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("setup.id", ondelete="CASCADE", name="fk_contact_setup"), nullable=False
    )
    part_a_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("setup_part.id", ondelete="CASCADE", name="fk_contact_part_a"),
        nullable=False,
    )
    part_b_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("setup_part.id", ondelete="CASCADE", name="fk_contact_part_b"),
        nullable=False,
    )
    friction_coefficient: Mapped[float] = mapped_column(Float, nullable=False)

    __table_args__ = (
        CheckConstraint("part_a_id <> part_b_id", name="ck_contact_two_parts"),
        # With the order fixed, the unique constraint covers a pair in either order.
        CheckConstraint("part_a_id < part_b_id", name="ck_contact_part_order"),
        CheckConstraint("friction_coefficient >= 0", name="ck_contact_friction_not_negative"),
        CheckConstraint(_finite("friction_coefficient"), name="ck_contact_friction_finite"),
        UniqueConstraint("setup_id", "part_a_id", "part_b_id", name="uq_contact_pair"),
        Index("ix_contact_part_b_id", "part_b_id"),
    )
