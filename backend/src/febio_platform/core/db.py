"""Database engine, sessions and declarative base (ADR-003, research R2/R3).

Database access is synchronous everywhere: endpoints that use it are plain ``def``.
"""

import time
from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache

import structlog
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from febio_platform.core.config import get_settings
from febio_platform.core.health import ComponentStatus

log = structlog.get_logger(__name__)


class Base(DeclarativeBase):
    """Declarative base for all ORM models."""


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    """Return the process-wide engine built from ``DATABASE_URL``."""
    url = get_settings().database_url.get_secret_value()
    return create_engine(url, pool_pre_ping=True, connect_args={"connect_timeout": 2})


@lru_cache(maxsize=1)
def get_sessionmaker() -> sessionmaker[Session]:
    """Return the process-wide session factory."""
    return sessionmaker(bind=get_engine(), expire_on_commit=False)


@contextmanager
def session_scope() -> Iterator[Session]:
    """Open a session; commit on success, roll back on error."""
    session = get_sessionmaker()()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def wait_for_database(timeout_s: float) -> None:
    """Retry ``SELECT 1`` once per second until it works or ``timeout_s`` passes."""
    deadline = time.monotonic() + timeout_s
    while True:
        try:
            with get_engine().connect() as conn:
                conn.execute(text("SELECT 1"))
            return
        except Exception as exc:
            if time.monotonic() >= deadline:
                raise RuntimeError(f"database unreachable after {timeout_s:g} s") from exc
            log.warning("database_unreachable_retrying", error=type(exc).__name__)
            time.sleep(1)


def check_database(timeout_s: float) -> ComponentStatus:
    """Health probe: run ``SELECT 1``. The detail never contains the URL (REQ-BF-073)."""
    try:
        with get_engine().connect() as conn:
            # SET does not accept bound parameters; set_config does.
            conn.execute(
                text("SELECT set_config('statement_timeout', :ms, true)"),
                {"ms": str(int(timeout_s * 1000))},
            )
            conn.execute(text("SELECT 1"))
        return ComponentStatus(status="ok")
    except Exception as exc:
        return ComponentStatus(status="unavailable", detail=type(exc).__name__)
