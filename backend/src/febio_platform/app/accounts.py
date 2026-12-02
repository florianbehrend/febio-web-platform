"""Account administration commands (specs/004-user-auth/contracts/account-cli.md, research R8).

    python -m febio_platform.app.accounts create --sign-in-name NAME --display-name NAME

Passwords come only from a hidden prompt or, with ``--password-stdin``, from one line of
standard input; there is no password argument (REQ-AU-053). Exit codes: 0 success, 1 rejected
input, 2 usage or configuration error, 3 database unreachable.
"""

import argparse
import getpass
import sys
from collections.abc import Sequence
from typing import TextIO

from pydantic import SecretStr
from sqlalchemy.exc import OperationalError

from febio_platform import identity
from febio_platform.core.config import load_settings_or_exit

EXIT_OK = 0
EXIT_REJECTED = 1
EXIT_USAGE = 2
EXIT_DATABASE_UNREACHABLE = 3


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


def _create(args: argparse.Namespace, stdin: TextIO) -> str:
    password = read_password(args.password_stdin, stdin)
    record = identity.create_account(args.sign_in_name, args.display_name, password)
    return f"Account {record.sign_in_name} created."


def main(argv: Sequence[str] | None = None, stdin: TextIO | None = None) -> int:
    """Run one command; return the exit code."""
    try:
        args = build_parser().parse_args(argv)
    except SystemExit as exc:  # argparse already printed the usage error
        return exc.code if isinstance(exc.code, int) else EXIT_USAGE
    load_settings_or_exit()
    stdin = stdin or sys.stdin
    try:
        message = _create(args, stdin)
    except UsageError as exc:
        sys.stderr.write(f"Error: {exc}\n")
        return EXIT_USAGE
    except (
        RejectedInput,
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
