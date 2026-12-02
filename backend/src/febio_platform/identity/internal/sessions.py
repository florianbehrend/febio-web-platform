"""Create, validate and end sessions (data-model.md state machine, research R7)."""

from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from febio_platform.core.config import Settings
from febio_platform.identity.internal.models import Account, UserSession
from febio_platform.identity.internal.tokens import hash_secret, new_secret
from febio_platform.identity.schemas import CurrentAccount


def utc_now() -> datetime:
    return datetime.now(UTC)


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


def find_valid_session(db: Session, secret: str, settings: Settings) -> CurrentAccount | None:
    """Return the account of an open session of an active account, or ``None``."""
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
    session, account = row.tuple()
    return CurrentAccount(
        account_id=account.id,
        sign_in_name=account.sign_in_name,
        display_name=account.display_name,
        session_id=session.id,
    )


def end_session(db: Session, session_id: UUID, reason: str) -> bool:
    """End one open session; ``False`` if it had already ended (REQ-AU-023)."""
    ended = db.execute(
        update(UserSession)
        .where(UserSession.id == session_id, UserSession.ended_at.is_(None))
        .values(ended_at=func.now(), end_reason=reason)
        .returning(UserSession.id, UserSession.account_id)
    ).all()
    return bool(ended)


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
    return len(ended)
