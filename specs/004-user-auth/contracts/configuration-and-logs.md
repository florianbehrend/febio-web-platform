# Contract: Configuration and Log Events (additions for spec 004)

**Requirements**: REQ-AU-021, REQ-AU-022, REQ-AU-025, REQ-AU-027, REQ-AU-043,
REQ-AU-060 to REQ-AU-065, REQ-AU-070

This file adds to [spec 001's contract](../../001-backend-foundation/contracts/configuration-and-logs.md).
During implementation, the rows below are copied into that file, which stays the single list
of all variables and events (AGENTS.md).

## New environment variables

Read by `febio_platform.core.config.Settings`. None of them is secret, so the feature adds no
secret to the configuration (research R1).

| Variable | Required | Default | `.env.example` | Used by | Meaning |
|---|---|---|---|---|---|
| `SESSION_IDLE_TIMEOUT_SECONDS` | no | `28800` (8 h) | `28800` | api | A session ends after this long without a request (REQ-AU-021) |
| `SESSION_MAX_LIFETIME_SECONDS` | no | `604800` (7 days) | `604800` | api | A session ends this long after sign-in (REQ-AU-022); must be ≥ the idle timeout |
| `SESSION_COOKIE_SECURE` | no | `true` | `false` | api | Adds `Secure` to the session cookie. Set `false` only for plain-HTTP local development and CI (REQ-AU-025) |
| `SIGN_IN_MAX_FAILURES_PER_NAME` | no | `5` | `5` | api | Failures per sign-in name in the window before attempts are refused (REQ-AU-040) |
| `SIGN_IN_MAX_FAILURES_PER_ADDRESS` | no | `20` | `20` | api | Failures per client address in the window (REQ-AU-041) |
| `SIGN_IN_FAILURE_WINDOW_SECONDS` | no | `900` (15 min) | `900` | api | Length of the sliding window (REQ-AU-043) |
| `FORWARDED_ALLOW_IPS` | no | `127.0.0.1` | not set (set in `compose.yaml` to the frontend proxy, `PROXY_ADDRESS`, default `10.231.250.10`) | api (read by Uvicorn) | Proxies allowed to set `X-Forwarded-For`; never `*` while port 8000 is published; see research R5 |

Validation (startup error naming the variable, REQ-BF-063): all integers ≥ 1, and
`SESSION_MAX_LIFETIME_SECONDS ≥ SESSION_IDLE_TIMEOUT_SECONDS`.

The API container's command gains `--proxy-headers` (Dockerfile `CMD`).

## New log events

Fields as in spec 001 (`timestamp`, `level`, `logger`, `event`, `service`, `request_id` when
known). Accounts are identified by `account_id` (UUID), never by sign-in name, so a mistyped
password in the name field cannot reach the logs. Sessions are identified by `session_id` (the
row ID), never by the secret.

| Event | Level | Written by | Extra fields | Requirement |
|---|---|---|---|---|
| `sign_in_attempt` | `info` (succeeded) / `warning` (other) | api | `outcome` (`succeeded`, `failed`, `rate_limited`, `service_unavailable`), `account_id` (`null` when unknown), `account_known` (bool; `null` on `service_unavailable`, where the lookup did not happen), `client_address`, `session_id` (on success), `limit` (`name` / `address`, when rate-limited) | REQ-AU-060, REQ-AU-061 |
| `session_ended` | `info` | api, cli | `session_id`, `account_id`, `reason` (`signed_out`, `idle_timeout`, `max_lifetime`, `account_deactivated`, `password_set`, `password_changed`) | REQ-AU-062 |
| `password_change_attempt` | `info` / `warning` | api | `account_id`, `outcome` (`changed`, `wrong_current_password`, `rule_violation`, `rate_limited`), `rule_id` (on rule violation), `sessions_ended` | REQ-AU-065 |
| `account_command` | `info` / `warning` | cli | `action` (`create`, `set_password`, `deactivate`, `reactivate`, `list`), `account_id` (when known), `outcome` (`ok`, `duplicate`, `not_found`, `rule_violation`, `invalid_field`), `sessions_ended` | REQ-AU-063 |
| `cross_site_request_refused` | `warning` | api | `method`, `path`, `origin`, `sec_fetch_site` | REQ-AU-014 |

`service` gains the value `cli` for the account commands. The account commands write their
log entries to stderr, so that stdout carries only their messages and the `list` table.

### Never logged (REQ-AU-064, SC-007)

Passwords, password hashes, session secrets, the `Cookie` and `Set-Cookie` headers, sign-in
names of unknown accounts, and request bodies. The existing `http_request` entry logs only
method, path, status, duration and request ID, so it stays safe. A test searches all captured
log output of a full test run for the test passwords and session secrets.

Example:

```json
{"timestamp":"2026-12-02T10:14:03.112Z","level":"warning","logger":"febio_platform.identity.internal.service","service":"api","event":"sign_in_attempt","outcome":"failed","account_id":null,"account_known":false,"client_address":"172.18.0.1","request_id":"5d0c3f1e9b2a4c7d"}
```
