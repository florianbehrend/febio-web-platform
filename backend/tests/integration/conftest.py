"""Fixtures for integration tests: real PostgreSQL and Valkey from DATABASE_URL / BROKER_URL."""

import os
import uuid
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import inspect, select, text

from febio_platform import identity
from febio_platform.app.main import create_app
from febio_platform.core import config
from febio_platform.core.db import get_engine, session_scope
from febio_platform.identity.internal.models import Account
from febio_platform.identity.internal.sessions import create_session
from febio_platform.jobs.internal.models import Job
from febio_platform.jobs.internal.tasks import run_job
from tests.conftest import BACKEND_DIR, make_settings
from tests.versioned_client import VersionedClient

pytestmark = pytest.mark.integration

#: Tables emptied after each test, children first. Tables of later migrations are skipped
#: until they exist.
TABLES = (
    "setup_share",
    "group_member",
    "account_group",
    "setup_mesh_part",
    "setup_mesh",
    "contact",
    "force",
    "prescribed_movement",
    "fixation",
    "setup_part",
    "setup",
    "geometry_body",
    "geometry",
    "job",
    "sign_in_failure",
    "user_session",
    # Refers to ``account`` (spec 013); emptied before the accounts are deleted.
    "administration_record",
    "account",
)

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
    """Empty all tables after each test; predefined materials stay."""
    yield
    existing = set(inspect(get_engine()).get_table_names())
    # ``material`` refers to ``account`` (spec 006), so a cascading TRUNCATE of ``account``
    # would empty it, predefined materials included: delete accounts row by row instead.
    tables = [table for table in TABLES if table in existing and table != "account"]
    with get_engine().begin() as conn:
        if "material" in existing:
            conn.execute(text("DELETE FROM material WHERE predefined = false"))
        if tables:
            conn.execute(text(f"TRUNCATE TABLE {', '.join(tables)} CASCADE"))
        if "account" in existing:
            conn.execute(text("DELETE FROM account"))


@pytest.fixture
def make_account(clean_db: None) -> MakeAccount:
    """Create an account through identity's public function (REQ-AU-071)."""

    def make(
        sign_in_name: str = TEST_SIGN_IN_NAME,
        password: str = TEST_PASSWORD,
        display_name: str = "Anna Example",
    ) -> identity.AccountRecord:
        with session_scope() as session:
            return identity.add_account(
                sign_in_name, display_name, SecretStr(password), session=session
            )

    return make


def account_id_of(sign_in_name: str = TEST_SIGN_IN_NAME) -> uuid.UUID:
    return identity.find_account(sign_in_name).account_id


def deactivate_account(sign_in_name: str) -> int:
    """Deactivate an account as the server command does; return the sessions ended."""
    with session_scope() as session:
        return identity.deactivate(account_id_of(sign_in_name), session=session).sessions_ended


def set_account_password(sign_in_name: str, password: str) -> int:
    """Set a password that is not temporary, as the server command does (REQ-AD-024)."""
    with session_scope() as session:
        change = identity.set_permanent_password(
            account_id_of(sign_in_name), SecretStr(password), session=session
        )
    return change.sessions_ended


def make_administrator(sign_in_name: str = TEST_SIGN_IN_NAME) -> uuid.UUID:
    """Give an account the administrator role, as ``accounts grant-admin`` does (spec 013)."""
    account_id = account_id_of(sign_in_name)
    with session_scope() as session:
        identity.grant_administrator(account_id, session=session)
    return account_id


def all_accounts() -> list[identity.AccountRecord]:
    with session_scope() as session:
        return identity.account_records(session=session)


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
    client = VersionedClient(create_app(make_settings()))
    client.cookies.set("febio_session", open_session(), path="/api")
    return client


@pytest.fixture
def storage_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """An empty storage directory for this test (``STORAGE_DIR``)."""
    directory = tmp_path / "storage"
    directory.mkdir()
    monkeypatch.setenv("STORAGE_DIR", str(directory))
    config.get_settings.cache_clear()
    return directory


@pytest.fixture
def fixture_file(geometry_fixtures: Path) -> Callable[[str], Path]:
    """Path of a generated CAD test file (tests/fixtures/geometry/README.md)."""

    def path(name: str) -> Path:
        return geometry_fixtures / name

    return path


@pytest.fixture
def api(storage_dir: Path, make_account: MakeAccount) -> TestClient:
    """Signed-in API client on the real database with an empty storage directory.

    The setup and geometry routes need a session (spec 004, REQ-AU-011).
    """
    make_account()
    client = VersionedClient(create_app(make_settings()), raise_server_exceptions=False)
    client.cookies.set("febio_session", open_session(), path="/api")
    return client


@pytest.fixture
def run_jobs(api: TestClient) -> Callable[[], list[uuid.UUID]]:
    """Run every queued job in this process, as a worker would; returns their IDs."""

    def run() -> list[uuid.UUID]:
        with session_scope() as s:
            queued = list(
                s.scalars(select(Job.id).where(Job.status == "queued").order_by(Job.created_at))
            )
        for job_id in queued:
            run_job(str(job_id), worker_id="test-worker")
        return queued

    return run


ClientAs = Callable[[str, str], TestClient]


@pytest.fixture
def client_as(api: TestClient, make_account: MakeAccount) -> ClientAs:
    """Create another account and return an API client signed in as it (spec 006).

    ``api`` stays signed in as ``anna@example.com``; this gives the second user, e.g. Bert.
    """

    def make(sign_in_name: str, display_name: str) -> TestClient:
        make_account(sign_in_name, OTHER_TEST_PASSWORD, display_name)
        client = VersionedClient(create_app(make_settings()), raise_server_exceptions=False)
        client.cookies.set("febio_session", open_session(sign_in_name), path="/api")
        return client

    return make


@pytest.fixture
def owned_setup(
    api: TestClient,
    fixture_file: Callable[[str], Path],
    run_jobs: Callable[[], list[uuid.UUID]],
) -> dict[str, str]:
    """A setup of ``api``'s account with every kind of input (tests/ownership_requests.py).

    Three parts, all with materials (ready for ``startSetupMesh``): ``part_id`` is fixed in
    x, y and z; ``other_part_id`` moves -4 mm in y; ``third_part_id`` has a force;
    ``contact_id`` joins the first two.
    """
    from febio_platform.materials import RUBBER_50_SHORE_A_ID, STEEL_ID

    def ok(response: Any, status: int = 200) -> dict[str, Any]:
        assert response.status_code == status, response.text
        body: dict[str, Any] = response.json()
        return body

    setup_id = ok(api.post("/api/v1/setups", json={"name": "O-ring demo"}), 201)["setup_id"]
    with fixture_file("assembly.step").open("rb") as handle:
        ok(
            api.post(
                f"/api/v1/setups/{setup_id}/geometry",
                files={"file": ("assembly.step", handle, "application/octet-stream")},
            ),
            202,
        )
    run_jobs()
    run_jobs()  # revolution analysis after import take-over
    parts = [part["part_id"] for part in ok(api.get(f"/api/v1/setups/{setup_id}"))["parts"]]
    assert len(parts) >= 3, parts
    first, second, third = parts[:3]
    base = f"/api/v1/setups/{setup_id}/parts"
    # Materials on every part so the setup is ready (startSetupMesh needs ready, REQ-ME-002).
    ok(api.put(f"{base}/{first}/material", json={"material_id": str(STEEL_ID)}))
    ok(api.put(f"{base}/{second}/material", json={"material_id": str(STEEL_ID)}))
    ok(api.put(f"{base}/{third}/material", json={"material_id": str(RUBBER_50_SHORE_A_ID)}))
    ok(api.put(f"{base}/{first}/fixation", json={"x": True, "y": True, "z": True}))
    ok(api.put(f"{base}/{second}/movement", json={"dx_mm": 0, "dy_mm": -4.0, "dz_mm": 0}))
    ok(api.put(f"{base}/{third}/force", json={"fx_n": 0, "fy_n": -1.0, "fz_n": 0}))
    contact = ok(
        api.post(
            f"/api/v1/setups/{setup_id}/contacts",
            json={"part_a_id": first, "part_b_id": second, "friction_coefficient": 0.05},
        ),
        201,
    )
    return {
        "setup_id": setup_id,
        "part_id": first,
        "other_part_id": second,
        "third_part_id": third,
        "contact_id": contact["contact_id"],
    }


@pytest.fixture
def owned_material(api: TestClient) -> dict[str, str]:
    """A user material of ``api``'s account (tests/ownership_requests.py, ``material_id``)."""
    response = api.post(
        "/api/v1/materials",
        json={
            "name": "NBR 70",
            "model": "neo_hooke",
            "density_kg_m3": 1250,
            "parameters": {"c10_mpa": 0.92, "bulk_modulus_mpa": 183.0},
        },
    )
    assert response.status_code == 201, response.text
    return {"material_id": response.json()["material_id"]}


# --- spec 011: groups and shared setups ------------------------------------------------------


@dataclass(frozen=True)
class Team:
    """Anna's group "O-ring team" and the people around it (specs/011, "User Scenarios")."""

    group_id: str
    other_group_id: str
    #: Manager of "O-ring team" and owner of the items.
    anna: TestClient
    #: Plain member of "O-ring team".
    bert: TestClient
    #: In no group.
    clara: TestClient
    #: Manager of "Materials team", not in "O-ring team".
    dora: TestClient
    #: Account IDs by first name in lower case; Emil is a second plain member.
    account_ids: dict[str, str]


def create_group(client: TestClient, name: str) -> str:
    response = client.post("/api/v1/groups", json={"name": name})
    assert response.status_code == 201, response.text
    group_id: str = response.json()["id"]
    return group_id


def add_member(client: TestClient, group_id: str, account_id: str) -> None:
    response = client.put(f"/api/v1/groups/{group_id}/members/{account_id}")
    assert response.status_code == 200, response.text


@pytest.fixture
def team(api: TestClient, client_as: ClientAs, make_account: MakeAccount) -> Team:
    bert = client_as("bert@example.com", "Bert Example")
    clara = client_as("clara@example.com", "Clara Example")
    dora = client_as("dora@example.com", "Dora Example")
    make_account("emil@example.com", OTHER_TEST_PASSWORD, "Emil Example")
    account_ids = {
        name: str(account_id_of(f"{name}@example.com"))
        for name in ("anna", "bert", "clara", "dora", "emil")
    }
    group_id = create_group(api, "O-ring team")
    add_member(api, group_id, account_ids["bert"])
    add_member(api, group_id, account_ids["emil"])
    return Team(
        group_id=group_id,
        other_group_id=create_group(dora, "Materials team"),
        anna=api,
        bert=bert,
        clara=clara,
        dora=dora,
        account_ids=account_ids,
    )


def share_setup(client: TestClient, setup_id: str, group_id: str) -> None:
    response = client.put(f"/api/v1/setups/{setup_id}/shares/{group_id}")
    assert response.status_code == 204, response.text


@pytest.fixture
def shared_setup(owned_setup: dict[str, str], team: Team) -> dict[str, str]:
    """``owned_setup`` shared with "O-ring team" (``group_id``)."""
    share_setup(team.anna, owned_setup["setup_id"], team.group_id)
    return {**owned_setup, "group_id": team.group_id}


# --- spec 013: administrators ---------------------------------------------------------------

CARLA = "carla@example.com"
ADMIN_API = "/api/v1/admin"


def signed_in_as(sign_in_name: str) -> TestClient:
    """An API client with a new session of an existing account."""
    client = VersionedClient(create_app(make_settings()), raise_server_exceptions=False)
    client.cookies.set("febio_session", open_session(sign_in_name), path="/api")
    return client


def make_temporary_account(
    sign_in_name: str, password: str, display_name: str = "Dan Example"
) -> identity.AccountRecord:
    """An account as an administrator creates it in the app: it must change the password."""
    with session_scope() as session:
        return identity.add_account(
            sign_in_name, display_name, SecretStr(password), session=session, temporary=True
        )


@pytest.fixture
def admin_api(make_account: MakeAccount) -> TestClient:
    """API client signed in as Carla, an administrator (spec 013)."""
    make_account(CARLA, OTHER_TEST_PASSWORD, "Carla Example")
    make_administrator(CARLA)
    return signed_in_as(CARLA)
