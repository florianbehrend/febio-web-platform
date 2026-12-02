"""Fixtures for integration tests: real PostgreSQL and Valkey from DATABASE_URL / BROKER_URL."""

import os
from collections.abc import Callable, Iterator

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import select, text

from febio_platform import identity
from febio_platform.app.main import create_app
from febio_platform.core.db import get_engine, session_scope
from febio_platform.identity.internal.models import Account
from febio_platform.identity.internal.sessions import create_session
from tests.conftest import BACKEND_DIR, make_settings

pytestmark = pytest.mark.integration

#: Passwords used by integration tests. The redaction test searches all output for them.
TEST_PASSWORD = "anna-integration-pw-2026"
NEW_TEST_PASSWORD = "anna-changed-pw-2026-new"
OTHER_TEST_PASSWORD = "bert-integration-pw-2026"
WRONG_TEST_PASSWORD = "definitely-not-the-pw-2026"
TEST_PASSWORDS = (TEST_PASSWORD, NEW_TEST_PASSWORD, OTHER_TEST_PASSWORD, WRONG_TEST_PASSWORD)

TEST_SIGN_IN_NAME = "anna@example.com"

MakeAccount = Callable[..., identity.AccountRecord]


def _require_services() -> None:
    if "DATABASE_URL" not in os.environ or "BROKER_URL" not in os.environ:
        pytest.fail("integration tests need DATABASE_URL and BROKER_URL (see quickstart.md §10)")


def alembic_config() -> Config:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    cfg.attributes["skip_logging_setup"] = True
    return cfg


@pytest.fixture(scope="session")
def migrated_database() -> None:
    """Apply all migrations once per test session."""
    _require_services()
    command.upgrade(alembic_config(), "head")


@pytest.fixture
def clean_db(migrated_database: None) -> Iterator[None]:
    """Empty all job and identity rows after each test."""
    yield
    with get_engine().begin() as conn:
        conn.execute(text("TRUNCATE TABLE job, sign_in_failure, user_session, account"))


@pytest.fixture
def make_account(clean_db: None) -> MakeAccount:
    """Create an account through identity's public function (REQ-AU-071)."""

    def make(
        sign_in_name: str = TEST_SIGN_IN_NAME,
        password: str = TEST_PASSWORD,
        display_name: str = "Anna Example",
    ) -> identity.AccountRecord:
        return identity.create_account(sign_in_name, display_name, SecretStr(password))

    return make


def open_session(sign_in_name: str = TEST_SIGN_IN_NAME) -> str:
    """Start a session for an existing account directly in the database; return the secret."""
    with session_scope() as db:
        account_id = db.scalar(select(Account.id).where(Account.sign_in_name == sign_in_name))
        assert account_id is not None
        secret, _ = create_session(db, account_id, make_settings())
    return secret


@pytest.fixture
def signed_in_client(make_account: MakeAccount) -> TestClient:
    """API client with a real session cookie for the account ``anna@example.com``."""
    make_account()
    client = TestClient(create_app(make_settings()))
    client.cookies.set("febio_session", open_session(), path="/api")
    return client
