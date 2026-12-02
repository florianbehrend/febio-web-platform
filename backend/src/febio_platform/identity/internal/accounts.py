"""Account creation and administration (contracts/identity-module.md, REQ-AU-004, REQ-AU-051)."""

import unicodedata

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
)
from febio_platform.identity.internal.models import Account
from febio_platform.identity.internal.names import normalise_sign_in_name
from febio_platform.identity.internal.passwords import (
    check_password_rules,
    hash_password,
    verify_password,
)
from febio_platform.identity.internal.rate_limit import check_limits, name_key, record_failure
from febio_platform.identity.internal.sessions import end_all_sessions, utc_now
from febio_platform.identity.schemas import AccountRecord, CurrentAccount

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


def create_account(sign_in_name: str, display_name: str, password: SecretStr) -> AccountRecord:
    """Create an active account (REQ-AU-051). The password is stored only as an Argon2id hash."""
    name = _validated_sign_in_name(sign_in_name)
    display = _validated_display_name(display_name)
    check_password_rules(password, name)
    password_hash = hash_password(password)
    try:
        with session_scope() as db:
            if db.scalar(select(Account.id).where(Account.sign_in_name == name)) is not None:
                raise DuplicateSignInName(name)
            account = Account(sign_in_name=name, display_name=display, password_hash=password_hash)
            db.add(account)
            db.flush()
            db.refresh(account)
            return to_record(account)
    except IntegrityError as exc:
        if "uq_account_sign_in_name" in str(exc.orig):
            raise DuplicateSignInName(name) from None
        raise InvalidAccountField("sign_in_name", SIGN_IN_NAME_RULE) from None


def _account_by_name(db: Session, sign_in_name: str) -> Account:
    name = normalise_sign_in_name(sign_in_name)
    account = db.scalar(select(Account).where(Account.sign_in_name == name).with_for_update())
    if account is None:
        raise AccountNotFound(name)
    return account


def set_password(sign_in_name: str, password: SecretStr) -> int:
    """Replace an account's password and end all its sessions (REQ-AU-024, REQ-AU-050).

    Returns the number of sessions ended.
    """
    name = normalise_sign_in_name(sign_in_name)
    check_password_rules(password, name)
    password_hash = hash_password(password)
    with session_scope() as db:
        account = _account_by_name(db, name)
        now = utc_now()
        account.password_hash = password_hash
        account.password_changed_at = now
        account.updated_at = now
        return end_all_sessions(db, account.id, "password_set")


def deactivate_account(sign_in_name: str) -> int:
    """Refuse further sign-ins and end all sessions, in one transaction (REQ-AU-024).

    Returns the number of sessions ended.
    """
    with session_scope() as db:
        account = _account_by_name(db, sign_in_name)
        account.is_active = False
        account.updated_at = utc_now()
        return end_all_sessions(db, account.id, "account_deactivated")


def reactivate_account(sign_in_name: str) -> None:
    """Allow sign-in again; sessions ended by the deactivation stay ended (REQ-AU-050)."""
    with session_scope() as db:
        account = _account_by_name(db, sign_in_name)
        account.is_active = True
        account.updated_at = utc_now()


def list_accounts() -> list[AccountRecord]:
    """All accounts ordered by sign-in name, without password data (REQ-AU-054)."""
    with session_scope() as db:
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
    account = db.get(Account, current.account_id)
    if account is None:
        raise CurrentPasswordIncorrect
    key = name_key(account.sign_in_name)
    check_limits(db, key, client_address, settings)
    if not verify_password(account.password_hash, current_password):
        record_failure(db, key, client_address, settings)
        raise CurrentPasswordIncorrect
    check_password_rules(new_password, account.sign_in_name)
    now = utc_now()
    account.password_hash = hash_password(new_password)
    account.password_changed_at = now
    account.updated_at = now
    return end_all_sessions(
        db, account.id, "password_changed", except_session_id=current.session_id
    )
