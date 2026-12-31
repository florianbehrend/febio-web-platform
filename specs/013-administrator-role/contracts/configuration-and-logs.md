# Configuration and Logs: Administrator Role

## Configuration

| Variable | Default | Meaning |
|----------|---------|---------|
| `TEMPORARY_PASSWORD_VALID_DAYS` | `7` | Days a temporary password signs in (REQ-AD-023); integer 1–90 |

Added to `core.config.Settings`, `.env.example` and
`specs/001-backend-foundation/contracts/configuration-and-logs.md` (AGENTS.md).

## Logs

| Event | Level | Fields | When |
|-------|-------|--------|------|
| `administration_action` | info | `action`, `actor_account_id`, `target_kind`, `target_id`, `outcome`, `reason`, numbers from `details` | An operation that changes data completes or is refused (REQ-AD-064); `outcome` is `done`, `refused` or `unchanged` (REQ-AD-069). A transfer also logs `source`, `to_account_id` and, for a source of the kind `account`, `source_account_id`, so that the event names both accounts without names |
| `administration_refused` | warning | `account_id`, `operation_id`, `reason` (`not_administrator` or `password_change_required`) | REQ-AD-067 |
| `account_command` *(existing)* | info | gains the actions `grant_admin`, `revoke_admin`, and the outcome `unchanged` | REQ-AD-065, REQ-AD-069 |
| `session_ended` *(existing)* | info | unchanged, with the reasons the code has today (`account_deactivated` for a deactivation) | REQ-AU-062 |
| `sign_in_attempt` *(existing)* | info | an expired temporary password is logged as a failed attempt | REQ-AD-023, REQ-AU-060 |

No event contains a sign-in name, a display name, an item or group name, or a password
(REQ-AD-064, REQ-AD-066).
