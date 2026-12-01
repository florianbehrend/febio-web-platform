# Research: Backend Foundation

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md) | **Date**: 2026-11-30

This document resolves every open technical question from the plan's Technical Context. Each
decision that introduces a framework or library is also recorded as an ADR in `docs/adr/`, as
the constitution requires.

Already decided before this plan:

- Web framework: FastAPI ([ADR-001](../../docs/adr/ADR-001-backend-framework.md)).
- Job queue: Celery with a Redis-compatible broker ([ADR-002](../../docs/adr/ADR-002-job-queue.md)).

---

## R1. Python version and package management

- **Decision**: Python 3.13. Dependencies and the virtual environment are managed with **uv**;
  `pyproject.toml` declares dependencies and `uv.lock` pins them.
- **Rationale**: 3.13 is supported by all chosen libraries and has years of security support
  left. uv gives one fast tool for installing, locking and running, works the same in Docker,
  CI and locally, and is well known to AI agents.
- **Alternatives considered**: Poetry (slower, separate lock semantics, more config);
  pip + pip-tools (two tools, no project management); Python 3.14 (newest, but some
  dependencies may lag behind).
- **ADR**: [ADR-005](../../docs/adr/ADR-005-python-toolchain-and-quality-gates.md).

## R2. Relational database, data access and migrations

- **Decision**: **PostgreSQL 17**; **SQLAlchemy 2.0** (typed ORM, `Mapped[...]` style) with the
  **psycopg 3** driver; **Alembic** for versioned migrations.
- **Rationale**: PostgreSQL is the default open-source relational database, with `jsonb` for
  job parameters and results, reliable transactions and row-level updates for safe status
  changes. SQLAlchemy 2.0 is the standard Python ORM for FastAPI and is fully typed. Alembic is
  SQLAlchemy's migration tool and generates migrations from model changes. psycopg 3 supports
  both sync and async use, so one driver covers API and worker.
- **Alternatives considered**: SQLite (no concurrent writers from several containers, weak
  fit for API + worker); SQLModel (thin layer over SQLAlchemy, but adds a second way to define
  models and lags SQLAlchemy features); asyncpg (async only, the Celery worker needs sync).
- **Licences**: PostgreSQL (PostgreSQL Licence), SQLAlchemy and Alembic (MIT), psycopg 3
  (LGPL-3.0, used as an unmodified library; commercial use allowed).
- **ADR**: [ADR-003](../../docs/adr/ADR-003-database-and-data-access.md).

## R3. Sync or async database access

- **Decision**: **Synchronous** SQLAlchemy sessions everywhere (API and worker). Endpoints that
  use the database are plain `def` functions, which FastAPI runs in its thread pool. `async def`
  is only used for endpoints that do no blocking I/O, or that offload it explicitly (the health
  endpoint, to enforce timeouts).
- **Rationale**: Celery tasks are synchronous, so the worker needs sync sessions anyway. Using
  one session style in both places halves the code paths, and it avoids the main pitfall named
  in ADR-001 (blocking calls inside `async def`). Request volume is low: a handful of
  developers now, tens of designers later. The thread pool is more than enough.
- **Alternatives considered**: async sessions in the API plus sync sessions in the worker
  (two session factories and two testing setups for no measurable gain at this scale).
- **Revisit when**: an endpoint needs to stream (job progress via Server-Sent Events or
  WebSockets); that endpoint can be `async def` without changing the rest.

## R4. Broker: Redis or Valkey

- **Decision**: **Valkey 8** as the Celery broker, connected through the standard `redis://`
  protocol and the `redis` Python client.
- **Rationale**: ADR-002 left this open because Redis 7.4+ is no longer BSD-licensed. Valkey is
  a BSD-3-Clause drop-in fork, so the licence question disappears with no code difference.
- **Alternatives considered**: Redis 8 (AGPLv3/SSPL/RSAL tri-licence; needs a licence review
  for every deployment); RabbitMQ (a heavier broker with more operations work).
- **ADR**: recorded as an update to [ADR-002](../../docs/adr/ADR-002-job-queue.md).

## R5. Job state: source of truth and lifecycle

- **Decision**: The **`job` table in PostgreSQL is the only source of truth** for job status.
  Celery carries only the job ID; the Celery result backend is disabled
  (`task_ignore_result = True`). Every status change is a **conditional update**, for example
  `UPDATE job SET status='running' ... WHERE id=:id AND status='queued'`, so that status only
  moves forward (REQ-BF-042) and a duplicated message cannot run a job twice (REQ-BF-041).
- **Rationale**: Celery results in the broker expire and are not queryable history
  (ADR-002). Conditional updates give at-most-once execution without distributed locks.
- **Alternatives considered**: Celery result backend as status store (expires, no history,
  second source of truth); database row locks (`SELECT ... FOR UPDATE`; works, but a
  conditional update is simpler and atomic).

## R6. Submitting a job without leaving orphans (REQ-BF-031, REQ-BF-037)

- **Decision**: (1) insert the job with status `queued` and **commit**; (2) publish the Celery
  message with a short broker timeout and no publish retries; (3) if publishing fails,
  **delete** the job row and return `503 Service Unavailable`.
- **Implementation note**: the broker transport options `max_retries=1`, `interval_start=0`,
  `interval_max=0.2` make a failed publish raise immediately instead of after kombu's default
  2 s reconnect interval (measured: 2.0 s → < 0.01 s).
- **Rationale**: Committing before publishing avoids the race where a fast worker receives the
  message before the row is visible. Deleting on failure satisfies "no `queued` record left
  behind". A publish timeout of about 0.5 s keeps the 1-second response target.
- **Alternatives considered**: publish inside the open transaction (race with fast workers);
  transactional outbox table plus relay process (correct, but a new moving part that is not
  needed at this scale; revisit when jobs become business-critical).

## R7. Worker loss and timeouts (REQ-BF-040, REQ-BF-041, REQ-BF-044)

- **Decision**: three layers, all ending in the same conditional update to `failed`:
  1. **Time limits in the worker**: each job type has `max_runtime_seconds` (default 600).
     Celery `soft_time_limit = max_runtime` raises inside the task, and the task marks the job
     `failed` with reason `timeout`. Hard `time_limit = max_runtime + 30 s` kills a stuck task.
  2. **Redelivery guard**: Celery runs with `task_acks_late = True` and
     `task_reject_on_worker_lost = True`, so a message whose worker died is redelivered. When
     a worker receives a job that is **already `running`**, it does **not** run it again; it
     marks it `failed` with reason `worker_lost`. Jobs already finished are acknowledged and
     ignored.
  3. **Worker start-up check**: when a worker starts, it fails every job still `running`
     under its own name with `worker_lost`. Docker Compose restarts keep the hostname, so a
     restarted worker would otherwise answer the reconciler's ping on behalf of its dead
     predecessor, and the broker would only redeliver after the visibility timeout.
  4. **Reconciler**: a periodic task (every 30 s, run by a single scheduler process) checks all
     `running` jobs. If the worker recorded on the job misses **two pings in a row** (3 s, then
     5 s to just the missing workers), the job becomes `failed` / `worker_lost`. One slow reply
     under load or a brief broker hiccup therefore does not fail healthy jobs (PR #7 review). If the job is older than `max_runtime + 60 s`, it becomes
     `failed` / `timeout`.
- **Broker settings**: `worker_prefetch_multiplier = 1`; broker `visibility_timeout` is
  **derived** from `JOB_MAX_RUNTIME_LIMIT_SECONDS` (default 6 h) + the 30 s hard-limit extra +
  a 60 s margin, and `register_job_type()` rejects runtimes above that limit (REQ-BF-047). So a
  Redis-protocol broker can never redeliver a job that is still running. A fixed timeout
  (originally 660 s) let job types with longer runtimes be redelivered and wrongly failed while
  the first worker was still computing (PR #7 review).
- **Rationale**: Clarification Q1 chose "fail, no automatic retry". Layer 2 turns Celery's
  redelivery into failure detection instead of a retry; layer 3 covers workers that never come
  back and catches jobs within ~30 s of loss instead of waiting for the visibility timeout.
- **Alternatives considered**: `task_reject_on_worker_lost = False` (lost messages are silently
  acknowledged; detection would depend on the reconciler only); `-B` beat embedded in the
  worker (breaks once there is more than one worker, because each would schedule its own
  reconciler).

## R8. Generic job types (REQ-BF-043)

- **Decision**: The jobs module exposes a **job type registry**: a job type is registered with
  a name, a Pydantic parameter model, a handler function `(params) -> result dict` and a
  `max_runtime_seconds`. There is **one** Celery task, `jobs.run`, which receives a job ID,
  loads the job, looks up its type and calls the handler. The dummy job is the first
  registered type.
- **Rationale**: Later features (simulation runs) add a job type without touching queueing,
  status tracking, logging or failure handling. Celery stays an internal detail of the jobs
  module.
- **Alternatives considered**: one Celery task per job type (each feature re-implements status
  updates and error handling; Celery leaks into every module).

## R9. Health checks (REQ-BF-010 to REQ-BF-015)

- **Decision**: `GET /api/v1/health` runs four checks **concurrently**, each with a 1-second
  timeout, so the endpoint answers in ~1 s at worst (target is under 2 s):
  - backend: always `ok` if the handler runs;
  - database: `SELECT 1`;
  - job queue: open a broker connection and send `PING`;
  - worker: Celery `control.ping` stopping at the first reply (`limit=1`, 0.8 × the timeout);
    `ok` if at least one worker answers.
  The overall status is `ok` (HTTP 200) when backend, database and queue are `ok`; otherwise
  `unavailable` (HTTP 503). The worker check is reported but does not affect the overall status
  (clarification Q2).
- **Rationale**: Concurrency plus per-check timeouts keeps the bound independent of how many
  components are down. Keeping the worker informational means a container orchestrator will
  not restart a healthy API because workers are absent.
- **Alternatives considered**: sequential checks (worst case 3–4 s); a separate liveness and
  readiness endpoint pair (useful for Kubernetes later, not needed for Docker Compose now).

## R10. API conventions: paths, errors, docs, contract drift

- **Decision**:
  - All endpoints live under **`/api/v1`**. Docs page at `/api/docs`, machine-readable
    description at `/api/v1/openapi.json` (OpenAPI 3.1, generated by FastAPI).
  - Error responses use **RFC 9457 Problem Details** (`application/problem+json`) with fields
    `type`, `title`, `status`, `detail`, `instance`, `request_id` and, for validation errors,
    `errors: [{field, message}]` (REQ-BF-004, REQ-BF-005). FastAPI's default validation and
    HTTP error handlers are replaced so every error has this shape.
  - The committed contract lives at **`backend/openapi.json`**. A script exports the schema
    from the app with default settings; CI regenerates it and fails on any `git diff`
    (REQ-BF-003).
  - The dummy job router is included only when `DUMMY_JOBS_ENABLED=true` (default `false`;
    `.env.example` and CI set it to `true`). When the
    router is not included, FastAPI returns 404 for the path and omits it from the schema
    (REQ-BF-045, REQ-BF-046).
- **Rationale**: RFC 9457 is the IETF standard for HTTP API errors and is understood by client
  generators and frontend libraries. A committed, diffed schema makes API changes visible in
  every pull request.
- **Alternatives considered**: FastAPI's default `{"detail": ...}` errors (inconsistent shape
  between validation and other errors); hand-written OpenAPI as source of truth (drifts from
  code; the generated schema is the contract and the hand-written
  [contracts/openapi.yaml](contracts/openapi.yaml) is the design target the tests check against).

## R11. Structured logging and correlation

- **Decision**: **structlog** with JSON output to stdout, one object per line, routed through
  the standard `logging` module so that Uvicorn, SQLAlchemy and Celery logs share the same
  format. Every entry has `timestamp` (ISO 8601 UTC), `level`, `logger` (module), `event`.
  - A request middleware creates or accepts an `X-Request-ID` header, binds it to the log
    context, returns it in the response, and writes one access entry per request (method,
    path, status, duration_ms, request_id). Uvicorn's own access log is turned off.
  - On submission the `request_id` is stored on the job row. The worker binds `job_id`,
    `job_type` and `request_id` to its log context, so filtering by either ID finds entries
    from API and worker (SC-007).
  - Every status change writes one `job_status_changed` entry with `job_id`, `job_type`,
    `from_status`, `to_status` (REQ-BF-072).
  - Settings are logged only through a redacting representation; secret fields use
    `SecretStr` and never print their value (REQ-BF-073).
- **Rationale**: structlog is the most widely used structured logging library for Python, works
  with the stdlib, and its context variables propagate through FastAPI's thread pool.
- **Alternatives considered**: `python-json-logger` (formatting only, no context binding);
  loguru (own logging model, harder to integrate with Celery and Uvicorn); OpenTelemetry
  (worth adding later for traces and metrics; too much for this feature).
- **ADR**: [ADR-004](../../docs/adr/ADR-004-structured-logging.md).

## R12. Configuration (REQ-BF-062 to REQ-BF-064)

- **Decision**: **pydantic-settings**. One `Settings` class in `core/config.py` reads
  environment variables, validates types and fails at startup with the name of each missing or
  invalid variable. Secret values (`DATABASE_URL`, `BROKER_URL`) are `SecretStr`.
  `.env.example` is committed with local-only placeholder values; `.env` is git-ignored and
  read by Docker Compose.
- **Rationale**: Same Pydantic model style as the API; validation errors already name the
  field.
- **Alternatives considered**: `os.environ` plus manual checks (error-prone); dynaconf (more
  features than needed).

## R13. Module boundaries and solver access (REQ-BF-050 to REQ-BF-055)

- **Decision**:
  - Each module is a package under `febio_platform/` with a **public surface**
    (`__init__.py`, `schemas.py`, and `router.py` if it has HTTP endpoints) and an
    **`internal/` subpackage** for everything else.
  - **import-linter** contracts, run in CI:
    - one `forbidden` contract per module: no other module may import `<module>.internal`;
    - a `layers` contract: `app` (composition root) above the feature modules above `core`;
      `core` imports no feature module.
  - **Direct solver access** is blocked by a Ruff `banned-api` rule: `subprocess` (and
    `os.system`, `os.exec*`, `os.spawn*`) may only be used inside `febio_platform.solver_adapter`.
    FEBio is a command-line binary, so starting a process is the only way to call it directly.
  - The solver adapter defines a `SolverAdapter` protocol (`prepare`, `run`, `progress`,
    `collect_results`) and a `StubSolverAdapter` that returns fixed results.
  - An architecture test copies the package to a temporary directory, injects one forbidden
    import of each kind, and asserts that import-linter / Ruff fail (SC-006).
- **Rationale**: Import contracts are deterministic, fast, and give an error that names the
  offending import. Tests that seed violations prove the contracts actually catch them.
- **Alternatives considered**: convention only (not enforced); separate installable packages
  per module (strong boundaries, but heavy tooling for a student team); `pytest-archon`
  (similar idea, smaller community).
- **ADR**: [ADR-006](../../docs/adr/ADR-006-module-boundary-enforcement.md).

## R14. Quality gates and testing

- **Decision**:
  - **Ruff** for linting and formatting, **mypy** (strict on `febio_platform`) for type
    checks, **pytest** with **pytest-cov** (`--cov-fail-under=70`) for tests.
  - Test layers: `unit/` (no external services; Celery in eager mode, stub adapter),
    `integration/` (real PostgreSQL and Valkey, from CI service containers or Docker Compose),
    `contract/` (generated schema vs [contracts/openapi.yaml](contracts/openapi.yaml); error
    shape), `architecture/` (boundary contracts and seeded violations), and an `e2e` smoke test
    that runs against the full Compose stack.
  - **gitleaks** CLI (MIT, run from its container image, not the GitHub Action, which needs a
    licence key for organisations) scans the repository in CI (REQ-BF-065).
  - GitHub Actions workflow `.github/workflows/backend-ci.yml`.
- **Rationale**: These are the default, best-documented choices in the Python ecosystem and
  cover every gate the constitution names (lint, type checks, tests, coverage).
- **ADR**: [ADR-005](../../docs/adr/ADR-005-python-toolchain-and-quality-gates.md).

## R15. Local stack and container layout (REQ-BF-060, REQ-BF-061, REQ-BF-066)

- **Decision**: One `compose.yaml` at the repository root, started with
  **`docker compose up --build`**. Services:

  | Service     | Image / command                                   | Purpose                               |
  | ----------- | ------------------------------------------------- | ------------------------------------- |
  | `db`        | `postgres:17`, named volume `pgdata`              | Database; healthcheck `pg_isready`    |
  | `broker`    | `valkey/valkey:8`                                 | Job queue broker; healthcheck `PING`  |
  | `migrate`   | backend image, `alembic upgrade head`, runs once  | Applies migrations, then exits        |
  | `api`       | backend image, `uvicorn`                          | HTTP API on port 8000                 |
  | `worker`    | backend image, `celery worker`                    | Runs jobs                             |
  | `scheduler` | backend image, `celery beat`                      | Runs the reconciler every 30 s        |

  `api`, `worker` and `scheduler` depend on `migrate` with
  `condition: service_completed_successfully`, so a failed migration prevents serving
  requests (REQ-BF-022, REQ-BF-023). One backend image (multi-stage, non-root user) is used
  for `migrate`, `api`, `worker` and `scheduler`. Stop: `docker compose down`; reset all data:
  `docker compose down -v`.
- **Rationale**: Compose dependency conditions give the required startup order without
  custom scripts. A single image keeps API and worker code identical.
- **Alternatives considered**: running migrations inside the API's startup (several API
  replicas would race; failures are harder to see); a Makefile as the single command (not
  available by default on Windows).
