"""Queries of the simulation_setup module."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from febio_platform.simulation_setup.internal.models import Setup, SetupPart


def lock_setup(session: Session, setup_id: uuid.UUID) -> Setup | None:
    """Lock the setup row for this transaction (REQ-SI-096).

    Every function that changes a setup calls this first and reads what it checks afterwards,
    so writes to one setup run one after the other.
    """
    return session.scalars(
        select(Setup)
        .where(Setup.id == setup_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).first()


def get_setup(session: Session, setup_id: uuid.UUID) -> Setup | None:
    return session.get(Setup, setup_id, populate_existing=True)


def list_setups(session: Session) -> list[Setup]:
    return list(session.scalars(select(Setup).order_by(Setup.updated_at.desc(), Setup.id)))


def create_setup(session: Session, name: str) -> Setup:
    setup = Setup(id=uuid.uuid4(), name=name)
    session.add(setup)
    session.flush()
    session.refresh(setup)
    return setup


def touch(setup: Setup) -> None:
    """Record that an input of the setup changed."""
    setup.updated_at = datetime.now(UTC)


def list_parts(session: Session, setup_id: uuid.UUID) -> list[SetupPart]:
    return list(session.scalars(select(SetupPart).where(SetupPart.setup_id == setup_id)))


def get_part(session: Session, setup_id: uuid.UUID, part_id: uuid.UUID) -> SetupPart | None:
    return session.scalars(
        select(SetupPart).where(SetupPart.id == part_id, SetupPart.setup_id == setup_id)
    ).first()


def part_name_taken(
    session: Session, setup_id: uuid.UUID, name: str, except_part_id: uuid.UUID
) -> bool:
    return (
        session.scalar(
            select(func.count())
            .select_from(SetupPart)
            .where(
                SetupPart.setup_id == setup_id,
                func.lower(SetupPart.name) == name.lower(),
                SetupPart.id != except_part_id,
            )
        )
        or 0
    ) > 0


def delete_parts(session: Session, setup_id: uuid.UUID) -> None:
    session.execute(delete(SetupPart).where(SetupPart.setup_id == setup_id))
