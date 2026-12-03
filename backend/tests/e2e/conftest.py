"""E2E fixtures: an account created per run with a random password (REQ-AU-071)."""

import os
import secrets
import subprocess
import time
from collections.abc import Iterator

import httpx
import pytest

from tests.conftest import REPO_ROOT

BASE_URL = os.environ.get("E2E_BASE_URL", "http://localhost:8000")


def _wait_until_healthy(timeout_s: float = 120) -> None:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        try:
            if httpx.get(f"{BASE_URL}/api/v1/health", timeout=5).status_code == 200:
                return
        except httpx.HTTPError:
            pass
        time.sleep(1)
    raise AssertionError(f"stack not healthy within {timeout_s}s")


@pytest.fixture(scope="session")
def e2e_account() -> tuple[str, str]:
    """Create ``e2e-<random>@example.com`` through the account command in the API container."""
    _wait_until_healthy()
    sign_in_name = f"e2e-{secrets.token_hex(6)}@example.com"
    password = secrets.token_urlsafe(24)
    subprocess.run(
        [
            "docker",
            "compose",
            "exec",
            "-T",
            "api",
            "python",
            "-m",
            "febio_platform.app.accounts",
            "create",
            "--sign-in-name",
            sign_in_name,
            "--display-name",
            "E2E test user",
            "--password-stdin",
        ],
        input=password + "\n",
        text=True,
        cwd=REPO_ROOT,
        check=True,
        capture_output=True,
    )
    return sign_in_name, password


@pytest.fixture(scope="session")
def e2e_client(e2e_account: tuple[str, str]) -> Iterator[httpx.Client]:
    """An HTTP client that has signed in through ``POST /api/v1/auth/session``."""
    sign_in_name, password = e2e_account
    with httpx.Client(base_url=BASE_URL, timeout=10) as client:
        response = client.post(
            "/api/v1/auth/session", json={"sign_in_name": sign_in_name, "password": password}
        )
        assert response.status_code == 200, response.text
        yield client
