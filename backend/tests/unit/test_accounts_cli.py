"""US4 account commands: arguments and output, without a database (REQ-AU-050, REQ-AU-053,
REQ-AU-054)."""

import io
import re
from datetime import UTC, datetime

import pytest

from febio_platform import identity
from febio_platform.app import accounts

PASSWORD = "cli-unit-test-pw-2026"

#: Each sub-command with its required arguments.
COMMANDS = {
    "create": ["create", "--sign-in-name", "a@example.com", "--display-name", "A"],
    "set-password": ["set-password", "--sign-in-name", "a@example.com"],
    "deactivate": ["deactivate", "--sign-in-name", "a@example.com"],
    "reactivate": ["reactivate", "--sign-in-name", "a@example.com"],
    "list": ["list"],
}


class FakeTerminal(io.StringIO):
    def isatty(self) -> bool:
        return True


@pytest.mark.parametrize("argv", COMMANDS.values(), ids=COMMANDS.keys())
def test_req_au_053_no_command_accepts_a_password_argument(
    argv: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    assert accounts.main([*argv, "--password", PASSWORD]) == 2
    captured = capsys.readouterr()
    assert PASSWORD not in captured.out + captured.err


@pytest.mark.parametrize("command", ["create", "set-password"])
def test_req_au_053_without_terminal_and_without_password_stdin_exits_2(
    command: str, capsys: pytest.CaptureFixture[str]
) -> None:
    assert accounts.main(COMMANDS[command], stdin=io.StringIO(PASSWORD + "\n")) == 2
    assert "--password-stdin" in capsys.readouterr().err


def test_req_au_053_password_stdin_reads_exactly_one_line() -> None:
    stdin = io.StringIO(f"{PASSWORD}\nnext line\n")
    assert accounts.read_password(True, stdin).get_secret_value() == PASSWORD
    assert stdin.read() == "next line\n"


@pytest.mark.parametrize("command", ["create", "set-password"])
def test_req_au_053_prompt_mismatch_exits_1(
    command: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    answers = iter([PASSWORD, PASSWORD + "-other"])
    monkeypatch.setattr(accounts.getpass, "getpass", lambda _prompt: next(answers))
    assert accounts.main(COMMANDS[command], stdin=FakeTerminal()) == 1
    captured = capsys.readouterr()
    assert captured.err == "Error: The passwords do not match.\n"
    assert PASSWORD not in captured.out + captured.err


def test_req_au_050_all_five_sub_commands_exist() -> None:
    parser = accounts.build_parser()
    for argv in COMMANDS.values():
        assert parser.parse_args(argv).command == argv[0]


def test_req_au_054_list_prints_columns_without_password_data(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    records = [
        identity.AccountRecord(
            sign_in_name="anna@example.com",
            display_name="Anna Example",
            is_active=True,
            created_at=datetime(2026, 12, 1, 9, 30, tzinfo=UTC),
            last_sign_in_at=datetime(2026, 12, 2, 10, 0, 5, tzinfo=UTC),
        ),
        identity.AccountRecord(
            sign_in_name="bert.with.a.long.name@example.com",
            display_name="Bert",
            is_active=False,
            created_at=datetime(2026, 12, 1, 9, 45, tzinfo=UTC),
            last_sign_in_at=None,
        ),
    ]
    monkeypatch.setattr(identity, "list_accounts", lambda: records)
    assert accounts.main(["list"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert [re.split(r"\s{2,}", line.strip()) for line in lines] == [
        ["SIGN-IN NAME", "DISPLAY NAME", "STATUS", "CREATED", "LAST SIGN-IN"],
        [
            "anna@example.com",
            "Anna Example",
            "active",
            "2026-12-01T09:30:00Z",
            "2026-12-02T10:00:05Z",
        ],
        [
            "bert.with.a.long.name@example.com",
            "Bert",
            "deactivated",
            "2026-12-01T09:45:00Z",
            "never",
        ],
    ]
    header, anna, bert = lines
    assert anna.index("active") == bert.index("deactivated") == header.index("STATUS")
    assert anna.index("2026-12-02") == bert.index("never") == header.index("LAST SIGN-IN")
    assert "argon2" not in "\n".join(lines)


def test_req_au_054_list_without_accounts_prints_the_header(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(identity, "list_accounts", lambda: [])
    assert accounts.main(["list"]) == 0
    assert capsys.readouterr().out == (
        "SIGN-IN NAME  DISPLAY NAME  STATUS  CREATED  LAST SIGN-IN\n"
    )
