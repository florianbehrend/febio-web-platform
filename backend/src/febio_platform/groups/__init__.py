"""Groups of accounts, with which setups and materials are shared (spec 011).

Public API (``specs/011-groups-and-shared-editing/contracts/module-interfaces.md``):

- :func:`groups_of`, :func:`is_member`, :func:`is_manager` and :func:`group_refs` answer what
  the feature modules need to decide access and to name groups. Each takes the caller's
  session, so the answer belongs to the transaction of the change (research R3);
- for the administrator command: :func:`list_groups_detail`, :func:`lock_group`,
  :func:`make_manager` and :func:`delete_group`, inside the caller's transaction and without a
  check of who asks (research R13);
- ``router`` serves ``/api/v1/groups``.

Layer: below the feature modules and above ``identity`` (research R1), so this module knows no
items. Each feature keeps its own sharings, with a foreign key to ``account_group`` that deletes
them together with the group (research R2). Everything in ``internal/`` is private (ADR-006).
"""

from febio_platform.groups.internal.errors import (
    AccountInactive,
    GroupNotFound,
    MemberNotFound,
)
from febio_platform.groups.internal.repository import (
    group_refs,
    groups_of,
    is_manager,
    is_member,
)
from febio_platform.groups.internal.service import (
    delete_group,
    list_groups_detail,
    lock_group,
    make_manager,
)
from febio_platform.groups.router import router
from febio_platform.groups.schemas import GroupDetail, GroupMember, GroupRef, GroupSummary

__all__ = [
    "AccountInactive",
    "GroupDetail",
    "GroupMember",
    "GroupNotFound",
    "GroupRef",
    "GroupSummary",
    "MemberNotFound",
    "delete_group",
    "group_refs",
    "groups_of",
    "is_manager",
    "is_member",
    "list_groups_detail",
    "lock_group",
    "make_manager",
    "router",
]
