# Implementation Plan: Simulation Input Setup

**Branch**: `feat/simulation-input-setup` | **Date**: 2026-12-01 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/003-simulation-input-setup/spec.md`

**Status**: Approved (2026-12-03, pull request #11)

## Summary

Let a designer prepare a simulation: upload a STEP or IGES file, see and name its parts in a
3D preview, pick or create materials, fix and move parts, define contacts with friction, set
mesh sizes, and see whether the setup is ready.

Backend: three modules. `geometry` validates and stores uploads, reads them in a worker
with the Open CASCADE kernel, and writes a glTF preview. `materials` is the shared library
with two seeded materials and a fixed hardness-to-coefficients estimate. `simulation_setup`
owns setups, parts and all inputs, runs the import job through the existing jobs module, and
computes a deterministic readiness report on every read. Frontend: a setup list, a
six-step workspace with a three.js preview linked to the part list, and a material library,
all using the REST API through types generated from the OpenAPI description. Details:
[research.md](research.md).

## Technical Context

**Language/Version**: Python 3.13 (backend); TypeScript strict with Angular 22, Node 26
(frontend)

**Primary Dependencies**: existing stack unchanged (FastAPI, Celery + Valkey, SQLAlchemy 2.0,
Alembic, Pydantic v2, structlog; Angular Material). **New**: `cadquery-ocp` (Open CASCADE
kernel) and `python-multipart` ([ADR-007](../../docs/adr/ADR-007-cad-kernel.md)); `three`
([ADR-008](../../docs/adr/ADR-008-3d-viewer.md)); `openapi-typescript`, development-only
([ADR-009](../../docs/adr/ADR-009-frontend-api-access.md))

**Storage**: PostgreSQL 17 (new tables `material`, `geometry`, `geometry_body`, `setup`,
`setup_part`, `fixation`, `prescribed_movement`, `force`, `contact`); a shared file volume
for uploaded files and previews (`STORAGE_DIR`)

**Testing**: pytest (unit, contract, architecture, integration, e2e) with coverage ≥ 70 %;
Vitest with coverage ≥ 70 %; Playwright + axe in Chromium. The O-ring reference case is an
automated acceptance test on both sides

**Target Platform**: Linux containers (Docker Compose); current desktop browsers with WebGL

**Project Type**: Web application (`backend/` + `frontend/`)

**Performance Goals**: upload confirmed < 2 s (REQ-SI-014); parts shown < 60 s after upload
(SC-003; measured import time for the provided files is under 1 s); part highlight < 1 s
(SC-007)

**Constraints**: no CAD parsing in the API process; uploaded files are untrusted; OCP only
inside `geometry/internal`; no process spawning; licences allow commercial use; no literal
colours in frontend styles; keyboard operation for everything except free rotation

**Scale/Scope**: tens of designers, hundreds of setups, files up to 50 MB, models with a few
to a few dozen parts; 82 requirements; 28 API operations; 3 routed screens

No open NEEDS CLARIFICATION items. All technical unknowns are resolved in
[research.md](research.md) (R1–R18). Four points there are marked "verify" or "open" and
are carried as tasks, see [Risks](#risks-and-open-points).

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

Checked against constitution v1.1.0.

| # | Rule | Status | How this plan complies |
|---|------|--------|------------------------|
| I | Feature starts as a Spec Kit spec | ✅ Pass | [spec.md](spec.md), clarified 2026-12-01 |
| I | EARS requirements with unique REQ-IDs | ✅ Pass | `REQ-SI-001` … `REQ-SI-096`, no duplicates |
| I | Commits, tests, PRs reference REQ-IDs | ✅ Pass (planned) | See [traceability](#requirement-to-test-traceability) |
| I | Behaviour change updates the spec first | ✅ Pass | Planning findings were written back to the spec (REQ-SI-028, REQ-SI-034, SC-002) |
| II | Acceptance tests from EARS criteria, written first | ✅ Pass (planned) | Each story's tests are written and failing before its code |
| II | Coverage ≥ 70 % | ✅ Pass (planned) | Existing gates in both projects; viewer logic is split so it can be unit-tested without WebGL |
| II | Reference-case test within a stated tolerance | ✅ Pass | The O-ring case is entered and must be `ready`; part volumes from the import are compared with the measured values within 1 %. Comparing simulation results is out of scope |
| III | Humans approve spec and plan before implementation | ⚠️ Pending | Spec status is still "Draft". **Implementation must not start until a team member has approved the spec and this plan** |
| III | Independent reviewer agent; branch in this repository | ✅ Pass | `feat/simulation-input-setup`; existing review workflow |
| IV | AI features: propose-only, deterministic checks first | N/A | No AI feature. The readiness check and the hardness estimate are fixed calculations |
| V | Modular monolith, clear modules | ✅ Pass | `geometry`, `materials` (new), `simulation_setup`; public surfaces in [contracts/module-interfaces.md](contracts/module-interfaces.md) |
| V | FEBio only through the solver adapter | ✅ Pass | No solver use in this feature; no process is started |
| V | API-first with OpenAPI | ✅ Pass | [contracts/openapi.yaml](contracts/openapi.yaml); `backend/openapi.json` regenerated; frontend types generated from it |
| TC | Python backend, TypeScript frontend, all in Docker | ✅ Pass | Frontend joins `compose.yaml` as a service |
| TC | No simulation or long work in a web request | ✅ Pass | CAD reading runs as job type `geometry_import` in a worker |
| TC | Open-source deps with commercial-use licences | ✅ Pass | OCCT LGPL-2.1 with exception; cadquery-ocp, python-multipart Apache-2.0; three, openapi-typescript MIT |
| TC | New frameworks/libraries have ADRs | ✅ Pass | ADR-007, ADR-008, ADR-009 (status "proposed", accepted with this plan) |
| WF | `main` protected; PR with green CI + 1 approval | ⚠️ Partial | Backend CI exists. No frontend CI workflow exists yet (known gap from spec 002, issue #5); `npm run check` and `npm run e2e` are run locally and their output is pasted into the PR until that workflow exists |

**Gate result (pre-research)**: PASS with one pending approval and one inherited gap.

**Re-check after Phase 1 design**: PASS. The design needs one change to an existing rule:
the import-linter layers contract currently makes all feature modules independent of each
other, so `simulation_setup` could not call `geometry`, `materials` or `jobs`. The contract
gets a new layer (see below). This keeps the rule's intent (ADR-006: public surfaces only,
`internal` forbidden) and is not a violation.

## Project Structure

### Documentation (this feature)

```text
specs/003-simulation-input-setup/
├── spec.md
├── plan.md                         # This file
├── research.md                     # Phase 0: decisions R1–R18
├── data-model.md                   # Phase 1: tables, rules, readiness findings
├── quickstart.md                   # Phase 1: run and validation guide
├── contracts/
│   ├── openapi.yaml                # HTTP API design contract
│   ├── module-interfaces.md        # Public interfaces of geometry, materials, simulation_setup
│   ├── ui-screens.md               # Routes, layout, selection contract, error states
│   └── configuration-and-logs.md   # New environment variables and log events
├── checklists/requirements.md
└── tasks.md                        # Phase 2 (/speckit-tasks, not created here)
docs/adr/ADR-007-cad-kernel.md
docs/adr/ADR-008-3d-viewer.md
docs/adr/ADR-009-frontend-api-access.md
```

### Source Code (repository root)

```text
compose.yaml                        # + volume filedata on api and worker; + service frontend
.env.example                        # + STORAGE_DIR, MAX_UPLOAD_BYTES, GEOMETRY_IMPORT_MAX_RUNTIME_SECONDS
AGENTS.md                           # + materials module in the layout; OCP rule; upload rule

backend/
├── Dockerfile                      # + /data owned by app; system libraries the kernel needs
├── pyproject.toml                  # + cadquery-ocp, python-multipart; layers + OCP contracts; mypy override OCP.*
├── openapi.json                    # regenerated
├── migrations/versions/
│   ├── 0003_geometry.py
│   ├── 0004_setup.py               # setup, setup_part
│   ├── 0005_material.py            # table + seeded Steel, Rubber 50 Shore A
│   ├── 0006_loads.py               # fixation, prescribed_movement, force
│   └── 0007_contact.py
├── src/febio_platform/
│   ├── app/main.py, app/worker.py  # include routers; simulation_setup.register_job_types()
│   ├── core/config.py              # new settings
│   ├── materials/                  # NEW module
│   │   ├── __init__.py, schemas.py, router.py
│   │   └── internal/               # models, repository, service, hardness (Gent estimate)
│   ├── geometry/
│   │   ├── __init__.py, schemas.py, router.py
│   │   └── internal/               # validation, storage, cad_kernel (only OCP import), glb, models, repository, service
│   └── simulation_setup/
│       ├── __init__.py, schemas.py, router.py
│       └── internal/               # models, repository, service, readiness, import_job, naming, mesh_defaults
└── tests/
    ├── fixtures/geometry/          # provided model files (see research R17)
    ├── unit/                       # validation, glb, hardness, readiness, naming, mesh defaults, schemas
    ├── contract/                   # generated schema vs contracts/openapi.yaml
    ├── architecture/               # materials in MODULES; OCP confined; seeded violations
    ├── integration/                # API + database + worker + storage, incl. reference case
    └── e2e/                        # upload through the Compose stack

frontend/
├── nginx.conf                      # + location /api/ → API_UPSTREAM; client_max_body_size
├── proxy.conf.json                 # dev server → http://localhost:8000
├── package.json                    # + three, @types/three, openapi-typescript; scripts api:generate, api:check
├── e2e/                            # + setup-reference-case, upload-rejections, materials; demo tests → /theme-demo
└── src/app/
    ├── app.routes.ts, app.html     # new routes; header links
    ├── core/api/                   # schema.d.ts (generated), api-client.ts, problem.ts (error mapping)
    ├── features/setups/
    │   ├── setup-list/             # list, create, rename, duplicate, delete
    │   ├── setup-workspace/        # shell: steps, part list, readiness chip, polling
    │   ├── steps/                  # geometry, materials, loads, interactions, mesh, readiness
    │   ├── model-viewer/           # three.js component + GPU-free scene logic
    │   └── setup.store.ts          # signals: setup, selectedPartId, save state
    └── features/materials/         # library table, material dialog (with hardness estimate)
```

**Structure Decision**: Keep the two existing top-level projects. Backend code goes into the
two reserved modules plus one new `materials` module, because the library is shared by all
setups and has no dependency on geometry or setups. Frontend screens go under a new
`features/` folder beside the existing `core/` and `pages/`.

## Design Overview

### Module dependencies (import-linter layers contract, changed)

```text
app
simulation_setup : results : projects          ← may use the layer below, not each other
jobs : solver_adapter : geometry : materials   ← independent of each other
core
```

Each module's `internal` stays forbidden for every other module, as today. A new
`forbidden` contract bans `OCP` for every package except `febio_platform.geometry`.

### Upload and import flow

```text
browser ─POST /setups/{id}/geometry (multipart)─▶ api
   api: extension ok? ─no─▶ 415          size > limit? ─▶ 413          signature ok? ─no─▶ 415
        store file under generated name → INSERT geometry(processing)
        setup.pending_geometry_id := geometry → submit job geometry_import
        ├─ queue unreachable → delete row + file → 503
        └─ 202 SetupDetail (geometry_import.status = processing)

worker: geometry.process_geometry(id)
          read with kernel → solids (or sew closed shells) → leftover open faces? → failed
          measure bodies → write preview.glb → geometry(ready)
        take over into setup (one transaction): replace parts, clear part-bound inputs,
          geometry_id := pending, pending := null → delete old geometry if unused

browser: polls GET /setups/{id} each second until geometry_import is null or failed,
         then loads preview_url into the viewer
```

A failed or lost job never changes the setup's current geometry or inputs.

### Reading a setup

`GET /setups/{id}` builds one `SetupDetail`: setup row, parts joined with body
measurements from `geometry.get_geometry`, material `library_state` from
`materials.material_versions`, contacts, import state (geometry row + job row), and the
readiness report from the pure function `evaluate_readiness`. The frontend store replaces
its state with each response; write endpoints return the changed part or contact, and the
store then refreshes the setup once to update readiness (REQ-SI-086).

### Frontend state

One signal store per open setup: `setup`, `selectedPartId`, `saving`. The part list and
the viewer both read and write `selectedPartId`
([contracts/ui-screens.md](contracts/ui-screens.md), selection contract). Forms save per
field group; there is no global save button (REQ-SI-094).

## Requirement-to-Test Traceability

Tests are written before the code they cover (Principle II). Test names or docstrings start
with the REQ-ID.

| Requirements | Test layer | What the tests check |
|---|---|---|
| REQ-SI-001 – 005 | integration, Vitest, Playwright | Create, list, rename, delete; name rules → 422 with field; delete removes rows and files, keeps materials; data survives restart (e2e) |
| REQ-SI-006 – 008 | integration, Playwright | Duplicate copies everything with new IDs and the same geometry; changing or deleting one side leaves the other; 409 while processing |
| REQ-SI-009 | integration | Delete a setup while its import is queued and while the worker is between "computed" and "finished" (handler paused in the test): 204 at once; afterwards no geometry row, no storage folder; the late handler succeeds with nothing imported |
| REQ-SI-010 – 013 | unit (validation), integration | Extension matrix incl. upper case; the 699-byte `.stp` and `.x_t` rejected; empty and oversize rejected with the limit in the message; a body above the limit is cut off with 413 while it arrives, with and without `Content-Length`, and leaves no temporary or stored file |
| REQ-SI-014 | integration | 202 in < 2 s; the kernel is never imported or called in the API process (handler spy, as REQ-BF-030) |
| REQ-SI-015, 016, 028 | unit (kernel, real fixtures), integration | STEP files → 3 bodies with volumes within 1 % of measured values; `oring_assembly.iges` → 3 bodies with positive volume; `circular_model.igs` → failed "surfaces do not form a closed part"; failure keeps the previous geometry and inputs |
| REQ-SI-029 | unit (import state), integration | State table of data-model.md row by row with a fake clock: queued job older than the limit → `failed` "did not finish in time"; geometry `ready` but not taken over + failed job → `failed`; a new upload is then accepted and the late job discards its work |
| REQ-SI-017 | unit, integration | Stored path contains only UUIDs; file names with `../`, control characters and 300 characters are stored as text only |
| REQ-SI-018, 019 | integration, Playwright | 409 without `replace`; after replacement old inputs are gone and old files deleted; file name, format, time shown |
| REQ-SI-020 – 023 | unit (naming), integration | Dimensions from bounding box; duplicate and missing names made distinct; rename rules |
| REQ-SI-024 – 027 | unit (glb, scene logic), Playwright | GLB parses and has one node per body named by body ID; list ↔ viewer selection via `data-selected-body`; axes shown; steps disabled until geometry is ready |
| REQ-SI-030 – 037, 040 | unit (schemas), integration, Vitest | Seeded materials present with exact values; parameter rules per model; name rules; predefined → 403; copy; units rendered next to every field |
| REQ-SI-038, 039, 048, 049 | integration, Playwright | Edit or delete in the library leaves snapshots unchanged; `library_state` becomes `changed` / `deleted`; update takes the current values |
| REQ-SI-041 – 043 | unit, integration, Vitest | Estimate for 50 Shore A equals the pinned values (research R12); outside 30–90 → 422; hardness stored and labelled |
| REQ-SI-045 – 047 | integration | Assign, replace, remove; shown per part |
| REQ-SI-050 – 058 | unit (schemas), integration, Vitest | Fixation needs one direction; zero vector and non-numeric rejected; conflict → 409 both ways; `held_stiff` derived; force does not set it; a second PUT replaces the first (REQ-SI-059) |
| REQ-SI-060 – 064 | integration, Vitest | Same part, duplicate pair (either order), negative friction rejected; friction > 1 stored with a warning |
| REQ-SI-070 – 072 | unit (defaults), integration | Default from dimensions (O-ring → 0.15); zero, negative, below 0.01 mm, larger than the part rejected |
| REQ-SI-080 – 088 | unit (readiness, table-driven), integration, Playwright | One test per finding code; reference case → ready with no findings for friction 0.05 and 0.01; same input → identical report; finding click navigates and selects |
| REQ-SI-090 | contract | Generated schema covers every path, method, status and schema field of `contracts/openapi.yaml`; OpenAPI drift check |
| REQ-SI-091 | architecture (frontend lint) | No `HttpClient` use and no `/api/` literal outside `core/api/` |
| REQ-SI-092 | contract, Vitest | 422 has `errors[].field`; the form shows each message at its field |
| REQ-SI-109 | Vitest, Playwright | after a refused save the message, its action or the first field with a message is in view, at 1366×768, 1366×650 and 375×667 |
| REQ-SI-093 – 095 | Playwright, axe | Step order and free navigation; reload keeps inputs; keyboard-only run of the reference case except rotation; contrast in light and dark |
| REQ-SI-096 | integration (two threads, real PostgreSQL) | Fixation in y and movement in y sent at the same moment: exactly one is stored, the other gets 409; duplicate and delete of the original at the same moment: either 404 for the duplicate, or the copy exists and its geometry row and folder still exist; the same contact pair twice: one 201, one 409 |

## Implementation Order (input for `/speckit-tasks`)

Tests are written first in every increment. The increments are grouped into pull requests
in the [pull request plan](#pull-request-plan) below.

1. **Setup and checks**: add dependencies; verify the kernel wheel and system libraries in
   the Docker image (research R1); confirm the Gent constants (R12) and the permission for
   the fixture files (R17); settings, volume, `frontend` Compose service, nginx and dev
   proxy; generated API types and `api:check`; layers contract change; `materials` module
   skeleton and architecture tests.
2. **Foundation**: test fixtures; `ApiClient` and Problem-to-form error mapping;
   route skeleton and header links; demo moved to `/theme-demo`.
3. **US1 (P1) geometry**: validation, storage, kernel reader, GLB writer, import job,
   setups CRUD, parts and rename; setup list, Geometry step, viewer with selection.
4. **US2 (P1) materials**: library API with seeds and estimate; assignment with snapshots;
   library screen and Materials step.
5. **US3 (P1) loads**: fixation, movement, force, conflict rule, `held_stiff`; Loads step.
6. **US4 (P2) interactions**: contacts API; Interactions step.
7. **US5 (P2) readiness and duplicate**: readiness function and endpoint, duplicate;
   Readiness step, chip, finding navigation; reference-case tests on both sides.
8. **US6 (P3) mesh**: default and validation; Mesh step.
9. **Polish**: log events, AGENTS.md and spec 001 configuration table, quickstart
   walk-through by a second team member, accessibility pass.

Increments 1 to 5 already give a usable result (the three P1 stories).

## Pull Request Plan

The feature is about 14,000 hand-written lines (roughly half of them tests), plus about
3,000 generated lines (`backend/openapi.json`, `frontend/src/app/core/api/schema.d.ts`).
That is too much for one review. The largest pull request merged so far (#7, backend
foundation) had about 4,000 hand-written lines, so each pull request below stays at or
under that size. Line counts are estimates.

| PR | Content | Tasks | Hand-written lines | Result after merge |
|----|---------|-------|--------------------|--------------------|
| 1 | Spec, plan, research, data model, contracts, tasks, ADR-007 to ADR-009 | (T001 is done by merging) | documents only | Spec and plan approved on record; libraries agreed |
| 2 | Setup and foundation, US1 backend: upload, CAD reader, preview file, import job, setups and parts API | T002–T019, backend tasks of T020–T046 | ~4,000 | Geometry upload works through the API |
| 3 | US1 frontend: setup list, workspace, 3D viewer, Geometry step | frontend tasks of T030–T051 | ~2,500 | First demo: upload a model, see and name its parts |
| 4 | US2 materials, backend and frontend | T052–T064 | ~2,800 | Material library and assignment |
| 5 | US3 loads and US4 contacts | T065–T077 | ~2,400 | All inputs can be entered |
| 6 | US5 readiness and duplicate, US6 mesh sizes, polish | T078–T097 | ~2,600 | Reference case automated and "ready" |

Rules for the sequence:

- Pull requests are opened one after another, each from a fresh branch off `main`. They all
  edit the same backend files in `simulation_setup` and the two generated API files, so
  parallel branches would conflict.
- Merging pull request 1 is the human approval of the spec and plan that Principle III
  requires. No code is written before it is merged.
- Pull request 2 carries the technical risks (kernel wheel in Docker, the changed layers
  contract). If one of them fails, the plan is revised before any screen is built.
- Each pull request adds at most the migrations of its stories, as one chain
  (`0003_geometry` … `0007_contact`).
- Each pull request lists its REQ-IDs, needs green CI and one human approval, and is
  reviewed by the reviewer agent. Frontend gates (`npm run check`, `npm run e2e`) are run
  locally and their output pasted in, until a frontend CI workflow exists.

## Risks and Open Points

| Risk or open point | Mitigation |
|--------------------|------------|
| Scope is large for one person (backend, frontend, 3D viewer) | Increments above are independent pull requests; P1 stories first; mesh step last |
| Kernel wheel missing for a Docker platform, or needs extra system libraries | First task of increment 1 builds the image on the team's machines; fallback is `pythonocc-core` in a conda-based worker image (would need an ADR update) |
| A malformed file crashes the kernel natively | Parsing only in workers; job ends as `worker_lost`; import state derived from the job (research R5); 300 s limit |
| No worker is running, so an import never starts | Time limit from upload to finished import (default 600 s, REQ-SI-029); after it the import is shown as failed and a new upload is allowed. Spec 001's reconciler only covers running jobs |
| API and worker act on the same upload at the same moment (delete during import, duplicate during delete, two tabs) | One rule per resource in data-model.md: setup row lock for every write, restricting foreign keys for geometry references, row-before-files order for deletes (REQ-SI-009, REQ-SI-096) |
| Large or hostile uploads | Request body cut off at the limit while it arrives (ASGI middleware, research R4), exact cap when storing, and the nginx limit; signature check before storing; generated storage names; no authentication yet, so the stack must not be exposed publicly (as in spec 001) |
| Gent formula constants quoted from memory | Task to verify against the source before coding; values pinned in a unit test |
| Rubber parameters are estimates | Labelled "estimated from hardness"; replaced when the project partner's material list arrives |
| The project partner's files in the repository | Ask before committing (research R17); generated fallback models otherwise |
| WebGL in CI for Playwright | Chromium's software renderer; tests assert DOM state (`data-selected-body`), not pixels |
| No frontend CI workflow yet | Inherited gap (issue #5); run `npm run check` and `npm run e2e` locally for each PR until it exists |
| "Held stiff" must be honoured by the simulation feature | Defined in the spec (REQ-SI-057, REQ-SI-059); tell the owner of that feature |

## Complexity Tracking

| Violation | Why Needed | Simpler Alternative Rejected Because |
|-----------|------------|-------------------------------------|
| Implementation before recorded human approval is not allowed, and the spec is still "Draft" | Planning was started by the spec's author to prepare the review | Not a justified exception: this row is a reminder that approval of spec and plan is required before `/speckit-implement` |
| Principle II, pull request 2: the integration tests of user story 1 (`backend/tests/integration/test_setups_api.py`, `test_geometry_upload.py`, `test_geometry_import.py`, `test_parts_api.py`) were written after the code they cover | The unit, contract and architecture tests were written first and seen failing. The integration tests need the database models, migrations and the CAD kernel wrapper to exist before they can run at all, and these were written in one pass with the service code | Not a justified exception for later work: from pull request 3 on, integration tests are written and seen failing before the implementation. The review fix for REQ-SI-029 in pull request 2 already follows this. A human reviewer accepts or rejects this deviation in the review of pull request 2 |
| No frontend CI gate (inherited from spec 002) | This feature adds substantial frontend code before the workflow exists | Adding the workflow here would widen an already large feature; local `npm run check` output in the PR is the interim evidence |
