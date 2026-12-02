"""Account administration commands (specs/004-user-auth/contracts/account-cli.md, research R8).

    python -m febio_platform.app.accounts create --sign-in-name NAME --display-name NAME
    python -m febio_platform.app.accounts set-password --sign-in-name NAME
    python -m febio_platform.app.accounts deactivate --sign-in-name NAME
    python -m febio_platform.app.accounts reactivate --sign-in-name NAME
    python -m febio_platform.app.accounts list

Passwords come only from a hidden prompt or, with ``--password-stdin``, from one line of
standard input; there is no password argument (REQ-AU-053). Exit codes: 0 success, 1 rejected
input, 2 usage or configuration error, 3 database unreachable.

Log entries (``account_command``, ``session_ended``; service ``cli``) go to stderr, so that
stdout carries only the messages and the ``list`` table.
"""

import argparse
import getpass
import sys
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from typing import TextIO

from pydantic import SecretStr
from sqlalchemy.exc import OperationalError

from febio_platform import identity
from febio_platform.core.config import load_settings_or_exit
from febio_platform.core.logging import configure_logging

EXIT_OK = 0
EXIT_REJECTED = 1
EXIT_USAGE = 2
EXIT_DATABASE_UNREACHABLE = 3

LIST_COLUMNS = ("SIGN-IN NAME", "DISPLAY NAME", "STATUS", "CREATED", "LAST SIGN-IN")


class UsageError(Exception):
    """The command cannot run as given (exit 2)."""


class RejectedInput(Exception):
    """The input was refused (exit 1)."""


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m febio_platform.app.accounts",
        description="Manage platform accounts. Passwords are never accepted as arguments.",
        allow_abbrev=False,
    )
    commands = parser.add_subparsers(dest="command", required=True, metavar="COMMAND")

    create = commands.add_parser("create", help="create an active account", allow_abbrev=False)
    create.add_argument("--sign-in-name", required=True)
    create.add_argument("--display-name", required=True)
    _add_password_stdin(create)

    set_password = commands.add_parser(
        "set-password",
        help="replace the password and end all of the account's sessions",
        allow_abbrev=False,
    )
    set_password.add_argument("--sign-in-name", required=True)
    _add_password_stdin(set_password)

    for name, help_text in (
        ("deactivate", "deactivate the account and end all of its sessions"),
        ("reactivate", "reactivate the account (old sessions stay ended)"),
    ):
        command = commands.add_parser(name, help=help_text, allow_abbrev=False)
        command.add_argument("--sign-in-name", required=True)

    commands.add_parser("list", help="print all accounts", allow_abbrev=False)
    return parser


def _add_password_stdin(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--password-stdin",
        action="store_true",
        help="read the password from one line of standard input instead of a prompt",
    )


def read_password(password_stdin: bool, stdin: TextIO) -> SecretStr:
    """Read a password without ever echoing it (REQ-AU-053)."""
    if password_stdin:
        return SecretStr(stdin.readline().removesuffix("\n").removesuffix("\r"))
    if not stdin.isatty():
        raise UsageError("No terminal for the password prompt; use --password-stdin.")
    first = getpass.getpass("Password: ")
    second = getpass.getpass("Repeat password: ")
    if first != second:
        raise RejectedInput("The passwords do not match.")
    return SecretStr(first)


def _sessions_ended(count: int) -> str:
    return f"{count} session{'' if count == 1 else 's'} ended"


def _timestamp(value: datetime | None) -> str:
    return value.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ") if value else "never"


def format_account_table(records: Sequence[identity.AccountRecord]) -> str:
    """Fixed-width table with no password data (REQ-AU-054)."""
    rows = [LIST_COLUMNS] + [
        (
            r.sign_in_name,
            r.display_name,
            "active" if r.is_active else "deactivated",
            _timestamp(r.created_at),
            _timestamp(r.last_sign_in_at),
        )
        for r in records
    ]
    widths = [max(len(row[i]) for row in rows) for i in range(len(LIST_COLUMNS))]
    return "\n".join(
        "  ".join(cell.ljust(width) for cell, width in zip(row, widths, strict=True)).rstrip()
        for row in rows
    )


def _create(args: argparse.Namespace, stdin: TextIO) -> str:
    password = read_password(args.password_stdin, stdin)
    record = identity.create_account(args.sign_in_name, args.display_name, password)
    return f"Account {record.sign_in_name} created."


def _shown_name(args: argparse.Namespace) -> str:
    """The sign-in name as stored: trimmed and lower-cased (REQ-AU-004)."""
    return str(args.sign_in_name).strip().casefold()


def _set_password(args: argparse.Namespace, stdin: TextIO) -> str:
    password = read_password(args.password_stdin, stdin)
    ended = identity.set_password(args.sign_in_name, password)
    return f"Password of account {_shown_name(args)} set; {_sessions_ended(ended)}."


def _deactivate(args: argparse.Namespace, _stdin: TextIO) -> str:
    ended = identity.deactivate_account(args.sign_in_name)
    return f"Account {_shown_name(args)} deactivated; {_sessions_ended(ended)}."


def _reactivate(args: argparse.Namespace, _stdin: TextIO) -> str:
    identity.reactivate_account(args.sign_in_name)
    return f"Account {_shown_name(args)} reactivated."


def _list(_args: argparse.Namespace, _stdin: TextIO) -> str:
    return format_account_table(identity.list_accounts())


COMMANDS: dict[str, Callable[[argparse.Namespace, TextIO], str]] = {
    "create": _create,
    "set-password": _set_password,
    "deactivate": _deactivate,
    "reactivate": _reactivate,
    "list": _list,
}


def main(argv: Sequence[str] | None = None, stdin: TextIO | None = None) -> int:
    """Run one command; return the exit code."""
    parser = build_parser()
    try:
        args, unknown = parser.parse_known_args(argv)
    except SystemExit as exc:  # argparse already printed the usage error
        return exc.code if isinstance(exc.code, int) else EXIT_USAGE
    if unknown:
        # argparse would echo the values, which may be a password typed as an argument.
        parser.print_usage(sys.stderr)
        sys.stderr.write(
            "Error: Unknown arguments. Passwords are never accepted as arguments; "
            "use the prompt or --password-stdin.\n"
        )
        return EXIT_USAGE
    configure_logging(load_settings_or_exit(), "cli", stream=sys.stderr)
    stdin = stdin or sys.stdin
    try:
        message = COMMANDS[args.command](args, stdin)
    except UsageError as exc:
        sys.stderr.write(f"Error: {exc}\n")
        return EXIT_USAGE
    except (
        RejectedInput,
        identity.AccountNotFound,
        identity.DuplicateSignInName,
        identity.PasswordRuleViolation,
        identity.InvalidAccountField,
    ) as exc:
        sys.stderr.write(f"Error: {exc}\n")
        return EXIT_REJECTED
    except OperationalError:
        sys.stderr.write("Error: The database is unreachable.\n")
        return EXIT_DATABASE_UNREACHABLE
    sys.stdout.write(message + "\n")
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
