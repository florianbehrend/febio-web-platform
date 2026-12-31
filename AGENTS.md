# AGENTS.md

Guidance for AI agents (Claude Code and others) working in this repository, and a good summary
for humans. The project [constitution](.specify/memory/constitution.md) takes precedence over
this file; if the two ever disagree, the constitution wins and this file must be fixed.

## Workflow

1. Every feature starts as a Spec Kit spec in `specs/NNN-name/` (`/speckit-specify`).
   Requirements use EARS notation and have unique REQ-IDs (e.g. `REQ-BF-031`).
2. A human approves the spec, then the plan, before implementation starts. Agents implement;
   humans decide.
3. Tests come first. Write acceptance tests from the EARS criteria, run them, see them fail,
   then implement. Test names or docstrings start with the REQ-ID
   (`def test_req_bf_031_submit_returns_queued_within_1s`).
4. Commits, tests and pull requests reference the REQ-IDs they implement.
5. A behaviour change updates the spec first, in the same pull request.
6. New frameworks or libraries need an ADR in `docs/adr/` (MADR template, see ADR-001).
7. Pull requests come from branches in this repository (not forks), need green CI and one
   human approval, and are reviewed by Claude Code Review and Copilot.
8. The repository is public. Name the industry partner only as "project partner" in code,
   docs, commits, issues and pull requests. Never commit files the partner provided (CAD
   models, slides, setup sheets) or detailed geometry taken from them (meshes, profile
   coordinates); these stay local and git-ignored. Overall sizes, material values and
   reference results may appear in tests and specs. CI fails if the partner's name appears
   in a tracked file.

## Repository layout

```text
compose.yaml                 Local stack: db, broker, migrate, api, worker, solver-worker, scheduler
deploy/                      Staging VM: compose.prod.yaml override, Caddyfile, deploy/backup/restore
                             scripts, compose.ci.yaml for CI (spec 005, ADR-012)
backend/
  pyproject.toml             Dependencies and all tool config (ruff, mypy, pytest, import-linter)
  openapi.json               Committed API description; regenerate after any API change
  migrations/versions/       Alembic migrations
  src/febio_platform/
    app/                     Composition root: FastAPI app, health, Celery entrypoint
    core/                    Shared base: config, logging, db, errors (imports no feature module)
    administration/          Operations under /admin and the administration record (spec 013);
                             its own layer between app and the feature modules
    groups/                  Groups of accounts to share items with; its own layer between the
                             feature modules and identity (spec 011)
    identity/                Accounts, sessions, sign-in; its own layer below groups
    jobs/                    Job queue, job records, job types
    solver_adapter/          The only place that may call a solver
    geometry/                Uploaded CAD files: validation, storage, import, preview
    simulation_setup/        Setups and their parts; owns the geometry import job
    simulation/              Runs of a setup: model description, solver runs (spec 010)
    materials/               Material library (spec 003, user story 2)
    projects/ results/       Reserved for later features
  tests/{unit,integration,contract,architecture,e2e}/
docs/adr/                    Architecture Decision Records
specs/                       Specs, plans, tasks
```

## Module rules (ADR-006)

- A module's **public surface** is `__init__.py`, `schemas.py` and `router.py`. Everything else
  goes in `<module>/internal/`.
- Never import another module's `internal`. Use its public surface.
- Layers: `app` → `administration` → feature modules → `groups` → `identity` → `core`. `core`
  never imports a feature module, and no module below `administration` imports it (spec 013).
  Among the feature modules: `results` → `simulation` → `simulation_setup`, `projects` →
  `jobs`, `solver_adapter`, `geometry`, `materials` (`backend/pyproject.toml`).
- Among feature modules, `simulation_setup` may use `geometry`, `materials` and `jobs`
  (public surface only). `simulation` may use `simulation_setup`, `geometry`, `jobs` and
  `solver_adapter` (public surface only); nothing below it imports it (spec 010).
  `geometry` and `materials` import no other feature module.
- `groups` knows no items. A feature that shares its items keeps its own table of sharings, with
  a foreign key to `account_group` (`ON DELETE CASCADE`), and asks `groups` with its own session
  who is in a group (spec 011 research R2, R3).
- Add routers only with `identity.include_protected` or `identity.include_public`; only
  `getHealth` and `signIn` are public; `create_app` fails otherwise.
- Only `febio_platform/geometry/internal/cad_kernel.py` may import `OCP` (the CAD kernel,
  ADR-007).
- Only `febio_platform/simulation_setup/internal/mesher.py` may import `netgen` (ADR-013).
- **Adding a module**: create `febio_platform/<name>/__init__.py` with a docstring (purpose and
  public API), an empty `internal/__init__.py`, and a new `forbidden` contract in
  `backend/pyproject.toml` protecting `febio_platform.<name>.internal`. Add the module to the
  layers contract and to `MODULES` in `tests/architecture/test_module_layout.py`.
- Only `febio_platform/solver_adapter/` may start processes (`subprocess`, `os.system`, …).
  FEBio is reached only through the `SolverAdapter` protocol. A model is described with the
  solver-neutral `solver_adapter.ModelDescription` and written with `write_model`; FEBio's file
  format and material names stay in `solver_adapter/internal/febio/` (spec 010 research R2).

## Backend rules

- **Database access is synchronous.** Endpoints that use the database are `def`, not
  `async def`. Use `core.db.session_scope()`.
- **Never run long work in a request.** Register a job type and submit it:

  ```python
  from febio_platform.jobs import register_job_type, submit_job

  register_job_type("simulation", SimulationParams, run_simulation, max_runtime_seconds=3600)
  job = submit_job("simulation", params)
  ```

  Simulation job types are registered with `queue="solver"` so they run in the solver worker
  (spec 008), and `submit_job` may pass a shorter `max_runtime_seconds` for one run.
  Handlers are plain synchronous functions `handler(params) -> dict`. They raise an exception
  to fail the job. They never change job status themselves.
- Do not use Celery directly and do not change Celery settings in
  `jobs/internal/celery_app.py` without a new ADR. Never write `async def` Celery tasks.
- Get the signed-in account with `Depends(identity.current_account)`.
- Operations for administrators live under `/api/v1/admin` in the `administration` module.
  Each depends on `identity.require_administrator`, writes its entry in the administration
  record in the transaction of its change, and needs an entry in
  `backend/tests/administration_requests.py` (CI fails otherwise, REQ-AD-091). The role
  gives no other right: an administrator is refused like every other user elsewhere
  (REQ-AD-050).
- Every schema change needs an Alembic migration in `backend/migrations/versions/`.
- Errors are RFC 9457 Problem Details: raise `core.errors.ProblemError(status, title, detail)`.
- Uploaded files are untrusted: never parse them in a request, never build a path from a
  user-supplied name; use `geometry.store_upload`.
- Every service function that changes a setup locks the setup row first
  (`SELECT … FOR UPDATE`; spec 003 data-model.md, "Concurrency and consistency").
- Every service function that changes a setup locks the row and then decides access:
  `lock_setup_for_change(…, need=)` with `Need.CHANGE` (the owner and the members of a group the
  setup is shared with) or `Need.DELETE` / `Need.SHARE` (the owner alone); the rule itself is
  only in `core/ownership.py` (spec 011, REQ-GR-030 to REQ-GR-036). Materials still know only
  their owner (`check_owner`, `NotMaterialOwner`, spec 006). The acting account comes from `identity.current_account` and is passed as `actor=`.
- A change of an existing setup or material is made on a version (spec 011, REQ-GR-050 to
  REQ-GR-054): the endpoint reads `If-Match` with `version: IfMatch`
  (`core.http_preconditions`), passes it as `lock_*_for_change(…, expected_version=)`, which
  compares it after the access decision, and answers with the new version as `ETag`. Only
  operations that change no input of the item, such as those on the mesh, pass
  `NO_VERSION_CHECK`. `repo.touch(setup, actor)` is the only place that raises the version of a
  setup; call it once per accepted change of its inputs.
- A new write operation under `/api/v1/setups`, `/api/v1/materials` or `/api/v1/groups` needs an
  entry in `backend/tests/ownership_requests.py` (CI fails otherwise, REQ-OW-061, REQ-GR-122),
  with `needs_version=False` if it needs no version (REQ-GR-123). For a setup the entry declares
  the answer to each of four callers: owner, member, outsider and member of another group
  (REQ-GR-120); for a group, to a manager, a member and a non-member (REQ-GR-121).
- Never return or log another account's sign-in name; display names and account IDs may be
  returned, but no names logged (REQ-GR-110, REQ-GR-111).
- API paths live under `/api/v1`. After changing the API, regenerate the description:
  `uv run python -m febio_platform.app.export_openapi > openapi.json` (CI checks it).
- Configuration comes only from environment variables via `core.config.Settings`. Add new
  variables to `Settings`, `.env.example` and `contracts/configuration-and-logs.md`.

## Logging rules (ADR-004)

- Use `structlog.get_logger(__name__)`. Never `print`. Never configure logging anywhere except
  `core/logging.py`.
- Log events as `snake_case` names with fields: `log.info("job_status_changed", job_id=...)`.
- Never log secrets, connection strings or full request bodies.

## Commands

```bash
cd backend
uv sync                                       # install
uv run ruff check . && uv run ruff format .   # lint and format
uv run mypy                                   # types (strict)
uv run lint-imports                           # module boundaries
uv run pytest --cov                           # unit, contract, architecture (≥ 70% coverage)
uv run pytest -m integration                  # needs DATABASE_URL and BROKER_URL
uv run pytest -m e2e                          # needs `docker compose up`
tests/solver/run_in_solver_image.sh IMAGE -q    # tests marked solver, in the solver image
docker compose exec api python -m febio_platform.app.accounts create \
  --sign-in-name NAME --display-name NAME     # create an account (prompts for the password)
docker compose exec api python -m febio_platform.app.accounts grant-admin --sign-in-name NAME
                                              # name an administrator (spec 013); revoke-admin
                                              # takes the role back
docker compose exec api python -m febio_platform.app.ownership transfer --to NAME \
  (--item ID | --from NAME | --unowned) [--only {materials,setups}]
                                              # give items another owner (spec 006)
docker compose exec api python -m febio_platform.app.groups list
                                              # also make-manager, delete, share and unshare
                                              # (spec 011, contracts/groups-cli.md)
COMPOSE_FILE=compose.yaml:deploy/compose.ci.yaml docker compose up -d --build --wait
                                              # the staging stack behind Caddy, on localhost:8080
```

Staging deploys on every merge to `main` (`.github/workflows/deploy-staging.yml`); never put a
secret, an `.env` or a key into `deploy/`.

## Pull request review

Every pull request is reviewed by a reviewer agent that did not write the code
(constitution Principle III). When you review a pull request, check it against the
rules below and name the violated rule in each finding, e.g. "Principle V: ...".

### Spec and traceability (Principle I)

- The PR description, commits and tests reference the REQ-IDs they implement.
- Any change in behaviour updates the Spec Kit spec in the same PR.
- New requirements use EARS notation and have a unique REQ-ID.

### Tests (Principle II)

- New behaviour comes with acceptance tests derived from the spec's EARS criteria.
- Simulation features with a reference case (analytical solution, published result or
  reference provided by the project partner) compare against it within a stated tolerance.
- Flag changes that are likely to push code coverage below 70%.

### AI features in the product (Principle IV)

- AI features only propose actions; nothing is executed without user confirmation.
- Deterministic checks run before any LLM-based check.
- Each AI feature has evals, guardrails (tool-call limits, schema validation of inputs
  and outputs) and token-usage logging.

### Architecture (Principle V and technical constraints)

- The backend stays a modular monolith; flag imports that cross module boundaries.
- Only the solver adapter may import or call FEBio.
- Frontend and agents use the backend only through the documented REST API; API
  changes update the OpenAPI description.
- Simulations never run inside a web request; they go through the job queue and workers.
- Backend code is Python, frontend code is TypeScript, and everything runs in Docker.
- New dependencies are open source with a licence that allows commercial use.
- New frameworks or libraries come with an ADR.

### General code quality

- Correctness bugs, unhandled errors and missing input validation.
- Security issues: injection, secrets in code, unsafe handling of uploaded model files.
- The partner's name, files the project partner provided, or detailed geometry taken from
  them (Workflow, rule 8).
- Python: type hints on public functions. TypeScript: no `any` without a reason.

### How to report

- Prioritise correctness, security and constitution violations over style.
- Do not comment on formatting that linters already enforce.
- Keep each finding short and give a concrete fix where possible.

### When the review runs

Claude Code Review runs once when a pull request is opened, reopened or marked ready for
review, not on every push. To get another review after new commits, add the label
`claude-review` to the pull request; it is removed automatically after the review.

## Decisions

[ADR-001](docs/adr/ADR-001-backend-framework.md) FastAPI ·
[ADR-002](docs/adr/ADR-002-job-queue.md) Celery + Valkey ·
[ADR-003](docs/adr/ADR-003-database-and-data-access.md) PostgreSQL, SQLAlchemy, Alembic ·
[ADR-004](docs/adr/ADR-004-structured-logging.md) structlog ·
[ADR-005](docs/adr/ADR-005-python-toolchain-and-quality-gates.md) uv, Ruff, mypy, pytest, gitleaks ·
[ADR-006](docs/adr/ADR-006-module-boundary-enforcement.md) import-linter + Ruff boundaries ·
[ADR-007](docs/adr/ADR-007-cad-kernel.md) Open CASCADE via cadquery-ocp ·
[ADR-008](docs/adr/ADR-008-3d-viewer.md) three.js viewer ·
[ADR-009](docs/adr/ADR-009-frontend-api-access.md) frontend API access via same-origin proxy ·
[ADR-010](docs/adr/ADR-010-password-hashing.md) Argon2id password hashing ·
[ADR-011](docs/adr/ADR-011-session-cookies.md) server-side sessions in cookies ·
[ADR-012](docs/adr/ADR-012-deployment-target.md) deployment: one VM with Docker Compose and
Caddy ·
[ADR-013](docs/adr/ADR-013-mesher.md) Netgen section→hex8 meshing (import only in
`simulation_setup.internal.mesher`, like OCP in `geometry.internal.cad_kernel`) ·
[ADR-014](docs/adr/ADR-014-idealisation-and-model-generation.md) sector wedge idealisation
(rigid steel outlines out of scope for mesh generation) ·
[ADR-015](docs/adr/ADR-015-febio-solver-image.md) FEBio 4.13 from source in the backend image,
own solver worker
