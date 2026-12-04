"""The client address survives Caddy and nginx (spec 005, REQ-DP-010, REQ-DP-011, REQ-DP-004).

Runs against the CI variant of the staging stack:
``COMPOSE_FILE=compose.yaml:deploy/compose.ci.yaml docker compose up``, with
``E2E_CADDY_URL`` pointing at Caddy. Skipped otherwise.
"""

import json
import os
import socket
import subprocess

import httpx
import pytest

from tests.conftest import REPO_ROOT
from tests.e2e.test_client_address import FORGED_ADDRESS, _sign_in

CADDY_URL = os.environ.get("E2E_CADDY_URL", "")

pytestmark = [
    pytest.mark.e2e,
    pytest.mark.skipif(not CADDY_URL, reason="E2E_CADDY_URL not set (staging stack not running)"),
]


@pytest.fixture(scope="module")
def proxy_addresses() -> set[str]:
    """Fixed addresses of Caddy and nginx in the running stack."""
    resolved = json.loads(
        subprocess.run(
            ["docker", "compose", "config", "--format", "json"],
            cwd=REPO_ROOT,
            check=True,
            capture_output=True,
            text=True,
        ).stdout
    )
    return {
        str(resolved["services"][name]["networks"]["default"]["ipv4_address"])
        for name in ("caddy", "frontend")
    }


def test_req_dp_001_health_through_caddy() -> None:
    response = httpx.get(f"{CADDY_URL}/api/v1/health", timeout=10)
    assert response.status_code == 200, response.text


def test_req_dp_010_client_address_through_caddy(
    e2e_account: tuple[str, str], proxy_addresses: set[str]
) -> None:
    logged = _sign_in(CADDY_URL, e2e_account)
    assert logged not in proxy_addresses


def test_req_dp_011_forged_forwarded_header_ignored(
    e2e_account: tuple[str, str], proxy_addresses: set[str]
) -> None:
    honest = _sign_in(CADDY_URL, e2e_account)
    forged = _sign_in(CADDY_URL, e2e_account, **{"X-Forwarded-For": FORGED_ADDRESS})
    assert forged != FORGED_ADDRESS
    assert forged not in proxy_addresses
    assert forged == honest


@pytest.mark.parametrize("port", [8000, 4200])
def test_req_dp_004_internal_ports_not_published(port: int) -> None:
    with pytest.raises(OSError), socket.create_connection(("127.0.0.1", port), timeout=3):
        pass
