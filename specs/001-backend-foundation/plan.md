# Implementation Plan: Backend Foundation

**Branch**: `feat/backend-foundation` | **Date**: 2026-11-30 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/001-backend-foundation/spec.md`

**Status**: Approved (2026-11-30)

## Summary

Build the backend base that every later feature depends on: a FastAPI service under
`/api/v1` with a generated, committed and CI-checked OpenAPI description; a health endpoint
that checks database, queue and (informationally) workers; PostgreSQL with Alembic migrations
applied by a one-shot container before the API starts; a generic jobs module where the
database is the only source of job status, Celery on Valkey carries job IDs, and worker loss
or timeouts end in `failed` instead of a retry; a dummy job type behind a setting; empty
feature modules with an `internal/` convention and import-linter contracts; a solver adapter
protocol with a stub; structlog JSON logs correlated by request and job ID; and a Docker
Compose stack started with `docker compose up --build`.

## Technical Context

**Language/Version**: Python 3.13

**Primary Dependencies**: FastAPI + Uvicorn ([ADR-001](../../docs/adr/ADR-001-backend-framework.md));
Celery 5 with the `redis` client ([ADR-002](../../docs/adr/ADR-002-job-queue.md)); SQLAlchemy 2.0,
Alembic, psycopg 3 ([ADR-003](../../docs/adr/ADR-003-database-and-data-access.md)); Pydantic v2,
pydantic-settings; structlog ([ADR-004](../../docs/adr/ADR-004-structured-logging.md)). Exact
versions are pinned in `backend/uv.lock`.

**Storage**: PostgreSQL 17 (table `job`); Valkey 8 as broker only (no result backend)

**Testing**: pytest, pytest-cov (≥ 70%), httpx `TestClient`, real PostgreSQL/Valkey for
integration tests, import-linter and Ruff for architecture rules, gitleaks for secrets
([ADR-005](../../docs/adr/ADR-005-python-toolchain-and-quality-gates.md),
[ADR-006](../../docs/adr/ADR-006-module-boundary-enforcement.md))

**Target Platform**: Linux containers (Docker Compose locally and in CI); developer machines on
macOS, Linux or Windows with Docker

**Project Type**: Web service (backend only; the TypeScript frontend is a later feature)

**Performance Goals**: job submission < 1 s; health < 2 s worst case (< 1 s under SC-004 load);
5 s dummy job `succeeded` within 10 s of submission

**Constraints**: no job work in HTTP requests; no secrets in git; licences allow commercial
use; all components in containers

**Scale/Scope**: 5 developers + CI; tens of concurrent jobs (SC-004 tests 20); 3 endpoints;
7 modules (6 feature modules + core) plus the composition root

No open NEEDS CLARIFICATION items. All technical unknowns are resolved in
[research.md](research.md) (R1–R15).

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

Checked against constitution v1.1.0.

| # | Rule | Status | How this plan complies |
|---|------|--------|------------------------|
| I | Feature starts as a Spec Kit spec | ✅ Pass | [spec.md](spec.md), approved 2026-11-30 |
| I | EARS requirements with unique REQ-IDs | ✅ Pass | `REQ-BF-001` … `REQ-BF-080` |
| I | Commits, tests, PRs reference REQ-IDs | ✅ Pass (planned) | Test names/docstrings carry REQ-IDs (see [Traceability](#requirement-to-test-traceability)); PR template lists REQ-IDs |
| II | Acceptance tests from EARS criteria, written first | ✅ Pass (planned) | Each user story's tests are written and failing before its implementation (task ordering in `/speckit-tasks`) |
| II | Coverage ≥ 70% enforced by CI | ✅ Pass | `pytest --cov-fail-under=70` in `backend-ci.yml` |
| II | Reference-case tests for simulation features | N/A | No simulation features in this feature |
| III | Humans approve spec and plan | ✅ Pass | Spec and plan approved 2026-11-30 |
| III | Independent reviewer agent on every PR | ✅ Pass | Existing `claude-code-review.yml` + Copilot review |
| III | Branch in this repository, not a fork | ✅ Pass | `feat/backend-foundation` |
| III | AGENTS.md exists and matches constitution | ⚠️ Gap, fixed by this feature | AGENTS.md does not exist yet; this feature creates it with backend rules (module layout, sync DB rule, logging, job types) |
| IV | AI features: propose-only, evals, guardrails, token logging | N/A | No AI features. Logging design (ADR-004) is ready for token-usage events later |
| V | Modular monolith with separated modules | ✅ Pass | One app; modules `core`, `jobs`, `projects`, `geometry`, `simulation_setup`, `results`, `solver_adapter` with `internal/` convention |
| V | FEBio only through solver adapter | ✅ Pass | `SolverAdapter` protocol + stub; Ruff `banned-api` blocks process calls elsewhere; import-linter guards `solver_adapter.internal` |
| V | API-first, documented REST API with OpenAPI | ✅ Pass | FastAPI OpenAPI 3.1, `/api/docs`, committed `backend/openapi.json` with CI drift check |
| TC | Backend in Python | ✅ Pass | Python 3.13 |
| TC | Everything runs in Docker | ✅ Pass | `compose.yaml` with `db`, `broker`, `migrate`, `api`, `worker`, `scheduler` |
| TC | Simulations only via job queue and workers | ✅ Pass | Jobs module; REQ-BF-030 tested by asserting the handler never runs in the API process |
| TC | Open-source deps with commercial-use licences | ✅ Pass | All MIT/BSD/Apache/PostgreSQL/PSF; psycopg 3 is LGPL-3.0 (unmodified library use, accepted in ADR-003); Redis licence question avoided with Valkey (BSD-3) |
| TC | Frameworks/libraries documented as ADRs | ✅ Pass | ADR-001 … ADR-006 (ADR-003 to ADR-006 written in this phase; all accepted with this plan on 2026-11-30) |
| WF | `main` protected, PR with green CI + 1 approval | ✅ Pass | New `backend-ci.yml` provides the required checks |

**Gate result (pre-research)**: PASS. One gap (AGENTS.md missing) is resolved inside this
feature, not deferred.

**Re-check after Phase 1 design**: PASS. The design adds no new dependencies beyond the ADRs;
the data model, contracts and quickstart stay within the rules above. No entries are needed in
Complexity Tracking.

## Project Structure

### Documentation (this feature)

```text
specs/001-backend-foundation/
├── spec.md                         # Approved specification
├── plan.md                         # This file
├── research.md                     # Phase 0: decisions R1–R15
├── data-model.md                   # Phase 1: Job entity, state machine, health report
├── quickstart.md                   # Phase 1: run & validation guide
├── contracts/
│   ├── openapi.yaml                # HTTP API design contract
│   ├── jobs-module.md              # Jobs module public interface
│   ├── solver-adapter.md           # Solver adapter interface
│   └── configuration-and-logs.md   # Environment variables and log events
├── checklists/requirements.md      # Spec quality checklist
└── tasks.md                        # Phase 2 (/speckit-tasks, not created here)
```

### Source Code (repository root)

```text
compose.yaml                        # db, broker, migrate, api, worker, scheduler
.env.example                        # Local-only placeholders; .env is git-ignored
.gitignore
.gitleaks.toml                      # Allowlist for .env.example placeholders only
AGENTS.md                           # Runtime guidance for coding agents (new)
README.md                           # Prerequisites; start / stop / reset commands
docs/adr/ADR-001 … ADR-006
.github/workflows/backend-ci.yml    # lint, types, imports, tests+coverage, openapi drift, alembic check, gitleaks, e2e

backend/
├── Dockerfile                      # Multi-stage, python:3.13-slim, uv, non-root user
├── pyproject.toml                  # deps; ruff, mypy, pytest, coverage, import-linter config
├── uv.lock
├── alembic.ini
├── openapi.json                    # Committed, generated API description (REQ-BF-003)
├── migrations/
│   ├── env.py
│   └── versions/0001_create_job.py
├── src/febio_platform/
│   ├── app/                        # Composition root (top layer)
│   │   ├── main.py                 # create_app(): routers, middleware, error handlers
│   │   ├── health.py               # GET /api/v1/health
│   │   ├── worker.py               # Celery entrypoint for worker & scheduler
│   │   └── export_openapi.py       # Writes openapi.json with default settings
│   ├── core/                       # Shared base layer (no feature imports)
│   │   ├── config.py               # Settings (pydantic-settings)
│   │   ├── logging.py              # structlog setup, request-ID middleware
│   │   ├── db.py                   # Engine, session factory, Base, startup retry
│   │   └── errors.py               # RFC 9457 Problem Details + handlers
│   ├── jobs/
│   │   ├── __init__.py             # Public: submit_job, get_job, register_job_type, ...
│   │   ├── schemas.py              # JobView, JobStatus, JobErrorCode, DummyJobParams
│   │   ├── router.py               # router (GET job), dummy_router (POST dummy)
│   │   └── internal/
│   │       ├── models.py           # Job ORM model
│   │       ├── repository.py       # Conditional status transitions
│   │       ├── registry.py         # Job type registry
│   │       ├── celery_app.py       # Celery config (acks_late, prefetch=1, ...)
│   │       ├── tasks.py            # jobs.run, jobs.reconcile
│   │       ├── service.py          # submit / get / health probes
│   │       └── dummy.py            # Dummy job type
│   ├── solver_adapter/
│   │   ├── __init__.py             # SolverAdapter protocol, dataclasses, get_solver_adapter
│   │   └── internal/stub.py        # StubSolverAdapter
│   ├── projects/                   # Each: __init__.py (docstring: purpose, planned public API)
│   ├── geometry/                   #       + empty internal/__init__.py
│   ├── simulation_setup/
│   └── results/
└── tests/
    ├── conftest.py
    ├── unit/                       # No external services
    ├── integration/                # Real PostgreSQL + Valkey (marker: integration)
    ├── contract/                   # Generated schema vs contracts/openapi.yaml; error shape
    ├── architecture/               # import-linter / Ruff contracts + seeded violations
    └── e2e/                        # Full Compose stack smoke test (marker: e2e)
```

**Structure Decision**: A `backend/` directory next to a future `frontend/`, with the Python
package `febio_platform` in a `src/` layout. Feature modules follow the public-surface +
`internal/` convention from ADR-006, with `app` as the composition root above them and `core`
below them. `compose.yaml` sits at the repository root because it will also start the
frontend later.

## Design Overview

### Request and job flow

```text
client ──POST /api/v1/jobs/dummy──▶ api: validate → INSERT job(queued) → COMMIT
                                          → publish {job_id} to Valkey (timeout 0.5 s)
                                          ├─ ok   → 202 Job(queued)
                                          └─ fail → DELETE job → 503 Problem

worker: receive {job_id} → UPDATE status=running WHERE status=queued
          ├─ 1 row  → run handler → UPDATE succeeded|failed WHERE status=running
          └─ 0 rows → job already running? → UPDATE failed(worker_lost) WHERE status=running
                       job finished?         → ack and ignore

scheduler (every 30 s): running jobs whose worker does not answer ping → failed(worker_lost)
                        running jobs past max_runtime + 60 s           → failed(timeout)
```

Details and rationale: [research.md](research.md) R5–R8; state machine:
[data-model.md](data-model.md).

### Key settings (Celery)

`task_acks_late=True`, `task_reject_on_worker_lost=True`, `worker_prefetch_multiplier=1`,
`task_ignore_result=True`, `broker_transport_options.visibility_timeout` = `JOB_MAX_RUNTIME_LIMIT_SECONDS` + 90 s (REQ-BF-047),
`soft_time_limit = max_runtime`, `time_limit = max_runtime + 30 s`, JSON serializer only.

### Compose startup order

`db` (healthy) + `broker` (healthy) → `migrate` (completed successfully) → `api`, `worker`,
`scheduler`. `DUMMY_JOBS_ENABLED` and `LOG_LEVEL` are passed with
`${VAR:-default}` substitution so they can be overridden from the shell.

## Requirement-to-Test Traceability

Tests are written before the code they cover (Principle II). Test names or docstrings start
with the REQ-ID.

| Requirements | Test layer | What the tests check |
|---|---|---|
| REQ-BF-001, 002, 003 | contract, CI | Generated schema contains every path/method/status/schema in `contracts/openapi.yaml`; `/api/docs` returns 200; CI drift check |
| REQ-BF-004, 005 | contract, unit | Validation → 422 Problem with `errors[].field`; 404/503 have Problem shape |
| REQ-BF-010 – 015 | unit (fake probes), integration | All-ok → 200; db/queue down → 503 naming component; probe hang → response < 2 s; worker down → 200 with worker `unavailable` |
| REQ-BF-020 – 024 | integration, e2e | Migrations apply on empty DB; `alembic check` clean; failed migration blocks `api` start (Compose); data survives restart |
| REQ-BF-030, 031 | unit, integration | Submit returns < 1 s with `queued`; handler is never called in the API process |
| REQ-BF-032 – 036 | integration | queued → running → succeeded with result; failing handler → failed with message; unknown ID → 404 |
| REQ-BF-037 | integration | Broker stopped → 503 and no `queued` row |
| REQ-BF-038, 039 | unit | Dummy params bounds (0–60, default 5); `should_fail` → fixed error |
| REQ-BF-040, 044 | integration | Soft time limit → `timeout`; redelivered running job → `worker_lost`, handler not called twice; reconciler marks lost/overdue jobs |
| REQ-BF-041, 042 | unit (repository), integration | Duplicate delivery runs once; transitions from final states change 0 rows |
| REQ-BF-043 | unit | Registering a new test job type runs it end to end without changes to the jobs module |
| REQ-BF-045, 046 | contract | Flag off → POST 404 and path absent from schema; GET job still works |
| REQ-BF-050 – 053 | architecture | Every module has public surface + `internal/` + a contract; seeded cross-module and subprocess violations fail |
| REQ-BF-054, 055 | unit | `StubSolverAdapter` satisfies `SolverAdapter`; returns documented fixed values |
| REQ-BF-060, 061, 066 | e2e, review | `docker compose up` reaches healthy; README documents start/stop/reset |
| REQ-BF-062, 063, 064 | unit, CI | Env overrides used; missing `DATABASE_URL` → exit with name; `.env` ignored |
| REQ-BF-065 | CI | gitleaks job |
| REQ-BF-070 – 074 | unit | One `http_request` per request; one `job_status_changed` per transition; JSON parseable; secrets redacted; level from config |
| REQ-BF-080 | CI | Workflow runs ruff, mypy, lint-imports, pytest with coverage ≥ 70% |

## Implementation Order (input for `/speckit-tasks`)

1. **Setup**: repository skeleton, `pyproject.toml`, tooling config, Dockerfile, `compose.yaml`
   (db, broker), `.env.example`, `.gitignore`, CI workflow with lint/type/test jobs.
2. **Foundation**: `core` (config, logging, db, errors), `app/main.py`, module skeletons,
   import-linter and Ruff boundary rules, architecture tests.
3. **US1 (P1)**: health endpoint, `migrate`/`api`/`worker`/`scheduler` services, README.
4. **US2 (P1)**: Job model + migration, repository, registry, Celery app, tasks, dummy job,
   endpoints, reconciler.
5. **US3 (P2)**: OpenAPI export, committed `openapi.json`, drift check, contract tests.
6. **US4 (P2)**: solver adapter protocol + stub; module docstrings; AGENTS.md.
7. **US5 (P3)**: request-ID middleware, log events, correlation via job row.
8. **US6 (P3)**: settings validation errors, gitleaks job, `.gitleaks.toml`.
9. **Polish**: e2e smoke test in CI, quickstart walk-through by a second team member (SC-009).

Within each story, tests come first and must fail before implementation starts.

## Risks

| Risk | Mitigation |
|------|------------|
| Celery defaults cause duplicate or lost jobs | Settings fixed in one module and covered by integration tests (REQ-BF-040/041/044) |
| Worker ping in health check is slow | 1 s timeout, run concurrently; worker result is informational |
| mypy strict slows the first sprint | Accepted (ADR-005); typed SQLAlchemy 2.0 and Pydantic reduce friction |
| e2e tests in CI are slow or flaky | e2e job runs only the quickstart happy path plus one failure path; other behaviour covered by integration tests |
| Students unfamiliar with Celery internals | AGENTS.md documents "how to add a job type" as the only supported extension path |

## Complexity Tracking

No constitution violations to justify.
