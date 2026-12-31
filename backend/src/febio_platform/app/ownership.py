"""Ownership transfer command (specs/006-resource-ownership/contracts/ownership-cli.md, R6).

    python -m febio_platform.app.ownership transfer --to SIGN_IN_NAME \\
        (--item ID | --from SIGN_IN_NAME | --unowned) [--only {materials,setups}]

Everything happens in one database transaction: either every selected item gets the new
owner or none does (REQ-OW-042). Exit codes: 0 done (also when nothing matched), 1 refused or
database unreachable, 2 usage error.

The messages name the sign-in names the administrator typed; the one ``ownership_transferred``
log event (service ``cli``, on stderr) carries only IDs and counts (REQ-OW-052).

Predefined materials never get an owner: ``--unowned`` and ``--from`` skip them, and
``--item`` with a predefined material's ID is refused (REQ-OW-043).

A transfer that ran is written to the administration record in the same transaction, with
the actor "server command" (spec 013, REQ-AD-065). A refused transfer changes nothing and
writes no entry. Neither does one that moves no item; it logs the outcome ``unchanged``
(REQ-AD-069).
"""

import argparse
import sys
import uuid
from collections.abc import Sequence
from typing import Any, TextIO

import structlog
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from febio_platform import administration, identity, materials, simulation_setup
from febio_platform.core.config import load_settings_or_exit
from febio_platform.core.db import session_scope
from febio_platform.core.logging import configure_logging
from febio_platform.core.ownership import (
    FromAccount,
    ItemOwner,
    OwnerSource,
    SingleItem,
    Unowned,
)

EXIT_OK = 0
EXIT_REFUSED = 1
EXIT_USAGE = 2

NOTHING_CHANGED = "Nothing was changed."

log = structlog.get_logger(__name__)


class Refused(Exception):
    """The transfer was refused; nothing was changed (exit 1)."""

    def __init__(self, outcome: str, message: str) -> None:
        super().__init__(message)
        self.outcome = outcome


def _item_id(value: str) -> uuid.UUID:
    try:
        return uuid.UUID(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"not a valid ID: {value!r}") from None


def build_parser() -> tuple[argparse.ArgumentParser, argparse.ArgumentParser]:
    """The command's parser and its ``transfer`` sub-parser."""
    parser = argparse.ArgumentParser(
        prog="python -m febio_platform.app.ownership",
        description="Transfer ownership of setups and materials to an active account.",
        allow_abbrev=False,
    )
    commands = parser.add_subparsers(dest="command", required=True, metavar="COMMAND")
    transfer = commands.add_parser(
        "transfer",
        help="give the selected items to an active account, all or nothing",
        allow_abbrev=False,
    )
    transfer.add_argument("--to", required=True, metavar="SIGN_IN_NAME", help="new owner")
    source = transfer.add_mutually_exclusive_group(required=True)
    source.add_argument("--item", type=_item_id, metavar="ID", help="one setup or material")
    source.add_argument(
        "--from",
        dest="from_account",
        metavar="SIGN_IN_NAME",
        help="every item of this account, active or deactivated",
    )
    source.add_argument("--unowned", action="store_true", help="every item without an owner")
    transfer.add_argument(
        "--only", choices=("materials", "setups"), help="limit --from or --unowned"
    )
    return parser, transfer


def _plural(count: int, noun: str) -> str:
    return f"{count} {noun}{'' if count == 1 else 's'}"


def _transfer(args: argparse.Namespace, fields: dict[str, Any]) -> str:
    """Run the transfer; fill ``fields`` for the log event; return the message."""
    # The source first, so that every later refusal logs it (REQ-OW-052).
    source: OwnerSource
    if args.from_account is not None:
        try:
            account = identity.find_account(args.from_account)
        except identity.AccountNotFound:
            raise Refused(
                "source_not_found",
                f"No account with this sign-in name: {args.from_account}.",
            ) from None
        source = FromAccount(account.account_id)
        fields["source"] = f"account:{account.account_id}"
    elif args.item is not None:
        source = SingleItem(args.item)
    else:
        source = Unowned()

    try:
        target = identity.find_account(args.to)
    except identity.AccountNotFound:
        message = f"No account with this sign-in name: {args.to}."
        raise Refused("target_not_found", message) from None
    fields["target_account_id"] = str(target.account_id)
    if not target.is_active:
        raise Refused(
            "target_inactive",
            f"The account {args.to} is deactivated. Reactivate it or choose another account.",
        )

    with session_scope() as session:
        # Again inside the transaction, with a shared lock: an account deactivated since
        # the lookup gets nothing (REQ-OW-042).
        if not identity.account_is_active(session=session, account_id=target.account_id):
            raise Refused(
                "target_inactive",
                f"The account {args.to} is deactivated. Reactivate it or choose another account.",
            )
        setups = moved = 0
        # Before the transfer: the record names the item and the owner it had (REQ-AD-061).
        item: ItemOwner | None = None
        if isinstance(source, SingleItem):
            item = simulation_setup.setup_owner_state(
                session=session, setup_id=source.item_id
            ) or materials.material_owner_state(session=session, material_id=source.item_id)
        if args.only != "materials":
            setups = simulation_setup.transfer_setups(
                session=session, to=target.account_id, source=source
            )
        # An item is a setup or a material; try the setups first (research R6).
        if args.only != "setups" and not (isinstance(source, SingleItem) and setups):
            try:
                moved = materials.transfer_materials(
                    session=session, to=target.account_id, source=source
                )
            except materials.MaterialReadOnly as exc:  # a predefined material (REQ-OW-043)
                raise Refused("item_predefined", str(exc)) from None
        if isinstance(source, SingleItem) and setups + moved == 0:
            raise Refused("item_not_found", f"No setup or material has the ID {source.item_id}.")
        if setups + moved:  # a transfer that moves nothing writes no entry (REQ-AD-069)
            _record(session, source, item, target.account_id, setups=setups, materials=moved)

    fields["materials"], fields["setups"] = moved, setups
    name = identity.display_names([target.account_id]).get(target.account_id, args.to)
    return f"Transferred {_plural(moved, 'material')} and {_plural(setups, 'setup')} to {name}."


def _record(
    session: Session,
    source: OwnerSource,
    item: ItemOwner | None,
    target: uuid.UUID,
    *,
    setups: int,
    materials: int,
) -> None:
    """Write the transfer to the administration record, in its transaction (REQ-AD-065)."""

    def name(account_id: uuid.UUID | None) -> str | None:
        account = identity.find_account_record(account_id, session=session) if account_id else None
        return account.display_name if account else None

    target_kind, target_id, target_name, from_name = "items", None, None, None
    match source:
        case SingleItem(item_id=item_id):
            target_kind = "setup" if setups else "material"
            target_id = item_id
            target_name = item.name if item else None
            from_name = name(item.owner_id) if item else None
            kind = "item"
        case FromAccount(account_id=account_id):
            target_name = from_name = name(account_id)
            kind = "account"
        case Unowned():
            kind = "no_owner"
    administration.record_command(
        session,
        "ownership_transferred",
        target_kind=target_kind,
        target_id=target_id,
        target_name=target_name,
        details={
            "source": kind,
            "from_name": from_name,
            "to_name": name(target),
            "setups": setups,
            "materials": materials,
        },
    )


def main(argv: Sequence[str] | None = None, stdin: TextIO | None = None) -> int:
    """Run one command; return the exit code. ``stdin`` is unused (same form as accounts)."""
    del stdin
    parser, transfer = build_parser()
    try:
        args = parser.parse_args(argv)
        if args.item is not None and args.only is not None:
            transfer.error("argument --only: not allowed with argument --item")
    except SystemExit as exc:  # argparse already printed the usage error
        return exc.code if isinstance(exc.code, int) else EXIT_USAGE
    configure_logging(load_settings_or_exit(), "cli", stream=sys.stderr)

    fields: dict[str, Any] = {"only": args.only or "all", "materials": 0, "setups": 0}
    if args.from_account is not None:
        fields["source"] = "account:unknown"  # until the account is found; never its name
    elif args.item is not None:
        fields["source"] = f"item:{args.item}"
    elif args.unowned:
        fields["source"] = "unowned"
    try:
        message = _transfer(args, fields)
    except Refused as exc:
        return _refuse(fields, exc.outcome, str(exc))
    except OperationalError:
        return _refuse(fields, "database_unavailable", "The database is unreachable.")
    outcome = "ok" if fields["setups"] + fields["materials"] else "unchanged"  # REQ-AD-069
    log.info("ownership_transferred", **fields, outcome=outcome)
    sys.stdout.write(message + "\n")
    return EXIT_OK


def _refuse(fields: dict[str, Any], outcome: str, reason: str) -> int:
    log.warning("ownership_transferred", **fields | {"materials": 0, "setups": 0}, outcome=outcome)
    sys.stderr.write(f"{reason} {NOTHING_CHANGED}\n")
    return EXIT_REFUSED


if __name__ == "__main__":
    sys.exit(main())
