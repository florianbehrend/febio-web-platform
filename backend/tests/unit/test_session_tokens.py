"""Session secrets and the session cookie (REQ-AU-005, REQ-AU-010, REQ-AU-025, REQ-AU-026)."""

import re

from starlette.responses import Response

from febio_platform.identity.internal import tokens

URL_SAFE = re.compile(r"^[A-Za-z0-9_-]+$")


def _cookie_parts(header: str) -> set[str]:
    return {part.strip().lower() for part in header.split(";")}


def test_req_au_005_each_new_secret_is_different() -> None:
    secrets = [tokens.new_secret() for _ in range(1000)]
    assert len(set(secrets)) == 1000
    for secret in secrets:
        assert len(secret) >= 43
        assert URL_SAFE.match(secret)


def test_req_au_026_stored_hash_is_32_bytes_and_not_the_secret() -> None:
    secret = tokens.new_secret()
    digest = tokens.hash_secret(secret)
    assert isinstance(digest, bytes)
    assert len(digest) == 32
    assert secret.encode() not in digest
    assert tokens.hash_secret(secret) == digest


def test_req_au_025_cookie_is_httponly_samesite_strict_path_api_with_max_age() -> None:
    response = Response()
    tokens.set_session_cookie(response, "abc123", max_age=3600, secure=False)
    header = response.headers["set-cookie"]
    assert header.startswith("febio_session=abc123;")
    parts = _cookie_parts(header)
    assert {"httponly", "path=/api", "samesite=strict", "max-age=3600"} <= parts


def test_req_au_025_cookie_has_secure_only_when_setting_is_true() -> None:
    insecure, secure = Response(), Response()
    tokens.set_session_cookie(insecure, "abc", max_age=10, secure=False)
    tokens.set_session_cookie(secure, "abc", max_age=10, secure=True)
    assert "secure" not in _cookie_parts(insecure.headers["set-cookie"])
    assert "secure" in _cookie_parts(secure.headers["set-cookie"])


def test_req_au_010_clearing_cookie_sets_max_age_0() -> None:
    response = Response()
    tokens.clear_session_cookie(response, secure=True)
    parts = _cookie_parts(response.headers["set-cookie"])
    assert {"max-age=0", "httponly", "path=/api", "samesite=strict", "secure"} <= parts

    header = tokens.clear_cookie_header(secure=False)
    assert header.startswith("febio_session=")
    parts = _cookie_parts(header)
    assert {"max-age=0", "httponly", "path=/api", "samesite=strict"} <= parts
    assert "secure" not in parts
