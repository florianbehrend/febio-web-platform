"""US6 authentication events are logged (REQ-AU-014, REQ-AU-060 to REQ-AU-063, REQ-AU-065)."""

import io
import json
from collections.abc import Iterator
from datetime import timedelta
from typing import Any
from uuid import UUID

import pytest
import structlog
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import select, update
from sqlalchemy.exc import OperationalError

from febio_platform import identity
from febio_platform.app.accounts import main
from febio_platform.app.main import create_app
from febio_platform.core.db import session_scope
from febio_platform.identity.internal import sessions
from febio_platform.identity.internal.models import Account, UserSession
from febio_platform.identity.internal.tokens import hash_secret
from tests.conftest import make_settings
from tests.integration.conftest import (
    NEW_TEST_PASSWORD,
    OTHER_TEST_PASSWORD,
    TEST_PASSWORD,
    TEST_SIGN_IN_NAME,
    WRONG_TEST_PASSWORD,
    MakeAccount,
    open_session,
)

pytestmark = pytest.mark.integration

SESSION = "/api/v1/auth/session"
PASSWORD = "/api/v1/auth/password"
Entries = list[dict[str, Any]]


@pytest.fixture
def auth_log() -> Iterator[Entries]:
    """Captured structlog entries including context variables such as ``request_id``."""
    with structlog.testing.capture_logs(
        processors=[structlog.contextvars.merge_contextvars]
    ) as entries:
        yield entries


def _events(entries: Entries, event: str) -> Entries:
    return [e for e in entries if e["event"] == event]


def _account_id(name: str = TEST_SIGN_IN_NAME) -> UUID:
    with session_scope() as db:
        account_id = db.scalar(select(Account.id).where(Account.sign_in_name == name))
    assert account_id is not None
    return account_id


def _session_id(secret: str) -> UUID:
    with session_scope() as db:
        session_id = db.scalar(
            select(UserSession.id).where(UserSession.token_hash == hash_secret(secret))
        )
    assert session_id is not None
    return session_id


def _sign_in(client: TestClient, name: str = TEST_SIGN_IN_NAME, password: str = TEST_PASSWORD):
    return client.post(
        SESSION,
        json={"sign_in_name": name, "password": password},
        headers={"X-Request-ID": "req-au-060"},
    )


def test_req_au_060_successful_sign_in_logs_one_sign_in_attempt_succeeded(
    make_account: MakeAccount, auth_log: Entries
) -> None:
    make_account()
    client = TestClient(create_app(make_settings()))
    assert _sign_in(client).status_code == 200

    [entry] = _events(auth_log, "sign_in_attempt")
    assert entry["log_level"] == "info"
    assert entry["outcome"] == "succeeded"
    assert entry["account_id"] == str(_account_id())
    assert entry["account_known"] is True
    assert entry["client_address"] == "testclient"
    assert entry["session_id"] == str(_session_id(client.cookies["febio_session"]))
    assert entry["request_id"] == "req-au-060"


def test_req_au_060_failed_and_rate_limited_and_unavailable_attempts_are_logged_with_outcome(
    make_account: MakeAccount, auth_log: Entries, monkeypatch: pytest.MonkeyPatch
) -> None:
    make_account()
    client = TestClient(create_app(make_settings()))
    for _ in range(5):
        assert _sign_in(client, password=WRONG_TEST_PASSWORD).status_code == 401
    assert _sign_in(client).status_code == 429

    def unreachable(*_: object) -> None:
        raise OperationalError("SELECT 1", {}, Exception("connection refused"))

    monkeypatch.setattr(sessions, "check_limits", unreachable)
    assert _sign_in(client).status_code == 503

    entries = _events(auth_log, "sign_in_attempt")
    assert [e["outcome"] for e in entries] == [
        *["failed"] * 5,
        "rate_limited",
        "service_unavailable",
    ]
    assert {e["log_level"] for e in entries} == {"warning"}
    assert all(e["request_id"] == "req-au-060" for e in entries)
    assert all(e["client_address"] == "testclient" for e in entries)
    assert all(e["account_id"] == str(_account_id()) for e in entries[:6])
    assert entries[5]["limit"] == "name"
    assert all("session_id" not in e for e in entries)


@pytest.mark.usefixtures("clean_db")
def test_req_au_061_unknown_name_is_logged_as_unknown_without_the_name(auth_log: Entries) -> None:
    client = TestClient(create_app(make_settings()))
    assert _sign_in(client, name="Nobody.Here@example.com").status_code == 401

    [entry] = _events(auth_log, "sign_in_attempt")
    assert entry["outcome"] == "failed"
    assert entry["account_known"] is False
    assert entry["account_id"] is None
    for entry in auth_log:
        assert "nobody.here" not in json.dumps(entry, default=str).casefold()


def _end_by_sign_out(client: TestClient, _: str) -> None:
    assert client.delete(SESSION).status_code == 204


def _end_by_idle_timeout(client: TestClient, secret: str) -> None:
    with session_scope() as db:
        db.execute(
            update(UserSession)
            .where(UserSession.token_hash == hash_secret(secret))
            .values(last_seen_at=UserSession.last_seen_at - timedelta(hours=9))
        )
    assert client.get(SESSION).status_code == 401


def _end_by_max_lifetime(client: TestClient, secret: str) -> None:
    with session_scope() as db:
        db.execute(
            update(UserSession)
            .where(UserSession.token_hash == hash_secret(secret))
            .values(expires_at=UserSession.created_at)
        )
    assert client.get(SESSION).status_code == 401


def _end_by_deactivation(_client: TestClient, _: str) -> None:
    identity.deactivate_account(TEST_SIGN_IN_NAME)


def _end_by_password_set(_client: TestClient, _: str) -> None:
    identity.set_password(TEST_SIGN_IN_NAME, SecretStr(NEW_TEST_PASSWORD))


def _end_by_password_change(_client: TestClient, _: str) -> None:
    other = TestClient(create_app(make_settings()))
    other.cookies.set("febio_session", open_session(), path="/api")
    response = other.post(
        PASSWORD, json={"current_password": TEST_PASSWORD, "new_password": NEW_TEST_PASSWORD}
    )
    assert response.status_code == 204


ENDINGS = {
    "signed_out": _end_by_sign_out,
    "idle_timeout": _end_by_idle_timeout,
    "max_lifetime": _end_by_max_lifetime,
    "account_deactivated": _end_by_deactivation,
    "password_set": _end_by_password_set,
    "password_changed": _end_by_password_change,
}


@pytest.mark.parametrize("reason", list(ENDINGS))
def test_req_au_062_each_session_end_reason_logs_one_session_ended(
    reason: str, make_account: MakeAccount, auth_log: Entries
) -> None:
    make_account()
    secret = open_session()
    client = TestClient(create_app(make_settings()))
    client.cookies.set("febio_session", secret, path="/api")

    ENDINGS[reason](client, secret)

    [entry] = _events(auth_log, "session_ended")
    assert entry["log_level"] == "info"
    assert entry["reason"] == reason
    assert entry["session_id"] == str(_session_id(secret))
    assert entry["account_id"] == str(_account_id())


def _cli(argv: list[str], password: str | None = None) -> int:
    stdin = io.StringIO(f"{password}\n" if password is not None else "")
    return main(argv, stdin=stdin)


def _log_lines(text: str) -> Entries:
    return [json.loads(line) for line in text.splitlines() if line.startswith("{")]


@pytest.mark.usefixtures("clean_db")
def test_req_au_063_account_commands_log_account_command_with_action_and_outcome(
    capsys: pytest.CaptureFixture[str],
) -> None:
    name = ["--sign-in-name", TEST_SIGN_IN_NAME]
    create = ["create", *name, "--display-name", "Anna", "--password-stdin"]
    open_sessions: list[str] = []
    runs: list[tuple[list[str], str | None, int]] = [
        (create, TEST_PASSWORD, 0),
        (create, TEST_PASSWORD, 1),
        (
            ["create", "--sign-in-name", "x", "--display-name", "X", "--password-stdin"],
            OTHER_TEST_PASSWORD,
            1,
        ),
        (["set-password", *name, "--password-stdin"], "short", 1),
        (["set-password", *name, "--password-stdin"], NEW_TEST_PASSWORD, 0),
        (["deactivate", *name], None, 0),
        (["reactivate", *name], None, 0),
        (["reactivate", "--sign-in-name", "nobody@example.com"], None, 1),
        (["list"], None, 0),
    ]
    stdout: list[str] = []
    entries: Entries = []
    for argv, password, code in runs:
        if argv[0] == "deactivate":
            open_sessions.append(open_session())
        assert _cli(argv, password) == code
        captured = capsys.readouterr()
        stdout.append(captured.out)
        entries += _log_lines(captured.err)

    commands = _events(entries, "account_command")
    account_id = str(_account_id())
    assert [(e["action"], e["outcome"], e.get("account_id")) for e in commands] == [
        ("create", "ok", account_id),
        ("create", "duplicate", None),
        ("create", "invalid_field", None),
        ("set_password", "rule_violation", None),
        ("set_password", "ok", account_id),
        ("deactivate", "ok", account_id),
        ("reactivate", "ok", account_id),
        ("reactivate", "not_found", None),
        ("list", "ok", None),
    ]
    assert {e["service"] for e in commands} == {"cli"}
    assert [e["level"] for e in commands] == [
        "info",
        "warning",
        "warning",
        "warning",
        "info",
        "info",
        "info",
        "warning",
        "info",
    ]
    assert commands[4]["sessions_ended"] == 0
    assert commands[5]["sessions_ended"] == 1
    assert [e["reason"] for e in _events(entries, "session_ended")] == ["account_deactivated"]
    assert all(not line.startswith("{") for out in stdout for line in out.splitlines())


def test_req_au_065_password_change_attempts_are_logged_with_outcome(
    signed_in_client: TestClient, auth_log: Entries
) -> None:
    client = signed_in_client

    def change(current: str, new: str) -> int:
        body = {"current_password": current, "new_password": new}
        return client.post(PASSWORD, json=body).status_code

    open_session()  # a second browser, ended by the change
    assert change(TEST_PASSWORD, NEW_TEST_PASSWORD) == 204
    assert change(WRONG_TEST_PASSWORD, OTHER_TEST_PASSWORD) == 403
    assert change(NEW_TEST_PASSWORD, "short") == 422
    anonymous = TestClient(create_app(make_settings()))
    for _ in range(4):
        assert _sign_in(anonymous, password=WRONG_TEST_PASSWORD).status_code == 401
    assert change(NEW_TEST_PASSWORD, OTHER_TEST_PASSWORD) == 429

    entries = _events(auth_log, "password_change_attempt")
    assert [(e["outcome"], e["log_level"]) for e in entries] == [
        ("changed", "info"),
        ("wrong_current_password", "warning"),
        ("rule_violation", "warning"),
        ("rate_limited", "warning"),
    ]
    assert {e["account_id"] for e in entries} == {str(_account_id())}
    assert entries[0]["sessions_ended"] == 1
    assert entries[2]["rule_id"] == "too_short"
    assert all("request_id" in e for e in entries)


def test_req_au_014_refused_cross_site_request_is_logged(auth_log: Entries) -> None:
    client = TestClient(create_app(make_settings()))
    response = client.post(
        SESSION,
        json={"sign_in_name": TEST_SIGN_IN_NAME, "password": TEST_PASSWORD},
        headers={"Origin": "https://evil.example", "Sec-Fetch-Site": "cross-site"},
    )
    assert response.status_code == 403

    [entry] = _events(auth_log, "cross_site_request_refused")
    assert entry["log_level"] == "warning"
    assert entry["method"] == "POST"
    assert entry["path"] == SESSION
    assert entry["origin"] == "https://evil.example"
    assert entry["sec_fetch_site"] == "cross-site"
    assert "request_id" in entry
    assert _events(auth_log, "sign_in_attempt") == []
