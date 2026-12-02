"""Account creation and administration (contracts/identity-module.md, REQ-AU-004, REQ-AU-051)."""

import unicodedata

from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from febio_platform.core.db import session_scope
from febio_platform.identity.internal.errors import DuplicateSignInName, InvalidAccountField
from febio_platform.identity.internal.models import Account
from febio_platform.identity.internal.passwords import check_password_rules, hash_password
from febio_platform.identity.schemas import AccountRecord

SIGN_IN_NAME_RULE = "The sign-in name must have 3–254 characters and no control characters."
DISPLAY_NAME_RULE = "The display name must have 1–100 characters and no control characters."


def normalise_sign_in_name(sign_in_name: str) -> str:
    """Trim and case-fold, so that names differing only in case or spaces match."""
    return sign_in_name.strip().casefold()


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
