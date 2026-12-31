"""Queries of the groups module."""

import uuid
from collections.abc import Collection

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from febio_platform.groups.internal.models import AccountGroup, GroupMembership
from febio_platform.groups.schemas import GroupRef


def groups_of(session: Session, account_id: uuid.UUID) -> frozenset[uuid.UUID]:
    """The groups the account is in, read in the caller's transaction (research R3)."""
    return frozenset(
        session.scalars(
            select(GroupMembership.group_id).where(GroupMembership.account_id == account_id)
        )
    )


def is_member(session: Session, group_id: uuid.UUID, account_id: uuid.UUID) -> bool:
    return _manager_flag(session, group_id, account_id) is not None


def is_manager(session: Session, group_id: uuid.UUID, account_id: uuid.UUID) -> bool:
    return bool(_manager_flag(session, group_id, account_id))


def _manager_flag(session: Session, group_id: uuid.UUID, account_id: uuid.UUID) -> bool | None:
    """A column, not the entity, so that nothing cached in the session answers."""
    return session.scalar(
        select(GroupMembership.manager).where(
            GroupMembership.group_id == group_id, GroupMembership.account_id == account_id
        )
    )


def group_refs(session: Session, ids: Collection[uuid.UUID]) -> dict[uuid.UUID, GroupRef]:
    """ID and name of the given groups in one query; unknown IDs are absent."""
    if not ids:
        return {}
    rows = session.execute(
        select(AccountGroup.id, AccountGroup.name).where(AccountGroup.id.in_(set(ids)))
    )
    return {group_id: GroupRef(id=group_id, name=name) for group_id, name in rows}


def list_groups(session: Session) -> list[AccountGroup]:
    """Every group by name, without regard to letter case."""
    return list(
        session.scalars(
            select(AccountGroup).order_by(func.lower(AccountGroup.name), AccountGroup.id)
        )
    )


def get_group(session: Session, group_id: uuid.UUID) -> AccountGroup | None:
    return session.get(AccountGroup, group_id, populate_existing=True)


def lock_group(session: Session, group_id: uuid.UUID) -> AccountGroup | None:
    """Lock the group's row; every change of a group calls this first (research R9)."""
    return session.scalars(
        select(AccountGroup)
        .where(AccountGroup.id == group_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).first()


def get_membership(
    session: Session, group_id: uuid.UUID, account_id: uuid.UUID
) -> GroupMembership | None:
    return session.get(GroupMembership, (group_id, account_id), populate_existing=True)


def memberships(
    session: Session, group_id: uuid.UUID | None = None
) -> dict[uuid.UUID, list[GroupMembership]]:
    """The members of one group or of every group, by group, in one query."""
    query = select(GroupMembership)
    if group_id is not None:
        query = query.where(GroupMembership.group_id == group_id)
    found: dict[uuid.UUID, list[GroupMembership]] = {}
    for membership in session.scalars(query):
        found.setdefault(membership.group_id, []).append(membership)
    return found


def count_managers(session: Session, group_id: uuid.UUID) -> int:
    return (
        session.scalar(
            select(func.count())
            .select_from(GroupMembership)
            .where(GroupMembership.group_id == group_id, GroupMembership.manager.is_(True))
        )
        or 0
    )


def name_like(session: Session, name: str) -> str | None:
    """The stored name of the group that has this name in any letter case."""
    return session.scalar(
        select(AccountGroup.name).where(func.lower(AccountGroup.name) == func.lower(name))
    )
