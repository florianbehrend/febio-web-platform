"""Password input of the account commands, without a database (REQ-AU-053)."""

import io

import pytest

from febio_platform.app import accounts


class FakeTerminal(io.StringIO):
    def isatty(self) -> bool:
        return True


def test_req_au_053_password_stdin_reads_one_line_without_the_newline() -> None:
    stdin = io.StringIO("first-line-password\nsecond line\n")
    password = accounts.read_password(password_stdin=True, stdin=stdin)
    assert password.get_secret_value() == "first-line-password"
    assert stdin.readline() == "second line\n"  # nothing beyond one line was consumed


def test_req_au_053_password_stdin_strips_windows_line_endings() -> None:
    password = accounts.read_password(True, io.StringIO("pw-with-crlf-ending\r\n"))
    assert password.get_secret_value() == "pw-with-crlf-ending"


def test_req_au_053_no_terminal_without_password_stdin_is_a_usage_error() -> None:
    with pytest.raises(accounts.UsageError, match="--password-stdin"):
        accounts.read_password(False, io.StringIO(""))


def test_req_au_053_prompt_asks_twice_and_rejects_a_mismatch(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    answers = iter(["first-password-typed", "second-password-typed"])
    monkeypatch.setattr(accounts.getpass, "getpass", lambda _prompt: next(answers))
    with pytest.raises(accounts.RejectedInput, match="do not match"):
        accounts.read_password(False, FakeTerminal())


def test_req_au_053_prompt_returns_the_password_when_both_match(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(accounts.getpass, "getpass", lambda _prompt: "same-password-twice")
    password = accounts.read_password(False, FakeTerminal())
    assert password.get_secret_value() == "same-password-twice"


def test_req_au_053_password_argument_is_refused_with_exit_2(
    capsys: pytest.CaptureFixture[str],
) -> None:
    code = accounts.main(
        ["create", "--sign-in-name", "a@example.com", "--display-name", "A", "--password", "x"]
    )
    assert code == 2
    assert "x" not in capsys.readouterr().out
