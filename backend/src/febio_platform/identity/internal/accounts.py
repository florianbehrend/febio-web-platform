"""Account creation and administration (contracts/identity-module.md, REQ-AU-004, REQ-AU-051;
spec 013: the administrator role and temporary passwords)."""

import contextlib
import secrets
import unicodedata
import uuid
from collections.abc import Collection

import structlog
from pydantic import SecretStr
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from febio_platform.core.config import Settings
from febio_platform.core.db import session_scope
from febio_platform.identity.internal.errors import (
    AccountDeactivated,
    AccountIdNotFound,
    AccountNotFound,
    CurrentPasswordIncorrect,
    DuplicateSignInName,
    InvalidAccountField,
    LastAdministrator,
    PasswordRuleViolation,
    SamePassword,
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
from febio_platform.identity.schemas import (
    AccountChange,
    AccountOption,
    AccountRecord,
    AccountRef,
    AccountSummary,
    CurrentAccount,
)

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
        account_id=account.id,
        sign_in_name=account.sign_in_name,
        display_name=account.display_name,
        is_active=account.is_active,
        is_administrator=account.is_administrator,
        must_change_password=account.must_change_password,
        temporary_password_set_at=account.temporary_password_set_at,
        created_at=account.created_at,
        last_sign_in_at=account.last_sign_in_at,
    )


# The core functions below take the caller's session and write no log event (spec 013,
# research R9 and R11). The caller owns the transaction, so that the change and its entry in
# the administration record commit together, and writes its own log event: the account
# commands ``account_command`` (REQ-AU-063), the app ``administration_action`` (REQ-AD-064).

#: Key of the transaction-level advisory lock that makes changes of the administrator role
#: and of the active state run one after the other (research R4, REQ-AD-009). Any fixed
#: number that no other feature uses.
ADMINISTRATOR_CHANGE_LOCK = 0x0AD0_0013


def _serialise_administrator_changes(session: Session) -> None:
    """Take the advisory lock. Always **before** any row lock on an account (research R4)."""
    session.execute(select(func.pg_advisory_xact_lock(ADMINISTRATOR_CHANGE_LOCK)))


def _locked_account(session: Session, account_id: uuid.UUID) -> Account:
    """The account row, locked ``FOR NO KEY UPDATE`` (research R4).

    The weaker lock does not block the ``FOR KEY SHARE`` lock that inserting a record entry
    takes on the acting administrator's row, so two administrators who reset each other's
    passwords do not wait for each other (REQ-AD-012).
    """
    account = session.scalar(
        select(Account)
        .where(Account.id == account_id)
        .with_for_update(key_share=True)
        .execution_options(populate_existing=True)
    )
    if account is None:
        raise AccountIdNotFound
    return account


def _require_another_administrator(session: Session, account: Account) -> None:
    """Raise :class:`LastAdministrator` if ``account`` is the only administrator.

    Called with the advisory lock held. The check constraint makes every administrator an
    active account, so "administrators" are "active administrators" (research R5).
    """
    others = session.scalar(
        select(func.count())
        .select_from(Account)
        .where(Account.is_administrator.is_(True), Account.id != account.id)
    )
    if not others:
        raise LastAdministrator


def account_by_sign_in_name(sign_in_name: str, *, session: Session) -> AccountRecord:
    """The account with this sign-in name, normalised as for sign-in (REQ-AU-004).

    Raises ``AccountNotFound``. Takes no lock: the core functions lock by account id.
    """
    name = normalise_sign_in_name(sign_in_name)
    account = session.scalar(select(Account).where(Account.sign_in_name == name))
    if account is None:
        raise AccountNotFound(name)
    return to_record(account)


def find_account_record(account_id: uuid.UUID, *, session: Session) -> AccountRecord | None:
    """The account with this id, or ``None``; without a lock."""
    account = session.scalar(
        select(Account).where(Account.id == account_id).execution_options(populate_existing=True)
    )
    return to_record(account) if account is not None else None


def account_records(*, session: Session) -> list[AccountRecord]:
    """All accounts ordered by sign-in name, without password data (REQ-AU-054, REQ-AD-010)."""
    accounts = session.scalars(select(Account).order_by(Account.sign_in_name)).all()
    return [to_record(account) for account in accounts]


def add_account(
    sign_in_name: str,
    display_name: str,
    password: SecretStr,
    *,
    session: Session,
    temporary: bool = False,
) -> AccountRecord:
    """Create an active account that is not an administrator (REQ-AU-051, REQ-AD-001).

    The password is stored only as an Argon2id hash. With ``temporary`` the account must
    change it at the first sign-in (REQ-AD-020). Raises ``InvalidAccountField``,
    ``PasswordRuleViolation`` or ``DuplicateSignInName``; the session stays usable.
    """
    name = _validated_sign_in_name(sign_in_name)
    display = _validated_display_name(display_name)
    check_password_rules(password, name)
    password_hash = hash_password(password)
    if session.scalar(select(Account.id).where(Account.sign_in_name == name)) is not None:
        raise DuplicateSignInName(name)
    now = utc_now()
    account = Account(
        sign_in_name=name,
        display_name=display,
        password_hash=password_hash,
        must_change_password=temporary,
        temporary_password_set_at=now if temporary else None,
    )
    try:
        # A savepoint, so that a concurrent creation of the same name does not end the
        # caller's transaction, which still writes the "refused" entry.
        with session.begin_nested():
            session.add(account)
            session.flush()
    except IntegrityError as exc:
        if "uq_account_sign_in_name" in str(exc.orig):
            raise DuplicateSignInName(name) from None
        raise InvalidAccountField("sign_in_name", SIGN_IN_NAME_RULE) from None
    session.refresh(account)
    return to_record(account)


def _set_password(
    account_id: uuid.UUID, password: SecretStr, *, session: Session, temporary: bool
) -> AccountChange:
    # Sign-in names never change, so the rules can be checked and the hash computed before
    # the row is locked.
    name = session.scalar(select(Account.sign_in_name).where(Account.id == account_id))
    if name is None:
        raise AccountIdNotFound
    check_password_rules(password, name)
    password_hash = hash_password(password)
    account = _locked_account(session, account_id)
    now = utc_now()
    account.password_hash = password_hash
    account.password_changed_at = now
    account.updated_at = now
    account.must_change_password = temporary
    account.temporary_password_set_at = now if temporary else None
    ended = end_all_sessions(session, account.id, "password_set")
    session.flush()
    return AccountChange(account=to_record(account), sessions_ended=ended)


def set_temporary_password(
    account_id: uuid.UUID, password: SecretStr, *, session: Session
) -> AccountChange:
    """Set a password the account must change, and end all its sessions (REQ-AD-012,
    REQ-AD-020). Raises ``AccountIdNotFound`` or ``PasswordRuleViolation``."""
    return _set_password(account_id, password, session=session, temporary=True)


def set_permanent_password(
    account_id: uuid.UUID, password: SecretStr, *, session: Session
) -> AccountChange:
    """Replace the password, end all sessions and clear "must change password" (REQ-AU-024,
    REQ-AU-050, REQ-AD-024). The way back in when no administrator can sign in."""
    return _set_password(account_id, password, session=session, temporary=False)


def deactivate(account_id: uuid.UUID, *, session: Session) -> AccountChange:
    """Refuse further sign-ins, end all sessions and take the administrator role away
    (REQ-AU-024, REQ-AD-005). Raises ``LastAdministrator`` (REQ-AD-004). ``changed`` is False
    for an account that already is deactivated (REQ-AD-069)."""
    _serialise_administrator_changes(session)
    account = _locked_account(session, account_id)
    if not account.is_active:
        # Its sessions ended and its role went with the deactivation (REQ-AD-069).
        return AccountChange(account=to_record(account), changed=False)
    role_removed = account.is_administrator
    if role_removed:
        _require_another_administrator(session, account)
    account.is_administrator = False
    account.is_active = False
    account.updated_at = utc_now()
    ended = end_all_sessions(session, account.id, "account_deactivated")
    session.flush()
    return AccountChange(
        account=to_record(account), sessions_ended=ended, role_removed=role_removed
    )


def reactivate(account_id: uuid.UUID, *, session: Session) -> AccountChange:
    """Allow sign-in again. Sessions ended by the deactivation stay ended (REQ-AU-050) and
    the administrator role does not come back (REQ-AD-005). ``changed`` is False for an
    account that already is active (REQ-AD-069)."""
    _serialise_administrator_changes(session)
    account = _locked_account(session, account_id)
    if account.is_active:
        return AccountChange(account=to_record(account), changed=False)
    account.is_active = True
    account.updated_at = utc_now()
    session.flush()
    return AccountChange(account=to_record(account))


def grant_administrator(account_id: uuid.UUID, *, session: Session) -> AccountChange:
    """Make an active account an administrator (REQ-AD-002, REQ-AD-003).

    Raises ``AccountIdNotFound`` or ``AccountDeactivated``. ``changed`` is False for an
    account that already is an administrator (REQ-AD-069).
    """
    _serialise_administrator_changes(session)
    account = _locked_account(session, account_id)
    if not account.is_active:
        raise AccountDeactivated
    if account.is_administrator:
        return AccountChange(account=to_record(account), changed=False)
    account.is_administrator = True
    account.updated_at = utc_now()
    session.flush()
    return AccountChange(account=to_record(account))


def revoke_administrator(account_id: uuid.UUID, *, session: Session) -> AccountChange:
    """Take the administrator role back (REQ-AD-003). Raises ``LastAdministrator`` when no
    administrator would remain (REQ-AD-004). ``changed`` is False for an account that is no
    administrator (REQ-AD-069)."""
    _serialise_administrator_changes(session)
    account = _locked_account(session, account_id)
    if not account.is_administrator:
        return AccountChange(account=to_record(account), changed=False)
    _require_another_administrator(session, account)
    account.is_administrator = False
    account.updated_at = utc_now()
    session.flush()
    return AccountChange(account=to_record(account))


def display_names(
    account_ids: Collection[uuid.UUID], *, session: Session | None = None
) -> dict[uuid.UUID, str]:
    """Display names of the given accounts, active or not; unknown IDs are absent.

    One query, so a list of items can show every owner (spec 006, REQ-OW-013). A caller that
    holds a row lock passes its ``session``, so that it does not wait for a second connection.
    """
    ids = set(account_ids)
    if not ids:
        return {}
    query = select(Account.id, Account.display_name).where(Account.id.in_(ids))
    with contextlib.nullcontext(session) if session is not None else session_scope() as db:
        return {account_id: name for account_id, name in db.execute(query)}


def account_summaries(account_ids: Collection[uuid.UUID]) -> dict[uuid.UUID, AccountSummary]:
    """Display name and active state of the given accounts; unknown IDs are absent.

    One query, so a list of items can show every owner and whether the owner is active
    (REQ-OW-013, REQ-AD-036).
    """
    ids = set(account_ids)
    if not ids:
        return {}
    with session_scope() as db:
        rows = db.execute(
            select(Account.id, Account.display_name, Account.is_active).where(Account.id.in_(ids))
        )
        return {
            account_id: AccountSummary(display_name=name, is_active=active)
            for account_id, name, active in rows
        }


def active_accounts() -> list[AccountOption]:
    """Every active account by display name, to choose members of a group (REQ-GR-011)."""
    with session_scope() as db:
        rows = db.execute(
            select(Account.id, Account.display_name)
            .where(Account.is_active.is_(True))
            .order_by(func.lower(Account.display_name), Account.id)
        )
        return [AccountOption(id=account_id, display_name=name) for account_id, name in rows]


def account_active_state(
    *, session: Session, account_id: uuid.UUID, lock: bool = True
) -> bool | None:
    """Whether the account is active, or ``None`` when it does not exist; read with a shared
    row lock unless ``lock`` is False (spec 013, research R4).

    For an administrator's transfer: called in the transfer's transaction for the owner of the
    items, the source account and the target. A deactivation or reactivation of the account
    then waits until the transfer has committed, so the state still holds at that moment
    (REQ-AD-030, REQ-AD-032). The preview reads without the lock (REQ-AD-068).
    """
    statement = select(Account.is_active).where(Account.id == account_id)
    if lock:
        statement = statement.with_for_update(read=True)
    return session.execute(statement).scalar_one_or_none()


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
    transfer sees it. The same lock as :func:`account_active_state`, so the command and the
    administrator's transfer guard the target the same way.
    """
    return bool(account_active_state(session=session, account_id=account_id))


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
    # Only for a password set by an administrator: the user must choose their own, so the
    # temporary one is not accepted again (REQ-AD-022). The current password has just been
    # verified, so "equal to it" is "equal to the stored one". REQ-AU-028 stays as it is for
    # every other account.
    if account.must_change_password and secrets.compare_digest(
        new_password.get_secret_value().encode(), current_password.get_secret_value().encode()
    ):
        attempt.warning("password_change_attempt", outcome="same_as_temporary")
        raise SamePassword
    now = utc_now()
    account.password_hash = hash_password(new_password)
    account.password_changed_at = now
    account.updated_at = now
    account.must_change_password = False
    account.temporary_password_set_at = None
    ended = end_all_sessions(
        db, account.id, "password_changed", except_session_id=current.session_id
    )
    attempt.info("password_change_attempt", outcome="changed", sessions_ended=ended)
    return ended
