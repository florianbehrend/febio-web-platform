"""The API sees the browser's address, also through the frontend proxy (REQ-AU-041, research R5).

Runs against ``docker compose up``. Uses the run's own account with the correct password, so no
failed attempt is stored and the limits of later runs are unaffected.
"""

import json
import os
import secrets
import subprocess
import time

import httpx
import pytest

from tests.conftest import REPO_ROOT
from tests.e2e.conftest import BASE_URL

pytestmark = pytest.mark.e2e

FRONTEND_URL = os.environ.get("E2E_FRONTEND_URL", "http://localhost:4200")


@pytest.fixture(scope="module")
def proxy_address() -> str:
    """The frontend proxy's fixed address; the only one FORWARDED_ALLOW_IPS trusts.

    Read from the resolved Compose file, so a ``PROXY_ADDRESS`` set in ``.env`` counts here
    just as it does for ``docker compose up``.
    """
    resolved = subprocess.run(
        ["docker", "compose", "config", "--format", "json"],
        cwd=REPO_ROOT,
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    frontend = json.loads(resolved)["services"]["frontend"]
    return str(frontend["networks"]["default"]["ipv4_address"])


FORGED_ADDRESS = "203.0.113.7"


def _logged_client_address(request_id: str, timeout_s: float = 15) -> str:
    """``client_address`` of the ``sign_in_attempt`` entry written for ``request_id``."""
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        logs = subprocess.run(
            ["docker", "compose", "logs", "api", "--no-log-prefix"],
            cwd=REPO_ROOT,
            check=True,
            capture_output=True,
            text=True,
        ).stdout
        for line in logs.splitlines():
            if not line.startswith("{"):
                continue
            entry = json.loads(line)
            if entry.get("event") == "sign_in_attempt" and entry.get("request_id") == request_id:
                return str(entry["client_address"])
        time.sleep(1)
    raise AssertionError(f"no sign_in_attempt logged for request {request_id}")


def _sign_in(base_url: str, account: tuple[str, str], **headers: str) -> str:
    """Sign in and return the client address the API logged for this request."""
    request_id = f"e2e-{secrets.token_hex(8)}"
    sign_in_name, password = account
    response = httpx.post(
        f"{base_url}/api/v1/auth/session",
        json={"sign_in_name": sign_in_name, "password": password},
        headers={"X-Request-ID": request_id, **headers},
        timeout=10,
    )
    assert response.status_code == 200, response.text
    return _logged_client_address(request_id)


def test_req_au_041_sign_in_through_the_proxy_logs_the_browser_address(
    e2e_account: tuple[str, str], proxy_address: str
) -> None:
    direct = _sign_in(BASE_URL, e2e_account)
    proxied = _sign_in(FRONTEND_URL, e2e_account, Origin=FRONTEND_URL)
    assert proxied != proxy_address
    assert proxied == direct


@pytest.mark.parametrize("base_url", [BASE_URL, FRONTEND_URL], ids=["direct", "proxied"])
def test_req_au_041_forged_x_forwarded_for_is_ignored(
    e2e_account: tuple[str, str], base_url: str, proxy_address: str
) -> None:
    logged = _sign_in(base_url, e2e_account, **{"X-Forwarded-For": FORGED_ADDRESS})
    assert logged != FORGED_ADDRESS
    assert logged != proxy_address
