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
| `TEMPORARY_PASSWORD_VALID_DAYS` | no      | `7`            | no     | api                        | Days a password set by an administrator signs in, 1 to 90 (spec 013, REQ-AD-023) |
| `FORWARDED_ALLOW_IPS`          | no       | `127.0.0.1`    | no     | api (read by Uvicorn)      | Proxies allowed to set `X-Forwarded-For` (spec 004 research R5); not set in `.env.example`; `compose.yaml` sets it to the frontend proxy, `PROXY_ADDRESS` (default `10.231.250.10`; never `*` while port 8000 is published) |
| `STORAGE_DIR`                  | no       | `/data`        | no     | api, worker                | Directory for uploaded geometry files (spec 003)    |
| `MAX_UPLOAD_BYTES`             | no       | `52428800`     | no     | api                        | Largest accepted geometry file (REQ-SI-013)         |
| `GEOMETRY_IMPORT_MAX_RUNTIME_SECONDS` | no | `300`         | no     | api, worker                | Maximum run time of a geometry import job           |
| `GEOMETRY_IMPORT_MAX_WAIT_SECONDS` | no  | `600`          | no     | api, worker                | Upload-to-finished limit of an import (REQ-SI-029)  |
| `MESH_SECTOR_ANGLE_DEG`            | no  | `3`            | no     | api, worker                | Sector angle when loads are along the axis within 1°; allowed (0, 10] (spec 009, REQ-ME-067) |
| `MESH_GENERATION_MAX_RUNTIME_SECONDS` | no | `1200`       | no     | api, worker                | Max run time of `mesh_generation` job |
| `MESH_GENERATION_MAX_WAIT_SECONDS` | no  | `1800`         | no     | api, worker                | Wall time from start until "did not finish" (REQ-ME-022) |
| `MESH_ELEMENT_LIMIT`               | no  | `3000`         | no     | api, worker                | Refuse start if the sector estimate exceeds this element count, and fail after meshing if the actual count does (REQ-ME-012) |
| `MESH_QUALITY_THRESHOLD`           | no  | `0.3`          | no     | api, worker                | Count elements below this quality (REQ-ME-031) |
| `MESH_VIEW_SURFACE_ELEMENT_LIMIT`  | no  | `250000`       | no     | api, worker                | Skip mesh preview glTF above this (REQ-ME-044) |
| `SOLVER_THREADS`               | no       | `2`            | no     | solver-worker              | OpenMP threads per FEBio run (spec 008, REQ-SR-018); ≥ 1 |
| `SOLVER_STALL_TIMEOUT_SECONDS` | no       | `600`          | no     | solver-worker              | Stop a run when no time step converged for this long (REQ-SR-034); > 0 |
| `SOLVER_EXECUTABLE`            | no       | `febio4`       | no     | solver-worker              | Solver binary on `PATH`; operators leave it, tests point it at a fake solver (spec 008 research R2) |
| `SOLVER_CPUS`                  | no (Compose only) | `0` (no limit) locally, `1.5` on staging | no | `solver-worker` (`cpus`) | CPU limit of the solver worker (REQ-SR-023, REQ-SR-071); commented out in `.env.example` so the staging default applies |
| `SOLVER_MEMORY_LIMIT`          | no (Compose only) | `4g` locally, `3g` on staging | no | `solver-worker` (`mem_limit`) | Memory limit of the solver worker (REQ-SR-023, REQ-SR-071); commented out in `.env.example` like `SOLVER_CPUS` |
| `SIMULATION_SECTOR_MAX_RUNTIME_SECONDS` | no | `3600`        | no     | api, solver-worker         | Time limit of one attempt of a sector run (spec 010, REQ-RN-038, REQ-RN-059); capped by `JOB_MAX_RUNTIME_LIMIT_SECONDS` |
| `SIMULATION_FULL3D_MAX_RUNTIME_SECONDS` | no | `21600`       | no     | api, solver-worker         | Time limit of one attempt of a full 3D run (REQ-RN-038, REQ-RN-059); capped by `JOB_MAX_RUNTIME_LIMIT_SECONDS` |
| `SIMULATION_CHECK_MAX_RUNTIME_SECONDS` | no  | `120`         | no     | api, worker                | Time limit of the check before a start (spec 010 research R4); capped by `JOB_MAX_RUNTIME_LIMIT_SECONDS` |
| `SIMULATION_FULL3D_ENABLED`    | no       | `false`        | no     | api, worker                | Offer full 3D runs (REQ-RN-016, REQ-RN-059); off by default |
| `STACK_SUBNET`                 | no (Compose only) | `10.231.250.0/24` | no | `compose.yaml` network   | Subnet of the Compose network (spec 004 research R5); change only if it is in use on the host |
| `STACK_IP_RANGE`               | no (Compose only) | `10.231.250.128/25` | no | `compose.yaml` network | Range Docker assigns to containers without a fixed address; must not contain `PROXY_ADDRESS` |
| `PROXY_ADDRESS`                | no (Compose only) | `10.231.250.10` | no | `frontend` (`ipv4_address`), `api` (`FORWARDED_ALLOW_IPS`) | Fixed address of the frontend proxy; inside `STACK_SUBNET`, outside `STACK_IP_RANGE` |
| `POSTGRES_USER` / `POSTGRES_PASSWORD` / `POSTGRES_DB` | yes (Compose only) | — | password: yes | `db` container | Initialise the local database |
| `TRUSTED_PROXY_ADDRESS`        | no (frontend image) | `10.231.250.11` | no | `frontend` (nginx `set_real_ip_from`) | Only sender whose `X-Forwarded-For` nginx accepts: Caddy on the staging VM (spec 005 research R3) |
| `SITE_ADDRESS`                 | staging only | — | no | `caddy` (`deploy/`) | Public host name of the staging instance; Caddy gets its certificate for it (spec 005) |
| `CADDY_ADDRESS`                | no (staging only) | `10.231.250.11` | no | `caddy` (`ipv4_address`), `frontend` (`TRUSTED_PROXY_ADDRESS`) | Caddy's fixed address; inside `STACK_SUBNET`, outside `STACK_IP_RANGE` |
| `IMAGE_REPOSITORY`             | staging only | — | no | `deploy/compose.prod.yaml` | Registry path of the images, `ghcr.io/<owner>` in lower case |
| `IMAGE_TAG`                    | no (staging only) | `staging` | no | `deploy/compose.prod.yaml` | Image tag to run; set by `deploy/scripts/deploy.sh` |
| `BACKUP_BUCKET`                | staging only | — | no | `deploy/scripts/backup.sh`, `restore.sh` | Cloud Storage bucket for backups (spec 005 research R9) |

On the staging VM, `deploy/compose.prod.yaml` forces `SESSION_COOKIE_SECURE=true` and
`DUMMY_JOBS_ENABLED=false` whatever `.env` says (REQ-DP-005). The deployment workflows read the
GitHub Environment `staging`: secrets `STAGING_SSH_KEY` (private key of the VM's `deploy`
user) and `STAGING_SSH_KNOWN_HOSTS`; repository variables `STAGING_HOST` (VM address) and
`STAGING_URL` (host name without scheme), which also switch the workflows on. See `specs/005-staging-deployment/contracts/deployment.md`.

## Log format

One JSON object per line on stdout (REQ-BF-070). The account commands (`service` = `cli`,
spec 004) write their entries to stderr instead, so that stdout carries only their messages
and the `list` table. Fields present on every entry:

| Field       | Example                          |
| ----------- | -------------------------------- |
| `timestamp` | `2026-11-30T14:03:12.481Z`       |
| `level`     | `info`                           |
| `logger`    | `febio_platform.jobs.internal.worker` |
| `event`     | `job_status_changed`             |
| `service`   | `api` \| `worker` \| `scheduler` \| `migrate` \| `cli` |

Context fields, when known: `request_id`, `job_id`, `job_type`.

### Required events

| Event                | Written by | Extra fields                                                         | Requirement |
| -------------------- | ---------- | -------------------------------------------------------------------- | ----------- |
| `http_request`       | api        | `method`, `path`, `status_code`, `duration_ms`, `request_id`         | REQ-BF-071  |
| `job_status_changed` | api, worker, scheduler | `job_id`, `job_type`, `from_status` (`null` on submit), `to_status`, `request_id`, `error_code` (on failure) | REQ-BF-072 |
| `job_submit_failed`  | api        | `job_type`, `reason`, `request_id`                                   | REQ-BF-037  |
| `migration_failed`   | migrate    | `revision`, `error`                                                  | REQ-BF-023  |
| `startup`            | all        | `service`, `version`, settings with secrets shown as `**********`    | REQ-BF-073  |

### Solver events (spec 008)

No solver event contains model or result file contents (REQ-SR-072).

| Event | Level | Written by | Extra fields | Requirement |
|---|---|---|---|---|
| `solver_check_ok` | `info` | solver-worker | `solver_version`, `seconds` | REQ-SR-054 |
| `solver_check_failed` | `error` | solver-worker | `reason`, `error_output` (last ≤ 20 lines of the solver's stderr, ≤ 500 characters each, or null) | REQ-SR-054, REQ-SR-078 |
| `solver_leftover_killed` | `warning` | solver-worker | `pids` | REQ-SR-036 |
| `solver_start_without_child_setup` | `warning` | solver-worker | `threads` (more than one, so no parent-death signal and OOM score for this run) | REQ-SR-036 |
| `solver_run_started` | `info` | solver-worker | `job_id` (context), `run_id`, `solver_version`, `threads`, `stall_timeout_seconds`, `max_runtime_seconds` | REQ-SR-072 |
| `solver_run_finished` | `info` | solver-worker | once per run, however it ended; `job_id` (context), `run_id`, `outcome` (`succeeded`, `failed`, `stalled`, `killed`, `timed_out`, `aborted`, `cancelled`), `stop_reason`, `exit_code`, `run_seconds`, `sim_time`, `output_bytes`, `error_output` (last ≤ 20 stderr lines of ≤ 500 characters when the run did not succeed, else null; REQ-SR-078) | REQ-SR-072 |

### Authentication events (spec 004)

Accounts are identified by `account_id` (UUID), never by sign-in name. Sessions are identified
by `session_id` (the row ID), never by the secret.

| Event | Level | Written by | Extra fields | Requirement |
|---|---|---|---|---|
| `sign_in_attempt` | `info` (succeeded) / `warning` (other) | api | `outcome` (`succeeded`, `failed`, `rate_limited`, `service_unavailable`), `account_id` (`null` when unknown), `account_known` (bool; `null` on `service_unavailable`), `client_address`, `session_id` (on success), `limit` (`name` / `address`, when rate-limited) | REQ-AU-060, REQ-AU-061 |
| `session_ended` | `info` | api, cli | `session_id`, `account_id`, `reason` (`signed_out`, `idle_timeout`, `max_lifetime`, `account_deactivated`, `password_set`, `password_changed`) | REQ-AU-062 |
| `password_change_attempt` | `info` / `warning` | api | `account_id`, `outcome` (`changed`, `wrong_current_password`, `rule_violation`, `same_as_temporary` (spec 013, REQ-AD-022), `rate_limited`), `rule_id` (on rule violation), `sessions_ended` | REQ-AU-065 |
| `account_command` | `info` / `warning` | cli | `action` (`create`, `set_password`, `deactivate`, `reactivate`, `list`, `grant_admin`, `revoke_admin`), `account_id` (when known), `outcome` (`ok`, `duplicate`, `not_found`, `rule_violation`, `invalid_field`, `last_administrator`, `deactivated`), `sessions_ended` | REQ-AU-063 |
| `administration_action` | `info` / `warning` | api | `action`, `actor_account_id`, `target_kind`, `target_id`, `outcome` (`done`, `refused`), `reason`, the numbers of the action (`sessions_ended`, `role_removed`; for a transfer `source`, `setups`, `materials`); never a name | spec 013, REQ-AD-064 |
| `administration_refused` | `warning` | api | `account_id`, `operation_id`, `reason` (`not_administrator`, `password_change_required`) | spec 013, REQ-AD-067 |
| `cross_site_request_refused` | `warning` | api | `method`, `path`, `origin`, `sec_fetch_site` | REQ-AU-014 |

#### Never logged (REQ-AU-064, SC-007)

Passwords, password hashes, session secrets, the `Cookie` and `Set-Cookie` headers, sign-in
names of unknown accounts, and request bodies. The existing `http_request` entry logs only
method, path, status, duration and request ID, so it stays safe. A test searches all captured
log output of a full test run for the test passwords and session secrets.

Example:

```json
{"timestamp":"2026-11-30T14:03:12.481Z","level":"info","logger":"febio_platform.jobs.internal.worker","service":"worker","event":"job_status_changed","job_id":"3f1c9a7e-2b4d-4c55-9d1e-7a0b2f6c8e11","job_type":"dummy","from_status":"queued","to_status":"running","request_id":"b7d2c1e0a9f84d3c"}
```
