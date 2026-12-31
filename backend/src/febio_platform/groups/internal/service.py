"""Groups and their members (spec 011, user story 2).

Every change of a group locks its row first, then checks that the acting account is a manager,
then counts managers where one goes, so two changes of one group run one after the other
(REQ-GR-007, REQ-GR-034, research R9). A call that changes nothing writes no log event
(REQ-GR-111). Changes of members take no lock on the items shared with the group (research R3).
"""

import uuid

import structlog
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from febio_platform import identity
from febio_platform.core.db import session_scope
from febio_platform.groups.internal import repository as repo
from febio_platform.groups.internal.errors import (
    AccountInactive,
    AccountUnknown,
    GroupNameTaken,
    GroupNotFound,
    LastManager,
    MemberNotFound,
    NotGroupManager,
)
from febio_platform.groups.internal.models import NAME_INDEX, AccountGroup, GroupMembership
from febio_platform.groups.schemas import GroupDetail, GroupMember, GroupRef, GroupSummary

log = structlog.get_logger(__name__)


# -- reading ---------------------------------------------------------------------------------


def _summary(
    group: AccountGroup, members: list[GroupMembership], viewer: uuid.UUID | None
) -> GroupSummary:
    mine = next((member for member in members if member.account_id == viewer), None)
    return GroupSummary(
        id=group.id,
        name=group.name,
        member_count=len(members),
        i_am_member=mine is not None,
        i_am_manager=mine is not None and mine.manager,
    )


def _details(
    groups: list[AccountGroup],
    members: dict[uuid.UUID, list[GroupMembership]],
    viewer: uuid.UUID | None,
) -> list[GroupDetail]:
    """The groups with their members by display name; one query for all names."""
    accounts = identity.account_summaries(
        {member.account_id for rows in members.values() for member in rows}
    )

    def member_view(member: GroupMembership) -> GroupMember:
        account = accounts[member.account_id]
        return GroupMember(
            account_id=member.account_id,
            display_name=account.display_name,
            me=member.account_id == viewer,
            manager=member.manager,
            active=account.is_active,
        )

    details = []
    for group in groups:
        rows = members.get(group.id, [])
        views = sorted(
            (member_view(row) for row in rows),
            key=lambda view: (view.display_name.casefold(), str(view.account_id)),
        )
        details.append(GroupDetail(**_summary(group, rows, viewer).model_dump(), members=views))
    return details


def list_groups(*, viewer: uuid.UUID) -> list[GroupSummary]:
    """Every group, those of ``viewer`` first, then by name (REQ-GR-010, REQ-GR-077)."""
    with session_scope() as s:
        groups = repo.list_groups(s)
        members = repo.memberships(s)
    summaries = [_summary(group, members.get(group.id, []), viewer) for group in groups]
    return sorted(summaries, key=lambda summary: not summary.i_am_member)  # keeps the names' order


def get_group(group_id: uuid.UUID, *, viewer: uuid.UUID) -> GroupDetail:
    """Raises ``GroupNotFound``."""
    with session_scope() as s:
        group = repo.get_group(s, group_id)
        if group is None:
            raise GroupNotFound(str(group_id))
        members = repo.memberships(s, group_id)
    [detail] = _details([group], members, viewer)
    return detail


# -- changes by users ------------------------------------------------------------------------


def _refused(group_id: uuid.UUID, actor: uuid.UUID, reason: str) -> None:
    log.warning(
        "group_change_refused", account_id=str(actor), group_id=str(group_id), reason=reason
    )


def _lock(session: Session, group_id: uuid.UUID) -> AccountGroup:
    group = repo.lock_group(session, group_id)
    if group is None:
        raise GroupNotFound(str(group_id))
    return group


def _check_manager(session: Session, group_id: uuid.UUID, actor: uuid.UUID) -> None:
    """Call it with the group locked (REQ-GR-009)."""
    if not repo.is_manager(session, group_id, actor):
        _refused(group_id, actor, "not_manager")
        raise NotGroupManager(str(group_id))


def _lock_for_change(session: Session, group_id: uuid.UUID, actor: uuid.UUID) -> AccountGroup:
    group = _lock(session, group_id)
    _check_manager(session, group_id, actor)
    return group


def _check_another_manager(session: Session, group_id: uuid.UUID, actor: uuid.UUID) -> None:
    """Refuse to take the last manager away; call it with the group locked (REQ-GR-007)."""
    if repo.count_managers(session, group_id) <= 1:
        _refused(group_id, actor, "last_manager")
        raise LastManager(str(group_id))


def _flush_name(session: Session, name: str) -> None:
    """The unique index is the last word on names (REQ-GR-003)."""
    try:
        session.flush()
    except IntegrityError as exc:
        diag = getattr(exc.orig, "diag", None)
        if getattr(diag, "constraint_name", None) == NAME_INDEX:
            session.rollback()
            taken = repo.name_like(session, name) or name
            raise GroupNameTaken(f"A group named “{taken}” already exists.") from None
        raise


def create_group(name: str, *, actor: uuid.UUID) -> GroupDetail:
    """A new group with ``actor`` as its only member and manager (REQ-GR-001).

    Raises ``GroupNameTaken``.
    """
    group_id = uuid.uuid4()
    with session_scope() as s:
        s.add(AccountGroup(id=group_id, name=name))
        _flush_name(s, name)
        s.add(GroupMembership(group_id=group_id, account_id=actor, manager=True))
    log.info("group_created", account_id=str(actor), group_id=str(group_id))
    return get_group(group_id, viewer=actor)


def rename_group(group_id: uuid.UUID, name: str, *, actor: uuid.UUID) -> GroupDetail:
    """Raises ``GroupNotFound``, ``NotGroupManager``, ``GroupNameTaken`` (REQ-GR-004)."""
    with session_scope() as s:
        group = _lock_for_change(s, group_id, actor)
        changed = group.name != name
        group.name = name
        _flush_name(s, name)
    if changed:
        log.info("group_renamed", account_id=str(actor), group_id=str(group_id))
    return get_group(group_id, viewer=actor)


def delete_group_as_manager(group_id: uuid.UUID, *, actor: uuid.UUID) -> None:
    """Raises ``GroupNotFound``, ``NotGroupManager`` (REQ-GR-008)."""
    with session_scope() as s:
        _lock_for_change(s, group_id, actor)
        delete_group(s, group_id)
    log.info("group_deleted", account_id=str(actor), group_id=str(group_id))


def _check_active(session: Session, account_id: uuid.UUID) -> None:
    """Read with a shared lock, so the account cannot be deactivated before the change has
    committed. Raises ``AccountUnknown``, ``AccountInactive``."""
    active = identity.account_active_state(session=session, account_id=account_id)
    if active is None:
        raise AccountUnknown(str(account_id))
    if not active:
        raise AccountInactive(str(account_id))


def add_member(group_id: uuid.UUID, account_id: uuid.UUID, *, actor: uuid.UUID) -> GroupDetail:
    """Add an active account, without asking it (REQ-GR-004, REQ-GR-005).

    A member stays as they are, manager or not. Raises ``GroupNotFound``,
    ``NotGroupManager``, ``AccountUnknown``, ``AccountInactive``.
    """
    with session_scope() as s:
        _lock_for_change(s, group_id, actor)
        added = repo.get_membership(s, group_id, account_id) is None
        if added:
            _check_active(s, account_id)
            s.add(GroupMembership(group_id=group_id, account_id=account_id, manager=False))
    if added:
        log.info(
            "group_member_added",
            account_id=str(actor),
            group_id=str(group_id),
            member_id=str(account_id),
        )
    return get_group(group_id, viewer=actor)


def _membership(session: Session, group_id: uuid.UUID, account_id: uuid.UUID) -> GroupMembership:
    membership = repo.get_membership(session, group_id, account_id)
    if membership is None:
        raise MemberNotFound(str(account_id))
    return membership


def set_manager(
    group_id: uuid.UUID, account_id: uuid.UUID, manager: bool, *, actor: uuid.UUID
) -> GroupDetail:
    """Make a member a manager, or stop them being one (REQ-GR-004).

    Raises ``GroupNotFound``, ``NotGroupManager``, ``MemberNotFound``, ``AccountInactive``
    and ``LastManager``.
    """
    with session_scope() as s:
        _lock_for_change(s, group_id, actor)
        membership = _membership(s, group_id, account_id)
        changed = membership.manager is not manager
        if changed and manager:
            _check_active(s, account_id)
        elif changed:
            _check_another_manager(s, group_id, actor)
        membership.manager = manager
    if changed:
        log.info(
            "group_manager_changed",
            account_id=str(actor),
            group_id=str(group_id),
            member_id=str(account_id),
            manager=manager,
        )
    return get_group(group_id, viewer=actor)


def remove_member(group_id: uuid.UUID, account_id: uuid.UUID, *, actor: uuid.UUID) -> None:
    """Remove a member as a manager, or leave the group (REQ-GR-004, REQ-GR-006).

    Raises ``GroupNotFound``, ``NotGroupManager``, ``MemberNotFound``, ``LastManager``.
    """
    left = account_id == actor
    with session_scope() as s:
        _lock(s, group_id)
        if not left:
            _check_manager(s, group_id, actor)
        membership = _membership(s, group_id, account_id)
        if membership.manager:
            _check_another_manager(s, group_id, actor)
        s.delete(membership)
    log.info(
        "group_member_removed",
        account_id=str(actor),
        group_id=str(group_id),
        member_id=str(account_id),
        left=left,
    )


# -- for the administrator command, in the caller's transaction (research R13) ----------------


def list_groups_detail() -> list[GroupDetail]:
    """Every group with its members, by name (REQ-GR-100)."""
    with session_scope() as s:
        groups = repo.list_groups(s)
        members = repo.memberships(s)
    return _details(groups, members, viewer=None)


def lock_group(session: Session, group_id: uuid.UUID) -> GroupRef:
    """The group, locked until the caller's transaction ends. Raises ``GroupNotFound``."""
    group = _lock(session, group_id)
    return GroupRef(id=group.id, name=group.name)


def make_manager(session: Session, group_id: uuid.UUID, account_id: uuid.UUID) -> bool:
    """Make an active member a manager; ``False`` when they already are one (REQ-GR-100).

    Raises ``GroupNotFound``, ``MemberNotFound``, ``AccountInactive`` (REQ-GR-101).
    """
    _lock(session, group_id)
    membership = _membership(session, group_id, account_id)
    _check_active(session, account_id)
    changed = not membership.manager
    membership.manager = True
    return changed


def delete_group(session: Session, group_id: uuid.UUID) -> None:
    """Lock the group, then delete it with its members and every sharing (REQ-GR-008).

    The only place that deletes a group: the foreign keys of ``group_member`` and of the
    features' sharing tables cascade (research R2). Raises ``GroupNotFound``.
    """
    session.delete(_lock(session, group_id))
    session.flush()
