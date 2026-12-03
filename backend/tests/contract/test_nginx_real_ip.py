"""nginx accepts a forwarded client address only from Caddy (REQ-DP-011, spec 005 research R3)."""

import re

from tests.conftest import REPO_ROOT

NGINX_CONF = REPO_ROOT / "frontend" / "nginx.conf"
DOCKERFILE = REPO_ROOT / "frontend" / "Dockerfile"


def _directives() -> list[str]:
    lines = (line.split("#", 1)[0].strip() for line in NGINX_CONF.read_text().splitlines())
    return [line for line in lines if line]


def test_req_dp_011_nginx_trusts_only_trusted_proxy_address() -> None:
    directives = _directives()
    assert "set_real_ip_from ${TRUSTED_PROXY_ADDRESS};" in directives
    assert "real_ip_header X-Forwarded-For;" in directives
    assert not any(line.startswith("real_ip_recursive on") for line in directives)
    assert len([line for line in directives if line.startswith("set_real_ip_from")]) == 1


def test_req_dp_011_nginx_still_replaces_forwarded_for() -> None:
    assert "proxy_set_header X-Forwarded-For $remote_addr;" in _directives()


def test_req_dp_011_frontend_image_defaults_to_caddy_address() -> None:
    assert re.search(r"^ENV TRUSTED_PROXY_ADDRESS=10\.231\.250\.11$", DOCKERFILE.read_text(), re.M)
