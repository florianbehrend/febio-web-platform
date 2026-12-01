---

description: "Task list for the Backend Foundation feature"
---

# Tasks: Backend Foundation

**Input**: Design documents from `specs/001-backend-foundation/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md),
[data-model.md](data-model.md), [contracts/](contracts/), [quickstart.md](quickstart.md)

**Tests**: Required. Constitution Principle II says acceptance tests come from the spec's EARS
criteria and are written **before** the code they cover. In every story phase, write the test
tasks first, run them, and confirm they **fail** before starting implementation tasks. Test
function names or docstrings MUST start with the REQ-ID they cover (e.g.
`def test_req_bf_031_submit_returns_queued_within_1s`).

**Organization**: Tasks are grouped by user story so each story can be implemented and tested
on its own.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependency on an unfinished task)
- **[Story]**: Which user story the task belongs to (US1–US6)
- Paths are relative to the repository root. Backend code lives in `backend/src/febio_platform/`,
  tests in `backend/tests/`.

## Rules that apply to every task

- Follow the decisions in [research.md](research.md) and ADR-001 … ADR-006 in `docs/adr/`.
  Do not add a dependency that is not listed in T002 without a new ADR.
- Module layout (ADR-006): public surface = `__init__.py`, `schemas.py`, `router.py`; everything
  else in `internal/`. Never import another module's `internal`.
- Database access is synchronous (research R3). Endpoints that touch the database are `def`,
  not `async def`.
- Never use `subprocess`, `os.system`, `os.exec*` or `os.spawn*` outside
  `febio_platform/solver_adapter/` (tests are exempt).
- Use `structlog.get_logger(__name__)`; never `print`, never log secrets.
- Commit messages reference the REQ-IDs of the task.

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Repository skeleton, tooling, container base and CI base.

- [X] T001 Create the package and test directory skeleton with empty `__init__.py` files: `backend/src/febio_platform/__init__.py` (with `__version__ = "0.1.0"`), `backend/src/febio_platform/{app,core}/__init__.py`, `backend/src/febio_platform/{jobs,solver_adapter,projects,geometry,simulation_setup,results}/__init__.py` and `.../<module>/internal/__init__.py` for each of those six modules, and `backend/tests/{unit,integration,contract,architecture,e2e}/__init__.py`
- [X] T002 Create `backend/pyproject.toml`: project `febio-platform`, `requires-python = ">=3.13"`, src layout with hatchling build backend; runtime dependencies `fastapi`, `uvicorn[standard]`, `celery[redis]>=5.4`, `sqlalchemy>=2.0`, `alembic`, `psycopg[binary]>=3.2`, `pydantic>=2`, `pydantic-settings>=2`, `structlog`; dev dependency group `pytest`, `pytest-cov`, `httpx`, `ruff`, `mypy`, `import-linter`, `pyyaml`, `types-pyyaml`; then run `uv lock` to create `backend/uv.lock`
- [X] T003 Add tool configuration to `backend/pyproject.toml`: **ruff** (line length 100, target py313, rule sets `E,F,W,I,B,UP,S,TID,ANN`, `[tool.ruff.lint.flake8-tidy-imports.banned-api]` banning `subprocess`, `os.system`, `os.execv`, `os.execve`, `os.execvp`, `os.spawnv`, `os.spawnl` with message "Only febio_platform.solver_adapter may start processes (ADR-006, REQ-BF-053)", per-file-ignores `"src/febio_platform/solver_adapter/**" = ["TID251"]` and `"tests/**" = ["TID251","S101","ANN"]`); **mypy** (`strict = true`, `files = ["src"]`, plugin `pydantic.mypy`); **pytest** (`testpaths = ["tests"]`, markers `integration` and `e2e`, `addopts = "-m 'not integration and not e2e'"`); **coverage** (`source = ["febio_platform"]`, `fail_under = 70`, `show_missing = true`)
- [X] T004 [P] Create root `.gitignore` with `.env`, `.venv/`, `__pycache__/`, `.coverage`, `htmlcov/`, `.mypy_cache/`, `.ruff_cache/`, `.pytest_cache/`, `*.egg-info/`
- [X] T005 [P] Create root `.env.example` with every variable from [contracts/configuration-and-logs.md](contracts/configuration-and-logs.md), using local-only placeholders: `POSTGRES_USER=febio`, `POSTGRES_PASSWORD=local-dev-only-change-me`, `POSTGRES_DB=febio`, `DATABASE_URL=postgresql+psycopg://febio:local-dev-only-change-me@db:5432/febio`, `BROKER_URL=redis://broker:6379/0`, `LOG_LEVEL=INFO`, `LOG_FORMAT=json`, `DUMMY_JOBS_ENABLED=true`, `JOB_DEFAULT_MAX_RUNTIME_SECONDS=600`, `JOB_RECONCILE_INTERVAL_SECONDS=30`, `WORKER_CONCURRENCY=2`, `HEALTH_CHECK_TIMEOUT_SECONDS=1.0`, `DB_CONNECT_RETRY_SECONDS=30`, with a header comment "Local development only. Copy to .env. Never commit real secrets."
- [X] T006 [P] Create `backend/Dockerfile` (multi-stage: builder copies `uv` from `ghcr.io/astral-sh/uv`, runs `uv sync --frozen --no-dev` into `/app/.venv`; runtime stage `python:3.13-slim`, non-root user `app`, `WORKDIR /app`, copies `.venv`, `src/`, `migrations/`, `alembic.ini`, sets `PATH=/app/.venv/bin:$PATH` and `PYTHONUNBUFFERED=1`, default `CMD ["uvicorn","febio_platform.app.main:create_app","--factory","--host","0.0.0.0","--port","8000","--no-access-log"]`) and `backend/.dockerignore` (`.venv`, caches, `tests/`)
- [X] T007 [P] Create root `compose.yaml` with services `db` (`postgres:17`, `env_file: .env`, named volume `pgdata:/var/lib/postgresql/data`, healthcheck `pg_isready -U $$POSTGRES_USER -d $$POSTGRES_DB`) and `broker` (`valkey/valkey:8`, healthcheck `valkey-cli ping`), and the `pgdata` volume
- [X] T008 [P] Create `.github/workflows/backend-ci.yml` triggered on `pull_request` and `push` to `main`, `defaults.run.working-directory: backend`, with job `lint` (checkout, `astral-sh/setup-uv`, `uv sync --locked`, `uv lock --check`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy`, `uv run lint-imports`) and job `test` (service containers `postgres:17` and `valkey/valkey:8` with health options, env `DATABASE_URL=postgresql+psycopg://febio:ci@localhost:5432/febio` and `BROKER_URL=redis://localhost:6379/0`, run `uv run pytest -m "not e2e" --cov --cov-report=term-missing --cov-fail-under=70`) (REQ-BF-080)

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Shared core (config, logging, database, errors), Celery app, composition root,
module skeletons and boundary rules. Every user story depends on this phase.

**⚠️ CRITICAL**: No user story work can begin until this phase is complete.

- [X] T009 Implement `Settings` in `backend/src/febio_platform/core/config.py` with pydantic-settings: `database_url: SecretStr`, `broker_url: SecretStr` (both required), `log_level: Literal["DEBUG","INFO","WARNING","ERROR"] = "INFO"`, `log_format: Literal["json","console"] = "json"`, `dummy_jobs_enabled: bool = True`, `job_default_max_runtime_seconds: PositiveInt = 600`, `job_reconcile_interval_seconds: PositiveInt = 30`, `worker_concurrency: PositiveInt = 2`, `health_check_timeout_seconds: PositiveFloat = 1.0`, `db_connect_retry_seconds: PositiveInt = 30`; `get_settings()` cached with `functools.lru_cache`; `safe_dump() -> dict` that shows `SecretStr` fields as `"**********"` (REQ-BF-062, REQ-BF-073)
- [X] T010 [P] Implement `configure_logging(settings, service: str)` in `backend/src/febio_platform/core/logging.py`: structlog routed through stdlib `logging`, processors `merge_contextvars`, add log level, logger name, ISO-8601 UTC `timestamp`, static `service` field; `JSONRenderer` when `log_format == "json"`, `ConsoleRenderer` otherwise; root level from `settings.log_level`; silence `uvicorn.access`; idempotent when called twice (REQ-BF-070, REQ-BF-074)
- [X] T011 [P] Implement `backend/src/febio_platform/core/db.py`: `class Base(DeclarativeBase)`, `get_engine()` (cached, `pool_pre_ping=True`, built from `settings.database_url.get_secret_value()`), `SessionLocal` sessionmaker, `session_scope()` context manager (commit on success, rollback on error), `wait_for_database(timeout_s)` that retries `SELECT 1` every second and raises `RuntimeError("database unreachable after N s")` (REQ-BF-020)
- [X] T012 [P] Implement RFC 9457 errors in `backend/src/febio_platform/core/errors.py`: Pydantic models `Problem` (`type="about:blank"`, `title`, `status`, `detail`, `instance`, `request_id`) and `ValidationProblem` (+ `errors: list[{field, message}]`, field = dotted `loc`, e.g. `body.duration_seconds`); exception `ProblemError(status, title, detail)`; `install_error_handlers(app)` registering handlers for `ProblemError`, `StarletteHTTPException`, `RequestValidationError` (→ 422) and `Exception` (→ 500, message without internals); all responses `application/problem+json`, `request_id` read from structlog contextvars; module-level `PROBLEM_RESPONSES` dict helper for documenting 404/422/503 in route decorators (REQ-BF-004, REQ-BF-005)
- [X] T013 [P] Add `ComponentStatus` Pydantic model (`status: Literal["ok","unavailable"]`, `detail: str | None`, `workers: int | None`) in `backend/src/febio_platform/core/health.py`, and export `Settings`, `get_settings`, `configure_logging`, `Base`, `session_scope`, `ProblemError`, `ComponentStatus` from `backend/src/febio_platform/core/__init__.py`
- [X] T014 Create the Celery app in `backend/src/febio_platform/jobs/internal/celery_app.py` exactly per plan "Key settings": broker from `settings.broker_url`, `task_acks_late=True`, `task_reject_on_worker_lost=True`, `worker_prefetch_multiplier=1`, `task_ignore_result=True`, `task_serializer="json"`, `accept_content=["json"]`, `broker_transport_options={"visibility_timeout": 660}`, `broker_connection_timeout=0.5`, `worker_concurrency=settings.worker_concurrency`, `worker_hijack_root_logger=False`, `include=["febio_platform.jobs.internal.tasks"]`; export `celery_app` from `backend/src/febio_platform/jobs/__init__.py`
- [X] T015 [P] Write module docstrings (purpose, planned public API, "no behaviour in this feature") in `backend/src/febio_platform/{projects,geometry,simulation_setup,results}/__init__.py` (REQ-BF-050)
- [X] T016 Add import-linter configuration to `backend/pyproject.toml` (`[tool.importlinter]`, `root_package = "febio_platform"`): one `forbidden` contract per module (`jobs`, `solver_adapter`, `projects`, `geometry`, `simulation_setup`, `results`) whose `source_modules` are all *other* modules and whose `forbidden_modules` is `febio_platform.<module>.internal`; one `layers` contract with layers `febio_platform.app` → `febio_platform.jobs : febio_platform.solver_adapter : febio_platform.projects : febio_platform.geometry : febio_platform.simulation_setup : febio_platform.results` (`:` = siblings may import each other's public surface) → `febio_platform.core` (REQ-BF-051, REQ-BF-052)
- [X] T017 Implement `create_app(settings: Settings | None = None) -> FastAPI` in `backend/src/febio_platform/app/main.py`: `FastAPI(title="FEBio Web Platform API", version=__version__, openapi_url="/api/v1/openapi.json", docs_url="/api/docs", redoc_url=None)`, `install_error_handlers(app)`, a lifespan that calls `configure_logging(settings, "api")` and `wait_for_database(settings.db_connect_retry_seconds)`; no database or broker connection at import or construction time (needed for OpenAPI export)
- [X] T018 Set up Alembic: `backend/alembic.ini` (script_location `migrations`), `backend/migrations/env.py` (URL from `get_settings().database_url`, `target_metadata = Base.metadata` after importing `febio_platform.jobs.internal.models`, `configure_logging(settings, "migrate")`, on exception log `migration_failed` with `revision` and `error` then exit non-zero), `backend/migrations/script.py.mako`, empty `backend/migrations/versions/` (REQ-BF-021, REQ-BF-023)
- [X] T019 Create shared fixtures in `backend/tests/conftest.py`: `settings` fixture (test env values, `monkeypatch` env, clears `get_settings` cache), `client` fixture (`TestClient(create_app(settings))`), `db_session` fixture for `integration` tests (runs `alembic upgrade head` once per session against `DATABASE_URL`, truncates tables after each test), `log_capture` fixture (`structlog.testing.capture_logs`)

**Checkpoint**: `uv run ruff check`, `uv run mypy`, `uv run lint-imports` and `uv run pytest` pass on the empty foundation.

---

## Phase 3: User Story 1 – Start the backend stack locally with one command (Priority: P1) 🎯 MVP

**Goal**: `docker compose up --build` starts API, database, queue, worker and scheduler; the health endpoint reports every component.

**Independent Test**: Fresh clone → `cp .env.example .env` → `docker compose up --build` → `GET /api/v1/health` returns 200 with backend, database, queue and worker `ok` ([quickstart.md](quickstart.md) §1–2).

### Tests for User Story 1 (write first, must fail) ⚠️

- [X] T020 [P] [US1] Unit tests for the health endpoint in `backend/tests/unit/test_health.py`, replacing the probes with fakes via `monkeypatch`: all ok → 200 and `status="ok"` (REQ-BF-010, REQ-BF-011); database down → 503, `components.database.status="unavailable"` (REQ-BF-012); queue down → 503 (REQ-BF-012); a probe that sleeps 5 s → response in < 2 s with that component `unavailable` and `detail` containing "timeout" (REQ-BF-013); no workers → 200 with `components.worker.status="unavailable"` (REQ-BF-014, REQ-BF-015); response body never contains the database password (REQ-BF-073)
- [X] T021 [P] [US1] Integration test in `backend/tests/integration/test_health_integration.py` (marker `integration`): with real PostgreSQL and Valkey and no worker, health returns 200, database and queue `ok`, worker `unavailable`; with `BROKER_URL` pointing to a closed port, health returns 503 naming `queue` within 2 s
- [X] T022 [P] [US1] E2E smoke test in `backend/tests/e2e/test_stack_smoke.py` (marker `e2e`, base URL from env `E2E_BASE_URL`, default `http://localhost:8000`): poll `GET /api/v1/health` up to 120 s until 200 with all four components `ok` (REQ-BF-060, SC-001)

### Implementation for User Story 1

- [X] T023 [US1] Add `check_database(timeout_s) -> ComponentStatus` to `backend/src/febio_platform/core/db.py` (runs `SELECT 1`; on error returns `unavailable` with a short `detail` such as the exception class name, never the URL)
- [X] T024 [US1] Implement `check_queue(timeout_s) -> ComponentStatus` (broker connection + `PING` via `celery_app.connection_for_write()` with `connect_timeout`) and `check_workers(timeout_s) -> ComponentStatus` (`celery_app.control.ping(timeout=timeout_s)`; `ok` with `workers=n` if n ≥ 1, else `unavailable`, `workers=0`) in `backend/src/febio_platform/jobs/internal/service.py`; export both from `backend/src/febio_platform/jobs/__init__.py`
- [X] T025 [US1] Implement `GET /api/v1/health` in `backend/src/febio_platform/app/health.py`: `async def` handler running backend/database/queue/worker checks concurrently with `asyncio.gather` of `asyncio.wait_for(asyncio.to_thread(probe, t), t)` where `t = settings.health_check_timeout_seconds`, mapping timeouts to `unavailable` + `detail="timeout after {t}s"`; `HealthReport` model per [data-model.md](data-model.md) (overall status from backend, database and queue only); 200 or 503; tag `health`; include the router in `backend/src/febio_platform/app/main.py`
- [X] T026 [US1] Create the Celery entrypoint `backend/src/febio_platform/app/worker.py`: loads settings, calls `configure_logging(settings, service)` from the `celeryd_init`/`beat_init` signals (service `worker` or `scheduler`), exposes `app = celery_app`
- [X] T027 [US1] Add services to `compose.yaml` per research R15, all built from `./backend` and using `env_file: .env`: `migrate` (`alembic upgrade head`, `restart: "no"`, depends on `db` healthy), `api` (default CMD, port `8000:8000`, depends on `migrate` `service_completed_successfully` and `broker` healthy, healthcheck on `/api/v1/health`), `worker` (`celery -A febio_platform.app.worker worker --loglevel=${LOG_LEVEL:-INFO}`, `stop_grace_period: 30s`), `scheduler` (`celery -A febio_platform.app.worker beat`); pass `DUMMY_JOBS_ENABLED: ${DUMMY_JOBS_ENABLED:-true}` and `LOG_LEVEL: ${LOG_LEVEL:-INFO}` in `environment` (REQ-BF-022, REQ-BF-023, REQ-BF-060, REQ-BF-061)
- [X] T028 [US1] Write root `README.md`: project one-liner, prerequisites (Docker with Compose v2, git), start (`cp .env.example .env`, `docker compose up --build`), stop (`docker compose down`), reset (`docker compose down -v`), URLs (`/api/docs`, `/api/v1/health`), how to run checks (`cd backend && uv sync && uv run pytest`), links to [quickstart.md](quickstart.md), `docs/adr/`, `AGENTS.md` and the constitution (REQ-BF-066)
- [X] T029 [US1] Add job `e2e` to `.github/workflows/backend-ci.yml`: `cp .env.example .env`, `docker compose up -d --build --wait`, `uv run pytest -m e2e`, on failure `docker compose logs`, always `docker compose down -v`

**Checkpoint**: US1 works on its own: the stack starts with one command and the health endpoint is accurate.

---

## Phase 4: User Story 2 – Submit a job and follow its status (Priority: P1)

**Goal**: Dummy jobs are queued by the API, executed by a worker, and their status, result or error can be queried; worker loss and timeouts end in `failed`.

**Independent Test**: With the stack running, submit a dummy job, poll until `succeeded` with the fixed result; submit with `should_fail` and see `failed` ([quickstart.md](quickstart.md) §3–5).

### Tests for User Story 2 (write first, must fail) ⚠️

- [X] T030 [P] [US2] Unit tests in `backend/tests/unit/test_dummy_job.py`: `DummyJobParams` defaults (`duration_seconds=5`, `should_fail=False`), rejects `-1` and `61`, rejects unknown fields (REQ-BF-038); handler (with injected no-op sleep) returns exactly `{"message": "dummy job completed", "duration_seconds": <value>}`; `should_fail=True` raises with message `"dummy job failed on request"` (REQ-BF-039); dummy type `max_runtime_seconds == 120`
- [X] T031 [P] [US2] Unit tests in `backend/tests/unit/test_job_registry.py`: registering and looking up a type, duplicate name raises `ValueError`, unknown type raises `UnknownJobType`, a newly registered test type is executable by the generic task without changes to the jobs module (REQ-BF-043)
- [X] T032 [P] [US2] Integration tests in `backend/tests/integration/test_job_repository.py` (marker `integration`): `queued→running→succeeded` and `running→failed` transitions set timestamps; each transition from a wrong state changes 0 rows and returns `False`; transitions from `succeeded`/`failed` never apply (REQ-BF-042); DB rejects `status='succeeded'` without `result`, `status='failed'` without `error_code`, unknown `status`, unknown `error_code` (data-model constraints); results/messages over 64 KiB are rejected or truncated as specified
- [X] T033 [P] [US2] Integration tests in `backend/tests/integration/test_job_lifecycle.py` (marker `integration`, real PostgreSQL + Valkey, in-process worker via `celery.contrib.testing.worker.start_worker`): `POST /api/v1/jobs/dummy` returns 202 with `status="queued"`, `job_id` and `Location` in < 1 s (REQ-BF-031); job moves to `running` with `started_at` (REQ-BF-032), then `succeeded` with result and `finished_at` (REQ-BF-033); `should_fail` → `failed`, `error.code="job_error"`, readable message (REQ-BF-034); `GET` returns status, timestamps, result/error (REQ-BF-035); unknown UUID → 404 Problem (REQ-BF-036); handler spy is never called in the API process (REQ-BF-030); with `BROKER_URL` on a closed port → 503 Problem and no `queued` row left (REQ-BF-037)
- [X] T034 [P] [US2] Integration tests in `backend/tests/integration/test_job_failures.py` (marker `integration`): a test job type with `max_runtime_seconds=1` that sleeps 3 s ends `failed`/`timeout` (REQ-BF-040); running the `jobs.run` task twice for the same job — second call while `running` sets `failed`/`worker_lost` and the handler is called once (REQ-BF-041, REQ-BF-044); second call after `succeeded` leaves the job unchanged; `jobs.reconcile` marks a `running` job whose `worker_id="ghost@nowhere"` as `failed`/`worker_lost`, and a `running` job with `started_at` older than `max_runtime_seconds + 60` as `failed`/`timeout`

### Implementation for User Story 2

- [X] T035 [US2] Implement public schemas in `backend/src/febio_platform/jobs/schemas.py`: `JobStatus` (`queued`, `running`, `succeeded`, `failed`), `JobErrorCode` (`job_error`, `timeout`, `worker_lost`), `JobError` (`code`, `message`), `JobView` (`job_id: UUID`, `job_type`, `status`, `params: dict`, `result: dict | None`, `error: JobError | None`, `created_at`, `started_at | None`, `finished_at | None`), `DummyJobParams` (`duration_seconds: float = Field(5, ge=0, le=60)`, `should_fail: bool = False`, `model_config = ConfigDict(extra="forbid")`) — matching [contracts/openapi.yaml](contracts/openapi.yaml)
- [X] T036 [US2] Implement the `Job` ORM model (table `job`) in `backend/src/febio_platform/jobs/internal/models.py` with the fields of [data-model.md](data-model.md): `id` UUID PK (UUID v4), `job_type` text not null, `status` text not null, `params` jsonb not null default `{}`, `result` jsonb null, `error_code` text null, `error_message` text null, `max_runtime_seconds` integer not null, `request_id` text null, `worker_id` text null, `created_at` timestamptz not null, `started_at`/`finished_at` timestamptz null; constraints verbatim: "`status IN ('queued','running','succeeded','failed')`", "`status = 'succeeded'` ⇒ `result IS NOT NULL AND finished_at IS NOT NULL`", "`status = 'failed'` ⇒ `error_code IS NOT NULL AND finished_at IS NOT NULL`", "`error_code IS NULL OR error_code IN ('job_error','timeout','worker_lost')`", "`max_runtime_seconds` … `CHECK > 0`"; partial index on `(status)` "`WHERE status = 'running'`"
- [X] T037 [US2] Create migration `backend/migrations/versions/0001_create_job.py` (generate with `uv run alembic revision --autogenerate -m "create job"`, then check that all CHECK constraints and the partial index are present and `downgrade()` drops the table) (REQ-BF-021)
- [X] T038 [US2] Implement `backend/src/febio_platform/jobs/internal/repository.py`: `create_queued(session, job_type, params, max_runtime_seconds, request_id) -> Job`, `delete(session, job_id)`, `get(session, job_id) -> Job | None`, `mark_running(session, job_id, worker_id) -> bool`, `mark_succeeded(session, job_id, result) -> bool`, `mark_failed(session, job_id, code, message, expected_status="running") -> bool`, `list_running(session) -> list[Job]`; every transition is a single `UPDATE … WHERE id=:id AND status=:expected` returning whether one row changed; results and error messages limited to 64 KiB ("Results and error messages are limited to 64 KiB each") — error messages truncated, oversize results turned into `failed`/`job_error` "result too large" (REQ-BF-041, REQ-BF-042)
- [X] T039 [P] [US2] Implement the job type registry in `backend/src/febio_platform/jobs/internal/registry.py`: frozen dataclass `JobType(name, params_model, handler, max_runtime_seconds)`, `register_job_type(...)` (raises `ValueError` on duplicate), `get_job_type(name)` (raises `UnknownJobType`), `clear_registry()` for tests (REQ-BF-043)
- [X] T040 [US2] Implement tasks in `backend/src/febio_platform/jobs/internal/tasks.py`: `@celery_app.task(name="jobs.run")` `run(job_id)` per plan "Request and job flow" — `mark_running(worker_id=self.request.hostname)`; if 0 rows: job `running` → `mark_failed(worker_lost, "worker lost")`, job finished → return; then call handler with validated params; `SoftTimeLimitExceeded` → `failed`/`timeout`; any other exception → `failed`/`job_error` with `str(exc)` (stack trace to log only); success → `mark_succeeded`. `@celery_app.task(name="jobs.reconcile")` per research R7 layer 3 (ping workers once, mark `running` jobs whose `worker_id` did not answer as `worker_lost`, jobs with `started_at < now - (max_runtime_seconds + 60 s)` as `timeout`); add `beat_schedule` entry for `jobs.reconcile` every `settings.job_reconcile_interval_seconds` in `backend/src/febio_platform/jobs/internal/celery_app.py` (REQ-BF-032 – REQ-BF-034, REQ-BF-040, REQ-BF-041, REQ-BF-044)
- [X] T041 [US2] Add `submit_job(job_type, params) -> JobView` and `get_job(job_id) -> JobView` to `backend/src/febio_platform/jobs/internal/service.py`: validate params with the type's model (`UnknownJobType` for unknown types), `create_queued` + **commit**, then `run.apply_async(args=[str(id)], soft_time_limit=max_runtime, time_limit=max_runtime+30, retry=False)`; on any publish error delete the row, commit, log `job_submit_failed`, raise `QueueUnavailable`; `get_job` raises `JobNotFound` (REQ-BF-030, REQ-BF-031, REQ-BF-035 – REQ-BF-037)
- [X] T042 [P] [US2] Implement the dummy job type in `backend/src/febio_platform/jobs/internal/dummy.py`: handler `run_dummy(params: DummyJobParams, sleep=time.sleep) -> dict` returning `{"message": "dummy job completed", "duration_seconds": params.duration_seconds}` or raising `JobHandlerError("dummy job failed on request")` when `should_fail`; `register_dummy_job_type()` registering name `dummy` with `max_runtime_seconds=120` (REQ-BF-038, REQ-BF-039)
- [X] T043 [US2] Implement routers in `backend/src/febio_platform/jobs/router.py`: `router` with `GET /api/v1/jobs/{job_id}` (`def`, `job_id: UUID`, 200 `JobView`, 404 via `ProblemError`) and `dummy_router` with `POST /api/v1/jobs/dummy` (`def`, optional body `DummyJobParams`, `status_code=202`, `Location` header `/api/v1/jobs/{job_id}`, `QueueUnavailable` → 503 `ProblemError`); document 404/422/503 with `PROBLEM_RESPONSES`; tag `jobs`
- [X] T044 [US2] Export the public surface from `backend/src/febio_platform/jobs/__init__.py` exactly as listed in [contracts/jobs-module.md](contracts/jobs-module.md): `register_job_type`, `submit_job`, `get_job`, `JobView`, `JobStatus`, `JobErrorCode`, `JobNotFound`, `QueueUnavailable`, `UnknownJobType`, `JobHandlerError`, `check_queue`, `check_workers`, `router`, `dummy_router`, `celery_app`, `register_dummy_job_type`
- [X] T045 [US2] Wire jobs into the composition root: in `backend/src/febio_platform/app/main.py` always include `jobs.router`, and include `jobs.dummy_router` and call `register_dummy_job_type()` only when `settings.dummy_jobs_enabled`; in `backend/src/febio_platform/app/worker.py` call `register_dummy_job_type()` when enabled (REQ-BF-045)
- [X] T046 [US2] Extend `backend/tests/e2e/test_stack_smoke.py`: submit a dummy job with `duration_seconds=2` and see `succeeded` within 10 s (SC-003); submit with `should_fail=true` and see `failed`/`job_error`

**Checkpoint**: US1 and US2 both work; the queue-and-worker mechanism is proven end to end.

---

## Phase 5: User Story 3 – Discover and use the documented API (Priority: P2)

**Goal**: Every endpoint is in the generated OpenAPI 3.1 description and docs page; the committed description is checked against the code in CI.

**Independent Test**: Open `/api/docs`, fetch `/api/v1/openapi.json`; change an endpoint without regenerating `backend/openapi.json` and see CI fail ([quickstart.md](quickstart.md) §7).

### Tests for User Story 3 (write first, must fail) ⚠️

- [X] T047 [P] [US3] Contract test in `backend/tests/contract/test_openapi_contract.py`: load `specs/001-backend-foundation/contracts/openapi.yaml` (path resolved from the repository root), generate `create_app(default settings).openapi()`; assert `openapi` starts with `3.1`, every path + method + response status in the design exists, and the required properties of `Job`, `HealthReport`, `Problem`, `ValidationProblem`, `DummyJobParams` are present; `GET /api/docs` returns 200 (REQ-BF-001, REQ-BF-002, SC-002)
- [X] T048 [P] [US3] Contract test in `backend/tests/contract/test_error_shape.py`: `POST /api/v1/jobs/dummy` with `{"duration_seconds": -1}` → 422, `content-type: application/problem+json`, `errors[0].field == "body.duration_seconds"` (REQ-BF-004); unknown job → 404 Problem; malformed UUID → 404 Problem (a non-UUID path is not a job; route uses the `uuid` path convertor so a disabled `/dummy` also gives 404); `QueueUnavailable` (monkeypatched) → 503 Problem; all include `type`, `title`, `status`, `request_id` (REQ-BF-005)
- [X] T049 [P] [US3] Contract test in `backend/tests/contract/test_dummy_flag.py`: with `dummy_jobs_enabled=False`, `POST /api/v1/jobs/dummy` → 404 Problem, `/api/v1/jobs/dummy` absent from the schema, `GET /api/v1/jobs/{job_id}` still present (REQ-BF-045, REQ-BF-046)

### Implementation for User Story 3

- [X] T050 [US3] Implement `backend/src/febio_platform/app/export_openapi.py` (`python -m febio_platform.app.export_openapi`): builds `create_app()` with default settings and placeholder URLs (no connection made), prints `json.dumps(schema, indent=2, sort_keys=True)` plus trailing newline to stdout (REQ-BF-003)
- [X] T051 [US3] Add summaries, descriptions and response examples to the route decorators in `backend/src/febio_platform/app/health.py` and `backend/src/febio_platform/jobs/router.py` so they match [contracts/openapi.yaml](contracts/openapi.yaml) (`operationId`s `getHealth`, `submitDummyJob`, `getJob`; `X-Request-ID` and `Location` headers documented)
- [X] T052 [US3] Generate and commit `backend/openapi.json` with `uv run python -m febio_platform.app.export_openapi > openapi.json`
- [X] T053 [US3] Add step "OpenAPI drift" to the `lint` job in `.github/workflows/backend-ci.yml`: regenerate to `openapi.json` and run `git diff --exit-code openapi.json`, failing with the message "backend/openapi.json is out of date: run python -m febio_platform.app.export_openapi" (REQ-BF-003)

**Checkpoint**: The API is fully documented and contract drift fails CI.

---

## Phase 6: User Story 4 – Add a feature module with clear boundaries (Priority: P2)

**Goal**: Modules for later features exist with documented public surfaces; boundary and solver rules are enforced and proven; the solver adapter interface and stub exist.

**Independent Test**: Inject a cross-module `internal` import and a `subprocess` import outside the adapter; CI fails naming both; remove them and CI passes ([quickstart.md](quickstart.md) §10).

### Tests for User Story 4 (write first, must fail) ⚠️

- [X] T054 [P] [US4] Architecture test in `backend/tests/architecture/test_module_layout.py`: each of `jobs`, `solver_adapter`, `projects`, `geometry`, `simulation_setup`, `results` has an `__init__.py` with a non-empty docstring and an `internal/` package, and `backend/pyproject.toml` (parsed with `tomllib`) contains a `forbidden` import-linter contract for `febio_platform.<module>.internal` (REQ-BF-050, REQ-BF-051)
- [X] T055 [P] [US4] Architecture test in `backend/tests/architecture/test_boundary_violations.py`: copy `backend/src` and `backend/pyproject.toml` to `tmp_path`; (a) unchanged copy → `lint-imports` exits 0; (b) add `from febio_platform.jobs.internal import models` to `projects/__init__.py` → `lint-imports` exits non-zero and output names `febio_platform.projects` and `febio_platform.jobs.internal` (REQ-BF-052); (c) add `import subprocess` to `geometry/__init__.py` → `ruff check --select TID251` exits non-zero naming the file (REQ-BF-053); (d) `import subprocess` in `solver_adapter/internal/stub.py` → ruff passes (SC-006)
- [X] T056 [P] [US4] Unit tests in `backend/tests/unit/test_solver_adapter.py`: `StubSolverAdapter()` is an instance of the `runtime_checkable` `SolverAdapter` protocol; `prepare` on an existing dir returns `SolverInput`, on a missing dir raises `SolverError`; `run` returns `run_id` starting with `"stub-"`; `progress` returns `fraction == 1.0`, `message == "stub complete"`; `collect_results` returns `succeeded=True`, no output files, `log_excerpt == "stub solver: no computation performed"`; `get_solver_adapter()` returns the stub (REQ-BF-054, REQ-BF-055)

### Implementation for User Story 4

- [X] T057 [P] [US4] Define the solver adapter public surface in `backend/src/febio_platform/solver_adapter/__init__.py` per [contracts/solver-adapter.md](contracts/solver-adapter.md): `@runtime_checkable class SolverAdapter(Protocol)` with `prepare`, `run`, `progress`, `collect_results`; frozen dataclasses `SolverInput(model_dir: Path, options: Mapping[str, Any])`, `SolverRun(run_id: str, work_dir: Path)`, `SolverProgress(fraction: float, sim_time: float | None, message: str)`, `SolverResult(succeeded: bool, output_files: Sequence[Path], log_excerpt: str)`; `SolverError`; `get_solver_adapter()`; module docstring stating it is the only module allowed to call a solver (REQ-BF-054)
- [X] T058 [US4] Implement `StubSolverAdapter` in `backend/src/febio_platform/solver_adapter/internal/stub.py` with the behaviour listed under "Stub behaviour" in [contracts/solver-adapter.md](contracts/solver-adapter.md) and re-export it from `solver_adapter/__init__.py` (REQ-BF-055)
- [X] T059 [US4] Write root `AGENTS.md` (consistent with `.specify/memory/constitution.md`): workflow (spec → plan → tasks, human approval, REQ-IDs in commits/tests/PRs, tests first, coverage ≥ 70%); repository layout; module convention and "how to add a module" (package + docstring + `internal/` + new import-linter `forbidden` contract); "how to add a job type" (`register_job_type` only, handlers are sync, never change Celery settings without an ADR); sync database rule (`def` endpoints); logging rules (`structlog.get_logger`, required events, no secrets); solver rule (only `solver_adapter` starts processes); commands to run all checks; links to ADR-001 … ADR-006

**Checkpoint**: Module boundaries are enforced and proven; the solver seam exists.

---

## Phase 7: User Story 5 – Diagnose behaviour from structured logs (Priority: P3)

**Goal**: Every request and every job status change is one structured JSON entry; a single request ID or job ID finds all related entries across API and worker.

**Independent Test**: Submit a dummy job, filter `docker compose logs api worker` by its job ID, and see JSON entries for every status change from both services ([quickstart.md](quickstart.md) §8).

### Tests for User Story 5 (write first, must fail) ⚠️

- [X] T060 [P] [US5] Unit tests in `backend/tests/unit/test_request_logging.py`: each request produces exactly one `http_request` entry with `method`, `path`, `status_code`, `duration_ms`, `request_id` (REQ-BF-071); response carries `X-Request-ID`; a valid client-supplied `X-Request-ID` (`^[A-Za-z0-9_-]{1,128}$`) is reused, an invalid one is replaced; JSON renderer output lines parse with `json.loads` and contain `timestamp`, `level`, `logger`, `event`, `service` (REQ-BF-070)
- [X] T061 [P] [US5] Integration test in `backend/tests/integration/test_job_logging.py` (marker `integration`): submit a dummy job with header `X-Request-ID: test-req-1`, run it with an in-process worker; captured logs contain exactly one `job_status_changed` per transition (`null→queued`, `queued→running`, `running→succeeded`), each with `job_id`, `job_type`, `from_status`, `to_status`, and `request_id="test-req-1"` (REQ-BF-072, SC-007)
- [X] T062 [P] [US5] Unit tests in `backend/tests/unit/test_log_redaction.py`: the `startup` entry shows `database_url` and `broker_url` as `"**********"` and the password never appears in any captured output (REQ-BF-073); with `LOG_LEVEL=WARNING`, `info` entries are not emitted (REQ-BF-074)

### Implementation for User Story 5

- [X] T063 [US5] Implement a pure-ASGI `RequestContextMiddleware` in `backend/src/febio_platform/core/logging.py`: read/validate or generate (`uuid4().hex`) the request ID, `structlog.contextvars.bind_contextvars(request_id=...)`, add `X-Request-ID` to the response, log one `http_request` entry with `method`, `path`, `status_code`, `duration_ms` after the response, clear contextvars; add it in `backend/src/febio_platform/app/main.py` (REQ-BF-071)
- [X] T064 [US5] Emit `job_status_changed` (`job_id`, `job_type`, `from_status`, `to_status`, `request_id`, `error_code` on failure) after every successful transition and after `create_queued` (`from_status=None`) in `backend/src/febio_platform/jobs/internal/repository.py`; store the current contextvar `request_id` on the job in `create_queued` (REQ-BF-072)
- [X] T065 [US5] In `backend/src/febio_platform/jobs/internal/tasks.py`, bind `job_id`, `job_type` and the job's stored `request_id` to structlog contextvars at the start of `run` and clear them in `finally` (SC-007)
- [X] T066 [US5] Log a `startup` entry with `service`, `version` and `settings.safe_dump()` in the API lifespan (`backend/src/febio_platform/app/main.py`) and in the worker/beat init signal handlers (`backend/src/febio_platform/app/worker.py`) (REQ-BF-073)

**Checkpoint**: Logs are structured, correlated and free of secrets.

---

## Phase 8: User Story 6 – Configure the stack without secrets in the repository (Priority: P3)

**Goal**: All configuration comes from environment variables, missing values stop the process with a clear message, and CI scans for secrets.

**Independent Test**: Start the API with `DATABASE_URL` unset and see a non-zero exit naming it; run gitleaks and see zero findings ([quickstart.md](quickstart.md) §9–10).

### Tests for User Story 6 (write first, must fail) ⚠️

- [X] T067 [P] [US6] Unit tests in `backend/tests/unit/test_config.py`: env values override defaults (e.g. `WORKER_CONCURRENCY=4`, `DUMMY_JOBS_ENABLED=false`) (REQ-BF-062); `load_settings_or_exit()` with `DATABASE_URL` unset raises `SystemExit` with non-zero code and stderr contains `DATABASE_URL`; invalid `LOG_LEVEL=LOUD` names `LOG_LEVEL`; the error message never echoes secret values (REQ-BF-063)
- [X] T068 [P] [US6] Unit test in `backend/tests/unit/test_repo_hygiene.py`: `git check-ignore .env` succeeds (REQ-BF-064); every `Settings` field appears as a variable in `.env.example`; `.env.example` contains no value matching common real-secret patterns (only `local-dev-only-*` passwords)

### Implementation for User Story 6

- [X] T069 [US6] Add `load_settings_or_exit() -> Settings` to `backend/src/febio_platform/core/config.py`: on `ValidationError`, write `Configuration error: <VAR> (<reason>)` per invalid/missing field (env var names in upper case, no input values) to stderr and `sys.exit(2)`; use it in `create_app` (`backend/src/febio_platform/app/main.py`), `backend/src/febio_platform/app/worker.py` and `backend/migrations/env.py` (REQ-BF-063)
- [X] T070 [P] [US6] Create root `.gitleaks.toml` that extends the default gitleaks config (`[extend] useDefault = true`) and allowlists only the path `.env.example` (REQ-BF-064, REQ-BF-065)
- [X] T071 [US6] Add job `secrets` to `.github/workflows/backend-ci.yml`: checkout with `fetch-depth: 0`, then `docker run --rm -v "$GITHUB_WORKSPACE:/repo" zricethezav/gitleaks:v8.21.2 git /repo --config /repo/.gitleaks.toml --redact --no-banner` (pin the current v8 tag at implementation time) (REQ-BF-065)

**Checkpoint**: All user stories are complete and independently testable.

---

## Phase 9: Polish & Cross-Cutting Concerns

**Purpose**: Remaining requirements that span stories, CI hardening and final validation.

- [X] T072 [P] Integration tests in `backend/tests/integration/test_migrations.py` (marker `integration`): `alembic upgrade head` on an empty database creates table `job`; `downgrade base` then `upgrade head` works; a deliberately broken revision in a temporary versions directory makes `env.py` log `migration_failed` and exit non-zero (REQ-BF-021, REQ-BF-022, REQ-BF-023)
- [X] T073 Add steps `uv run alembic upgrade head` and `uv run alembic check` (fails if models and migrations differ) to the `test` job in `.github/workflows/backend-ci.yml` (ADR-003 Confirmation)
- [X] T074 [P] E2E resilience tests in `backend/tests/e2e/test_stack_resilience.py` (marker `e2e`, uses the `docker compose` CLI): job survives `docker compose restart api worker` with its last status (REQ-BF-024, SC-005); a 60 s dummy job whose worker is killed (`docker compose kill worker`, then `start`) ends `failed`/`worker_lost` within 60 s and is not re-run (REQ-BF-044); `docker compose stop broker` → submit returns 503 and the job count is unchanged, then `start broker` (REQ-BF-037)
- [X] T075 [P] E2E load test in `backend/tests/e2e/test_stack_load.py` (marker `e2e`): submit 20 dummy jobs (`duration_seconds=2`) concurrently with a thread pool; health answers in < 1 s while they run; all 20 reach `succeeded` within 120 s (SC-004)
- [X] T076 [P] Add `.github/pull_request_template.md` with sections "REQ-IDs implemented", "Spec/plan updated in this PR?", "Tests (written first)", "ADR needed?" (constitution Principle I and Development Workflow)
- [X] T077 Run all checks locally (`ruff check`, `ruff format --check`, `mypy`, `lint-imports`, `pytest -m "not e2e" --cov --cov-fail-under=70`, e2e against `docker compose up`) and fix any failure; confirm coverage ≥ 70% (REQ-BF-080, SC-008)
- [X] T078 Walk through every section of [quickstart.md](quickstart.md) on a clean clone and fix any mismatch between the guide, `README.md` and the actual behaviour
- [ ] T079 Ask a team member who did not build this feature to start the stack and run a dummy job using only `README.md`; record the result and the time taken in the pull request description (SC-001, SC-009)

**Status notes (2026-12-01)**: T077 ran in CI (all jobs green, including integration and e2e).
T078 was run on a teammate's machine with Docker (PR #7 comment); its findings are fixed in
Phase 10. T079 was run by an agent on a teammate's machine (2.5 min from README to a finished
dummy job); the team decides whether that satisfies SC-009.

---

## Phase 10: PR #7 review follow-up

**Purpose**: Changes requested in the PR #7 review (2026-11-30).

- [X] T080 Merge `main` into the branch and combine both `AGENTS.md` versions: keep the workflow and engineering rules and the full "Pull request review" section from `main`
- [X] T081 Add `job_max_runtime_limit_seconds` (default 21600) to `Settings` in `backend/src/febio_platform/core/config.py`, validate that the default runtime does not exceed it, derive the broker `visibility_timeout` from it in `backend/src/febio_platform/jobs/internal/celery_app.py`, and reject longer runtimes in `register_job_type()` in `backend/src/febio_platform/jobs/internal/registry.py`; tests in `backend/tests/unit/test_job_registry.py` and `backend/tests/unit/test_config.py` (REQ-BF-047)
- [X] T082 Validate `database_url` and `broker_url` in `Settings` (non-empty, `postgresql` / `redis` scheme, host present) so `load_settings_or_exit()` names the variable without echoing it; parametrised tests in `backend/tests/unit/test_config.py` (REQ-BF-063)
- [X] T083 Reconciler treats a worker as lost only after two missed pings (3 s, then 5 s to the missing workers only) via `find_alive_workers()` in `backend/src/febio_platform/jobs/internal/tasks.py`; ignore running jobs without a recorded worker; tests in `backend/tests/unit/test_reconciler.py` (REQ-BF-044)
- [X] T084 Make the dummy endpoint off by default (`Settings`, `compose.yaml`), enable it in `.env.example` and test settings, regenerate `backend/openapi.json` with default settings, update `backend/tests/contract/test_dummy_flag.py` (REQ-BF-045, REQ-BF-046)
- [X] T085 Fix `quickstart.md` step 8 (fresh job after the restart in step 5), step 9 (invalid URL case) and step 10 (gitleaks command identical to CI)
- [X] T086 Update spec (clarification amendment, REQ-BF-045, new REQ-BF-047, REQ-BF-063), research R7/R9/R10, plan, data model, contracts and ADR-002 for the above

---

## Dependencies & Execution Order

### Phase dependencies

- **Setup (Phase 1)**: no dependencies.
- **Foundational (Phase 2)**: depends on Setup; **blocks all user stories**.
- **US1 (Phase 3)** and **US2 (Phase 4)**: both depend only on Foundational. US2's API endpoints and e2e test (T046) need the Compose services from US1 (T027) to run end to end; its unit and integration tests do not.
- **US3 (Phase 5)**: needs the endpoints from US1 (T025) and US2 (T043) to exist, since it documents and contract-tests them.
- **US4 (Phase 6)**: depends only on Foundational; can run in parallel with US1–US3.
- **US5 (Phase 7)**: needs US2's repository and tasks (T038, T040) for job-log events; the request middleware part (T060, T063) only needs Foundational.
- **US6 (Phase 8)**: depends only on Foundational; can run in parallel with all other stories.
- **Polish (Phase 9)**: after the stories it validates (T072/T073 after US2; T074/T075 after US1 + US2).

### Within each story

- Tests first; run them and confirm they fail.
- Schemas/models → repository/registry → service/tasks → routers → wiring.
- Story checkpoint passes before the story counts as done.

### Same-file sequences (do not run in parallel)

- `backend/pyproject.toml`: T002 → T003 → T016
- `backend/src/febio_platform/core/db.py`: T011 → T023
- `backend/src/febio_platform/core/config.py`: T009 → T069
- `backend/src/febio_platform/core/logging.py`: T010 → T063
- `backend/src/febio_platform/jobs/internal/service.py`: T024 → T041
- `backend/src/febio_platform/jobs/internal/tasks.py`: T040 → T065
- `backend/src/febio_platform/jobs/internal/repository.py`: T038 → T064
- `backend/src/febio_platform/app/main.py`: T017 → T025 → T045 → T063 → T066 → T069
- `backend/src/febio_platform/app/worker.py`: T026 → T045 → T066 → T069
- `.github/workflows/backend-ci.yml`: T008 → T029 → T053 → T071 → T073
- `compose.yaml`: T007 → T027

---

## Parallel Examples

### Setup

```text
T004 .gitignore | T005 .env.example | T006 Dockerfile | T007 compose.yaml | T008 CI workflow
```

### Foundational

```text
T010 core/logging.py | T011 core/db.py | T012 core/errors.py | T013 core/health.py | T015 module docstrings
```

### User Story 1 (tests, then implementation)

```text
T020 unit health tests | T021 integration health test | T022 e2e smoke test
```

### User Story 2

```text
Tests:          T030 dummy | T031 registry | T032 repository | T033 lifecycle | T034 failures
Implementation: T039 registry | T042 dummy job   (after T035 schemas, T036 model)
```

### User Story 4 (fully parallel with US1–US3)

```text
T054 layout test | T055 boundary-violation test | T056 solver tests → T057 protocol | T058 stub
```

### Across the team (after Phase 2)

```text
Developer A: US1 → US3     Developer B: US2 → US5     Developer C: US4     Developer D: US6
```

---

## Implementation Strategy

### MVP first (User Story 1)

1. Phase 1 Setup → Phase 2 Foundational.
2. Phase 3 (US1): the stack starts with one command and health is accurate.
3. **Stop and validate** with [quickstart.md](quickstart.md) §1–2; open the first PR.

### Incremental delivery

1. + US2 → jobs work end to end (the core purpose of the feature).
2. + US3 → API contract committed and checked in CI.
3. + US4 → module boundaries enforced; solver seam ready for the FEBio feature.
4. + US5 → correlated structured logs.
5. + US6 → configuration hardening and secret scanning.
6. Polish → resilience/load e2e tests, PR template, quickstart walk-through.

Each increment is a separate pull request that keeps CI green and lists its REQ-IDs.

---

## Notes

- [P] = different files and no dependency on an unfinished task.
- Story labels map tasks to user stories for traceability; REQ-IDs map tasks to requirements.
- Verify that tests fail before implementing.
- Commit after each task or logical group, referencing REQ-IDs.
- Any behaviour change discovered during implementation updates `spec.md` first, in the same PR (Principle I).
