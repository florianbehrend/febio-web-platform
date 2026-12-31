"""Accounts and the administrator role in the app (spec 013, user stories 1 and 2).

Every operation that changes data runs in one transaction with its entry in the
administration record (research R9) and writes one ``administration_action`` log event without
any name (REQ-AD-064). A refused action is rolled back; its ``refused`` entry is written in a
second, short transaction. An operation that finds the account already in the asked state
writes no entry and logs the outcome ``unchanged`` (REQ-AD-069).
"""

import uuid
from collections.abc import Callable, Mapping
from typing import Any, NamedTuple

import structlog
from pydantic import SecretStr
from sqlalchemy.orm import Session

from febio_platform import identity
from febio_platform.administration.internal import errors
from febio_platform.administration.internal.errors import Refused
from febio_platform.administration.internal.record import add_entry
from febio_platform.core.db import session_scope
from febio_platform.core.errors import FieldError, ProblemError
from febio_platform.identity import AccountChange, AccountRecord, CurrentAccount

log = structlog.get_logger(__name__)


class Outcome(NamedTuple):
    """What a change did: the account, the numbers for the entry and the log event, and
    whether anything changed (REQ-AD-069)."""

    account: AccountRecord
    details: Mapping[str, Any]
    changed: bool = True


Change = Callable[[Session], Outcome]


def list_accounts() -> list[AccountRecord]:
    """All accounts (REQ-AD-010). A read: no record entry and no log event (REQ-AD-068)."""
    with session_scope() as session:
        return identity.account_records(session=session)


def _log(
    actor: CurrentAccount,
    action: str,
    target_id: uuid.UUID | None,
    outcome: str,
    reason: str | None,
    details: Mapping[str, Any],
) -> None:
    """One ``administration_action`` entry: identifiers and numbers, no names (REQ-AD-064)."""
    write = log.warning if outcome == "refused" else log.info
    write(
        "administration_action",
        action=action,
        actor_account_id=str(actor.account_id),
        target_kind="account",
        target_id=str(target_id) if target_id else None,
        outcome=outcome,
        reason=reason,
        **details,
    )


def _refuse(
    actor: CurrentAccount,
    action: str,
    target_id: uuid.UUID | None,
    target_name: str | None,
    refusal: Refused,
) -> ProblemError:
    """Write the ``refused`` entry and the log event; return the answer (REQ-AD-060)."""
    with session_scope() as session:
        if target_id is not None:
            target = identity.find_account_record(target_id, session=session)
            # A request may name an account that does not exist (data-model.md, target_id).
            target_id = target.account_id if target else None
            target_name = target.display_name if target else None
        add_entry(
            session,
            actor=actor,
            action=action,
            target_kind="account",
            target_id=target_id,
            target_name=target_name,
            outcome="refused",
            reason=refusal.reason,
        )
    _log(actor, action, target_id, "refused", refusal.reason, {})
    return refusal.problem()


def _perform(
    actor: CurrentAccount,
    action: str,
    change: Change,
    *,
    target_id: uuid.UUID | None = None,
    target_name: str | None = None,
) -> AccountRecord:
    """Run ``change`` and insert its entry in one transaction (research R9)."""
    try:
        with session_scope() as session:
            try:
                account, details, changed = change(session)
            except identity.AccountIdNotFound:
                raise errors.not_found() from None
            except identity.LastAdministrator:
                raise errors.last_administrator() from None
            except identity.AccountDeactivated:
                raise errors.target_deactivated() from None
            except identity.DuplicateSignInName:
                raise errors.duplicate_sign_in_name() from None
            except identity.PasswordRuleViolation as exc:
                raise errors.password_rule(exc.message) from None
            if changed:
                add_entry(
                    session,
                    actor=actor,
                    action=action,
                    target_kind="account",
                    target_id=account.account_id,
                    target_name=account.display_name,
                    details=details,
                )
    except Refused as refusal:
        raise _refuse(actor, action, target_id, target_name, refusal) from None
    outcome = "done" if changed else "unchanged"
    _log(actor, action, account.account_id, outcome, None, details if changed else {})
    return account


def _of_change(change: AccountChange, *keys: str) -> Outcome:
    return Outcome(change.account, {key: getattr(change, key) for key in keys}, change.changed)


def _not_own_account(
    actor: CurrentAccount, action: str, account_id: uuid.UUID, detail: str
) -> None:
    """Refuse an action on the administrator's own account (REQ-AD-014)."""
    if account_id == actor.account_id:
        raise _refuse(actor, action, account_id, None, errors.own_account(detail))


def create_account(
    actor: CurrentAccount, sign_in_name: str, display_name: str, password: SecretStr
) -> AccountRecord:
    """Create an account with a temporary password (REQ-AD-011, REQ-AD-020)."""

    def change(session: Session) -> Outcome:
        account = identity.add_account(
            sign_in_name, display_name, password, session=session, temporary=True
        )
        return Outcome(account, {})

    try:
        return _perform(actor, "account_created", change, target_name=display_name)
    except identity.InvalidAccountField as exc:
        # An invalid body is no refused action: no entry and no log event (rest-api.md).
        raise ProblemError(
            422,
            "Unprocessable Content",
            "The request contains invalid fields.",
            errors=[FieldError(field=exc.field, message=exc.message)],
        ) from None


def set_temporary_password(
    actor: CurrentAccount, account_id: uuid.UUID, password: SecretStr
) -> AccountRecord:
    """Set a temporary password for another account and end its sessions (REQ-AD-012)."""
    action = "temporary_password_set"
    _not_own_account(
        actor,
        action,
        account_id,
        "You cannot set a temporary password for your own account. Change your password instead.",
    )

    def change(session: Session) -> Outcome:
        return _of_change(
            identity.set_temporary_password(account_id, password, session=session),
            "sessions_ended",
        )

    return _perform(actor, action, change, target_id=account_id)


def deactivate_account(actor: CurrentAccount, account_id: uuid.UUID) -> AccountRecord:
    """Deactivate another account; its sessions end and it loses the role (REQ-AD-013,
    REQ-AD-005)."""
    action = "account_deactivated"
    _not_own_account(actor, action, account_id, "You cannot deactivate your own account.")

    def change(session: Session) -> Outcome:
        return _of_change(
            identity.deactivate(account_id, session=session), "sessions_ended", "role_removed"
        )

    return _perform(actor, action, change, target_id=account_id)


def reactivate_account(actor: CurrentAccount, account_id: uuid.UUID) -> AccountRecord:
    """Reactivate an account; the role does not come back (REQ-AD-013, REQ-AD-005)."""

    def change(session: Session) -> Outcome:
        return _of_change(identity.reactivate(account_id, session=session))

    return _perform(actor, "account_reactivated", change, target_id=account_id)


def grant_administrator(actor: CurrentAccount, account_id: uuid.UUID) -> AccountRecord:
    """Give the administrator role to an active account (REQ-AD-003)."""

    def change(session: Session) -> Outcome:
        return _of_change(identity.grant_administrator(account_id, session=session))

    return _perform(actor, "administrator_granted", change, target_id=account_id)


def revoke_administrator(actor: CurrentAccount, account_id: uuid.UUID) -> AccountRecord:
    """Take the role back, also from the own account, unless no other administrator
    whose password is not temporary would remain (REQ-AD-003, REQ-AD-004)."""

    def change(session: Session) -> Outcome:
        return _of_change(identity.revoke_administrator(account_id, session=session))

    return _perform(actor, "administrator_revoked", change, target_id=account_id)
