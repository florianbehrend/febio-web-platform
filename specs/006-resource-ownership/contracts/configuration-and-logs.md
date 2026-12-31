# Configuration and Logs: Resource Ownership

**Feature**: [../spec.md](../spec.md) | **Plan**: [../plan.md](../plan.md)

## Configuration

No new environment variables. `.env.example` and `core.config.Settings` are unchanged.

## Log events

All events are structlog events with the usual `request_id` (API) and never contain sign-in
names, display names, passwords, session secrets or request bodies (REQ-OW-051, SC-006).

### New

| Event | Process | Level | Fields | Requirement |
|---|---|---|---|---|
| `ownership_refused` | api | warning | `account_id` (the actor), `item_kind` (`setup` \| `material`), `item_id`, `request_id` | REQ-OW-051 |
| `ownership_transferred` | command | info, or warning when refused | `source` (`account:<uuid>` \| `unowned` \| `item:<uuid>`; `account:unknown` when the `--from` account was not found or not yet looked up), `target_account_id` (absent when the target was not found), `only` (`materials` \| `setups` \| `all`), `materials`, `setups` (counts, 0 when refused), `outcome` (`ok`, `unchanged` when nothing was moved (REQ-AD-069), `target_not_found`, `target_inactive`, `source_not_found`, `item_not_found`, `item_predefined`, `database_unavailable`; PR 1 also had `materials_pending`, which PR 2 removed) | REQ-OW-052 |

Exactly one `ownership_refused` is written per refused request. It is written by the module
that refuses (`simulation_setup` or `materials`), inside `check_owner`.

### Changed

| Event | Change | Requirement |
|---|---|---|
| `setup_changed` (spec 003) | gains `account_id`, the acting account | REQ-OW-053 |
| `material_changed` (spec 003) | gains `account_id`, the acting account | REQ-OW-053 |

Update the event table in
[../../003-simulation-input-setup/contracts/configuration-and-logs.md](../../003-simulation-input-setup/contracts/configuration-and-logs.md)
in the same pull request.
