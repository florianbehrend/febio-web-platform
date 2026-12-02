"""US4 account commands against the real database (REQ-AU-024, REQ-AU-050 to REQ-AU-054)."""

import io

import pytest
from fastapi.testclient import TestClient

from febio_platform import identity
from febio_platform.app.accounts import main
from febio_platform.app.main import create_app
from tests.conftest import make_settings
from tests.integration.conftest import (
    NEW_TEST_PASSWORD,
    OTHER_TEST_PASSWORD,
    TEST_PASSWORD,
    TEST_SIGN_IN_NAME,
    MakeAccount,
)

pytestmark = pytest.mark.integration

SESSION = "/api/v1/auth/session"


def _run(argv: list[str], password: str | None = None) -> int:
    stdin = io.StringIO(f"{password}\n") if password is not None else io.StringIO()
    return main(argv, stdin=stdin)


def _messages(stderr: str) -> str:
    """Stderr without the JSON log lines the command writes there."""
    return "".join(line for line in stderr.splitlines(keepends=True) if not line.startswith("{"))


def _sign_in(name: str = TEST_SIGN_IN_NAME, password: str = TEST_PASSWORD) -> TestClient:
    """A client that tried to sign in; check ``.get(SESSION)`` to see whether it worked."""
    client = TestClient(create_app(make_settings()))
    client.post(SESSION, json={"sign_in_name": name, "password": password})
    return client


def _sign_in_status(name: str = TEST_SIGN_IN_NAME, password: str = TEST_PASSWORD) -> int:
    client = TestClient(create_app(make_settings()))
    return client.post(SESSION, json={"sign_in_name": name, "password": password}).status_code


@pytest.mark.usefixtures("clean_db")
def test_req_au_051_create_then_sign_in_works(capsys: pytest.CaptureFixture[str]) -> None:
    argv = ["create", "--sign-in-name", " Carl@Example.com ", "--display-name", "Carl"]
    assert _run([*argv, "--password-stdin"], OTHER_TEST_PASSWORD) == 0
    assert capsys.readouterr().out == "Account carl@example.com created.\n"
    assert _sign_in_status("carl@example.com", OTHER_TEST_PASSWORD) == 200


def test_req_au_051_duplicate_name_in_other_case_exits_1_and_changes_nothing(
    make_account: MakeAccount, capsys: pytest.CaptureFixture[str]
) -> None:
    make_account()
    argv = ["create", "--sign-in-name", "ANNA@example.com", "--display-name", "Other"]
    assert _run([*argv, "--password-stdin"], OTHER_TEST_PASSWORD) == 1
    assert _messages(capsys.readouterr().err) == (
        "Error: An account with the sign-in name anna@example.com already exists.\n"
    )
    assert [a.display_name for a in identity.list_accounts()] == ["Anna Example"]
    assert _sign_in_status(password=TEST_PASSWORD) == 200


@pytest.mark.usefixtures("clean_db")
def test_req_au_052_create_with_short_password_exits_1_naming_the_rule(
    capsys: pytest.CaptureFixture[str],
) -> None:
    argv = ["create", "--sign-in-name", "dora@example.com", "--display-name", "Dora"]
    assert _run([*argv, "--password-stdin"], "short-pw") == 1
    assert _messages(capsys.readouterr().err) == (
        "Error: The password must have at least 12 characters.\n"
    )
    assert identity.list_accounts() == []


def test_req_au_024_deactivate_ends_all_sessions_and_reports_count(
    make_account: MakeAccount, capsys: pytest.CaptureFixture[str]
) -> None:
    make_account()
    browsers = [_sign_in(), _sign_in()]
    assert all(b.get(SESSION).status_code == 200 for b in browsers)

    capsys.readouterr()  # drop the API's request log lines
    assert _run(["deactivate", "--sign-in-name", "Anna@Example.com"]) == 0
    assert capsys.readouterr().out == "Account anna@example.com deactivated; 2 sessions ended.\n"
    assert all(b.get(SESSION).status_code == 401 for b in browsers)
    refused = TestClient(create_app(make_settings())).post(
        SESSION, json={"sign_in_name": TEST_SIGN_IN_NAME, "password": TEST_PASSWORD}
    )
    assert refused.status_code == 401
    assert refused.json()["title"] == "Sign-in failed"


def test_req_au_024_set_password_ends_all_sessions_and_only_new_password_works(
    make_account: MakeAccount, capsys: pytest.CaptureFixture[str]
) -> None:
    make_account()
    browsers = [_sign_in(), _sign_in()]

    argv = ["set-password", "--sign-in-name", TEST_SIGN_IN_NAME, "--password-stdin"]
    capsys.readouterr()  # drop the API's request log lines
    assert _run(argv, NEW_TEST_PASSWORD) == 0
    assert capsys.readouterr().out == (
        "Password of account anna@example.com set; 2 sessions ended.\n"
    )
    assert all(b.get(SESSION).status_code == 401 for b in browsers)
    assert _sign_in_status(password=TEST_PASSWORD) == 401
    assert _sign_in_status(password=NEW_TEST_PASSWORD) == 200


def test_req_au_050_reactivate_allows_sign_in_again_old_sessions_stay_ended(
    make_account: MakeAccount, capsys: pytest.CaptureFixture[str]
) -> None:
    make_account()
    old = _sign_in()
    old_secret = old.cookies["febio_session"]
    assert _run(["deactivate", "--sign-in-name", TEST_SIGN_IN_NAME]) == 0
    assert _run(["reactivate", "--sign-in-name", TEST_SIGN_IN_NAME]) == 0
    assert capsys.readouterr().out.splitlines()[-1] == "Account anna@example.com reactivated."

    old.cookies.set("febio_session", old_secret, path="/api")
    assert old.get(SESSION).status_code == 401
    assert _sign_in_status() == 200


def test_req_au_054_list_shows_status_and_last_sign_in(
    make_account: MakeAccount, capsys: pytest.CaptureFixture[str]
) -> None:
    make_account()
    make_account(sign_in_name="bert@example.com", password=OTHER_TEST_PASSWORD, display_name="Bert")
    assert _sign_in_status() == 200
    assert _run(["deactivate", "--sign-in-name", "bert@example.com"]) == 0
    capsys.readouterr()

    assert _run(["list"]) == 0
    header, anna, bert = capsys.readouterr().out.splitlines()
    assert header.split() == [
        "SIGN-IN",
        "NAME",
        "DISPLAY",
        "NAME",
        "STATUS",
        "CREATED",
        "LAST",
        "SIGN-IN",
    ]
    assert anna.split()[:4] == ["anna@example.com", "Anna", "Example", "active"]
    assert anna.split()[-1].endswith("Z")
    assert bert.split()[:3] == ["bert@example.com", "Bert", "deactivated"]
    assert bert.split()[-1] == "never"


@pytest.mark.parametrize("command", ["set-password", "deactivate", "reactivate"])
def test_req_au_050_unknown_account_exits_1(
    command: str, clean_db: None, capsys: pytest.CaptureFixture[str]
) -> None:
    argv = [command, "--sign-in-name", "nobody@example.com"]
    password = NEW_TEST_PASSWORD if command == "set-password" else None
    if password is not None:
        argv.append("--password-stdin")
    assert _run(argv, password) == 1
    assert _messages(capsys.readouterr().err) == (
        "Error: No account with the sign-in name nobody@example.com exists.\n"
    )


@pytest.mark.usefixtures("clean_db")
def test_req_au_053_password_never_appears_in_output(capsys: pytest.CaptureFixture[str]) -> None:
    create = ["create", "--sign-in-name", "erik@example.com", "--display-name", "Erik"]
    assert _run([*create, "--password-stdin"], OTHER_TEST_PASSWORD) == 0
    assert _run([*create, "--password-stdin"], OTHER_TEST_PASSWORD) == 1
    set_password = ["set-password", "--sign-in-name", "erik@example.com", "--password-stdin"]
    assert _run(set_password, NEW_TEST_PASSWORD) == 0
    assert _run(set_password, "erik@example.com") == 1
    assert _run(["list"]) == 0
    captured = capsys.readouterr()
    output = captured.out + captured.err
    for secret in (OTHER_TEST_PASSWORD, NEW_TEST_PASSWORD, "$argon2"):
        assert secret not in output
