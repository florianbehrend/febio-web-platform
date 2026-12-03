"""US1 failed sign-ins take the same time whatever the cause (REQ-AU-003, SC-003)."""

import statistics
import time

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import update

from febio_platform.app.main import create_app
from febio_platform.core.db import session_scope
from febio_platform.identity.internal.models import Account
from tests.conftest import make_settings
from tests.integration.conftest import (
    TEST_PASSWORD,
    TEST_SIGN_IN_NAME,
    WRONG_TEST_PASSWORD,
    MakeAccount,
)

pytestmark = pytest.mark.integration

ATTEMPTS = 50


def _median_seconds(client: TestClient, name: str, password: str) -> float:
    durations = []
    for _ in range(ATTEMPTS):
        start = time.perf_counter()
        response = client.post(
            "/api/v1/auth/session", json={"sign_in_name": name, "password": password}
        )
        durations.append(time.perf_counter() - start)
        assert response.status_code == 401
    return statistics.median(durations)


def test_req_au_003_unknown_and_wrong_password_take_similar_time(
    make_account: MakeAccount,
) -> None:
    make_account()
    make_account(sign_in_name="bert@example.com", password=TEST_PASSWORD)
    with session_scope() as db:
        db.execute(
            update(Account)
            .where(Account.sign_in_name == "bert@example.com")
            .values(is_active=False)
        )
    settings = make_settings(
        sign_in_max_failures_per_name=10_000, sign_in_max_failures_per_address=10_000
    )
    client = TestClient(create_app(settings))
    medians = [
        _median_seconds(client, "nobody@example.com", WRONG_TEST_PASSWORD),
        _median_seconds(client, TEST_SIGN_IN_NAME, WRONG_TEST_PASSWORD),
        _median_seconds(client, "bert@example.com", TEST_PASSWORD),
    ]
    assert max(medians) / min(medians) < 1.2, medians
