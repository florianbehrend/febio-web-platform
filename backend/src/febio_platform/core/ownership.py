"""Which items an ownership transfer selects (spec 006, REQ-OW-040, research R6).

Shared by ``simulation_setup``, ``materials`` and the transfer command in ``app``, which may
not import each other's types. Imports no feature module.
"""

from dataclasses import dataclass
from uuid import UUID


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
