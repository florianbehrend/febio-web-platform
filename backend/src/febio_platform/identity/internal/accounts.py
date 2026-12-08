"""Account creation and administration (contracts/identity-module.md, REQ-AU-004, REQ-AU-051)."""

import unicodedata
import uuid
from collections.abc import Collection, Iterator
from contextlib import contextmanager

import structlog
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from febio_platform.core.config import Settings
from febio_platform.core.db import session_scope
from febio_platform.identity.internal.errors import (
    AccountNotFound,
    CurrentPasswordIncorrect,
    DuplicateSignInName,
    InvalidAccountField,
    PasswordRuleViolation,
)
from febio_platform.identity.internal.models import Account
from febio_platform.identity.internal.names import normalise_sign_in_name
from febio_platform.identity.internal.passwords import (
    check_password_rules,
    hash_password,
    verify_password,
)
from febio_platform.identity.internal.rate_limit import (
    RateLimited,
    check_limits,
    name_key,
    record_failure,
)
from febio_platform.identity.internal.sessions import end_all_sessions, utc_now
from febio_platform.identity.schemas import AccountRecord, AccountRef, CurrentAccount

log = structlog.get_logger(__name__)

SIGN_IN_NAME_RULE = "The sign-in name must have 3–254 characters and no control characters."
DISPLAY_NAME_RULE = "The display name must have 1–100 characters and no control characters."


def _has_control_characters(value: str) -> bool:
    return any(unicodedata.category(ch) == "Cc" for ch in value)


def _validated_sign_in_name(sign_in_name: str) -> str:
    name = normalise_sign_in_name(sign_in_name)
    if not 3 <= len(name) <= 254 or _has_control_characters(name):
        raise InvalidAccountField("sign_in_name", SIGN_IN_NAME_RULE)
    return name


def _validated_display_name(display_name: str) -> str:
    name = display_name.strip()
    if not 1 <= len(name) <= 100 or _has_control_characters(name):
        raise InvalidAccountField("display_name", DISPLAY_NAME_RULE)
    return name


def to_record(account: Account) -> AccountRecord:
    return AccountRecord(
        sign_in_name=account.sign_in_name,
        display_name=account.display_name,
        is_active=account.is_active,
        created_at=account.created_at,
        last_sign_in_at=account.last_sign_in_at,
    )


#: ``account_command`` outcomes of the errors the account functions raise.
_OUTCOMES: dict[type[Exception], str] = {
    DuplicateSignInName: "duplicate",
    AccountNotFound: "not_found",
    PasswordRuleViolation: "rule_violation",
    InvalidAccountField: "invalid_field",
}


@contextmanager
def _account_command(action: str) -> Iterator[dict[str, object]]:
    """Log one ``account_command`` entry when the block ends (REQ-AU-063).

    The block adds ``account_id`` and ``sessions_ended`` to the yielded fields once known.
    """
    fields: dict[str, object] = {}
    try:
        yield fields
    except tuple(_OUTCOMES) as exc:
        log.warning("account_command", action=action, outcome=_OUTCOMES[type(exc)], **fields)
        raise
    log.info("account_command", action=action, outcome="ok", **fields)


def create_account(sign_in_name: str, display_name: str, password: SecretStr) -> AccountRecord:
    """Create an active account (REQ-AU-051). The password is stored only as an Argon2id hash."""
    with _account_command("create") as fields:
        name = _validated_sign_in_name(sign_in_name)
        display = _validated_display_name(display_name)
        check_password_rules(password, name)
        password_hash = hash_password(password)
        try:
            with session_scope() as db:
                if db.scalar(select(Account.id).where(Account.sign_in_name == name)) is not None:
                    raise DuplicateSignInName(name)
                account = Account(
                    sign_in_name=name, display_name=display, password_hash=password_hash
                )
                db.add(account)
                db.flush()
                db.refresh(account)
                fields["account_id"] = str(account.id)
                record = to_record(account)
        except IntegrityError as exc:
            if "uq_account_sign_in_name" in str(exc.orig):
                raise DuplicateSignInName(name) from None
            raise InvalidAccountField("sign_in_name", SIGN_IN_NAME_RULE) from None
    return record


def _account_by_name(db: Session, sign_in_name: str, fields: dict[str, object]) -> Account:
    name = normalise_sign_in_name(sign_in_name)
    account = db.scalar(select(Account).where(Account.sign_in_name == name).with_for_update())
    if account is None:
        raise AccountNotFound(name)
    fields["account_id"] = str(account.id)
    return account


def set_password(sign_in_name: str, password: SecretStr) -> int:
    """Replace an account's password and end all its sessions (REQ-AU-024, REQ-AU-050).

    Returns the number of sessions ended.
    """
    with _account_command("set_password") as fields:
        name = normalise_sign_in_name(sign_in_name)
        check_password_rules(password, name)
        password_hash = hash_password(password)
        with session_scope() as db:
            account = _account_by_name(db, name, fields)
            now = utc_now()
            account.password_hash = password_hash
            account.password_changed_at = now
            account.updated_at = now
            ended = fields["sessions_ended"] = end_all_sessions(db, account.id, "password_set")
    return ended


def deactivate_account(sign_in_name: str) -> int:
    """Refuse further sign-ins and end all sessions, in one transaction (REQ-AU-024).

    Returns the number of sessions ended.
    """
    with _account_command("deactivate") as fields, session_scope() as db:
        account = _account_by_name(db, sign_in_name, fields)
        account.is_active = False
        account.updated_at = utc_now()
        ended = fields["sessions_ended"] = end_all_sessions(db, account.id, "account_deactivated")
    return ended


def reactivate_account(sign_in_name: str) -> None:
    """Allow sign-in again; sessions ended by the deactivation stay ended (REQ-AU-050)."""
    with _account_command("reactivate") as fields, session_scope() as db:
        account = _account_by_name(db, sign_in_name, fields)
        account.is_active = True
        account.updated_at = utc_now()


def display_names(account_ids: Collection[uuid.UUID]) -> dict[uuid.UUID, str]:
    """Display names of the given accounts, active or not; unknown IDs are absent.

    One query, so a list of items can show every owner (spec 006, REQ-OW-013).
    """
    ids = set(account_ids)
    if not ids:
        return {}
    with session_scope() as db:
        rows = db.execute(select(Account.id, Account.display_name).where(Account.id.in_(ids)))
        return {account_id: name for account_id, name in rows}


def find_account(sign_in_name: str) -> AccountRef:
    """The account with this sign-in name, normalised as for sign-in (REQ-OW-042).

    Raises ``AccountNotFound``.
    """
    name = normalise_sign_in_name(sign_in_name)
    with session_scope() as db:
        row = db.execute(
            select(Account.id, Account.is_active).where(Account.sign_in_name == name)
        ).first()
    if row is None:
        raise AccountNotFound(name)
    return AccountRef(account_id=row.id, is_active=row.is_active)


def account_is_active(*, session: Session, account_id: uuid.UUID) -> bool:
    """Whether the account exists and is active, read with a shared row lock (REQ-OW-042).

    For the ownership transfer: called in the transfer's transaction, so the account cannot
    be deactivated until the transfer has committed; a deactivation waits, or wins and the
    transfer sees it.
    """
    active = session.execute(
        select(Account.is_active).where(Account.id == account_id).with_for_update(read=True)
    ).scalar_one_or_none()
    return bool(active)


def list_accounts() -> list[AccountRecord]:
    """All accounts ordered by sign-in name, without password data (REQ-AU-054)."""
    with _account_command("list"), session_scope() as db:
        accounts = db.scalars(select(Account).order_by(Account.sign_in_name)).all()
        return [to_record(account) for account in accounts]


def change_password(
    db: Session,
    current: CurrentAccount,
    current_password: SecretStr,
    new_password: SecretStr,
    client_address: str,
    settings: Settings,
) -> int:
    """Replace the signed-in user's password and end their other sessions (REQ-AU-028).

    A wrong current password raises :class:`CurrentPasswordIncorrect`, changes nothing and
    counts as a failed sign-in of the account (REQ-AU-029); a limited account or address raises
    :class:`RateLimited`. Returns the number of other sessions ended.
    """
    attempt = log.bind(account_id=str(current.account_id))
    account = db.get(Account, current.account_id)
    if account is None:
        raise CurrentPasswordIncorrect
    key = name_key(account.sign_in_name)
    try:
        check_limits(db, key, client_address, settings)
    except RateLimited:
        attempt.warning("password_change_attempt", outcome="rate_limited")
        raise
    if not verify_password(account.password_hash, current_password):
        record_failure(db, key, client_address, settings)
        attempt.warning("password_change_attempt", outcome="wrong_current_password")
        raise CurrentPasswordIncorrect
    try:
        check_password_rules(new_password, account.sign_in_name)
    except PasswordRuleViolation as exc:
        attempt.warning("password_change_attempt", outcome="rule_violation", rule_id=exc.rule_id)
        raise
    now = utc_now()
    account.password_hash = hash_password(new_password)
    account.password_changed_at = now
    account.updated_at = now
    ended = end_all_sessions(
        db, account.id, "password_changed", except_session_id=current.session_id
    )
    attempt.info("password_change_attempt", outcome="changed", sessions_ended=ended)
    return ended
