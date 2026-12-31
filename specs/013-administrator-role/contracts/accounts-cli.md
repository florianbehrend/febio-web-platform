# Command Changes: Administrator Role

`docker compose exec api python -m febio_platform.app.accounts …` (spec 004,
`contracts/account-cli.md`). Exit codes and output style stay as they are.

## New commands (REQ-AD-002)

| Command | Effect | Refused when |
|---------|--------|--------------|
| `grant-admin --sign-in-name NAME` | Makes the account an administrator | The account does not exist or is deactivated |
| `revoke-admin --sign-in-name NAME` | Takes the role back | The account does not exist; it is the last active administrator (REQ-AD-004) |

Both print one line with the outcome, write one structured log event `account_command` with the
action and outcome (REQ-AU-063) and one record entry with the actor "server command"
(REQ-AD-065).

When the account already is in the asked state, `grant-admin` prints "Account NAME is already an
administrator.", `revoke-admin` prints "Account NAME is not an administrator.", and both exit
0. `deactivate` and `reactivate` keep their output and exit codes. In all four cases the
command writes no record entry and logs `account_command` with the outcome `unchanged`
(REQ-AD-069).

## Changed commands

- `list`: one more column, `administrator` (`yes` or `no`) (REQ-AD-002).
- `deactivate`: refuses the last active administrator (REQ-AD-004); otherwise also takes the
  role away and says so (REQ-AD-005).
- `set-password`: the password is not temporary and clears "must change password"
  (REQ-AD-024).
- `create`, `set-password`, `deactivate`, `reactivate`, and the commands `ownership transfer`
  (REQ-OW-040) and `groups` (REQ-GR-100): each change writes one record entry with the actor
  "server command" (REQ-AD-065). Their log events are unchanged, except that a transfer that
  moves nothing writes no entry and logs the outcome `unchanged` (REQ-AD-069).

## First administrator

```bash
docker compose exec api python -m febio_platform.app.accounts create \
  --sign-in-name carla --display-name Carla
docker compose exec api python -m febio_platform.app.accounts grant-admin --sign-in-name carla
```

`deploy/README.md` and AGENTS.md ("Commands") gain these two lines.
