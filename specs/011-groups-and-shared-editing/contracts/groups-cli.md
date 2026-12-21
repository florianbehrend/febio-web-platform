# Administrator Command: `groups`

REQ-GR-100 … REQ-GR-102, REQ-GR-114. Runs in the API container, like `accounts` (spec 004) and
`ownership` (spec 006):

```bash
docker compose exec api python -m febio_platform.app.groups <subcommand> …
```

| Subcommand | Arguments | Effect | Output |
|------------|-----------|--------|--------|
| `list` | – | Lists every group with its ID, name, managers and members (sign-in names, since only the administrator sees this) | Table |
| `make-manager` | `--group ID --account NAME` | Makes a member of the group its manager | "NAME is now a manager of GROUP." |
| `delete` | `--group ID` | Deletes the group and its sharings | "Deleted GROUP; N setups and M materials are no longer shared." |
| `share` | `--group ID --item ID` | Shares any setup or material that has an owner and is not predefined with the group, whether the owner is active or deactivated and whether or not the owner is a member of the group | "Shared ITEM with GROUP." |
| `unshare` | `--group ID --item ID` | Takes back any sharing, whatever the owner's state | "ITEM is no longer shared with GROUP." |

Exit code 0 on success. Exit code 1, nothing changed and one line with the reason, when: the group,
account or item does not exist; the account is deactivated or not a member (`make-manager`); the
item is predefined or has no owner (`share`, REQ-GR-023).

Each run writes one `groups_admin_command` log event with the subcommand, group ID, account or
item ID and counts, and no names (REQ-GR-114).
