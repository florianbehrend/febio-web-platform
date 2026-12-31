"""Administration: what an administrator does in the app, and the record of it (spec 013).

Owns the operations under ``/api/v1/admin`` and the administration record. The role itself
and the temporary-password state belong to ``identity``, which owns accounts and sessions
(research R1).

Layer: between ``app`` and the feature modules. This module may call the public surfaces of
``simulation_setup``, ``materials`` and ``identity``; no module below imports it, so they stay
unaware of administration (REQ-AD-050).

Public interface (specs/013-administrator-role/contracts/module-interfaces.md):

- ``router``: the operations under ``/admin``; include it with ``identity.include_protected``.
  Every operation depends on ``identity.require_administrator`` (REQ-AD-007).
- ``record_command``: called by the server commands in ``app`` in the transaction of their
  change, so that the change is in the record with the actor "server command" (REQ-AD-065).
- the schemas of ``schemas.py``.

Everything else is in ``internal/`` (ADR-006). The record has no update or delete path
(REQ-AD-063).
"""

from febio_platform.administration.internal.record import record_command
from febio_platform.administration.router import router
from febio_platform.administration.schemas import (
    AdminAccountView,
    AdminCreateAccountRequest,
    AdminTemporaryPasswordRequest,
    OwnershipOverview,
    RecordEntryView,
    RecordPage,
    TransferCounts,
    TransferSelection,
)

__all__ = [
    "AdminAccountView",
    "AdminCreateAccountRequest",
    "AdminTemporaryPasswordRequest",
    "OwnershipOverview",
    "RecordEntryView",
    "RecordPage",
    "TransferCounts",
    "TransferSelection",
    "record_command",
    "router",
]
