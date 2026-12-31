"""Administrator command for groups (specs/011-groups-and-shared-editing/contracts/groups-cli.md).

    python -m febio_platform.app.groups list
    python -m febio_platform.app.groups make-manager --group ID --account SIGN_IN_NAME
    python -m febio_platform.app.groups delete --group ID
    python -m febio_platform.app.groups share --group ID --item ID
    python -m febio_platform.app.groups unshare --group ID --item ID

Repairs a group whose managers are all deactivated, and changes the sharing of an item whose
owner is (REQ-GR-100). Each command is one database transaction. Exit codes: 0 done (also when
nothing had to change), 1 refused or database unreachable, 2 usage error.

The output names groups, items and sign-in names, which only the administrator sees. The one
``groups_admin_command`` log event per run (service ``cli``, on stderr) carries only IDs and
counts (REQ-GR-114).
"""

import argparse
import sys
import uuid
from collections.abc import Callable, Sequence
from typing import Any, TextIO

import structlog
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from febio_platform import groups, identity, materials, simulation_setup
from febio_platform.core.config import load_settings_or_exit
from febio_platform.core.db import session_scope
from febio_platform.core.logging import configure_logging

EXIT_OK = 0
EXIT_REFUSED = 1
EXIT_USAGE = 2

NOTHING_CHANGED = "Nothing was changed."
LIST_COLUMNS = ("GROUP ID", "NAME", "MANAGERS", "MEMBERS")

log = structlog.get_logger(__name__)

Fields = dict[str, Any]


class Refused(Exception):
    """The command was refused; nothing was changed (exit 1, REQ-GR-101)."""

    def __init__(self, outcome: str, message: str) -> None:
        super().__init__(message)
        self.outcome = outcome


def _id(value: str) -> uuid.UUID:
    try:
        return uuid.UUID(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"not a valid ID: {value!r}") from None


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m febio_platform.app.groups",
        description="List and repair groups, and change with which groups an item is shared.",
        allow_abbrev=False,
    )
    commands = parser.add_subparsers(dest="command", required=True, metavar="COMMAND")
    commands.add_parser("list", help="print all groups with their members", allow_abbrev=False)
    for name, help_text in (
        ("make-manager", "make a member of the group its manager"),
        ("delete", "delete the group and every sharing with it"),
        ("share", "share any setup that has an owner with the group"),
        ("unshare", "take a sharing with the group back"),
    ):
        command = commands.add_parser(name, help=help_text, allow_abbrev=False)
        command.add_argument("--group", type=_id, required=True, metavar="ID")
        if name == "make-manager":
            command.add_argument("--account", required=True, metavar="SIGN_IN_NAME")
        elif name in ("share", "unshare"):
            command.add_argument("--item", type=_id, required=True, metavar="ID")
    return parser


def _plural(count: int, noun: str) -> str:
    return f"{count} {noun}{'' if count == 1 else 's'}"


def _group(session: Session, group_id: uuid.UUID) -> groups.GroupRef:
    """The group, locked for the command's transaction."""
    try:
        return groups.lock_group(session, group_id)
    except groups.GroupNotFound:
        raise Refused("group_not_found", f"No group has the ID {group_id}.") from None


def _list(_args: argparse.Namespace, fields: Fields) -> str:
    details = groups.list_groups_detail()
    with session_scope() as session:
        names = {r.account_id: r.sign_in_name for r in identity.account_records(session=session)}

    def line(members: list[groups.GroupMember]) -> str:
        shown = (
            names[m.account_id] + ("" if m.active else " (deactivated)")
            for m in members
            if m.account_id in names
        )
        return ", ".join(shown) or "none"

    rows = [LIST_COLUMNS] + [
        (
            str(group.id),
            group.name,
            line([member for member in group.members if member.manager]),
            line(group.members),
        )
        for group in details
    ]
    widths = [max(len(row[i]) for row in rows) for i in range(len(LIST_COLUMNS))]
    fields["groups"] = len(details)
    return "\n".join(
        "  ".join(cell.ljust(width) for cell, width in zip(row, widths, strict=True)).rstrip()
        for row in rows
    )


def _make_manager(args: argparse.Namespace, fields: Fields) -> str:
    with session_scope() as session:
        group = _group(session, args.group)
        try:
            account = identity.account_by_sign_in_name(args.account, session=session)
        except identity.AccountNotFound:
            raise Refused(
                "account_not_found", f"No account with this sign-in name: {args.account}."
            ) from None
        fields["account_id"] = str(account.account_id)
        name = account.sign_in_name
        try:
            changed = groups.make_manager(session, group.id, account.account_id)
        except groups.MemberNotFound:
            raise Refused("not_a_member", f"{name} is not a member of {group.name}.") from None
        except groups.AccountInactive:
            raise Refused("account_inactive", f"The account {name} is deactivated.") from None
    if not changed:
        return f"{name} already is a manager of {group.name}."
    return f"{name} is now a manager of {group.name}."


def _delete(args: argparse.Namespace, fields: Fields) -> str:
    with session_scope() as session:
        group = _group(session, args.group)
        # Under the lock of the group, which a new sharing waits for (REQ-GR-102).
        setups = simulation_setup.setups_shared_with(session, group.id)
        groups.delete_group(session, group.id)
    # Materials cannot be shared yet (spec 011, pull request 3).
    fields["setups"], fields["materials"] = setups, 0
    lost = f"{_plural(setups, 'setup')} and {_plural(0, 'material')}"
    return f"Deleted {group.name}; {lost} are no longer shared."


def _change_sharing(
    args: argparse.Namespace,
    fields: Fields,
    change: Callable[[Session, uuid.UUID, uuid.UUID], str],
) -> tuple[str, str]:
    """Apply ``change`` to the item; return the names of the item and the group."""
    fields["item_id"] = str(args.item)
    with session_scope() as session:
        # The item before the group, the order of every other change (research R3): the item
        # function locks the item, and the sharing's foreign key guards the group.
        group = groups.group_refs(session, [args.group]).get(args.group)
        if group is None:
            raise Refused("group_not_found", f"No group has the ID {args.group}.")
        try:
            return change(session, args.item, group.id), group.name
        except groups.GroupNotFound:
            raise Refused("group_not_found", f"No group has the ID {args.group}.") from None
        except simulation_setup.ShareNeedsOwner:
            raise Refused("item_unowned", "An item without an owner cannot be shared.") from None
        except simulation_setup.SetupNotFound:
            pass
        item = materials.material_owner_state(session=session, material_id=args.item)
    if item is None:
        raise Refused("item_not_found", f"No setup or material has the ID {args.item}.")
    if item.state == "predefined":
        raise Refused("item_predefined", "Predefined materials cannot be shared.")
    raise Refused("item_not_shareable", "Materials cannot be shared yet.")


def _share(args: argparse.Namespace, fields: Fields) -> str:
    item, group = _change_sharing(args, fields, simulation_setup.share_as_administrator)
    return f"Shared {item} with {group}."


def _unshare(args: argparse.Namespace, fields: Fields) -> str:
    item, group = _change_sharing(args, fields, simulation_setup.unshare_as_administrator)
    return f"{item} is no longer shared with {group}."


COMMANDS: dict[str, Callable[[argparse.Namespace, Fields], str]] = {
    "list": _list,
    "make-manager": _make_manager,
    "delete": _delete,
    "share": _share,
    "unshare": _unshare,
}


def main(argv: Sequence[str] | None = None, stdin: TextIO | None = None) -> int:
    """Run one command; return the exit code. ``stdin`` is unused (same form as accounts)."""
    del stdin
    try:
        args = build_parser().parse_args(argv)
    except SystemExit as exc:  # argparse already printed the usage error
        return exc.code if isinstance(exc.code, int) else EXIT_USAGE
    configure_logging(load_settings_or_exit(), "cli", stream=sys.stderr)

    fields: Fields = {"subcommand": args.command}
    if args.command != "list":
        fields["group_id"] = str(args.group)
    try:
        message = COMMANDS[args.command](args, fields)
    except Refused as exc:
        return _refuse(fields, exc.outcome, str(exc))
    except OperationalError:
        return _refuse(fields, "database_unavailable", "The database is unreachable.")
    log.info("groups_admin_command", **fields, outcome="ok")
    sys.stdout.write(message + "\n")
    return EXIT_OK


def _refuse(fields: Fields, outcome: str, reason: str) -> int:
    log.warning("groups_admin_command", **fields, outcome=outcome)
    sys.stderr.write(f"{reason} {NOTHING_CHANGED}\n")
    return EXIT_REFUSED


if __name__ == "__main__":
    sys.exit(main())
