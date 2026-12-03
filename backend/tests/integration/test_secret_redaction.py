"""US6 passwords, hashes and session secrets never leak (REQ-AU-064, SC-007)."""

import io
import json
from typing import Any

import pytest
from fastapi.testclient import TestClient

from febio_platform.app.accounts import main
from febio_platform.app.main import create_app
from febio_platform.core.logging import configure_logging
from tests.conftest import make_settings, openapi_schema
from tests.integration.conftest import (
    NEW_TEST_PASSWORD,
    TEST_PASSWORD,
    TEST_PASSWORDS,
    TEST_SIGN_IN_NAME,
    WRONG_TEST_PASSWORD,
)

pytestmark = pytest.mark.integration

SESSION = "/api/v1/auth/session"
PASSWORD = "/api/v1/auth/password"
HASH_PREFIX = "$argon2id$"
PASSWORD_FIELDS = {"password", "current_password", "new_password"}


def _sign_in(password: str) -> TestClient:
    client = TestClient(create_app(make_settings()))
    client.post(SESSION, json={"sign_in_name": TEST_SIGN_IN_NAME, "password": password})
    return client


@pytest.mark.usefixtures("clean_db")
def test_req_au_064_full_flow_logs_contain_no_password_hash_or_secret(
    capsys: pytest.CaptureFixture[str],
) -> None:
    create = ["create", "--sign-in-name", TEST_SIGN_IN_NAME, "--display-name", "Anna"]
    assert main([*create, "--password-stdin"], stdin=io.StringIO(f"{TEST_PASSWORD}\n")) == 0
    configure_logging(make_settings(log_level="DEBUG"), "api")

    first = _sign_in(TEST_PASSWORD)
    assert _sign_in(WRONG_TEST_PASSWORD).cookies.get("febio_session") is None
    second = _sign_in(TEST_PASSWORD)
    secrets = [first.cookies["febio_session"], second.cookies["febio_session"]]
    wrong = {"current_password": WRONG_TEST_PASSWORD, "new_password": NEW_TEST_PASSWORD}
    assert first.post(PASSWORD, json=wrong).status_code == 403
    right = {"current_password": TEST_PASSWORD, "new_password": NEW_TEST_PASSWORD}
    assert first.post(PASSWORD, json=right).status_code == 204
    assert first.delete(SESSION).status_code == 204
    third = _sign_in(NEW_TEST_PASSWORD)
    secrets.append(third.cookies["febio_session"])
    assert main(["deactivate", "--sign-in-name", TEST_SIGN_IN_NAME]) == 0

    captured = capsys.readouterr()
    output = captured.out + captured.err
    for event in ("sign_in_attempt", "password_change_attempt", "session_ended", "account_command"):
        assert f'"event": "{event}"' in output
    for secret in (*TEST_PASSWORDS, *secrets, HASH_PREFIX):
        assert secret not in output


@pytest.mark.usefixtures("clean_db")
def test_req_au_064_error_responses_never_echo_submitted_passwords() -> None:
    client = TestClient(create_app(make_settings()))
    too_long = "leak-marker-" + "x" * 1100
    bodies = [
        {"sign_in_name": TEST_SIGN_IN_NAME, "password": WRONG_TEST_PASSWORD},
        {"sign_in_name": TEST_SIGN_IN_NAME, "password": too_long},
        {"sign_in_name": "", "password": WRONG_TEST_PASSWORD},
        {"sign_in_name": TEST_SIGN_IN_NAME, "password": WRONG_TEST_PASSWORD, "x": TEST_PASSWORD},
    ]
    responses = [client.post(SESSION, json=body) for body in bodies]
    assert [r.status_code for r in responses] == [401, 422, 422, 422]
    for response in responses:
        for secret in (WRONG_TEST_PASSWORD, TEST_PASSWORD, "leak-marker"):
            assert secret not in response.text


def _password_properties(node: Any) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    if isinstance(node, dict):
        for key, value in node.get("properties", {}).items():
            if key in PASSWORD_FIELDS:
                found.append(value)
        for value in node.values():
            found += _password_properties(value)
    elif isinstance(node, list):
        for value in node:
            found += _password_properties(value)
    return found


def test_req_au_064_openapi_description_contains_no_example_passwords() -> None:
    schema = openapi_schema()
    text = json.dumps(schema)
    for secret in (*TEST_PASSWORDS, HASH_PREFIX):
        assert secret not in text
    fields = _password_properties(schema)
    assert len(fields) == 3
    for field in fields:
        assert not {"example", "examples", "default"} & set(field)
