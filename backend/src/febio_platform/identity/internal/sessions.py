"""Create, validate and end sessions (data-model.md state machine, research R7)."""

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from uuid import UUID

import structlog
from pydantic import SecretStr
from sqlalchemy import Row, func, select, update
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from febio_platform.core.config import Settings
from febio_platform.identity.internal.errors import ServiceUnavailable, SignInFailed
from febio_platform.identity.internal.models import Account, UserSession
from febio_platform.identity.internal.names import normalise_sign_in_name
from febio_platform.identity.internal.passwords import (
    hash_password,
    needs_rehash,
    verify_dummy,
    verify_password,
)
from febio_platform.identity.internal.rate_limit import (
    RateLimited,
    check_limits,
    name_key,
    record_failure,
)
from febio_platform.identity.internal.tokens import hash_secret, new_secret
from febio_platform.identity.schemas import AccountView, CurrentAccount, SessionView

log = structlog.get_logger(__name__)


def utc_now() -> datetime:
    return datetime.now(UTC)


def log_sign_in_attempt(
    outcome: str, account_id: UUID | None, client_address: str, **fields: str
) -> None:
    """One ``sign_in_attempt`` entry (REQ-AU-060). Never the name, so an unknown name or a
    password typed into the name field stays out of the logs (REQ-AU-061)."""
    write = log.info if outcome == "succeeded" else log.warning
    write(
        "sign_in_attempt",
        outcome=outcome,
        account_id=str(account_id) if account_id else None,
        account_known=account_id is not None,
        client_address=client_address,
        **fields,
    )


def find_account(db: Session, normalised_name: str) -> Account | None:
    return db.scalar(select(Account).where(Account.sign_in_name == normalised_name))


def sign_in(
    db: Session, sign_in_name: str, password: SecretStr, client_address: str, settings: Settings
) -> tuple[str, SessionView]:
    """Check the credentials and start a session; return the secret and the session view.

    A limited name or address raises :class:`RateLimited` before any lookup (REQ-AU-040..042).
    Otherwise exactly one password verification runs whatever the outcome, against the dummy
    hash for an unknown name (REQ-AU-003). Every refusal raises the same :class:`SignInFailed`
    (REQ-AU-002); database errors raise :class:`ServiceUnavailable` (REQ-AU-006).
    """
    name = normalise_sign_in_name(sign_in_name)
    key = name_key(name)
    try:
        try:
            check_limits(db, key, client_address, settings)
        except RateLimited as exc:
            known = find_account(db, name)
            log_sign_in_attempt(
                "rate_limited", known.id if known else None, client_address, limit=exc.limit
            )
            raise
        account = find_account(db, name)
        if account is None:
            verify_dummy(password)
            accepted = False
        else:
            accepted = (
                verify_password(account.password_hash, password)
                and account.is_active
                # Checked after the verification, so that the timing does not differ and
                # the answer does not say that the password was right (research R8).
                and not temporary_password_expired(account, settings)
            )
        if account is None or not accepted:
            account_id = account.id if account else None
            record_failure(db, key, client_address, settings)
            log_sign_in_attempt("failed", account_id, client_address)
            raise SignInFailed
        secret, session = create_session(db, account.id, settings)
        account.last_sign_in_at = session.created_at
        if needs_rehash(account.password_hash):
            account.password_hash = hash_password(password)
        db.flush()
    except OperationalError as exc:
        raise ServiceUnavailable from exc
    log_sign_in_attempt("succeeded", account.id, client_address, session_id=str(session.id))
    view = SessionView(
        account=AccountView(sign_in_name=account.sign_in_name, display_name=account.display_name),
        expires_at=session.expires_at,
        idle_timeout_seconds=settings.session_idle_timeout_seconds,
        is_administrator=account.is_administrator,
        must_change_password=account.must_change_password,
    )
    return secret, view


def temporary_password_expires_at(
    temporary_password_set_at: datetime | None, settings: Settings
) -> datetime | None:
    """When a temporary password stops signing in; ``None`` without one (REQ-AD-023)."""
    if temporary_password_set_at is None:
        return None
    return temporary_password_set_at + timedelta(days=settings.temporary_password_valid_days)


def temporary_password_expired(account: Account, settings: Settings) -> bool:
    """Whether the account's password is a temporary one past its period (REQ-AD-023)."""
    expires_at = temporary_password_expires_at(account.temporary_password_set_at, settings)
    return account.must_change_password and expires_at is not None and utc_now() >= expires_at


def create_session(db: Session, account_id: UUID, settings: Settings) -> tuple[str, UserSession]:
    """Start a session; return the secret (for the cookie only) and the stored row."""
    secret = new_secret()
    now = utc_now()
    session = UserSession(
        account_id=account_id,
        token_hash=hash_secret(secret),
        created_at=now,
        last_seen_at=now,
        expires_at=now + timedelta(seconds=settings.session_max_lifetime_seconds),
    )
    db.add(session)
    db.flush()
    return secret, session


#: ``last_seen_at`` is written only when older than this, so most requests do not write.
LAST_SEEN_RESOLUTION = timedelta(seconds=60)


def find_valid_session(db: Session, secret: str, settings: Settings) -> CurrentAccount | None:
    """Return the account of a valid session, or ``None`` (research R7).

    A session past its lifetime or idle for longer than the timeout is ended here, when the
    browser next presents it (REQ-AU-021, REQ-AU-022).
    """
    row = db.execute(
        select(UserSession, Account)
        .join(Account, Account.id == UserSession.account_id)
        .where(
            UserSession.token_hash == hash_secret(secret),
            UserSession.ended_at.is_(None),
            Account.is_active.is_(True),
        )
    ).first()
    if row is None:
        return None
    session, account = row
    now = utc_now()
    if now >= session.expires_at:
        end_session(db, session.id, "max_lifetime")
        return None
    if now - session.last_seen_at > timedelta(seconds=settings.session_idle_timeout_seconds):
        end_session(db, session.id, "idle_timeout")
        return None
    if now - session.last_seen_at > LAST_SEEN_RESOLUTION:
        session.last_seen_at = now
    return CurrentAccount(
        account_id=account.id,
        sign_in_name=account.sign_in_name,
        display_name=account.display_name,
        session_id=session.id,
        is_administrator=account.is_administrator,
        must_change_password=account.must_change_password,
    )


def session_view(db: Session, current: CurrentAccount, settings: Settings) -> SessionView:
    """The current session as returned by ``GET /api/v1/auth/session`` (REQ-AU-015)."""
    expires_at = db.scalar(
        select(UserSession.expires_at).where(UserSession.id == current.session_id)
    )
    if expires_at is None:
        raise RuntimeError("session_view needs the session of a protected request")
    return SessionView(
        account=AccountView(sign_in_name=current.sign_in_name, display_name=current.display_name),
        expires_at=expires_at,
        idle_timeout_seconds=settings.session_idle_timeout_seconds,
        is_administrator=current.is_administrator,
        must_change_password=current.must_change_password,
    )


def end_session(db: Session, session_id: UUID, reason: str) -> bool:
    """End one open session; ``False`` if it had already ended (REQ-AU-023)."""
    ended = db.execute(
        update(UserSession)
        .where(UserSession.id == session_id, UserSession.ended_at.is_(None))
        .values(ended_at=func.now(), end_reason=reason)
        .returning(UserSession.id, UserSession.account_id)
    ).all()
    _log_ended(ended, reason)
    return bool(ended)


def _log_ended(ended: Sequence[Row[UUID, UUID]], reason: str) -> None:
    """One ``session_ended`` entry per ended session (REQ-AU-062)."""
    for session_id, account_id in ended:
        log.info(
            "session_ended", session_id=str(session_id), account_id=str(account_id), reason=reason
        )


def end_all_sessions(
    db: Session, account_id: UUID, reason: str, except_session_id: UUID | None = None
) -> int:
    """End every open session of an account, optionally keeping one; return how many ended."""
    statement = update(UserSession).where(
        UserSession.account_id == account_id, UserSession.ended_at.is_(None)
    )
    if except_session_id is not None:
        statement = statement.where(UserSession.id != except_session_id)
    ended = db.execute(
        statement.values(ended_at=func.now(), end_reason=reason).returning(
            UserSession.id, UserSession.account_id
        )
    ).all()
    _log_ended(ended, reason)
    return len(ended)
