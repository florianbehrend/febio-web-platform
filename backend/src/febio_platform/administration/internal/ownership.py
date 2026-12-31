"""Ownership transfers by an administrator in the app (spec 013, user story 3).

An administrator moves only items whose owner is deactivated or missing (REQ-AD-030), and
never to their own account (REQ-AD-035). The transfer itself is the one of spec 006
(``transfer_setups``, ``transfer_materials``); it runs in one transaction with its entry in
the administration record (research R9), so every chosen item moves or none (REQ-AD-034).

Every account the transfer depends on (the target, the source account, the owner of one item)
is read with a shared row lock. A deactivation or reactivation of one of them waits until the
transfer has committed, so "the owner is deactivated" still holds at that moment (research R4).
"""

import uuid
from dataclasses import dataclass
from typing import Any

import structlog
from sqlalchemy.orm import Session

from febio_platform import identity, materials, simulation_setup
from febio_platform.administration.internal import errors
from febio_platform.administration.internal.errors import Refused
from febio_platform.administration.internal.record import add_entry
from febio_platform.administration.schemas import (
    AccountSource,
    DeactivatedOwner,
    ItemSource,
    OwnershipOverview,
    TransferCounts,
    TransferSelection,
)
from febio_platform.core.db import session_scope
from febio_platform.core.errors import ProblemError
from febio_platform.core.ownership import FromAccount, ItemOwner, OwnerSource, SingleItem, Unowned
from febio_platform.identity import CurrentAccount

log = structlog.get_logger(__name__)

ACTION = "ownership_transferred"


@dataclass(frozen=True)
class _Plan:
    """A transfer that the rules allow: what moves, and the names for the record."""

    source: OwnerSource
    with_setups: bool
    with_materials: bool
    target_kind: str
    target_id: uuid.UUID | None
    target_name: str | None
    from_name: str | None
    to_name: str


def overview() -> OwnershipOverview:
    """The deactivated accounts that own items, and the items without an owner (REQ-AD-033).

    A read: no record entry and no log event (REQ-AD-068).
    """
    with session_scope() as session:
        setups = simulation_setup.setup_owner_counts(session=session)
        user_materials = materials.material_owner_counts(session=session)
        accounts = identity.account_records(session=session)
    owners = [
        DeactivatedOwner(
            account_id=account.account_id,
            display_name=account.display_name,
            setups=setups.get(account.account_id, 0),
            materials=user_materials.get(account.account_id, 0),
        )
        for account in accounts
        if not account.is_active
        and (account.account_id in setups or account.account_id in user_materials)
    ]
    owners.sort(key=lambda owner: (owner.display_name.casefold(), str(owner.account_id)))
    return OwnershipOverview(
        deactivated_owners=owners,
        without_owner=TransferCounts(
            setups=setups.get(None, 0), materials=user_materials.get(None, 0)
        ),
    )


def _display_name(session: Session, account_id: uuid.UUID | None) -> str | None:
    account = identity.find_account_record(account_id, session=session) if account_id else None
    return account.display_name if account else None


def _item_owner(session: Session, source: ItemSource, *, lock: bool) -> ItemOwner | None:
    if source.item_kind == "setup":
        return simulation_setup.setup_owner_state(
            session=session, setup_id=source.item_id, lock=lock
        )
    return materials.material_owner_state(session=session, material_id=source.item_id, lock=lock)


def _plan(
    session: Session, actor: CurrentAccount, selection: TransferSelection, *, lock: bool
) -> _Plan:
    """Check the selection in the caller's transaction; raise :class:`Refused` otherwise.

    The same checks for the preview and the transfer (rest-api.md). The target first, then the
    source, so that a transfer to the own account is refused whatever is selected. Only the
    transfer locks (``lock``): its checks must hold until it commits. The preview changes
    nothing and holds up nothing (REQ-AD-068).
    """
    if selection.to_account_id == actor.account_id:
        raise errors.own_account("You cannot transfer items to your own account.")
    target_active = identity.account_active_state(
        session=session, account_id=selection.to_account_id, lock=lock
    )
    if target_active is None:
        raise errors.not_found()
    if not target_active:
        raise errors.new_owner_deactivated()
    to_name = _display_name(session, selection.to_account_id) or ""

    source = selection.source
    if isinstance(source, ItemSource):
        item = _item_owner(session, source, lock=lock)
        if item is None:
            raise errors.item_not_found()
        if item.state == "predefined":
            raise errors.predefined_material(item.name)
        if item.state == "active":
            raise errors.owner_active(
                "The owner of this item is active. Only the owner can give it to someone else."
            )
        return _Plan(
            source=SingleItem(source.item_id),
            with_setups=source.item_kind == "setup",
            with_materials=source.item_kind == "material",
            target_kind=source.item_kind,
            target_id=source.item_id,
            target_name=item.name,
            from_name=_display_name(session, item.owner_id),
            to_name=to_name,
        )
    with_setups, with_materials = selection.only != "materials", selection.only != "setups"
    if isinstance(source, AccountSource):
        source_active = identity.account_active_state(
            session=session, account_id=source.account_id, lock=lock
        )
        if source_active is None:
            raise errors.source_not_found()
        if source_active:
            raise errors.owner_active(
                "This account is active. Only the items of a deactivated account can be "
                "transferred."
            )
        from_name = _display_name(session, source.account_id)
        return _Plan(
            source=FromAccount(source.account_id),
            with_setups=with_setups,
            with_materials=with_materials,
            target_kind="items",
            target_id=None,
            target_name=from_name,
            from_name=from_name,
            to_name=to_name,
        )
    return _Plan(
        source=Unowned(),
        with_setups=with_setups,
        with_materials=with_materials,
        target_kind="items",
        target_id=None,
        target_name=None,
        from_name=None,
        to_name=to_name,
    )


def preview(actor: CurrentAccount, selection: TransferSelection) -> TransferCounts:
    """How many setups and materials the transfer would move (REQ-AD-031).

    Changes nothing and writes nothing, also when it is refused (REQ-AD-068).
    """
    try:
        with session_scope() as session:
            plan = _plan(session, actor, selection, lock=False)
            return TransferCounts(
                setups=simulation_setup.count_setups(session=session, source=plan.source)
                if plan.with_setups
                else 0,
                materials=materials.count_materials(session=session, source=plan.source)
                if plan.with_materials
                else 0,
            )
    except Refused as refusal:
        raise refusal.problem() from None


def _log(
    actor: CurrentAccount,
    selection: TransferSelection,
    target_kind: str,
    target_id: uuid.UUID | None,
    outcome: str,
    reason: str | None,
    counts: TransferCounts,
) -> None:
    """One ``administration_action`` entry: identifiers and numbers, no names (REQ-AD-064).

    Both accounts are named by their IDs, as the command's ``ownership_transferred`` does
    (configuration-and-logs.md).
    """
    accounts: dict[str, str] = {"to_account_id": str(selection.to_account_id)}
    if isinstance(selection.source, AccountSource):
        accounts["source_account_id"] = str(selection.source.account_id)
    write = log.warning if outcome == "refused" else log.info
    write(
        "administration_action",
        action=ACTION,
        actor_account_id=str(actor.account_id),
        target_kind=target_kind,
        target_id=str(target_id) if target_id else None,
        outcome=outcome,
        reason=reason,
        source=selection.source.kind,
        setups=counts.setups,
        materials=counts.materials,
        **accounts,
    )


def _refuse(actor: CurrentAccount, selection: TransferSelection, refusal: Refused) -> ProblemError:
    """Write the ``refused`` entry and the log event; return the answer (REQ-AD-060)."""
    source = selection.source
    target_kind, target_id, target_name = "items", None, None
    with session_scope() as session:
        if isinstance(source, ItemSource):
            # A request may name an item that does not exist (data-model.md, target_id).
            # Only the name for the entry: no lock (REQ-AD-068).
            item = _item_owner(session, source, lock=False)
            target_kind = source.item_kind
            target_id = source.item_id if item else None
            target_name = item.name if item else None
        elif isinstance(source, AccountSource):
            target_name = _display_name(session, source.account_id)
        add_entry(
            session,
            actor=actor,
            action=ACTION,
            target_kind=target_kind,
            target_id=target_id,
            target_name=target_name,
            details={"source": source.kind},
            outcome="refused",
            reason=refusal.reason,
        )
    none = TransferCounts(setups=0, materials=0)
    _log(actor, selection, target_kind, target_id, "refused", refusal.reason, none)
    return refusal.problem()


def transfer(actor: CurrentAccount, selection: TransferSelection) -> TransferCounts:
    """Give the selected items the new owner, all or none, and record it (REQ-AD-030,
    REQ-AD-034). Returns how many setups and materials moved (REQ-AD-031). A transfer that
    moves nothing writes no entry and logs ``unchanged`` (REQ-AD-069)."""
    try:
        with session_scope() as session:
            plan = _plan(session, actor, selection, lock=True)
            moved_setups = moved_materials = 0
            if plan.with_setups:
                moved_setups = simulation_setup.transfer_setups(
                    session=session,
                    to=selection.to_account_id,
                    source=plan.source,
                    actor=actor.account_id,
                )
            if plan.with_materials:
                try:
                    moved_materials = materials.transfer_materials(
                        session=session,
                        to=selection.to_account_id,
                        source=plan.source,
                        actor=actor.account_id,
                    )
                except materials.MaterialReadOnly:  # checked in _plan; kept as a guard
                    raise errors.predefined_material(plan.target_name or "") from None
            counts = TransferCounts(setups=moved_setups, materials=moved_materials)
            moved = counts.setups + counts.materials > 0
            if moved:
                details: dict[str, Any] = {
                    "source": selection.source.kind,
                    "from_name": plan.from_name,
                    "to_name": plan.to_name,
                    "setups": counts.setups,
                    "materials": counts.materials,
                }
                add_entry(
                    session,
                    actor=actor,
                    action=ACTION,
                    target_kind=plan.target_kind,
                    target_id=plan.target_id,
                    target_name=plan.target_name,
                    details=details,
                )
    except Refused as refusal:
        raise _refuse(actor, selection, refusal) from None
    outcome = "done" if moved else "unchanged"
    _log(actor, selection, plan.target_kind, plan.target_id, outcome, None, counts)
    return counts
