"""Shared test fixtures (T019).

Unit, contract and architecture tests need no external services. Integration tests
(``-m integration``) use ``DATABASE_URL`` and ``BROKER_URL`` from the environment; see
``tests/integration/conftest.py``.
"""

import json
import logging
import os
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
import structlog
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from febio_platform import identity
from febio_platform.app.main import create_app
from febio_platform.core import config, db
from febio_platform.core.config import Settings
from febio_platform.geometry import load_cad_kernel
from febio_platform.identity import CurrentAccount

# Netgen ships its own Open CASCADE libraries and whichever copy loads first serves both;
# with Netgen's, OCP can neither read nor write STEP and IGES. Some test modules import
# netgen when they are collected, so the CAD kernel is loaded here, before any of them.
load_cad_kernel()

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_DIR.parent

#: Placeholder values for tests that never connect. The password is checked for leaks.
TEST_DB_PASSWORD = "test-secret-pw-42"
DEFAULT_TEST_DATABASE_URL = f"postgresql+psycopg://febio:{TEST_DB_PASSWORD}@127.0.0.1:1/febio"
DEFAULT_TEST_BROKER_URL = "redis://127.0.0.1:1/0"


def make_settings(**overrides: object) -> Settings:
    """Settings for tests; uses real service URLs from the environment when present."""
    values: dict[str, object] = {
        "database_url": os.environ.get("DATABASE_URL", DEFAULT_TEST_DATABASE_URL),
        "broker_url": os.environ.get("BROKER_URL", DEFAULT_TEST_BROKER_URL),
        "log_format": "json",
        # Off by default in Settings; local development and CI turn it on (REQ-BF-045).
        "dummy_jobs_enabled": True,
        # As in .env.example: the test client talks plain HTTP (REQ-AU-025).
        "session_cookie_secure": False,
    }
    values.update(overrides)
    return Settings(**values)  # type: ignore[arg-type]


def set_test_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """Required variables for code that reads ``get_settings()`` from the environment."""
    monkeypatch.setenv("DATABASE_URL", os.environ.get("DATABASE_URL", DEFAULT_TEST_DATABASE_URL))
    monkeypatch.setenv("BROKER_URL", os.environ.get("BROKER_URL", DEFAULT_TEST_BROKER_URL))
    config.get_settings.cache_clear()


def openapi_schema(**overrides: object) -> dict[str, Any]:
    """OpenAPI description of the app; usable at collection time, outside any fixture."""
    with pytest.MonkeyPatch.context() as monkeypatch:
        set_test_environment(monkeypatch)
        schema = create_app(make_settings(**overrides)).openapi()
    config.get_settings.cache_clear()
    return schema


@pytest.fixture(autouse=True)
def _reset_caches(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Each test starts with fresh settings, engine and job registry."""
    set_test_environment(monkeypatch)
    db.get_engine.cache_clear()
    db.get_sessionmaker.cache_clear()
    structlog.contextvars.clear_contextvars()
    yield
    structlog.contextvars.clear_contextvars()
    config.get_settings.cache_clear()
    db.get_engine.cache_clear()
    db.get_sessionmaker.cache_clear()


@pytest.fixture(autouse=True)
def _restore_logging() -> Iterator[None]:
    """Undo ``configure_logging`` calls (the account CLI makes one) after each test."""
    structlog_config = structlog.get_config()
    root = logging.getLogger()
    handlers, level = root.handlers[:], root.level
    yield
    structlog.configure(**structlog_config)
    root.handlers[:] = handlers
    root.setLevel(level)


@pytest.fixture
def settings() -> Settings:
    return make_settings()


@pytest.fixture
def client(settings: Settings) -> TestClient:
    """API client without running the lifespan (no database wait) and without a session."""
    return TestClient(create_app(settings), raise_server_exceptions=False)


#: The account that ``authenticated_client`` acts as; no database row exists for it.
TEST_ACCOUNT = CurrentAccount(
    account_id=uuid.UUID(int=1),
    sign_in_name="test@example.com",
    display_name="Test User",
    session_id=uuid.UUID(int=2),
)


#: A second signed-in account for router tests of spec 006 (not the owner).
OTHER_ACCOUNT = CurrentAccount(
    account_id=uuid.UUID(int=3),
    sign_in_name="other@example.com",
    display_name="Other User",
    session_id=uuid.UUID(int=4),
)


def sign_in_as(app: FastAPI, account: CurrentAccount) -> FastAPI:
    """Make every request to ``app`` count as signed in as ``account``."""

    def signed_in(request: Request) -> CurrentAccount:
        request.state.account = account
        return account

    app.dependency_overrides[identity.require_session] = signed_in
    return app


def sign_in_as_test_account(app: FastAPI) -> FastAPI:
    """Make every request to ``app`` count as signed in as ``TEST_ACCOUNT``."""
    return sign_in_as(app, TEST_ACCOUNT)


@pytest.fixture
def authenticated_client(settings: Settings, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    """API client whose requests count as signed in, without a database (research R11)."""
    # The check that runs before an upload body is read looks the cookie up in the database.
    monkeypatch.setattr(
        "febio_platform.identity.internal.body_guard._has_valid_session",
        lambda secret, settings: True,
    )
    client = TestClient(
        sign_in_as_test_account(create_app(settings)), raise_server_exceptions=False
    )
    client.cookies.set("febio_session", "test-session", path="/api")
    return client


@pytest.fixture
def log_capture() -> Iterator[list[dict[str, object]]]:
    """Capture structlog entries as dicts."""
    with structlog.testing.capture_logs() as entries:
        yield entries


#: The models the project partner provided, if a developer has copied them here (not committed).
REFERENCE_MODELS_DIR = BACKEND_DIR / "tests" / "fixtures" / "geometry" / "reference"


@pytest.fixture(scope="session")
def geometry_fixtures(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Directory with the generated CAD test files (spec 003, research R17)."""
    from tests.fixtures.geometry.generate import generate

    return generate(tmp_path_factory.mktemp("geometry-fixtures"))


def reference_model(name: str) -> Path:
    """Path of a provided model; skips the test when the file is not available locally."""
    path = REFERENCE_MODELS_DIR / name
    if not path.is_file():
        pytest.skip(f"provided model {name} is not available (tests/fixtures/geometry/README.md)")
    return path


def reference_model_for_module(name: str) -> Path:
    """Like :func:`reference_model`, for a module whose tests all need the model: skips the
    whole module, before session fixtures such as the database are set up."""
    path = REFERENCE_MODELS_DIR / name
    if not path.is_file():
        pytest.skip(
            f"provided model {name} is not available (tests/fixtures/geometry/README.md)",
            allow_module_level=True,
        )
    return path


#: Deployment files as they are laid out on the staging VM (spec 005, data-model.md).
DEPLOY_DIR = REPO_ROOT / "deploy"


def resolved_compose(
    workdir: Path, *, override: str | None = None, environment: dict[str, str] | None = None
) -> dict[str, Any]:
    """Resolve ``compose.yaml`` (plus a file from ``deploy/``) the way the staging VM does.

    The VM keeps ``compose.yaml``, the override and the ``Caddyfile`` side by side in one
    directory with a ``.env`` (spec 005, data-model.md). This copies them into ``workdir`` in
    the same layout, uses ``.env.example`` as ``.env`` and returns the output of
    ``docker compose config --format json`` (spec 005, research R8).
    """
    import shutil
    import subprocess

    if shutil.which("docker") is None:
        pytest.skip("docker is not installed")
    shutil.copy(REPO_ROOT / "compose.yaml", workdir / "compose.yaml")
    shutil.copy(REPO_ROOT / ".env.example", workdir / ".env")
    for context in ("backend", "frontend"):
        (workdir / context).mkdir(exist_ok=True)
    files = ["compose.yaml"]
    if override is not None:
        shutil.copy(DEPLOY_DIR / override, workdir / override)
        shutil.copy(DEPLOY_DIR / "Caddyfile", workdir / "Caddyfile")
        files.append(override)
    env = {k: v for k, v in os.environ.items() if not k.startswith("COMPOSE_")}
    env.update(environment or {})
    command = ["docker", "compose"]
    for name in files:
        command += ["-f", name]
    resolved = subprocess.run(
        [*command, "config", "--format", "json"],
        cwd=workdir,
        env=env,
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    result: dict[str, Any] = json.loads(resolved)
    return result
