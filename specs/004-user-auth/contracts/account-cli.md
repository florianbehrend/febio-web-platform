# Contract: Account Administration Commands

**Requirements**: REQ-AU-050 to REQ-AU-055, REQ-AU-063, REQ-AU-072 | **Research**: R8

Entry point: `python -m febio_platform.app.accounts <command> [options]`. On the local stack,
run it in the API container, which already has `DATABASE_URL`:

```bash
docker compose exec api python -m febio_platform.app.accounts <command> [options]
# non-interactive (scripts, CI): add -T and --password-stdin
printf '%s\n' "$PASSWORD" | docker compose exec -T api python -m febio_platform.app.accounts create \
  --sign-in-name ci@example.com --display-name "CI user" --password-stdin
```

## Commands

| Command | Options | Effect |
|---|---|---|
| `create` | `--sign-in-name NAME` `--display-name NAME` [`--password-stdin`] | Creates an active account |
| `set-password` | `--sign-in-name NAME` [`--password-stdin`] | Replaces the password and ends all of the account's sessions |
| `deactivate` | `--sign-in-name NAME` | Deactivates the account and ends all of its sessions |
| `reactivate` | `--sign-in-name NAME` | Reactivates the account (old sessions stay ended) |
| `grant-admin` | `--sign-in-name NAME` | Makes an active account an administrator (spec 013, REQ-AD-002) |
| `revoke-admin` | `--sign-in-name NAME` | Takes the administrator role back |
| `list` | — | Prints one line per account (see below) |

Changes of spec 013 ([accounts-cli.md](../../013-administrator-role/contracts/accounts-cli.md)):
`deactivate` also takes the administrator role away and says so; `deactivate` and
`revoke-admin` refuse the last active administrator whose password is not temporary
(REQ-AD-004); a password set with
`set-password` is not temporary and clears "must change password" (REQ-AD-024); every
change writes one entry in the administration record with the actor "server command"
(REQ-AD-065).

## Password input (REQ-AU-053)

- There is **no** option that takes the password as an argument.
- Without `--password-stdin`: hidden prompt (`getpass`), asked twice. A mismatch is exit 1.
  If stdin is not a terminal, the command fails with exit 2 and tells the user to use
  `--password-stdin`.
- With `--password-stdin`: reads exactly one line from stdin and strips the trailing newline.
- The password is never printed, not even partly or masked.

## Output

- Success messages name the account and, for `set-password` and `deactivate`, the number of
  sessions ended: `Account anna@example.com deactivated; 2 sessions ended.`
- `list` prints a fixed-width table with the columns `SIGN-IN NAME`, `DISPLAY NAME`,
  `STATUS` (`active` / `deactivated`), `CREATED`, `LAST SIGN-IN` (ISO 8601 UTC, or `never`)
  and `ADMINISTRATOR` (`yes` / `no`, spec 013).
  It contains no password data (REQ-AU-054).
- Errors go to stderr as one line: `Error: <message>`. Messages for password rules are the
  rule messages from [data-model.md](../data-model.md).

## Exit codes

| Code | Meaning |
|---|---|
| 0 | Success |
| 1 | Rejected input: duplicate name, unknown account, rule violation, prompt mismatch, the last active administrator, `grant-admin` for a deactivated account |
| 2 | Usage or configuration error (unknown option, missing `DATABASE_URL`, no terminal for the prompt) |
| 3 | Database unreachable |

## Logging

Each command writes one structured `account_command` entry with `service="cli"` (see
[configuration-and-logs.md](configuration-and-logs.md)). It never writes the password or any
hash. Log entries go to stderr as JSON lines, next to any `Error: <message>` line; stdout
carries only the messages and the `list` table.
