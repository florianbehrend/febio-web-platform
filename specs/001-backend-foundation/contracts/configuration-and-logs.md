# Contract: Configuration and Log Format

**Requirements**: REQ-BF-062 to REQ-BF-065, REQ-BF-070 to REQ-BF-074

## Environment variables

Read by `febio_platform.core.config.Settings` (pydantic-settings). Missing or invalid required
values stop the process with an error naming each variable, never its value (REQ-BF-063). Database
and broker URLs must be non-empty and use the `postgresql` / `redis` scheme with a host. `.env.example`
contains every variable with a local-only placeholder; `.env` is git-ignored (REQ-BF-064).
The session and sign-in variables from spec 004 are validated too: all integers must be ≥ 1, and
`SESSION_MAX_LIFETIME_SECONDS` must be ≥ `SESSION_IDLE_TIMEOUT_SECONDS`.

| Variable                       | Required | Default        | Secret | Used by                    | Meaning                                             |
| ------------------------------ | -------- | -------------- | ------ | -------------------------- | --------------------------------------------------- |
| `DATABASE_URL`                 | yes      | —              | yes    | api, worker, scheduler, migrate | SQLAlchemy URL, `postgresql+psycopg://...`     |
| `BROKER_URL`                   | yes      | —              | yes    | api, worker, scheduler     | Broker URL, `redis://broker:6379/0`                 |
| `LOG_LEVEL`                    | no       | `INFO`         | no     | all                        | `DEBUG`, `INFO`, `WARNING`, `ERROR` (REQ-BF-074)    |
| `LOG_FORMAT`                   | no       | `json`         | no     | all                        | `json` (default) or `console` for readable local logs |
| `DUMMY_JOBS_ENABLED`           | no       | `false`        | no     | api, worker                | Enables the dummy job endpoint and type (REQ-BF-045) |
| `JOB_DEFAULT_MAX_RUNTIME_SECONDS` | no    | `600`          | no     | api, worker, scheduler     | Default maximum run time per job (REQ-BF-040); must not exceed the limit below |
| `JOB_MAX_RUNTIME_LIMIT_SECONDS` | no      | `21600`        | no     | api, worker, scheduler     | Largest run time any job type may register; the broker's redelivery timeout is derived from it (REQ-BF-047) |
| `JOB_RECONCILE_INTERVAL_SECONDS`  | no    | `30`           | no     | scheduler                  | How often lost / overdue jobs are checked           |
| `WORKER_CONCURRENCY`           | no       | `2`            | no     | worker                     | Parallel jobs per worker container                  |
| `HEALTH_CHECK_TIMEOUT_SECONDS` | no       | `1.0`          | no     | api                        | Per-component timeout (REQ-BF-013)                  |
| `DB_CONNECT_RETRY_SECONDS`     | no       | `30`           | no     | api, worker, migrate       | How long to retry the database at startup           |
| `SESSION_IDLE_TIMEOUT_SECONDS` | no       | `28800` (8 h)  | no     | api                        | A session ends after this long without a request (spec 004, REQ-AU-021) |
| `SESSION_MAX_LIFETIME_SECONDS` | no       | `604800` (7 days) | no  | api                        | A session ends this long after sign-in (REQ-AU-022); must be ≥ the idle timeout |
| `SESSION_COOKIE_SECURE`        | no       | `true`         | no     | api                        | Adds `Secure` to the session cookie. `.env.example` sets `false`, for plain-HTTP local development and CI only (REQ-AU-025) |
| `SIGN_IN_MAX_FAILURES_PER_NAME` | no      | `5`            | no     | api                        | Failures per sign-in name in the window before attempts are refused (REQ-AU-040) |
| `SIGN_IN_MAX_FAILURES_PER_ADDRESS` | no   | `20`           | no     | api                        | Failures per client address in the window (REQ-AU-041) |
| `SIGN_IN_FAILURE_WINDOW_SECONDS` | no     | `900` (15 min) | no     | api                        | Length of the sliding window (REQ-AU-043)           |
| `FORWARDED_ALLOW_IPS`          | no       | `127.0.0.1`    | no     | api (read by Uvicorn)      | Proxies allowed to set `X-Forwarded-For` (spec 004 research R5); not set in `.env.example` |
| `POSTGRES_USER` / `POSTGRES_PASSWORD` / `POSTGRES_DB` | yes (Compose only) | — | password: yes | `db` container | Initialise the local database |

## Log format

One JSON object per line on stdout (REQ-BF-070). Fields present on every entry:

| Field       | Example                          |
| ----------- | -------------------------------- |
| `timestamp` | `2026-11-30T14:03:12.481Z`       |
| `level`     | `info`                           |
| `logger`    | `febio_platform.jobs.internal.worker` |
| `event`     | `job_status_changed`             |
| `service`   | `api` \| `worker` \| `scheduler` \| `migrate` |

Context fields, when known: `request_id`, `job_id`, `job_type`.

### Required events

| Event                | Written by | Extra fields                                                         | Requirement |
| -------------------- | ---------- | -------------------------------------------------------------------- | ----------- |
| `http_request`       | api        | `method`, `path`, `status_code`, `duration_ms`, `request_id`         | REQ-BF-071  |
| `job_status_changed` | api, worker, scheduler | `job_id`, `job_type`, `from_status` (`null` on submit), `to_status`, `request_id`, `error_code` (on failure) | REQ-BF-072 |
| `job_submit_failed`  | api        | `job_type`, `reason`, `request_id`                                   | REQ-BF-037  |
| `migration_failed`   | migrate    | `revision`, `error`                                                  | REQ-BF-023  |
| `startup`            | all        | `service`, `version`, settings with secrets shown as `**********`    | REQ-BF-073  |

Example:

```json
{"timestamp":"2026-11-30T14:03:12.481Z","level":"info","logger":"febio_platform.jobs.internal.worker","service":"worker","event":"job_status_changed","job_id":"3f1c9a7e-2b4d-4c55-9d1e-7a0b2f6c8e11","job_type":"dummy","from_status":"queued","to_status":"running","request_id":"b7d2c1e0a9f84d3c"}
```
