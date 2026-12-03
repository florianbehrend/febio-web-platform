"""Slow down repeated failed sign-ins, shared by all instances (research R5, REQ-AU-040..044).

Failures are rows in ``sign_in_failure``; the name is stored only as its SHA-256.
"""

import hashlib
import math
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

from sqlalchemy import delete, func, select
from sqlalchemy.orm import InstrumentedAttribute, Session

from febio_platform.core.config import Settings
from febio_platform.identity.internal.models import SignInFailure

Limit = Literal["name", "address"]


class RateLimited(Exception):
    """Too many recent failures for the sign-in name or the client address (REQ-AU-040/041)."""

    def __init__(self, retry_after_seconds: int, limit: Limit) -> None:
        super().__init__(f"Sign-in limited by {limit} for {retry_after_seconds} s.")
        self.retry_after_seconds = retry_after_seconds
        self.limit = limit


def name_key(normalised_name: str) -> bytes:
    """The SHA-256 of a normalised sign-in name, so failures for unknown names count too."""
    return hashlib.sha256(normalised_name.encode()).digest()


def retry_after_seconds(oldest: datetime, now: datetime, window_seconds: int) -> int:
    """Whole seconds until ``oldest`` leaves the window, rounded up and at least 1."""
    remaining = (oldest + timedelta(seconds=window_seconds) - now).total_seconds()
    return max(1, math.ceil(remaining))


def failure_times(
    db: Session, column: InstrumentedAttribute[Any], value: object, since: datetime
) -> Sequence[datetime]:
    """Times of the failures in the window matching ``column == value``, oldest first."""
    return db.scalars(
        select(SignInFailure.attempted_at)
        .where(column == value, SignInFailure.attempted_at > since)
        .order_by(SignInFailure.attempted_at)
    ).all()


def lock_name_key(db: Session, key: bytes) -> None:
    """Serialise attempts for one name until the transaction ends (PostgreSQL advisory lock).

    Without it, parallel attempts could all pass the count before any failure is stored.
    """
    lock_id = int.from_bytes(key[:8], "big", signed=True)
    db.execute(select(func.pg_advisory_xact_lock(lock_id)))


def check_limits(
    db: Session,
    key: bytes,
    client_address: str,
    settings: Settings,
    now: datetime | None = None,
) -> None:
    """Raise :class:`RateLimited` if the name or the address has reached its limit.

    Runs before the password is checked, so a limited attempt costs no hash (REQ-AU-040).
    Holds the name's lock until the caller's transaction ends, which ``record_failure``
    does by committing.
    """
    lock_name_key(db, key)
    now = now or datetime.now(UTC)
    window = settings.sign_in_failure_window_seconds
    since = now - timedelta(seconds=window)
    checks: tuple[tuple[Limit, InstrumentedAttribute[Any], object, int], ...] = (
        ("name", SignInFailure.name_key, key, settings.sign_in_max_failures_per_name),
        (
            "address",
            SignInFailure.client_address,
            client_address,
            settings.sign_in_max_failures_per_address,
        ),
    )
    for limit, column, value, maximum in checks:
        times = failure_times(db, column, value, since)
        if len(times) >= maximum:
            # The count drops below the maximum when this failure leaves the window.
            releasing = times[len(times) - maximum]
            raise RateLimited(retry_after_seconds(releasing, now, window), limit)


def record_failure(db: Session, key: bytes, client_address: str, settings: Settings) -> None:
    """Store one failure and delete failures older than the window (research R5).

    Commits at once: the caller raises right after, which rolls its transaction back.
    """
    now = datetime.now(UTC)
    cutoff = now - timedelta(seconds=settings.sign_in_failure_window_seconds)
    db.execute(delete(SignInFailure).where(SignInFailure.attempted_at <= cutoff))
    db.add(SignInFailure(name_key=key, client_address=client_address, attempted_at=now))
    db.commit()
