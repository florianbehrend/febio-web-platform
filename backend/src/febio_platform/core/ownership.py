"""Who may do what with an item (spec 011, research R4), and which items an ownership transfer
selects (spec 006, REQ-OW-040, research R6).

Shared by ``simulation_setup``, ``materials`` and the commands in ``app``, which may not import
each other's types. Imports no feature module.
"""

from collections.abc import Set as AbstractSet
from dataclasses import dataclass
from enum import StrEnum
from typing import Literal
from uuid import UUID

from febio_platform.core.errors import ProblemError


class Access(StrEnum):
    """What an account is to an item (spec 011, "Requirements")."""

    OWNER = "owner"
    #: In at least one group the item is shared with.
    MEMBER = "member"
    OUTSIDER = "outsider"


class Need(StrEnum):
    """What a request wants to do with an item."""

    CHANGE = "change"
    DELETE = "delete"
    #: Share the item with a group or take a sharing back.
    SHARE = "share"


def decide(
    owner_id: UUID | None,
    shared_group_ids: AbstractSet[UUID],
    actor: UUID,
    actor_group_ids: AbstractSet[UUID],
) -> Access:
    """What ``actor`` is to an item that is shared with ``shared_group_ids``.

    An item without an owner has no members either (REQ-GR-036).
    """
    if owner_id is None:
        return Access.OUTSIDER
    if owner_id == actor:
        return Access.OWNER
    if shared_group_ids & actor_group_ids:
        return Access.MEMBER
    return Access.OUTSIDER


def allows(access: Access, need: Need, *, owner_active: bool) -> bool:
    """Whether someone with this access may do what the request needs.

    The owner and the members change an item (REQ-GR-030). Only the owner deletes and shares it
    (REQ-GR-031, REQ-GR-032), and nobody does while the owner is deactivated (REQ-GR-035).
    """
    if need is Need.CHANGE:
        return access is not Access.OUTSIDER
    return access is Access.OWNER and owner_active


class OwnerOnlyAction(ProblemError):
    """A member tried what only the owner may do (REQ-GR-031, REQ-GR-032, research R5).

    Never raised for an outsider, who gets the refusal of spec 006 (REQ-GR-033).
    """

    def __init__(self, item_kind: Literal["setup", "material"], need: Need) -> None:
        action = f"delete this {item_kind}"
        if need is Need.SHARE:
            action = f"change who this {item_kind} is shared with"
        super().__init__(403, "Forbidden", f"Only the owner can {action}.")


@dataclass(frozen=True)
class FromAccount:
    """Every item that this account owns, active or deactivated."""

    account_id: UUID


@dataclass(frozen=True)
class Unowned:
    """Every item without an owner; never a predefined material (REQ-OW-043)."""


@dataclass(frozen=True)
class SingleItem:
    """The one setup or user material with this ID."""

    item_id: UUID


OwnerSource = FromAccount | Unowned | SingleItem


OwnerState = Literal["active", "deactivated", "none", "predefined"]


@dataclass(frozen=True)
class ItemOwner:
    """One setup or material and the state of its owner, for an administrator's transfer
    (spec 013, REQ-AD-030).

    ``state`` is ``none`` for an item without an owner and ``predefined`` for a predefined
    material, which never has one (REQ-OW-043).
    """

    name: str
    owner_id: UUID | None
    state: OwnerState
