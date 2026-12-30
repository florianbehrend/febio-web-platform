"""Account administration commands (specs/004-user-auth/contracts/account-cli.md, research R8).

    python -m febio_platform.app.accounts create --sign-in-name NAME --display-name NAME
    python -m febio_platform.app.accounts set-password --sign-in-name NAME
    python -m febio_platform.app.accounts deactivate --sign-in-name NAME
    python -m febio_platform.app.accounts reactivate --sign-in-name NAME
    python -m febio_platform.app.accounts grant-admin --sign-in-name NAME
    python -m febio_platform.app.accounts revoke-admin --sign-in-name NAME
    python -m febio_platform.app.accounts list

Passwords come only from a hidden prompt or, with ``--password-stdin``, from one line of
standard input; there is no password argument (REQ-AU-053). Exit codes: 0 success, 1 rejected
input, 2 usage or configuration error, 3 database unreachable.

Log entries (``account_command``, ``session_ended``; service ``cli``) go to stderr, so that
stdout carries only the messages and the ``list`` table.

Spec 013 (contracts/accounts-cli.md): ``grant-admin`` names the first administrator. Every
command runs in one transaction: it finds the account, calls the core function of ``identity``
and writes the entry in the administration record with the actor "server command"
(REQ-AD-065), then logs ``account_command`` after the commit, or with the refusal (research
R11). No command may leave the platform without an active administrator (REQ-AD-004). A command
that finds the account already in the asked state writes no entry and logs the outcome
``unchanged`` (REQ-AD-069).
"""

import argparse
import getpass
import sys
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import TextIO

import structlog
from pydantic import SecretStr
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from febio_platform import administration, identity
from febio_platform.core.config import load_settings_or_exit
from febio_platform.core.db import session_scope
from febio_platform.core.logging import configure_logging

EXIT_OK = 0
EXIT_REJECTED = 1
EXIT_USAGE = 2
EXIT_DATABASE_UNREACHABLE = 3

LIST_COLUMNS = (
    "SIGN-IN NAME",
    "DISPLAY NAME",
    "STATUS",
    "CREATED",
    "LAST SIGN-IN",
    "ADMINISTRATOR",
)

log = structlog.get_logger(__name__)

#: Errors that refuse a command (exit 1), with their ``account_command`` outcome.
_OUTCOMES: dict[type[Exception], str] = {
    identity.DuplicateSignInName: "duplicate",
    identity.AccountNotFound: "not_found",
    identity.PasswordRuleViolation: "rule_violation",
    identity.InvalidAccountField: "invalid_field",
    identity.LastAdministrator: "last_administrator",
    identity.AccountDeactivated: "deactivated",
}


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
        ("grant-admin", "make an active account an administrator"),
        ("revoke-admin", "take the administrator role back"),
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
            "yes" if r.is_administrator else "no",
        )
        for r in records
    ]
    widths = [max(len(row[i]) for row in rows) for i in range(len(LIST_COLUMNS))]
    return "\n".join(
        "  ".join(cell.ljust(width) for cell, width in zip(row, widths, strict=True)).rstrip()
        for row in rows
    )


@contextmanager
def _account_command(action: str) -> Iterator[dict[str, object]]:
    """Log one ``account_command`` entry when the block ends (REQ-AU-063).

    The block adds ``account_id`` and ``sessions_ended`` to the yielded fields once known, and
    ``outcome`` when it is not ``ok`` (``unchanged``, REQ-AD-069).
    Written after the transaction inside the block has committed, or with the refusal
    (research R11). Never a name (REQ-AU-061).
    """
    fields: dict[str, object] = {}
    try:
        yield fields
    except tuple(_OUTCOMES) as exc:
        log.warning("account_command", action=action, outcome=_OUTCOMES[type(exc)], **fields)
        raise
    outcome = fields.pop("outcome", "ok")
    log.info("account_command", action=action, outcome=outcome, **fields)


def _record(
    session: Session,
    action: str,
    account: identity.AccountRecord,
    details: dict[str, object] | None = None,
) -> None:
    """The entry of a command, in the transaction of its change (REQ-AD-065). If it cannot
    be written, the change is rolled back with it."""
    administration.record_command(
        session,
        action,
        target_kind="account",
        target_id=account.account_id,
        target_name=account.display_name,
        details=details,
    )


def _changed(change: identity.AccountChange, fields: dict[str, object]) -> bool:
    """Whether the command changed the account; if not, it writes no entry (REQ-AD-069)."""
    if not change.changed:
        fields["outcome"] = "unchanged"
    return change.changed


def _create(args: argparse.Namespace, stdin: TextIO) -> str:
    password = read_password(args.password_stdin, stdin)
    with _account_command("create") as fields, session_scope() as session:
        account = identity.add_account(
            args.sign_in_name, args.display_name, password, session=session
        )
        fields["account_id"] = str(account.account_id)
        _record(session, "account_created", account)
    return f"Account {account.sign_in_name} created."


def _found(
    args: argparse.Namespace, session: Session, fields: dict[str, object]
) -> identity.AccountRecord:
    account = identity.account_by_sign_in_name(args.sign_in_name, session=session)
    fields["account_id"] = str(account.account_id)
    return account


def _set_password(args: argparse.Namespace, stdin: TextIO) -> str:
    password = read_password(args.password_stdin, stdin)
    with _account_command("set_password") as fields, session_scope() as session:
        # The account id is logged only once the password met the rules, as before spec 013.
        account = _found(args, session, {})
        # Not temporary: the command is the way back in when no administrator can sign in
        # (REQ-AD-024).
        change = identity.set_permanent_password(account.account_id, password, session=session)
        fields["account_id"] = str(account.account_id)
        fields["sessions_ended"] = change.sessions_ended
        _record(
            session,
            "password_set_by_command",
            change.account,
            {"sessions_ended": change.sessions_ended},
        )
    ended = _sessions_ended(change.sessions_ended)
    return f"Password of account {account.sign_in_name} set; {ended}."


def _deactivate(args: argparse.Namespace, _stdin: TextIO) -> str:
    with _account_command("deactivate") as fields, session_scope() as session:
        account = _found(args, session, fields)
        change = identity.deactivate(account.account_id, session=session)
        fields["sessions_ended"] = change.sessions_ended
        if _changed(change, fields):
            _record(
                session,
                "account_deactivated",
                change.account,
                {"sessions_ended": change.sessions_ended, "role_removed": change.role_removed},
            )
    message = (
        f"Account {account.sign_in_name} deactivated; {_sessions_ended(change.sessions_ended)}"
    )
    if change.role_removed:
        message += "; administrator role removed"
    return message + "."


def _reactivate(args: argparse.Namespace, _stdin: TextIO) -> str:
    with _account_command("reactivate") as fields, session_scope() as session:
        account = _found(args, session, fields)
        change = identity.reactivate(account.account_id, session=session)
        if _changed(change, fields):
            _record(session, "account_reactivated", change.account)
    # The same line when it already was active, as before spec 013 (REQ-AD-051).
    return f"Account {account.sign_in_name} reactivated."


def _grant_admin(args: argparse.Namespace, _stdin: TextIO) -> str:
    with _account_command("grant_admin") as fields, session_scope() as session:
        account = _found(args, session, fields)
        change = identity.grant_administrator(account.account_id, session=session)
        if _changed(change, fields):
            _record(session, "administrator_granted", change.account)
    if not change.changed:
        return f"Account {account.sign_in_name} is already an administrator."
    return f"Account {account.sign_in_name} is now an administrator."


def _revoke_admin(args: argparse.Namespace, _stdin: TextIO) -> str:
    with _account_command("revoke_admin") as fields, session_scope() as session:
        account = _found(args, session, fields)
        change = identity.revoke_administrator(account.account_id, session=session)
        if _changed(change, fields):
            _record(session, "administrator_revoked", change.account)
    if not change.changed:
        return f"Account {account.sign_in_name} is not an administrator."
    return f"Account {account.sign_in_name} is no longer an administrator."


def _list(_args: argparse.Namespace, _stdin: TextIO) -> str:
    # A read: no entry in the administration record (REQ-AD-068).
    with _account_command("list"), session_scope() as session:
        return format_account_table(identity.account_records(session=session))


COMMANDS: dict[str, Callable[[argparse.Namespace, TextIO], str]] = {
    "create": _create,
    "set-password": _set_password,
    "deactivate": _deactivate,
    "reactivate": _reactivate,
    "grant-admin": _grant_admin,
    "revoke-admin": _revoke_admin,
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
        identity.LastAdministrator,
        identity.AccountDeactivated,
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
