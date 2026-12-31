# Ownership Transfer Command

**Feature**: [../spec.md](../spec.md) | **Plan**: [../plan.md](../plan.md) |
Requirements: REQ-OW-040 to REQ-OW-043, REQ-OW-052

Run inside the API container, like the account commands of spec 004
([../../004-user-auth/contracts/account-cli.md](../../004-user-auth/contracts/account-cli.md)).
That file also documents `deactivate` (before moving a leaving member's items) and `list`
(to find the sign-in names to pass to `--to` and `--from`):

```bash
docker compose exec api python -m febio_platform.app.ownership transfer --to SIGN_IN_NAME SOURCE [--only {materials,setups}]
```

`SOURCE` is exactly one of:

| Option | Moves | `--only` allowed |
|---|---|---|
| `--item ID` | the one setup or user material with this ID | no |
| `--from SIGN_IN_NAME` | every item owned by this account, active or deactivated | yes |
| `--unowned` | every item without an owner; never predefined materials | yes |

Argument errors (none or two sources, `--only` with `--item`, malformed ID) exit with code 2
and the usage text, as `argparse` does.

## Output and exit codes

| Case | Exit | Standard output / error |
|---|---|---|
| Done (also when nothing matched) | 0 | `Transferred 3 materials and 5 setups to <display name>.` |
| `--to` names no account | 1 | `No account with this sign-in name: <name>. Nothing was changed.` |
| `--to` names a deactivated account | 1 | `The account <name> is deactivated. Reactivate it or choose another account. Nothing was changed.` |
| `--from` names no account | 1 | `No account with this sign-in name: <name>. Nothing was changed.` |
| `--item` names no setup and no material | 1 | `No setup or material has the ID <id>. Nothing was changed.` |
| `--item` names a predefined material (PR 2) | 1 | `<name> is a predefined material and cannot have an owner. Nothing was changed.` |
| Database unreachable | 1 | `The database is unreachable. Nothing was changed.` |

The command prints the sign-in names that the administrator typed, so the administrator
sees what was done. It never logs them (REQ-OW-052, SC-006).

## Behaviour

- Everything happens in one database transaction. Either all selected items change owner or
  none do (REQ-OW-042).
- Items that already belong to the target count as transferred and stay unchanged.
- `--from A --to A` is allowed and reports the counts.
- PR 1 handled setups only (`--only materials` and material IDs answered "Materials get
  owners with a later update."); PR 2 moves materials too. For `--item` the setups are tried
  first, then the materials.

## Log

One event per run, written by `app.ownership` ([configuration-and-logs.md](configuration-and-logs.md)):
`ownership_transferred` with `source` (`account:<uuid>`, `unowned` or `item:<uuid>`),
`target_account_id`, `only`, `materials`, `setups`, `outcome`.

## Administration record (spec 013)

A transfer that ran writes one entry `ownership_transferred` in the administration record, in
the transaction of the transfer, with the actor "server command" and the numbers of setups and
materials (REQ-AD-065). A refused transfer changes nothing and writes no entry. A transfer that
moves nothing writes no entry either and logs the outcome `unchanged` (REQ-AD-069).
