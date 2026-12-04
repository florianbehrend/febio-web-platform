"""Queries of the simulation_setup module."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from febio_platform.simulation_setup.internal.models import (
    Contact,
    Fixation,
    Force,
    PrescribedMovement,
    Setup,
    SetupPart,
)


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


def setup_names(session: Session) -> set[str]:
    """The names of all setups, to give a copy a name that is not in use (REQ-SI-006)."""
    return set(session.scalars(select(Setup.name)))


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


def loads_by_part[Load: (Fixation, PrescribedMovement, Force)](
    session: Session, model: type[Load], setup_id: uuid.UUID
) -> dict[uuid.UUID, Load]:
    """All rows of one kind of load for the parts of a setup, by part ID."""
    rows = session.scalars(
        select(model)
        .join(SetupPart, SetupPart.id == model.part_id)
        .where(SetupPart.setup_id == setup_id)
    )
    return {row.part_id: row for row in rows}


def delete_load(
    session: Session, model: type[Fixation | PrescribedMovement | Force], part_id: uuid.UUID
) -> None:
    session.execute(delete(model).where(model.part_id == part_id))


def list_contacts(session: Session, setup_id: uuid.UUID) -> list[Contact]:
    return list(session.scalars(select(Contact).where(Contact.setup_id == setup_id)))


def get_contact(session: Session, setup_id: uuid.UUID, contact_id: uuid.UUID) -> Contact | None:
    return session.scalars(
        select(Contact).where(Contact.id == contact_id, Contact.setup_id == setup_id)
    ).first()


def contact_of_pair(
    session: Session, setup_id: uuid.UUID, part_a_id: uuid.UUID, part_b_id: uuid.UUID
) -> Contact | None:
    return session.scalars(
        select(Contact).where(
            Contact.setup_id == setup_id,
            Contact.part_a_id == part_a_id,
            Contact.part_b_id == part_b_id,
        )
    ).first()
