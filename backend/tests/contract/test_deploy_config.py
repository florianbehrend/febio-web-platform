"""The staging stack as it runs on the VM (spec 005, research R1, R3, R8).

Resolves ``compose.yaml`` + ``deploy/compose.prod.yaml`` with ``docker compose config`` in
the VM's flat directory layout and checks what the deployed system exposes and trusts.
"""

import ipaddress
import re
from pathlib import Path
from typing import Any

import pytest

from tests.conftest import DEPLOY_DIR, REPO_ROOT, resolved_compose

BACKEND_SERVICES = ("migrate", "api", "worker", "scheduler")
PROD_ENVIRONMENT = {"IMAGE_REPOSITORY": "ghcr.io/example", "SITE_ADDRESS": "staging.example.org"}


@pytest.fixture(scope="module")
def prod(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    return resolved_compose(
        tmp_path_factory.mktemp("vm"), override="compose.prod.yaml", environment=PROD_ENVIRONMENT
    )


@pytest.fixture(scope="module")
def base(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    return resolved_compose(tmp_path_factory.mktemp("base"))


def _address(service: dict[str, Any]) -> str:
    return str(service["networks"]["default"]["ipv4_address"])


def test_req_dp_004_only_caddy_publishes_ports(prod: dict[str, Any]) -> None:
    published = {
        name: sorted(int(port["published"]) for port in service.get("ports", []))
        for name, service in prod["services"].items()
        if service.get("ports")
    }
    assert published == {"caddy": [80, 443, 443]}


def test_req_dp_005_secure_cookie_and_no_dummy_jobs(prod: dict[str, Any]) -> None:
    for name in BACKEND_SERVICES:
        environment = prod["services"][name]["environment"]
        assert environment["SESSION_COOKIE_SECURE"] == "true", name
        assert environment["DUMMY_JOBS_ENABLED"] == "false", name


def test_req_dp_011_trusted_addresses_chain(prod: dict[str, Any]) -> None:
    services = prod["services"]
    ipam = prod["networks"]["default"]["ipam"]["config"][0]
    subnet = ipaddress.ip_network(ipam["subnet"])
    dynamic_range = ipaddress.ip_network(ipam["ip_range"])
    caddy = ipaddress.ip_address(_address(services["caddy"]))
    assert caddy in subnet
    assert caddy not in dynamic_range
    assert services["frontend"]["environment"]["TRUSTED_PROXY_ADDRESS"] == str(caddy)
    assert services["api"]["environment"]["FORWARDED_ALLOW_IPS"] == _address(
        services["frontend"]
    )


def test_req_dp_020_all_compose_services_present(
    prod: dict[str, Any], base: dict[str, Any]
) -> None:
    assert set(prod["services"]) == set(base["services"]) | {"caddy"}


def test_req_dp_020_images_from_registry(prod: dict[str, Any]) -> None:
    for name in (*BACKEND_SERVICES, "frontend"):
        service = prod["services"][name]
        assert "build" not in service, name
        assert service["image"].startswith(PROD_ENVIRONMENT["IMAGE_REPOSITORY"] + "/"), name


def test_req_dp_020_caddy_serves_the_site_address(prod: dict[str, Any]) -> None:
    caddy = prod["services"]["caddy"]
    assert caddy["environment"]["SITE_ADDRESS"] == PROD_ENVIRONMENT["SITE_ADDRESS"]
    targets = {volume["target"] for volume in caddy["volumes"]}
    assert "/etc/caddy/Caddyfile" in targets
    caddyfile = (DEPLOY_DIR / "Caddyfile").read_text()
    assert "{$SITE_ADDRESS}" in caddyfile
    assert "reverse_proxy frontend:8080" in caddyfile


def test_req_dp_040_named_volumes(prod: dict[str, Any]) -> None:
    assert {"pgdata", "filedata", "caddy_data"} <= set(prod["volumes"])
    mounts = {
        volume["source"]
        for volume in prod["services"]["db"]["volumes"] + prod["services"]["api"]["volumes"]
    }
    assert {"pgdata", "filedata"} <= mounts


def test_req_dp_052_log_limits(prod: dict[str, Any]) -> None:
    for name, service in prod["services"].items():
        logging = service.get("logging", {})
        assert logging.get("driver") == "local", name
        assert logging.get("options", {}).get("max-size"), name


def test_req_dp_060_no_secrets_in_override() -> None:
    for path in (DEPLOY_DIR / "compose.prod.yaml", DEPLOY_DIR / "compose.ci.yaml"):
        text = path.read_text()
        assert not re.search(r"PASSWORD\s*[:=]\s*\S", text), path
        assert not re.search(r"://[^:/@\s]+:[^@\s]+@", text), path


def test_req_dp_060_vm_files_are_not_in_git() -> None:
    ignored = (REPO_ROOT / ".gitignore").read_text().splitlines()
    assert ".env" in ignored
    assert not (DEPLOY_DIR / ".env").exists()


def test_req_dp_004_ci_variant_matches_production(
    tmp_path: Path, prod: dict[str, Any]
) -> None:
    ci = resolved_compose(tmp_path, override="compose.ci.yaml")
    ci_published = {
        name for name, service in ci["services"].items() if service.get("ports")
    }
    assert ci_published == {"caddy"}
    assert _address(ci["services"]["caddy"]) == _address(prod["services"]["caddy"])
    assert (
        ci["services"]["frontend"]["environment"]["TRUSTED_PROXY_ADDRESS"]
        == prod["services"]["frontend"]["environment"]["TRUSTED_PROXY_ADDRESS"]
    )
