---

description: "Task list for the Simulation Input Setup feature"
---

# Tasks: Simulation Input Setup

**Input**: Design documents from `specs/003-simulation-input-setup/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md),
[data-model.md](data-model.md), [contracts/](contracts/), [quickstart.md](quickstart.md)

**Tests**: Required. Constitution Principle II says acceptance tests come from the spec's EARS
criteria and are written **before** the code they cover. In every story phase, write the test
tasks first, run them, and confirm they **fail** before starting implementation tasks. Test
function names or docstrings MUST start with the REQ-ID they cover (e.g.
`def test_req_si_012_content_mismatch_is_rejected`; in TypeScript
`it('REQ-SI-025 selecting a list row highlights the part', …)`).

**Organization**: Tasks are grouped by user story so each story can be implemented, tested
and merged as its own pull request.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependency on an unfinished task)
- **[Story]**: Which user story the task belongs to (US1–US6)
- Paths are relative to the repository root. Backend code lives in
  `backend/src/febio_platform/`, backend tests in `backend/tests/`, frontend code in
  `frontend/src/app/`, frontend end-to-end tests in `frontend/e2e/`.

## Rules that apply to every task

- **Do not start before a team member has approved [spec.md](spec.md) and [plan.md](plan.md)**
  (constitution Principle III; see T001).
- Follow [research.md](research.md) (R1–R18) and ADR-001 … ADR-009. Do not add a dependency
  that is not named in T003 or T008 without a new ADR.
- Backend module layout (ADR-006): public surface = `__init__.py`, `schemas.py`, `router.py`;
  everything else in `internal/`. Never import another module's `internal`. Allowed
  directions: `simulation_setup` → `geometry`, `materials`, `jobs`; `geometry` and `materials`
  import no feature module ([contracts/module-interfaces.md](contracts/module-interfaces.md)).
- `OCP` (the CAD kernel) is imported **only** in
  `backend/src/febio_platform/geometry/internal/cad_kernel.py`, and that file is imported
  lazily inside functions that run in a worker, never at module import time of a router.
- Database access is synchronous: endpoints are `def`, use `core.db.session_scope()`. Errors
  leave routers as `core.errors.ProblemError(status, title, detail)`. Never start a process.
- Log with `structlog.get_logger(__name__)` using the events in
  [contracts/configuration-and-logs.md](contracts/configuration-and-logs.md). Never log file
  content or request bodies.
- After any API change: `cd backend && uv run python -m febio_platform.app.export_openapi > openapi.json`,
  then `cd frontend && npm run api:generate`.
- Frontend: Angular Material components first; colours only from `--mat-sys-*` tokens,
  spacing from `--app-space-*`; no `HttpClient` and no `/api/` literal outside
  `frontend/src/app/core/api/`; no `any` without a comment giving the reason.
- Commit messages and the pull request description reference the REQ-IDs of the task.

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Approvals, dependencies, verification of the risky assumptions, containers.

- [x] T001 Obtain and record human approval: a team member reviews `specs/003-simulation-input-setup/spec.md` and `plan.md`; then set `**Status**` in both files to `Approved (<date>)` and set `status: accepted` in `docs/adr/ADR-007-cad-kernel.md`, `docs/adr/ADR-008-3d-viewer.md` and `docs/adr/ADR-009-frontend-api-access.md`. Stop here if approval is not given.
- [ ] T002 (partly done: generated test files are in place; the question itself is still open; **moved to #75 on 2026-12-06**, see research R17) Ask the team (and through them the project partner or the course supervisors) whether the provided model files may be committed to the GitHub repository (research R17). If yes: copy `oring_assembly.step`, `oring_assembly.iges`, `oring_assembly.stp` (the 699-byte file, renamed `not_step_content.stp`), `oring_assembly.x_t` (renamed `parasolid.x_t`), `circular_model.stp` and `circular_model.igs` into `backend/tests/fixtures/geometry/` with a `README.md` stating their origin. If no: record the answer in `specs/003-simulation-input-setup/research.md` R17 and instead add `backend/tests/fixtures/geometry/generate.py`, a pytest session fixture that builds equivalent files with the kernel (three concentric ring solids written as STEP; the same faces written as IGES; one IGES with a face removed), and use those names in all later tasks.
- [x] T003 Add backend dependencies in `backend/pyproject.toml`: runtime `cadquery-ocp>=8.0` and `python-multipart>=0.0.18`; add a mypy override `[[tool.mypy.overrides]] module = ["OCP", "OCP.*"] ignore_missing_imports = true`; run `cd backend && uv lock && uv sync` (ADR-007)
- [x] T004 Verify the kernel in the container (research R1): update `backend/Dockerfile` runtime stage to create `/data` owned by user `app` (`RUN mkdir /data && chown app:app /data`) and to install the system libraries the wheel needs (start with none; if `python -c "import OCP"` fails in the built image, add the missing ones with `apt-get install -y --no-install-recommends`, typically `libgl1`); build with `docker compose build api` and run `docker compose run --rm api python -c "from OCP.STEPControl import STEPControl_Reader; print('ok')"`. Record the result (platforms tested, libraries added, image size before and after) in `specs/003-simulation-input-setup/research.md` under R1. If no wheel exists for a platform the team uses, stop and report: the fallback in plan.md needs an ADR update.
- [x] T005 [P] Verify the constants of Gent's hardness relation (research R12) against the original paper or a second independent source and record the source and the checked values (E, G, C10, K for 50 Shore A) in `specs/003-simulation-input-setup/research.md` R12. If the constants differ, update R12, the seeded values in `data-model.md` and the examples in `quickstart.md` in the same commit.
- [x] T006 Add settings to `backend/src/febio_platform/core/config.py`: `storage_dir: Path = Path("/data")`, `max_upload_bytes: PositiveInt = 52_428_800`, `geometry_import_max_runtime_seconds: PositiveInt = 300`, with a model validator that `geometry_import_max_runtime_seconds` does not exceed `job_max_runtime_limit_seconds`; add tests for defaults, overrides and the validator to `backend/tests/unit/test_config.py`; add the three variables to `.env.example` and to the table in `specs/001-backend-foundation/contracts/configuration-and-logs.md` Also add `geometry_import_max_wait_seconds: PositiveInt = 600` (variable `GEOMETRY_IMPORT_MAX_WAIT_SECONDS`, REQ-SI-029) with a validator that it is greater than `geometry_import_max_runtime_seconds`, its tests, `.env.example` line and table row.
- [x] T007 Update `compose.yaml`: add named volume `filedata` mounted at `/data` in the shared `x-backend` anchor (so `api` and `worker` both have it); add service `frontend` (`build: ./frontend`, `ports: ["8080:8080"]`, `environment: API_UPSTREAM: http://api:8000`, `depends_on: api: condition: service_healthy`, `restart: unless-stopped`); update the header comment with the app URL
- [x] T008 [P] Add frontend dependencies in `frontend/package.json`: runtime `three`; dev `@types/three`, `openapi-typescript`; scripts `"api:generate": "openapi-typescript ../backend/openapi.json -o src/app/core/api/schema.d.ts"` and `"api:check": "npm run api:generate && git diff --exit-code src/app/core/api/schema.d.ts"`; append `&& npm run api:check` to the `check` script; run `npm install` (ADR-008, ADR-009)
- [x] T009 [P] Make the frontend reach the API same-origin (ADR-009): in `frontend/nginx.conf` add `location /api/ { include /etc/nginx/snippets/security-headers.conf; client_max_body_size 55m; proxy_pass ${API_UPSTREAM}; proxy_set_header Host $host; proxy_set_header X-Request-ID $request_id; }` placed before the asset and SPA locations; change `frontend/Dockerfile` so nginx.conf is rendered from a template with `envsubst` restricted to `API_UPSTREAM` (default `http://api:8000`) and the container still starts when the upstream host does not resolve at start (use a `resolver` and a variable in `proxy_pass`); add `frontend/proxy.conf.json` (`{"/api": {"target": "http://localhost:8000", "secure": false}}`) and reference it in the `serve` options of `frontend/angular.json`; document both in `frontend/README.md`
- [x] T010 Change module boundaries in `backend/pyproject.toml` (plan.md "Module dependencies"): replace the layers contract's middle layer by two layers, `"febio_platform.simulation_setup : febio_platform.results : febio_platform.projects"` above `"febio_platform.jobs : febio_platform.solver_adapter : febio_platform.geometry : febio_platform.materials"`; add a `forbidden` contract "materials.internal is private to materials" listing every other module as source; add `febio_platform.materials` to the source lists of the existing `forbidden` contracts; add a `forbidden` contract "OCP is used only by geometry" with `forbidden_modules = ["OCP"]`, `include_external_packages = true` under `[tool.importlinter]`, and every package except `febio_platform.geometry` as source
- [x] T011 Create the `materials` module skeleton: `backend/src/febio_platform/materials/__init__.py` with a docstring (purpose: shared material library; public API as in `contracts/module-interfaces.md`) and empty `backend/src/febio_platform/materials/internal/__init__.py`; add `"materials"` to `MODULES` in `backend/tests/architecture/test_module_layout.py`; add a seeded-violation case to `backend/tests/architecture/test_boundary_violations.py` proving that an `import OCP` in `simulation_setup` and an import of `febio_platform.materials.internal` from `simulation_setup` each fail `lint-imports`; run `uv run lint-imports && uv run pytest tests/architecture`
- [x] T012 [P] Update `AGENTS.md`: add `materials/` to the repository layout and remove "Reserved for later features" from `geometry/` and `simulation_setup/`; under "Module rules" add "Only `febio_platform/geometry/internal/cad_kernel.py` may import `OCP`" and the allowed directions `simulation_setup → geometry, materials, jobs`; under "Backend rules" add "Uploaded files are untrusted: never parse them in a request, never build a path from a user-supplied name; use `geometry.store_upload`"; add ADR-007, ADR-008, ADR-009 to "Decisions"; add the frontend commands (`npm run check`, `npm run e2e`, `npm run api:generate`) to "Commands"

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Shared pieces every story builds on.

**⚠️ CRITICAL**: No user story work starts before this phase is complete.

- [x] T013 Extend the integration test fixtures in `backend/tests/integration/conftest.py`: a `storage_dir` fixture that points `STORAGE_DIR` at a `tmp_path` and clears the settings cache; extend `clean_db` to truncate (with `CASCADE`) every table that exists out of `contact, force, prescribed_movement, fixation, setup_part, setup, geometry_body, geometry, job` and to delete user materials (`DELETE FROM material WHERE predefined = false`), skipping tables that do not exist yet; a `fixture_file(name) -> Path` helper for `backend/tests/fixtures/geometry/`; an `api` fixture returning an httpx `TestClient` for `create_app()`; a `run_jobs` helper that executes queued jobs synchronously in the test process through the jobs module's public API
- [x] T014 [P] Add the contract-test helper in `backend/tests/contract/test_openapi_contract.py` (or a shared helper beside it): parametrise the existing "generated schema covers the design contract" check over a list of contract files so that `specs/003-simulation-input-setup/contracts/openapi.yaml` can be added story by story with a per-tag filter (`setups`, `geometry`, `parts`, `materials`, `contacts`); at this point no tag of spec 003 is enabled
- [x] T015 [P] Generate the frontend API types for the first time: run `npm run api:generate` in `frontend/` and commit `frontend/src/app/core/api/schema.d.ts`
- [x] T016 [P] Write failing unit tests in `frontend/src/app/core/api/problem.spec.ts` for the error mapping (REQ-SI-092): a 422 body with `errors: [{field: "body.name", message: "…"}]` maps to `{fieldErrors: {name: "…"}, formError: null}`; nested fields `body.parameters.c10_mpa` map to `parameters.c10_mpa`; a 409/413/415 Problem maps to `{fieldErrors: {}, formError: detail}`; a network error maps to `formError: "Could not save. Try again."`
- [x] T017 Implement `frontend/src/app/core/api/problem.ts` (`toFormErrors(error: unknown): FormErrors`) and `frontend/src/app/core/api/api-client.ts`: an injectable `ApiClient` wrapping `HttpClient` with typed `get`, `post`, `put`, `patch`, `delete` and `upload` (multipart) helpers that take path templates and types from `schema.d.ts` and prefix `/api/v1`; register `provideHttpClient(withFetch())` in `frontend/src/app/app.config.ts`; make T016 pass
- [x] T018 [P] Add an ESLint rule block in `frontend/eslint.config.js` (REQ-SI-091): `no-restricted-imports` forbidding `HttpClient` from `@angular/common/http` and `no-restricted-syntax` forbidding string literals starting with `/api/` in all files except `src/app/core/api/**`; prove it with a fixture check in `frontend/scripts/` in the same style as the existing Stylelint self-test, wired into `npm run lint`
- [x] T019 Restructure routes in `frontend/src/app/app.routes.ts` ([contracts/ui-screens.md](contracts/ui-screens.md), research R18): `''` redirects to `/setups` (`pathMatch: 'full'`); `theme-demo` loads the existing demo page; placeholders (lazy `loadComponent`) for `setups`, `setups/:setupId` (redirect to `geometry`), `setups/:setupId/:step` and `materials`, each for now rendering an empty-state component in `frontend/src/app/features/`; add header links "Setups" and "Materials" in `frontend/src/app/app.html`; update `frontend/e2e/theme.spec.ts`, `frontend/e2e/a11y-contrast.spec.ts` and `frontend/e2e/routing.spec.ts` so demo-specific checks open `/theme-demo` and the root check expects the redirect to `/setups`; run `npm run check` and `npm run e2e`

**Checkpoint**: The stack builds and starts with the frontend; boundaries are enforced; the
frontend can call the API with generated types.

---

## Phase 3: User Story 1 - Upload a geometry and identify its parts (Priority: P1) 🎯 MVP

**Goal**: Create a setup, upload a STEP or IGES file, see its parts in a list and a 3D
preview that highlight each other, and rename the parts.

**Independent Test**: Upload `oring_assembly.step`; the setup shows three parts, each
can be highlighted in the preview and renamed, and the names survive a reload.

### Tests for User Story 1 ⚠️ write first, confirm they fail

- [x] T020 [P] [US1] Unit tests in `backend/tests/unit/test_geometry_validation.py`: REQ-SI-010 extensions `.stp .step .igs .iges` accepted in any letter case; REQ-SI-011 `.x_t`, `.stl`, no extension rejected with a message containing "STEP" and "IGES"; REQ-SI-012 signature sniff: bytes starting with `ISO-10303-21;` (also after a UTF-8 BOM and leading whitespace) are STEP, an 80-column first record with `S` in column 73 is IGES, the first bytes of `not_step_content.stp` are neither, STEP content with an `.igs` name is a mismatch; REQ-SI-017 `display_filename()` removes control characters and path separators and truncates to 255 characters
- [x] T021 [P] [US1] Unit tests in `backend/tests/unit/test_geometry_storage.py` (with `tmp_path` as storage directory): REQ-SI-013 a stream longer than the limit raises `FileTooLarge` and leaves no file behind, an empty stream raises `EmptyFile`; REQ-SI-017 the written path is `<storage_dir>/geometry/<uuid>/source` and contains no part of the original name even for `../../etc/passwd.step`; delete removes the folder and is silent when it is already gone Also: `preview_tmp_path(geometry_id)` is `<folder>/preview.glb.tmp`; `list_folders_older_than(seconds)` returns only folders named by a UUID.
- [x] T022 [P] [US1] Unit tests in `backend/tests/unit/test_cad_kernel.py` using the real fixture files (REQ-SI-015, REQ-SI-016, REQ-SI-028, SC-002): `oring_assembly.step` → 3 bodies with volumes 579.7, 775.0 and 91.0 mm³ within 1 % and bounding-box extents 21.84×4.48×21.84, 17.29×4.00×17.29, 17.90×1.50×17.90 mm within 0.01 mm; `circular_model.stp` → 3 bodies; `oring_assembly.iges` → 3 bodies, all volumes positive; `circular_model.igs` → `OpenSurfacesError`; `not_step_content.stp` → `UnreadableFileError`; a STEP file holding only a planar face (built in the test with the kernel) → `NoSolidsError`; every returned body has a non-empty triangle mesh with as many normals as vertices
- [x] T023 [P] [US1] Unit tests in `backend/tests/unit/test_glb.py` (REQ-SI-024): writing two small meshes gives bytes that start with the magic `glTF` and version 2; the JSON chunk parses and has one node per mesh whose `name` is the given body ID; accessor counts match the input arrays; indices use `UNSIGNED_INT`; position accessors carry `min` and `max`
- [x] T024 [P] [US1] Unit tests in `backend/tests/unit/test_setup_naming.py` and `backend/tests/unit/test_mesh_defaults.py`: REQ-SI-020/021 initial names from `["Assembly", "Assembly", None, ""]` are `["Assembly", "Assembly (2)", "Part 3", "Part 4"]`, all distinct ignoring case; REQ-SI-070 default mesh size is the smallest bounding-box extent divided by 10, rounded to 2 significant digits, never below 0.01 (extents 17.9×1.5×17.9 → 0.15; 0.05×10×10 → 0.01)
- [x] T025 [P] [US1] Integration tests in `backend/tests/integration/test_setups_api.py`: REQ-SI-001/002 create, list (newest change first), get, rename, delete; REQ-SI-003 empty name, whitespace-only name and a 101-character name → 422 with `errors[].field` ending in `name`; unknown ID → 404 Problem; REQ-SI-004 delete removes the setup's parts, its geometry rows and its storage folder REQ-SI-009: deleting a setup whose import is still queued answers 204 at once and leaves no geometry row and no storage folder; running the queued job afterwards succeeds with nothing imported and logs `geometry_import_discarded`.
- [x] T026 [P] [US1] Integration tests in `backend/tests/integration/test_geometry_upload.py`: REQ-SI-014 a valid upload returns 202 in under 2 s with `geometry_import.status == "processing"` and the kernel is never called in the API process (patch `geometry.internal.cad_kernel` functions to raise and assert the upload still succeeds); REQ-SI-011 → 415 naming the formats; REQ-SI-012 `not_step_content.stp` → 415 "not a readable STEP file"; REQ-SI-013 a body over `MAX_UPLOAD_BYTES` (set to 1024 for the test) → 413 with the limit in `detail`, an empty file → 422; in every rejected case no `geometry` row and no file exist afterwards; the job queue unreachable → 503 and no row or file (as REQ-BF-037); REQ-SI-018 a second upload without `replace=true` → 409, an upload while one is `processing` → 409 REQ-SI-013 (research R4): a request with `Content-Length` above `MAX_UPLOAD_BYTES` + 1 MiB gets 413 without the body being read; a chunked request without `Content-Length` that sends more than that gets 413 while it arrives; in both cases no file is left in the storage directory or the temporary directory. Add `backend/tests/unit/test_body_limit.py` for the middleware alone (under the limit passes through unchanged; over the limit → 413 Problem; other routes are not limited).
- [x] T027 [P] [US1] Integration tests in `backend/tests/integration/test_geometry_import.py` (use `run_jobs`): REQ-SI-015 after the job, `geometry` is set, `geometry_import` is null and three parts exist with initial names, `dimensions_mm`, `volume_mm3` and default `max_mesh_size_mm`; REQ-SI-016/028 `circular_model.igs` → `geometry_import.status == "failed"` with a message about surfaces not forming a closed part, and a previously imported geometry and its part names are unchanged; a job row forced to `failed` with code `worker_lost` while the geometry row is `processing` is reported as `failed` with a readable reason (research R5); REQ-SI-018 a successful replacement (`replace=true`) swaps the parts, and the old geometry rows and folder are deleted; running the handler twice leaves one set of parts; REQ-SI-019 file name, format and upload time are returned; REQ-SI-024 `GET /api/v1/geometries/{id}/preview` → 200 `model/gltf-binary` with an immutable cache header and one node per part named by `body_id`, and 404 while processing REQ-SI-029 (state table of data-model.md, with the clock patched): a job still `queued` after `GEOMETRY_IMPORT_MAX_WAIT_SECONDS` → `failed` with "did not finish in time", a new upload is then accepted, and the earlier job run afterwards discards its work; a geometry row set to `ready` whose take-over did not run, with the job `failed` → `failed`; the same with the job delivered again → the take-over completes and three parts exist. REQ-SI-009 with the handler paused between computing and finishing: the setup is deleted, the handler resumes, no row and no folder remain.
- [x] T028 [P] [US1] Integration tests in `backend/tests/integration/test_parts_api.py`: REQ-SI-022 `PATCH …/parts/{part_id}` with `name` renames and the new name is returned by `GET setup`; REQ-SI-023 empty name, 101 characters, or a name another part of the same setup already has (case-insensitive) → 422 with the reason; a part of another setup → 404
- [x] T029 [P] [US1] Enable the tags `setups`, `geometry` and the `updatePart` operation of `specs/003-simulation-input-setup/contracts/openapi.yaml` in the contract test from T014 (`backend/tests/contract/test_openapi_contract.py`); REQ-SI-090, REQ-SI-092
- [x] T030 [P] [US1] Unit tests in `frontend/src/app/features/setups/setup.store.spec.ts` (with `HttpTestingController`): loading a setup fills `setup()`; while `geometry_import.status === 'processing'` the store polls `GET /setups/{id}` every second and stops when it becomes null or `failed` or when the store is destroyed (REQ-SI-014); `select(partId)` / `clearSelection()` update `selectedPartId()`; `partsEnabled()` is false while `geometry` is null (REQ-SI-027)
- [x] T031 [P] [US1] Unit tests in `frontend/src/app/features/setups/model-viewer/scene-logic.spec.ts` for the GPU-free viewer logic (REQ-SI-025): `bodyIdForObject(object)` walks up to the node whose name is a body ID; `highlightChange(previousBodyId, nextBodyId)` returns which meshes get the highlight and which the base material; `viewerColors(computedStyle)` reads the surface, primary and outline colours from `--mat-sys-*` tokens and throws if one is missing
- [x] T032 [P] [US1] Component tests in `frontend/src/app/features/setups/setup-list/setup-list.spec.ts` and `frontend/src/app/features/setups/steps/geometry-step.spec.ts`: REQ-SI-001/002 list rows, create dialog, rename, delete with confirmation, empty state; REQ-SI-003 the 422 message is shown at the name field; REQ-SI-010 the file input's `accept` is `.stp,.step,.igs,.iges`; REQ-SI-011–013 a 415/413 Problem `detail` is shown in the upload zone; REQ-SI-016 "failed" shows the reason and "upload again"; REQ-SI-018 choosing a file when a geometry exists opens a confirmation and sends `replace=true` only after confirming; REQ-SI-022/023 rename on Enter and blur, server reason shown at the field
- [x] T033 [P] [US1] Playwright test `frontend/e2e/setup-geometry.spec.ts` against the Compose stack (base URL `http://localhost:8080`): create a setup, upload `oring_assembly.step`, wait for `[data-loaded="true"]` on the viewer host, expect three list rows; select the second row and expect `data-selected-body` to equal that row's body ID (REQ-SI-025); click the canvas centre and expect some row to become selected; rename a part to "O-Ring", reload, expect the name (REQ-SI-022, SC-006); expect steps 2–6 disabled before the upload and enabled after (REQ-SI-027, REQ-SI-093); expect the axes indicator to be visible (REQ-SI-026); upload `not_step_content.stp` and `parasolid.x_t` and expect the rejection messages; add an axe scan of `/setups` and the Geometry step in light and dark

### Implementation for User Story 1

- [x] T034 [P] [US1] Implement `backend/src/febio_platform/geometry/internal/validation.py`: `SUPPORTED_EXTENSIONS`, `format_for_filename(name) -> GeometryFormat` (raises `UnsupportedFormat` with a message naming STEP and IGES), `sniff_format(first_bytes) -> GeometryFormat | None`, `display_filename(name) -> str`; make T020 pass
- [x] T035 [P] [US1] Implement `backend/src/febio_platform/geometry/internal/storage.py`: `source_path(geometry_id)`, `preview_path(geometry_id)` built only from `settings.storage_dir` and the UUID; `write_stream(geometry_id, stream, max_bytes) -> (size_bytes, sha256, first_bytes)` copying in 1 MiB chunks, raising `FileTooLarge` or `EmptyFile` and removing the partial file; `delete(geometry_id)`; make T021 pass
- [x] T036 [P] [US1] Implement `backend/src/febio_platform/geometry/internal/cad_kernel.py` (the only file importing `OCP`; research R1, R2, R8): `read_bodies(path, fmt) -> list[KernelBody]` where `KernelBody` is a frozen dataclass with `source_name: str | None`, `bbox_min`, `bbox_max` (3-tuples, mm), `volume_mm3: float`, `positions`, `normals` (flat float lists), `indices` (flat int list). Steps: read with `STEPControl_Reader` or `IGESControl_Reader` (failure → `UnreadableFileError`); collect solids; sew all faces that belong to no solid with tolerance 0.01 mm (also when the file has solids), turn each closed shell into a solid and reverse it when its volume is negative; if any face belongs to no closed shell → `OpenSurfacesError`; if there are still no solids → `NoSolidsError`; a solid without volume → `DegeneratePartError`; read names from the STEP representation items where available; triangulate each solid with linear deflection = 0.1 % of the whole model's bounding-box diagonal and angular deflection 0.3 rad, applying each face's location and orientation to vertices, normals and triangle winding. All three errors derive from `KernelError` and carry a readable message. Make T022 pass
- [x] T037 [P] [US1] Implement `backend/src/febio_platform/geometry/internal/glb.py`: `write_glb(meshes: Sequence[GlbMesh], out: Path)` producing binary glTF 2.0 with one node and mesh per entry (node `name` = body ID), `POSITION` and `NORMAL` as float32, indices as uint32, 4-byte chunk alignment, written to a temporary file and renamed; no `OCP` import; make T023 pass
- [x] T038 [US1] Create `backend/src/febio_platform/geometry/internal/models.py` (ORM `Geometry`, `GeometryBody` exactly as in [data-model.md](data-model.md): `format` CHECK in (`step`, `iges`); `status` CHECK in (`processing`, `ready`, `failed`); `size_bytes > 0`; `geometry_body.geometry_id` FK `ON DELETE CASCADE`; `UNIQUE (geometry_id, index)`; `volume_mm3 > 0`) and the migration `backend/migrations/versions/0003_geometry.py`; make sure `migrations/env.py` imports the new models so `alembic check` is clean
- [x] T039 [US1] Create `backend/src/febio_platform/geometry/schemas.py` (`GeometryFormat`, `GeometryStatus`, `BodyView`, `GeometryView`), `backend/src/febio_platform/geometry/internal/repository.py` and `backend/src/febio_platform/geometry/internal/service.py` implementing the public functions of [contracts/module-interfaces.md](contracts/module-interfaces.md): `store_upload` (validation → storage → row with status `processing`; on any error no row and no file remain), `attach_job`, `process_geometry` (kernel → bodies → preview → `ready` with `processed_at`; on `KernelError` set `failed` with the message and raise `GeometryImportError`; on any other exception set `failed` with "The file could not be processed." and re-raise; returns unchanged when already `ready`), `get_geometry`, `open_preview`, `delete_geometry`; export them and the error classes from `backend/src/febio_platform/geometry/__init__.py` and update its docstring; log `geometry_upload_accepted`, `geometry_upload_rejected`, `geometry_import_succeeded`, `geometry_import_failed`, `geometry_deleted` `process_geometry` follows the ownership rule of data-model.md "Files": write `preview.glb.tmp` without a lock, then lock the row with `SELECT … FOR UPDATE`, rename, store bodies and set `ready` in one transaction; row gone → remove the folder and return `None`. `delete_geometry` deletes the row, commits, then removes the folder, and raises `GeometryInUse` on a foreign-key violation. Add `remove_orphan_files()` and call it from the worker start hook in `app/worker.py`; unit test: a folder without a row older than the limit is removed, a younger one and one with a row are kept.
- [x] T040 [US1] Create `backend/src/febio_platform/geometry/router.py`: `GET /api/v1/geometries/{geometry_id}/preview` returning `FileResponse` with media type `model/gltf-binary` and `Cache-Control: private, max-age=31536000, immutable`; 404 Problem when unknown or not ready; include the router in `backend/src/febio_platform/app/main.py`
- [x] T041 [P] [US1] Implement `backend/src/febio_platform/simulation_setup/internal/naming.py` (`initial_part_names(source_names) -> list[str]`, `normalise_name(name) -> str` trimming and checking 1–100 characters) and `backend/src/febio_platform/simulation_setup/internal/mesh_defaults.py` (`default_max_mesh_size(extents) -> float`); make T024 pass
- [x] T042 [US1] Create `backend/src/febio_platform/simulation_setup/internal/models.py` with `Setup` (`name` 1–100 characters; `geometry_id` and `pending_geometry_id` nullable UUIDs; `created_at`, `updated_at`) and `SetupPart` (`setup_id` FK `ON DELETE CASCADE`; `body_id`; `name`; `max_mesh_size_mm` CHECK `> 0`; `material_snapshot` jsonb nullable; `material_source_id` nullable UUID without foreign key; `material_source_version` nullable integer; `UNIQUE (setup_id, body_id)`; unique index on `(setup_id, lower(name))`) and the migration `backend/migrations/versions/0004_setup.py` `geometry_id` and `pending_geometry_id` are foreign keys to `geometry.id` with `ON DELETE RESTRICT`, declared by table name (`ForeignKey("geometry.id", ondelete="RESTRICT")`) without importing the geometry module's models; the migration creates both constraints.
- [x] T043 [US1] Create `backend/src/febio_platform/simulation_setup/schemas.py` with `SetupNameInput`, `SetupSummary`, `SetupDetail`, `PartView`, `PartUpdate`, `GeometryInfo`, `GeometryImport` matching `contracts/openapi.yaml` (`extra="forbid"` on inputs; `material`, `fixation`, `movement`, `force` typed as optional fields that stay `None` until their stories; `contacts` an empty list; `readiness` a `ReadinessReport` with `ready: bool` and `findings: list[Finding]`), and a first `backend/src/febio_platform/simulation_setup/internal/readiness.py` whose `evaluate_readiness` reports only `geometry_missing` (the full rules come in US5)
- [x] T044 [US1] Implement `backend/src/febio_platform/simulation_setup/internal/repository.py` and `internal/service.py`: create, list, get (building `SetupDetail` from the setup row, parts joined with `geometry.get_geometry` body data, and the import state derived from the pending geometry and `jobs.get_job` as in research R5), rename, delete (removes the setup, then deletes its geometry and pending geometry through `geometry.delete_geometry` when no other setup references them), rename part with the uniqueness rule; every change sets `updated_at` and logs `setup_changed` Every changing function starts with `SELECT … FOR UPDATE` on the setup row (one repository helper `lock_setup(session, setup_id)`; REQ-SI-096). The import state follows the four-row table of data-model.md "State transitions" in a pure function `import_state(geometry, job, now, max_wait)` with unit tests in `backend/tests/unit/test_import_state.py` (REQ-SI-029). Delete commits the setup delete first and then calls `geometry.delete_geometry` for both IDs, ignoring `GeometryInUse` (REQ-SI-009).
- [x] T045 [US1] Implement `backend/src/febio_platform/simulation_setup/internal/import_job.py`: `GeometryImportParams(setup_id, geometry_id)`, the handler described in `contracts/module-interfaces.md` ("Job type `geometry_import`", including the take-over transaction of data-model.md "Import succeeds", the idempotence check and deletion of the replaced geometry) and `register_job_types()` (registers once with `max_runtime_seconds=settings.geometry_import_max_runtime_seconds`); add `start_geometry_upload(setup_id, filename, stream, replace)` to the service: 409 rules of data-model.md, `geometry.store_upload`, set `pending_geometry_id`, `jobs.submit_job`, `geometry.attach_job`, and on `QueueUnavailable` undo everything; export `register_job_types`, `get_setup`, `evaluate_readiness` from `backend/src/febio_platform/simulation_setup/__init__.py` and update its docstring The take-over starts by locking the setup row; setup gone or `pending_geometry_id` different → `geometry.delete_geometry`, log `geometry_import_discarded`, succeed (REQ-SI-009). `process_geometry` returning `None` ends the job the same way.
- [x] T046 [US1] Create `backend/src/febio_platform/simulation_setup/router.py` with `listSetups`, `createSetup`, `getSetup`, `renameSetup`, `deleteSetup`, `uploadSetupGeometry` (a `def` endpoint taking `UploadFile` and `replace: bool = False`; maps `UnsupportedFormat`/`ContentMismatch` → 415, `FileTooLarge` → 413 with the limit in MB, `EmptyFile` → 422, conflicts → 409, `QueueUnavailable` → 503) and `updatePart` (name only for now); include the router and call `simulation_setup.register_job_types()` in both `backend/src/febio_platform/app/main.py` and `backend/src/febio_platform/app/worker.py`; regenerate `backend/openapi.json` and `frontend/src/app/core/api/schema.d.ts`; make T025–T029 pass and run `uv run ruff check . && uv run mypy && uv run lint-imports` Add `backend/src/febio_platform/core/body_limit.py` (pure ASGI middleware: for configured method and path patterns, refuse by `Content-Length` and count received bytes, answering 413 as a Problem; research R4) and register it in `app/main.py` for `POST /api/v1/setups/{setup_id}/geometry` with `max_upload_bytes + 1 MiB`; make the T026 additions pass.
- [x] T047 [P] [US1] Implement `frontend/src/app/features/setups/setups-api.ts` (typed functions for the setup, geometry and part operations, using `ApiClient`) and `frontend/src/app/features/setups/setup.store.ts` (signals `setup`, `selectedPartId`, `saving`, computed `partsEnabled`; `load`, `refresh`, polling, `select`, `clearSelection`); make T030 pass
- [x] T048 [US1] Implement `frontend/src/app/features/setups/setup-list/` (table with name, part count, ready state, last change; create dialog; rename; delete with confirmation; empty state) on route `/setups`; make the list part of T032 pass
- [x] T049 [P] [US1] Implement `frontend/src/app/features/setups/model-viewer/scene-logic.ts` (the functions tested in T031) and `frontend/src/app/features/setups/model-viewer/model-viewer.ts`: a standalone component with inputs `previewUrl` and `selectedBodyId` and output `bodyPicked`; creates the three.js renderer, camera, `OrbitControls`, lights and an axes indicator labelled x, y, z; loads the GLB with `GLTFLoader`, frames the model, swaps materials on selection, raycasts on click (a drag does not select), re-reads colours when the theme changes, renders on demand, disposes everything on destroy; host attributes `data-loaded` and `data-selected-body`; canvas `role="img"` with a label listing part names; a "reset view" button; a text fallback when WebGL is unavailable; make T031 pass
- [x] T050 [US1] Implement `frontend/src/app/features/setups/setup-workspace/` on route `/setups/:setupId/:step` per `contracts/ui-screens.md`: editable setup name, step navigation (six steps; steps 2–6 disabled while `partsEnabled()` is false; unknown step → not-found view), the part list (selectable rows, keyboard operable, shows name and dimensions) bound to `selectedPartId`, the shared `ModelViewer`, the two-column layout that stacks below 960 px, and placeholders for steps 2–6
- [x] T051 [US1] Implement `frontend/src/app/features/setups/steps/geometry-step.ts`: upload zone (file input and drag-and-drop), replacement confirmation dialog, file info, processing indicator, failure reason with "upload again", inline rename of parts with server errors at the field; make the rest of T032 pass, then run T033 against `docker compose up --build` and make it pass

**Checkpoint**: User Story 1 works end to end and can be merged and demonstrated on its own.

---

## Phase 4: User Story 2 - Choose and create materials, assign them to parts (Priority: P1)

**Goal**: A material library with two predefined materials and user-created ones (by
coefficients or from Shore A hardness), and assignment to parts as a copy.

**Independent Test**: Assign Steel to two parts, create a custom hyperelastic material and
assign it to the third; all three are shown and survive a reload. The library alone can be
tested without any geometry.

### Tests for User Story 2 ⚠️ write first, confirm they fail

- [x] T052 [P] [US2] Unit tests in `backend/tests/unit/test_material_schemas.py` (REQ-SI-033, REQ-SI-034, REQ-SI-035): per model the required keys (`linear_elastic`: `youngs_modulus_mpa`, `poissons_ratio`; `neo_hooke`: `c10_mpa`, `bulk_modulus_mpa`; `mooney_rivlin`: `c10_mpa`, `c01_mpa`, `bulk_modulus_mpa`); missing key, unknown key, non-numeric, `NaN`, infinity rejected; `youngs_modulus_mpa`, `c10_mpa`, `bulk_modulus_mpa`, `density_kg_m3` must be `> 0`; `poissons_ratio` must be `≥ 0 and < 0.5` (0.5 rejected, 0 and 0.499 accepted); `c01_mpa` must be `≥ 0` (0 accepted, −0.1 rejected); name trimmed, 1–100 characters; `estimated_from_shore_a` only with `neo_hooke` and within 30–90; each error names its field
- [x] T053 [P] [US2] Unit tests in `backend/tests/unit/test_hardness_estimate.py` (REQ-SI-041, REQ-SI-042): for 50 Shore A the estimate equals the values recorded in research R12 after T005 (E ≈ 2.456, C10 ≈ 0.409, K ≈ 81.6 MPa) within 0.5 %; the estimate increases strictly with hardness over 30…90; 29.9, 90.1, `NaN` raise `ValueError`
- [x] T054 [P] [US2] Integration tests in `backend/tests/integration/test_materials_api.py`: REQ-SI-030/031/032 the list contains "Steel" (`linear_elastic`, E 210000, ν 0.3, density 7850, predefined) and "Rubber 50 Shore A" (`neo_hooke`, density 1400, `estimated_from_shore_a` 50, coefficients equal to the estimate, predefined), predefined first; REQ-SI-033 create each model; REQ-SI-034 invalid parameters → 422 listing each field; REQ-SI-035 duplicate name in another letter case → 409; REQ-SI-036 update raises `version` by 1, delete works, copy gives "`<name>` copy" and a second copy a distinct name; REQ-SI-037 update and delete of a predefined material → 403; REQ-SI-041/042 `POST /materials/estimate-from-hardness` returns the pinned values for 50 and 422 with the range for 20; REQ-SI-043 a material saved with `estimated_from_shore_a: 70` returns it
- [x] T055 [P] [US2] Integration tests in `backend/tests/integration/test_material_assignment.py`: REQ-SI-045 assign and replace; REQ-SI-046 remove; REQ-SI-047 `GET setup` shows the material or null per part; REQ-SI-048 the assignment equals the library values at the time; REQ-SI-038 after editing and after deleting the library material the assignment's values are unchanged; REQ-SI-039 `library_state` is `current`, then `changed` after an edit, `deleted` after deletion; REQ-SI-049 assigning the same material again takes the current values and returns `current`; unknown material → 422 naming `material_id`
- [x] T056 [P] [US2] Enable the tag `materials` and the operations `assignPartMaterial`, `removePartMaterial` in the contract test (`backend/tests/contract/test_openapi_contract.py`)
- [x] T057 [P] [US2] Component tests in `frontend/src/app/features/materials/material-library.spec.ts`, `frontend/src/app/features/materials/material-dialog.spec.ts` and `frontend/src/app/features/setups/steps/materials-step.spec.ts`: REQ-SI-030/040 every parameter is rendered with its unit (MPa, kg/m³, no unit for Poisson's ratio); REQ-SI-037 predefined rows offer only "copy"; REQ-SI-033 the dialog shows exactly the fields of the chosen model; REQ-SI-034 server field errors appear under the matching inputs; REQ-SI-041 with Neo-Hooke, enabling "from Shore A hardness" and entering 50 calls the estimate endpoint and fills editable C10 and bulk modulus; REQ-SI-042 entering 20 shows the allowed range and does not call the endpoint; REQ-SI-043 the label "estimated from hardness (50 Shore A)"; REQ-SI-047 each part shows its material or "none"; REQ-SI-039/049 the "library version has changed" note with the update action, and the "deleted from library" note
- [x] T058 [P] [US2] Playwright test `frontend/e2e/materials.spec.ts`: quickstart Scenario 5 (predefined materials listed and not editable; create a Neo-Hooke material from hardness 70; assign it; edit C10 in the library; the part keeps the old value and shows the note; "update to library version" takes the new value); axe scan of `/materials` and the Materials step

### Implementation for User Story 2

- [x] T059 [P] [US2] Implement `backend/src/febio_platform/materials/internal/hardness.py` (`estimate_neo_hooke_from_shore_a(shore_a) -> HardnessEstimate` with the formula and constants of research R12, citing the source in the docstring) and `backend/src/febio_platform/materials/schemas.py` (`MaterialModel`, the three parameter models with `extra="forbid"`, `MaterialInput` with a model validator that checks `parameters` against `model` and the hardness rule, `MaterialView`, `HardnessEstimate`); make T052 and T053 pass
- [x] T060 [US2] Create `backend/src/febio_platform/materials/internal/models.py` (`Material` as in data-model.md: `model` CHECK in (`linear_elastic`, `neo_hooke`, `mooney_rivlin`); `density_kg_m3 > 0`; `parameters` jsonb; `predefined` boolean; `estimated_from_shore_a` nullable; `version` integer starting at 1; unique index on `lower(name)`) and the migration `backend/migrations/versions/0005_material.py`, which also inserts the two predefined rows with fixed UUIDs (constants exported as `STEEL_ID` and `RUBBER_50_SHORE_A_ID` from `materials/__init__.py`) and the values of data-model.md "Seeded rows"; the downgrade removes them
- [x] T061 [US2] Implement `backend/src/febio_platform/materials/internal/repository.py`, `internal/service.py` and `backend/src/febio_platform/materials/router.py` with all functions and endpoints of `contracts/module-interfaces.md` and `contracts/openapi.yaml` (tag `materials`); errors `MaterialNotFound` → 404, `MaterialReadOnly` → 403, `MaterialNameTaken` → 409; log `material_changed`; export the public API from `backend/src/febio_platform/materials/__init__.py`; include the router in `backend/src/febio_platform/app/main.py`; make T054 pass
- [x] T062 [US2] Add material assignment to `simulation_setup`: `MaterialAssignment` schema with `library_state`; service functions `assign_material(setup_id, part_id, material_id)` (stores the snapshot `{name, model, density_kg_m3, parameters, estimated_from_shore_a}`, `material_source_id`, `material_source_version`) and `remove_material`; `get_setup` fills `library_state` with one call to `materials.material_versions`; endpoints `assignPartMaterial` and `removePartMaterial` in `backend/src/febio_platform/simulation_setup/router.py`; regenerate `backend/openapi.json` and `frontend/src/app/core/api/schema.d.ts`; make T055 and T056 pass
- [x] T063 [P] [US2] Implement `frontend/src/app/features/materials/materials-api.ts`, `material-library.ts` (table, labels, copy, delete with confirmation, empty state) and `material-dialog.ts` (reactive form whose parameter group follows the chosen model, units as field suffixes, hardness toggle and estimate call, client-side required/number/range checks, server errors mapped with `toFormErrors`) on route `/materials`; make the library and dialog parts of T057 pass
- [x] T064 [US2] Implement `frontend/src/app/features/setups/steps/materials-step.ts`: per part the assigned material with values and units or "none", a select listing the library, a link to `/materials`, the `changed` note with "update to library version" and the `deleted` note; saves on selection and refreshes the store; make the rest of T057 and T058 pass

**Checkpoint**: User Stories 1 and 2 work; materials can be managed and assigned.

---

## Phase 5: User Story 3 - Define boundary conditions and loads (Priority: P1)

**Goal**: Fix a part in chosen directions, prescribe a movement, put a force on a part; show
"held stiff".

**Independent Test**: Fix one part in all directions and move another 4.0 mm in −y; both are
listed with part, direction, value and unit and survive a reload.

### Tests for User Story 3 ⚠️ write first, confirm they fail

- [x] T065 [P] [US3] Unit tests in `backend/tests/unit/test_load_schemas.py`: REQ-SI-050 `Fixation` needs at least one of x, y, z true; REQ-SI-053 `Movement` and `Force` reject all-zero vectors, non-numeric values, `NaN` and infinity and accept negative components; unknown keys rejected
- [x] T066 [P] [US3] Integration tests in `backend/tests/integration/test_loads_api.py`: REQ-SI-050/055 PUT, replace and DELETE a fixation; REQ-SI-051/055 the same for a movement (`dx_mm: 0, dy_mm: -4.0, dz_mm: 0` is stored exactly); REQ-SI-052/055 the same for a force; REQ-SI-054 a movement with a non-zero y component on a part fixed in y → 409 naming the direction, and fixing y on a part that moves in y → 409; a movement in y on a part fixed only in x is accepted; REQ-SI-056 `GET setup` returns all three per part with their values; REQ-SI-057 `held_stiff` is true with a fixation or a movement and false again after removing them; REQ-SI-058 a force alone leaves `held_stiff` false; deleting an absent entry is not an error REQ-SI-059: a second PUT of a fixation, movement or force replaces the first and one row exists. REQ-SI-096 (new file `backend/tests/integration/test_concurrent_changes.py`, two threads released by a barrier, real PostgreSQL): a fixation in y and a movement in y for the same part sent at the same moment → exactly one is stored and the other answers 409.
- [x] T067 [P] [US3] Enable the operations `setPartFixation`, `removePartFixation`, `setPartMovement`, `removePartMovement`, `setPartForce`, `removePartForce` in the contract test (`backend/tests/contract/test_openapi_contract.py`)
- [x] T068 [P] [US3] Component tests in `frontend/src/app/features/setups/steps/loads-step.spec.ts`: REQ-SI-050 three checkboxes per part; unchecking the last one removes the fixation; REQ-SI-051/052 the "axis + distance" form with axis −y and 4.0 sends `{dx_mm: 0, dy_mm: -4, dz_mm: 0}` and the "components" form sends its three values, units mm and N shown; REQ-SI-053 a zero vector or text is flagged before sending; REQ-SI-054 a 409 `detail` is shown at the part; REQ-SI-056 existing entries are listed; REQ-SI-057 the "held stiff" chip and its explanation appear with a fixation or movement and not with only a force

### Implementation for User Story 3

- [x] T069 [US3] Add ORM models `Fixation`, `PrescribedMovement`, `Force` to `backend/src/febio_platform/simulation_setup/internal/models.py` exactly as in data-model.md (`part_id` is primary key and FK → `setup_part` `ON DELETE CASCADE`; CHECK "at least one of `fix_x`, `fix_y`, `fix_z` is true"; CHECK "not all of `dx_mm`, `dy_mm`, `dz_mm` are zero"; the same for `fx_n`, `fy_n`, `fz_n`) and the migration `backend/migrations/versions/0006_loads.py`
- [x] T070 [US3] Add schemas `Fixation`, `Movement`, `Force` to `backend/src/febio_platform/simulation_setup/schemas.py` (make T065 pass); service functions set/remove for each, with the conflict rule of data-model.md checked in the same transaction and raised as a conflict error naming the direction; `PartView.held_stiff` derived; endpoints in `backend/src/febio_platform/simulation_setup/router.py` (conflict → 409); regenerate `backend/openapi.json` and `frontend/src/app/core/api/schema.d.ts`; make T066 and T067 pass Each set/remove function calls `lock_setup` before reading the other rows (REQ-SI-096).
- [x] T071 [US3] Implement `frontend/src/app/features/setups/steps/loads-step.ts` (and a small reusable `vector-input` component in the same folder for the "axis + distance" / "components" toggle): per part fixation checkboxes, movement and force inputs, save per field group on blur or Enter, "held stiff" chip with tooltip "This part keeps its shape during the simulation"; show the chip also in the workspace part list; make T068 pass

**Checkpoint**: All three P1 stories work. This is the first result worth showing to
the project partner.

---

## Phase 6: User Story 4 - Define interactions between parts (Priority: P2)

**Goal**: Contacts between two different parts with a coefficient of friction.

**Independent Test**: With three parts, add a contact between two with friction 0.05; it is
listed with both names and the value and survives a reload.

### Tests for User Story 4 ⚠️ write first, confirm they fail

- [x] T072 [P] [US4] Integration tests in `backend/tests/integration/test_contacts_api.py`: REQ-SI-060 create with friction 0.05; REQ-SI-061 the same part twice → 422, a part of another setup → 422, friction −0.1 or text → 422, the same pair again in either order → 409; friction 0 accepted; REQ-SI-062 friction 1.5 is stored and the response has one warning; REQ-SI-063 PATCH friction to 0.01, DELETE; REQ-SI-064 `GET setup` lists contacts with both part IDs and the value; contacts disappear when the geometry is replaced REQ-SI-096 in `test_concurrent_changes.py`: the same pair created twice at the same moment → one 201 and one 409, never a 500.
- [x] T073 [P] [US4] Enable the tag `contacts` in the contract test (`backend/tests/contract/test_openapi_contract.py`)
- [x] T074 [P] [US4] Component tests in `frontend/src/app/features/setups/steps/interactions-step.spec.ts`: REQ-SI-060 adding a contact sends both part IDs and the friction; REQ-SI-061 the second select does not offer the first part or parts that already have a contact with it, and a negative value is flagged; REQ-SI-062 the warning text is shown above 1; REQ-SI-063 edit on blur or Enter and delete; REQ-SI-064 rows show both part names; empty state with the primary action

### Implementation for User Story 4

- [x] T075 [US4] Add ORM model `Contact` to `backend/src/febio_platform/simulation_setup/internal/models.py` as in data-model.md (`part_a_id`, `part_b_id` FK → `setup_part` `ON DELETE CASCADE`, stored with `part_a_id < part_b_id`; CHECK `part_a_id <> part_b_id`; `UNIQUE (setup_id, part_a_id, part_b_id)`; `friction_coefficient` CHECK `>= 0`) and the migration `backend/migrations/versions/0007_contact.py`
- [x] T076 [US4] Add `ContactInput`, `ContactUpdate`, `ContactView` (with `warnings`) to `backend/src/febio_platform/simulation_setup/schemas.py`, service functions create/update/delete (ordering the pair before storing, both parts must belong to the setup), the endpoints `createContact`, `updateContact`, `deleteContact`, and `contacts` in `SetupDetail`; regenerate `backend/openapi.json` and `frontend/src/app/core/api/schema.d.ts`; make T072 and T073 pass
- [x] T077 [US4] Implement `frontend/src/app/features/setups/steps/interactions-step.ts` as specified in `contracts/ui-screens.md`; selecting a contact row selects its first part in the store so it is highlighted; make T074 pass

**Checkpoint**: Multi-part models can be described completely.

---

## Phase 7: User Story 5 - See whether the setup is ready for simulation (Priority: P2)

**Goal**: A deterministic readiness report with findings that lead to the place to fix them,
and duplication of a setup for variants.

**Independent Test**: Enter the complete O-ring reference case and see "ready"; remove one
material and see "not ready" naming that part.

### Tests for User Story 5 ⚠️ write first, confirm they fail

- [x] T078 [P] [US5] Table-driven unit tests in `backend/tests/unit/test_readiness.py`, building `SetupDetail` objects in memory, one case per finding code of data-model.md: `geometry_missing` (blocking), `material_missing` (blocking, one per part, REQ-SI-082), `fixation_missing`, `drive_missing`, `no_deformable_part` (all REQ-SI-081), `contacts_missing` (warning, only with more than one part, REQ-SI-083), `part_unused` (warning, REQ-SI-084), `rubber_held_stiff` (warning, for `neo_hooke` and `mooney_rivlin`, REQ-SI-088), `friction_high` (warning); REQ-SI-080 every finding has code, severity, message naming the part, and `step`; `ready` is true exactly when there is no blocking finding; warnings alone keep `ready` true; findings are ordered blocking first, then by part order; REQ-SI-085 calling twice with equal input gives equal output; the reference case of data-model.md gives `ready = true` and no findings for friction 0.05 and for 0.01
- [x] T079 [P] [US5] Integration test `backend/tests/integration/test_reference_case.py` (constitution Principle II; spec "Reference Case"): through the API only, create a setup, upload `oring_assembly.step`, run the job, rename the parts by size (largest bounding box → Housing, the 17.29 mm part → Seating, the 1.5 mm high part → O-Ring), assign Steel, Steel, Rubber 50 Shore A, fix Seating in x, y, z, move Housing `(0, -4.0, 0)`, add contacts O-Ring–Housing and O-Ring–Seating with 0.05, set mesh sizes 1.0 / 0.4 / 0.1 (skip the mesh step with a marker until US6 is merged); assert every value is returned exactly as entered and `GET …/readiness` is `{"ready": true, "findings": []}`; then remove the O-Ring's material and assert `material_missing` for that part (REQ-SI-081, REQ-SI-082, SC-005)
- [x] T080 [P] [US5] Integration tests in `backend/tests/integration/test_setup_duplicate.py`: REQ-SI-006 the copy has a new ID, the default name "`<name>` copy" or the given name, the same `geometry_id`, and equal part names, materials, fixations, movements, forces, contacts (pointing at the copy's own part IDs) and mesh sizes; REQ-SI-007 changing a friction in the copy leaves the original, deleting the original leaves the copy usable and its preview still downloadable, deleting both removes the geometry files; REQ-SI-008 → 409 while the source is `processing`; a source without geometry or with a failed import gives a copy with the name only REQ-SI-096 in `test_concurrent_changes.py`: duplicate and delete of the original at the same moment, repeated 20 times → each time either the duplicate answers 404, or the copy exists, `GET` of the copy returns its parts, and its geometry row and storage folder still exist (REQ-SI-007).
- [x] T081 [P] [US5] Enable the operations `getSetupReadiness` and `duplicateSetup` in the contract test (`backend/tests/contract/test_openapi_contract.py`); after this task no path of `specs/003-simulation-input-setup/contracts/openapi.yaml` is excluded
- [x] T082 [P] [US5] Component tests in `frontend/src/app/features/setups/steps/readiness-step.spec.ts` and `frontend/src/app/features/setups/setup-workspace/setup-workspace.spec.ts`: REQ-SI-086 the chip shows "Ready" or "n to fix" (counting blocking findings) and changes after a save refreshes the store; the step shows "Ready for simulation" or findings grouped by severity; REQ-SI-087 selecting a finding navigates to `finding.step` and selects `finding.part_id`; REQ-SI-006 "Duplicate" in the setup list calls the endpoint and opens the copy
- [x] T083 [P] [US5] Playwright test `frontend/e2e/reference-case.spec.ts`: quickstart Scenarios 1 and 2 through the screens (SC-001 steps, then duplicate and change friction to 0.01; the copy is ready with 0.01 and the original still shows 0.05), a reload in between (REQ-SI-094, SC-006), and a keyboard-only pass that completes the Materials, Loads and Interactions steps without the mouse (REQ-SI-095)

### Implementation for User Story 5

- [x] T084 [US5] Complete `backend/src/febio_platform/simulation_setup/internal/readiness.py`: one small rule function per finding code, combined by `evaluate_readiness(setup: SetupDetail) -> ReadinessReport`; messages are full sentences naming the part (for example "O-Ring has no material."); add `Finding`, `FindingCode`, `Severity`, `ReadinessReport` to `schemas.py`; `get_setup` and `list_setups` use it (`SetupSummary.ready`); add the endpoint `getSetupReadiness`; make T078 and T079 pass
- [x] T085 [US5] Implement `duplicate_setup(setup_id, name)` in `backend/src/febio_platform/simulation_setup/internal/service.py` as in data-model.md "Duplicate" (one transaction; part IDs remapped for fixations, movements, forces and contacts; `pending_geometry_id` not copied; 409 while processing) and the endpoint `duplicateSetup`; confirm that setup deletion only deletes a geometry no other setup references; regenerate `backend/openapi.json` and `frontend/src/app/core/api/schema.d.ts`; make T080 and T081 pass Lock the source setup row first; rely on the `geometry_id` foreign key, not on a prior "is it used" check (REQ-SI-096).
- [x] T086 [US5] Implement `frontend/src/app/features/setups/steps/readiness-step.ts`, the readiness chip in the workspace header, finding navigation (router navigation plus `store.select(partId)`), and the "Duplicate" action in `frontend/src/app/features/setups/setup-list/`; make sure every save in the other steps ends with `store.refresh()`; make T082 and T083 pass

**Checkpoint**: The reference case is automated on both sides and reports "ready".

---

## Phase 8: User Story 6 - Set mesh sizes per part (Priority: P3)

**Goal**: A maximum mesh size per part, with a default.

**Independent Test**: Every part shows a default; change one to 0.5 mm; the value survives a
reload.

### Tests for User Story 6 ⚠️ write first, confirm they fail

- [x] T087 [P] [US6] Integration tests in `backend/tests/integration/test_mesh_size_api.py`: REQ-SI-070 after import every part has the default of research R14 (the O-ring → 0.15); REQ-SI-071 `PATCH …/parts/{part_id}` with `max_mesh_size_mm: 0.5` is stored; REQ-SI-072 0, −1, text, and a value larger than the part's largest bounding-box extent → 422 with the reason naming `max_mesh_size_mm`; a value equal to the largest extent is accepted; name and mesh size can be changed in one request
- [x] T088 [P] [US6] Component tests in `frontend/src/app/features/setups/steps/mesh-step.spec.ts`: REQ-SI-070 the default is pre-filled per part; REQ-SI-071 save on blur or Enter with unit mm; REQ-SI-072 zero, negative and too-large values are flagged with the limit, and a server 422 is shown at the field

### Implementation for User Story 6

- [x] T089 [US6] Extend `PartUpdate` and the part update service in `backend/src/febio_platform/simulation_setup/` with `max_mesh_size_mm` and the upper bound from the body's bounding box; regenerate `backend/openapi.json` and `frontend/src/app/core/api/schema.d.ts`; make T087 pass; remove the skip marker from the mesh step in `backend/tests/integration/test_reference_case.py`
- [x] T090 [US6] Implement `frontend/src/app/features/setups/steps/mesh-step.ts` (per part a number input with suffix mm and a hint "at most `<largest dimension>` mm"); add the mesh step to `frontend/e2e/reference-case.spec.ts`; make T088 pass

**Checkpoint**: All six stories work.

---

## Phase 9: Polish & Cross-Cutting Concerns

**Purpose**: Whole-stack proof, documentation, accessibility, hygiene.

- [x] T091 [P] End-to-end test `backend/tests/e2e/test_stack_geometry.py` against the running Compose stack: upload `oring_assembly.step` through `http://localhost:8080/api/v1` (through nginx, proving the proxy and body-size setting), poll until three parts exist within 60 s (SC-003), fetch the preview; restart the stack with `docker compose restart` and check that the setup, its parts and the preview are still there (REQ-SI-005, SC-006); upload a 51 MB file of zeros named `big.step` and expect the readable 413 from the backend, not an nginx error page
- [x] T092 [P] Unit test `backend/tests/unit/test_geometry_logging.py`: the five geometry events and `setup_changed` / `material_changed` are emitted with the fields of `contracts/configuration-and-logs.md`; no event contains file content or a path outside `STORAGE_DIR`; the logged file name is truncated to 100 characters
- [x] T093 [P] Accessibility pass: extend `frontend/e2e/a11y-contrast.spec.ts` to cover `/setups`, `/materials` and all six workspace steps (with the reference setup loaded) in light and dark; fix every violation; check focus order and visible focus in the workspace by keyboard (REQ-SI-095, REQ-FE-011)
- [x] T094 [P] Documentation: update the root `README.md` (app URL, the new volume, how to reset uploaded files), `frontend/README.md` (features folder, API client, viewer, proxy), `backend` module docstrings, and the status and R1/R12/R17 results in `specs/003-simulation-input-setup/research.md`; confirm `AGENTS.md` matches the code (T012)
- [x] T095 Run every gate and paste the output into the pull request: `cd backend && uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run lint-imports && uv run pytest --cov && uv run pytest -m integration && uv run alembic check`; OpenAPI drift check; `cd frontend && npm run check && npm run e2e`; with the stack up, `cd backend && uv run pytest -m e2e`
- [x] T096 A second team member walks through `specs/003-simulation-input-setup/quickstart.md` Scenarios 1–5 on their machine, times Scenario 1 (SC-001: under 10 minutes) and Scenario 2 (SC-009: under 1 minute), and records the result and any deviation in the pull request — done 2026-12-06 by a team member who did not build spec 003, against the local Compose stack with the generated stand-in files (research R17): Scenario 1 in about 5 minutes (SC-001 met), Scenario 2 within the minute (SC-009 met), Scenarios 3 and 5 as described in the browser, Scenario 4 through the API. One deviation: a failed upload stayed as a red error for good; fixed by REQ-SI-104 to REQ-SI-106 (Phase 11, pull request 58).
- [x] T097 Tell the owner of the simulation feature (and note in the pull request) the two facts their work depends on: parts with a fixation or movement are "held stiff" (spec Clarifications, research R13), and materials are stored as E/ν (linear elastic) or C10/C01/K (Neo-Hooke, Mooney-Rivlin) in MPa with density in kg/m³ and must be converted for the solver (research R11) — done 2026-12-06: comment on #45, the issue of the simulation feature.

---

## Phase 11: Dismissing a failed upload (found in the T096 walk-through)

**Purpose**: A failed upload no longer stays as a red error for good: it is a neutral note
while the previous geometry is still in use, and the designer can dismiss it
(REQ-SI-104 to REQ-SI-106).

- [x] T102 Spec first: REQ-SI-104 to REQ-SI-106, US1 acceptance scenario 7 and the clarification of 2026-12-06 in `spec.md`; the lifecycle rule "Dismiss a failed upload" in `data-model.md`; `dismissGeometryImport` in `contracts/openapi.yaml`; the Geometry step in `contracts/ui-screens.md`.
- [x] T103 [P] Integration tests first, in `backend/tests/integration/test_geometry_import.py`: REQ-SI-105 dismissing a failed upload clears `geometry_import`, keeps geometry, parts and inputs, removes the failed file, and is still cleared after a new read; also for a setup without a previous geometry; without a pending upload the call changes nothing; REQ-SI-106 409 while processing, and the upload is still pending; 404 for an unknown setup; a late job of a dismissed upload discards its work.
- [x] T104 [P] Component tests first, in `frontend/src/app/features/setups/steps/geometry-step.spec.ts`: REQ-SI-104 the failure is a note (not an alert) with the file name and "previous geometry is still in use" when the setup has a geometry, and an alert when it has none; REQ-SI-105 "Dismiss" calls the endpoint and the message is gone; an error of the dismissal is shown at the message.
- [x] T105 Implement `dismiss_failed_import(setup_id)` in `backend/src/febio_platform/simulation_setup/internal/service.py` (lock pattern of the upload, see data-model.md) and the endpoint `dismissGeometryImport`; regenerate `backend/openapi.json` and `frontend/src/app/core/api/schema.d.ts`; make T103 and the contract test pass.
- [x] T106 Implement the note, the alert and "Dismiss" in `frontend/src/app/features/setups/steps/geometry-step.*` and `dismissImport()` in `setup.store.ts`; make T104 pass.

---

## Phase 10: Moving through a setup (issue #54)

**Purpose**: Go through the six steps and back to the list of setups without the step bar
and without the app header (REQ-SI-097 to REQ-SI-103). Frontend only; no API change.

- [x] T098 Spec first: REQ-SI-097 to REQ-SI-103 in `spec.md` and the step footer, the breadcrumb and the main action of the Readiness step in `contracts/ui-screens.md`.
- [x] T099 [P] Component tests first, in `frontend/src/app/features/setups/setup-workspace/setup-workspace.spec.ts` (REQ-SI-097, REQ-SI-099, REQ-SI-100, REQ-SI-103) and `frontend/src/app/features/setups/steps/readiness-step.spec.ts` (REQ-SI-101, REQ-SI-102).
- [x] T100 [P] Playwright tests first, in `frontend/e2e/setup-navigation.spec.ts`: forward through all six steps and back to the list, back by keyboard, the footer in view on a long step (REQ-SI-098), no geometry, the first thing to fix. Extend the focus-order test in `frontend/e2e/a11y-contrast.spec.ts` (REQ-SI-095).
- [x] T101 Implement the breadcrumb, the step footer and the focus move in `frontend/src/app/features/setups/setup-workspace/` and the main action in `frontend/src/app/features/setups/steps/readiness-step.*`.

---

## Phase 12: Readiness while a replacement geometry is processing (issue #55)

**Goal**: A setup is not "ready" while a replacement upload is still being processed
(REQ-SI-081, REQ-SI-082).

- [x] T107 Tests first, seen failing: in `backend/tests/unit/test_readiness.py` the reference case with a processing replacement is not ready and reports `geometry_processing` (blocking, step `geometry`) first, next to the other findings; a failed replacement changes nothing; a first upload that is processing still reports only `geometry_missing`. Through the API in `backend/tests/integration/test_geometry_import.py`, in the replacement test (REQ-SI-081, REQ-SI-082)
- [x] T108 Add `FindingCode.GEOMETRY_PROCESSING` in `backend/src/febio_platform/simulation_setup/schemas.py` and the rule in `internal/readiness.py`; regenerate `backend/openapi.json` and `frontend/src/app/core/api/schema.d.ts`; mirror the rule in `frontend/e2e/setup-api-stub.ts` (REQ-SI-081)

---

## Phase 13: Yeoh material model (issue #93)

**Goal**: The reference case can be entered with the project partner's material, a Yeoh
model (REQ-SI-044; REQ-SI-033, REQ-SI-034 and REQ-SI-088 name the new model).

- [x] T110 Tests first, seen failing: in `backend/tests/unit/test_material_schemas.py` the Yeoh parameter set (`c10_mpa` > 0, `c20_mpa` and `c30_mpa` any finite number, `bulk_modulus_mpa` > 0; missing and unknown keys named; no hardness); in `backend/tests/unit/test_readiness.py` `rubber_held_stiff` for a Yeoh material (REQ-SI-088); in `backend/tests/integration/test_materials_api.py` creating and reading a Yeoh material; in `backend/tests/contract/test_openapi_contract.py` `YeohParameters` as the fourth designed set; in `frontend/src/app/features/materials/material-dialog.spec.ts` the Yeoh fields with units, a negative C20 accepted and the D1 hint
- [x] T111 Add `MaterialModel.YEOH` and `YeohParameters` in `backend/src/febio_platform/materials/schemas.py`, the model in the `CHECK` of `materials/internal/models.py` with migration `backend/migrations/versions/0011_material_model_yeoh.py`, and the model in `_RUBBER_MODELS` of `simulation_setup/internal/readiness.py`; regenerate `backend/openapi.json` and `frontend/src/app/core/api/schema.d.ts`
- [x] T112 Add the model, its fields and the D1 hint in `frontend/src/app/features/materials/material-format.ts` and `material-dialog.ts`

---

## Phase 14: Lower limit of the maximum mesh size (issue #56)

**Goal**: A maximum mesh size below 0.01 mm is refused with the reason (REQ-SI-072).

- [x] T113 Tests first, seen failing: in `backend/tests/unit/test_setup_router.py` and `backend/tests/integration/test_mesh_size_api.py` a size below 0.01 mm is a 422 at its field that states the limit, 0.01 itself is stored, and the database refuses less; in `backend/tests/integration/test_migrations.py` migration `0012` raises smaller stored sizes to 0.01 and leaves the others; in `frontend/src/app/features/setups/steps/mesh-step.spec.ts` and `frontend/e2e/reference-case.spec.ts` the Mesh step shows the range and flags smaller sizes without sending them (REQ-SI-072)
- [x] T114 Use `MIN_MESH_SIZE_MM` of `backend/src/febio_platform/simulation_setup/internal/mesh_defaults.py` in `PartUpdate` and in the `CHECK` of `internal/models.py`, with migration `backend/migrations/versions/0012_mesh_size_minimum.py`; regenerate `backend/openapi.json` and `frontend/src/app/core/api/schema.d.ts` (REQ-SI-072)
- [x] T115 Show the range and check the lower limit in `frontend/src/app/features/setups/steps/mesh-step.*`; mirror the rule in `frontend/e2e/setup-api-stub.ts` (REQ-SI-072)
- [x] T125 Review of pull request 118: a part smaller than 0.01 mm shows that it keeps 0.01 mm instead of an empty range, and its field is read-only; test first in `frontend/src/app/features/setups/steps/mesh-step.spec.ts` (REQ-SI-072). A readiness finding for such a part is a follow-up issue

---

## Phase 15: The upload area stays still while a part is renamed

**Purpose**: Every save replaced the upload area by "Sending the file…" for a moment, so
the page jumped on each rename (REQ-SI-107). Frontend only; no API change.

- [x] T116 Spec first: REQ-SI-107 in `spec.md` and the Geometry step in `contracts/ui-screens.md`.
- [x] T117 Component test first, in `frontend/src/app/features/setups/steps/geometry-step.spec.ts`: the upload area is unchanged while a rename is being stored, and shows "Sending the file…" while a file is being sent.
- [x] T118 Add `uploading` to `setup.store.ts` and use it in `frontend/src/app/features/setups/steps/geometry-step.*`; make T117 pass.

---

## Phase 16: Warnings for Yeoh values (issue #116)

**Goal**: Yeoh values that lose their stiffness at larger strains, or a bulk modulus that is
far too small, are saved and reported with a warning (REQ-SI-108, REQ-SI-089). Phase 14 and
T113 to T115 are taken by the lower bound of the mesh size (issue #56, pull request 118).

- [x] T119 Tests first, seen failing: `backend/tests/unit/test_material_warnings.py` (each rule at and around its limit, the reference values without a warning, no rule for the other models); in `backend/tests/unit/test_readiness.py` the finding `material_warning` (one per warning, part and material named, setup stays ready, order); in `backend/tests/integration/test_materials_api.py` that such a material is saved and read with `warnings`; in `backend/tests/integration/test_reference_case.py` that the reference Yeoh rubber has none; in `backend/tests/contract/test_openapi_contract.py` the new field and code; in `frontend/src/app/features/materials/material-format.spec.ts`, `material-dialog.spec.ts` and `material-library.spec.ts` the warnings in the form and in the row
- [x] T120 Add `material_warnings` in `backend/src/febio_platform/materials/internal/warnings.py` and export it from `materials/__init__.py`; add `warnings` to `MaterialView` in `materials/schemas.py` and fill it in `materials/internal/service.py`; add `FindingCode.MATERIAL_WARNING` in `simulation_setup/schemas.py` and its rule in `simulation_setup/internal/readiness.py`; regenerate `backend/openapi.json` and `frontend/src/app/core/api/schema.d.ts`. No migration: nothing is stored
- [x] T121 Add `yeohWarnings` in `frontend/src/app/features/materials/material-format.ts`, the live warning in `material-dialog.ts` and the warnings of a row in `material-library.html`

---

## Phase 17: A refused save in the material dialog is in view (issue #120)

**Purpose**: In a form taller than the dialog the message after a refused save was below the
visible area (REQ-SI-109). Frontend only; no API change. Phase 14 (T113 to T115) is taken by
pull request 118.

- [x] T122 Spec first: REQ-SI-109 in `spec.md`, the material dialog in `contracts/ui-screens.md` and the row in `plan.md`.
- [x] T123 Tests first, seen failing: in `frontend/src/app/features/materials/material-dialog.spec.ts` what the dialog scrolls to (the message, its action, the first field with a message, nothing after a save); in `frontend/e2e/materials.spec.ts` and `frontend/e2e/ownership.spec.ts` that it is in view at 1366×768, 1366×650 and 375×667.
- [x] T124 Scroll to it after the refusal is rendered, in `frontend/src/app/features/materials/material-dialog.ts`; make T123 pass.

---

## Dependencies & Execution Order

### Phase dependencies

- **Setup (Phase 1)**: starts after T001 (approval). T004 and T005 are checks whose result
  can change later tasks, so finish them before Phase 3 and Phase 4 respectively.
- **Foundational (Phase 2)**: needs Phase 1. Blocks all stories.
- **US1 (Phase 3)**: needs Phase 2. Every later story needs US1 (parts exist only after an
  import).
- **US2, US3, US4, US6**: each needs only US1; they are independent of each other and can be
  done in any order or in parallel by different people. They all add fields to
  `simulation_setup/schemas.py`, `router.py`, `internal/models.py` and `internal/service.py`,
  so parallel work on them means merge conflicts in those files: merge one story before
  rebasing the next.
- **US5 (Phase 7)**: the readiness rules use materials (US2), loads (US3) and contacts
  (US4). Its unit tests (T078) need only the schemas; the reference-case tests (T079, T083)
  need US2, US3 and US4 merged. Duplicate (T080, T085) copies whatever stories exist.
- **Polish (Phase 9)**: after the stories that are in scope for the release.

### Within each story

1. Write the tests of the story and confirm they fail.
2. Models and migration → schemas → service → router → regenerate `openapi.json` and
   `schema.d.ts` → frontend API functions → components → Playwright.
3. Run the backend and frontend gates before opening the pull request.

### Migration order

`0003_geometry` → `0004_setup` → `0005_material` → `0006_loads` → `0007_contact` →
`0008_mesh_size_finite`. If stories
are merged in another order, renumber so that the files stay a single chain
(`alembic heads` must show one head).

### Parallel opportunities

- Phase 1: T005, T008, T009, T012 beside the T003 → T004 → T006 → T007 chain.
- Phase 2: T014, T015, T016, T018 in parallel; T017 after T015 and T016.
- US1 tests: T020–T033 are all in different files.
- US1 implementation: T034, T035, T036, T037, T041 in parallel (pure functions in separate
  files); T047 and T049 in parallel with the backend chain T038 → T039 → T040 → T042 → T043
  → T044 → T045 → T046 once the schema is generated.
- US2: T059 and T063 in parallel; US3–US6: the backend and the frontend task of a story can
  be done by two people once the API contract is fixed.

## Parallel Example: User Story 1

```text
# Tests first, all in parallel (different files):
T020 test_geometry_validation.py      T021 test_geometry_storage.py
T022 test_cad_kernel.py               T023 test_glb.py
T024 test_setup_naming.py / test_mesh_defaults.py
T025 test_setups_api.py               T026 test_geometry_upload.py
T027 test_geometry_import.py          T028 test_parts_api.py
T030 setup.store.spec.ts              T031 scene-logic.spec.ts

# Then the independent building blocks in parallel:
T034 validation.py    T035 storage.py    T036 cad_kernel.py    T037 glb.py    T041 naming.py
```

## Implementation Strategy

### MVP first (User Story 1 only)

1. Phase 1 and Phase 2.
2. Phase 3. Stop and validate with `frontend/e2e/setup-geometry.spec.ts` and by hand: a
   designer can upload a model and see and name its parts. Open the first pull request.

### Incremental delivery

| Pull request | Content | Tasks |
|--------------|---------|-------|
| 1 | Spec, plan, tasks, contracts, ADR-007 to ADR-009 (documents only) | merging it completes T001 |
| 2 | Setup, foundation, US1 backend | T002–T007, T010–T014; T020–T029, T034–T046 |
| 3 | Frontend foundation and US1 frontend (first demo) | T008, T009, T015–T019; T030–T033, T047–T051 |
| 4 | US2 materials | T052–T064 |
| 5 | US3 loads and US4 contacts | T065–T077 |
| 6 | US5 readiness and duplicate, US6 mesh sizes, polish | T078–T097 |

Changes made while implementing pull request 2 (2026-12-03):

- The frontend tasks of Phase 1 and 2 (T008, T009, T015–T019) and the `frontend` service of
  T007 moved to pull request 3. Spec 004 (user authentication, pull request #12) adds the
  same pieces (`/api/` proxy in nginx, `ApiClient`, generated `schema.d.ts`, `frontend`
  Compose service); pull request 3 starts from whatever is on `main` then.
- T001: ADR-009 came to `main` with spec 004 (pull request #12); pull request 2 sets its
  status to `accepted`.
- T002: the provided models are not committed; the tests generate their files (research
  R17). File names in later tasks read: `assembly.step`, `assembly.iges`,
  `open_surfaces.igs`, `face_only.step`, `not_step_content.stp`, `parasolid.x_t`.
- T007: the `frontend` Compose service came to `main` with spec 004 (port 4200); pull
  request 2 adds only the `filedata` volume.
- Spec 004 was merged before pull request 2. Its routers are therefore registered with
  `identity.include_protected` (every endpoint of spec 003 needs a session), and its
  migrations are `0003_geometry` and `0004_setup`, after `0002` of spec 004.
- Review of pull request 2, changed in it: surfaces beside solids are checked (REQ-SI-028),
  "open surfaces" is reported before "no solid parts", a solid without volume has its own
  message, the kernel errors live in `geometry/internal/errors.py`, one source for the
  generic failure sentence, units and axes of the preview stated in the contract.
- Review of pull request 2, left for later (not tasks of this list yet):
  - store a failure code instead of the sentence in `geometry.error_message` (needs a
    migration; allows rewording and translation);
  - large files: build meshes in arrays instead of Python lists; log faces without a
    triangulation and the kernel's own warnings at debug level;
  - `list_setups` uses several queries per setup; the upload holds the setup row lock while
    the file is copied;
  - hollow parts given as surfaces only (research R2, known limitation);
  - ownership of setups: every signed-in user sees every setup and preview (out of scope in
    spec 004); the preview endpoint needs its own check when ownership is added.
- T029: the contract test enables single operations, not whole tags, because
  `duplicateSetup` and `getSetupReadiness` carry the tag `setups` and belong to user story 5.

Sizes and the reasons for this grouping are in [plan.md](plan.md#pull-request-plan). Pull
requests are opened one after another, each from a fresh branch off `main`.

Each pull request references its REQ-IDs, comes from a branch in this repository, needs
green CI and one human approval, and is reviewed by the reviewer agent.

### Notes

- Tasks marked [P] touch different files and have no unfinished dependency.
- A failing "verify" task (T002, T004, T005) is a reason to stop and report, not to work
  around it.
- If implementation shows that a requirement must change, update `spec.md` first, in the
  same pull request (Principle I).
- Pull request 3 (frontend foundation, user story 1 frontend), where it differs from the
  task text:
  - T047: there is no `setups-api.ts`. The operations are methods of the existing
    `ApiClient` class in `frontend/src/app/core/api/api-client.ts`, like the operations of
    spec 004, so API paths stay in one file (ADR-009).
  - T049: the viewer takes `geometryId`, not `previewUrl`, and gets the file through
    `ApiClient.getGeometryPreview`, so the request passes the sign-in interceptor and no
    component fetches on its own. `viewerColors` reads three tokens; the axes indicator is
    an SVG styled with CSS.
  - T033: the Playwright test runs like the other frontend end-to-end tests: against the
    production build with the API answered in the test (`frontend/e2e/setup-api-stub.ts`).
    The preview it loads (`frontend/e2e/fixtures/preview.glb`) was written by the backend's
    GLB writer from the generated O-ring assembly, so the real `GLTFLoader` reads a real
    file (the open point from the review of pull request 2). The partner's file is not
    used because it is not in the repository (T002). The whole flow was also run by hand in
    a browser against the Compose stack (port 4200): sign in, create, upload, preview,
    select, pick, rename, reload, refused and failed files. An automated test through the
    stack stays with T091.
  - T050: the setup is renamed in a dialog (button beside the name), not in place. The
    workspace has a part list for selecting ("Parts", every step) and the Geometry step a
    list of name fields ("Part names"); a field inside a selectable row is not allowed for
    assistive technology.
  - ui-screens.md, "Network error or 5xx": the sentence "Could not save. Try again." is
    shown at the place of the action, not in a snackbar.
  - Before pull request 3: an upload without a valid session is no longer read before the
    401 (`identity.SessionBeforeBodyMiddleware`; REQ-AU-010, REQ-SI-013), the nice-to-have
    from the review of pull request 2.
  - T059: the hardness estimate is given with three significant digits, so the predefined
    rubber (migration 0005) stores exactly the values the estimate returns for 50 Shore A.
  - T061: `backend/tests/unit/test_material_router.py` was added: the material endpoints
    with the service replaced, like `test_setup_router.py`.
  - T062: removing the material is logged as `setup_changed` with `change="material_removed"`;
    removing it from a part that has none answers 200.
  - T063: there is no `materials-api.ts`. The material calls are methods of `ApiClient`,
    the only place that may know API paths (ADR-009, the ESLint rule of REQ-SI-091). What
    the library and the Materials step share is in `material-format.ts` (labels, units,
    parameters per model) and `material-values.ts` (values with units).
  - T063, T064: the model and material selects are Material selects (`mat-select`), as are
    the axis select of T071 and the part selects of T077. They were native `<select>` elements
    (`matNativeControl`) until issue #63: the browser draws the option list of a native
    select, and Firefox drew it near-black on black in dark mode (REQ-FE-011). A Material
    select draws its list from the theme, the same in every browser. A closed select still
    takes the first letters of an entry (REQ-SI-095). Material picks that entry only after a
    short pause and drops the letters on focus loss, so every select uses the directive
    `appCommitTypeahead` (`core/forms/commit-typeahead.ts`): letters typed just before Tab
    still pick the entry, as with a native select.
  - T064: a part's material is removed with the button "Remove material", not with an
    entry of the select.
  - T033, resolved (#28, pull request #29): the Playwright test "REQ-SI-024 to 026: the
    preview shows the model, the selection and the axes" (`frontend/e2e/setup-geometry.spec.ts`)
    failed in about 1 of 10 full local runs. Cause: the click loop read `data-selected-body`
    right after the click, but the attribute changes only with the next change detection;
    a hit could read as empty, the next click could miss and clear the selection. The test
    now waits up to 2 s per point for a selection and runs with `test.slow()`.
  - T065: the rules that need no database (`conflicting_directions`, the refusal sentences,
    `contact_warnings`) are in `simulation_setup/internal/loads.py` and are unit tested in
    the same file as the schemas.
  - T066: the load endpoints are logged as `setup_changed` with `change` = `fixation_set`,
    `fixation_removed`, `movement_set`, `movement_removed`, `force_set`, `force_removed`.
    A new geometry and deleting the setup are also tested (the rows go with the part).
  - T066, T072: the tests of simultaneous changes call the service from two threads; each
    case is repeated eight times.
  - T070, T076: `backend/tests/unit/test_loads_router.py` was added: the load and contact
    endpoints with the service replaced, so the coverage without a database stays above
    70 % (it is 70.1 %).
  - T071: the fixation is saved when a checkbox changes. The movement and the force are
    saved when focus leaves their group of fields or on Enter; each has a button to remove
    it. The "axis + distance" form asks for a distance above 0, the axis gives the sign; a
    decimal comma is accepted. A field left empty in the "components" form counts as 0.
  - T071, T077: an entry made while another change of the setup is still being saved is
    kept and saved as soon as that change has ended (REQ-SI-094; review of pull request 30).
  - T071: the workspace scrolls the part list to the selected part only when the part was
    picked in the 3D preview. Before, any selection scrolled, and focusing a field of the
    Loads step moved the page under the pointer so that the click was lost.
  - T072: contacts are logged as `setup_changed` with `contact_created`, `contact_updated`
    or `contact_deleted` and the field `contact_id` (added to
    `contracts/configuration-and-logs.md`). A part that does not belong to the setup is a
    422 at `part_a_id` or `part_b_id`.
  - T075: the table has a second check constraint, `part_a_id < part_b_id`, so the unique
    constraint covers a pair in either order (data-model.md states the order as a rule).
  - T077: the form offers as first part only parts that still have a free partner; when
    every pair has a contact, "Add contact" is disabled and says why. A contact is deleted
    without a confirmation.
  - T069, T075 (review of pull request 30): the three tables also refuse NaN and infinity
    by a check constraint (`ck_prescribed_movement_finite`, `ck_force_finite`,
    `ck_contact_friction_finite`), as data-model.md says "finite".
  - T071, T077 (review of pull request 30): an error text is the `aria-describedby` of the
    fields it is about, and a row of the part list that shows "held stiff" has the
    explanation as its description (REQ-SI-057, REQ-SI-095). With fewer than two parts the
    empty state of the Interactions step says "A contact needs two parts."
  - T079, T083, T087, T091: the tests upload the generated `assembly.step` (same three
    parts and bounding boxes), because the partner's file is not in the repository
    (T002, research R17). The mesh step of T079 is part of the test from the start; there
    was no need for a skip marker because US6 is in the same pull request.
  - T084: without a geometry the report contains only `geometry_missing` (REQ-SI-082 and
    data-model.md were completed). Findings of one severity come in the order of the codes
    in data-model.md, findings of one code in part order.
  - T085: the copy is logged as `setup_changed` with `change="duplicated"`, the copy's
    `setup_id` and `source_setup_id`. A default name that would pass 100 characters is
    shortened so that " copy" still fits.
  - T086: "Duplicate" opens the name dialog, pre-filled with "`<name>` copy", and then
    opens the copy (ui-screens.md was completed). `step-placeholder.ts` is deleted: every
    step has its component now.
  - T086: renaming a part now ends with a read of the setup like every other change,
    because the readiness messages name the parts.
  - T089: `max_mesh_size_mm` also has a check constraint (`ck_setup_part_mesh_size_finite`,
    migration `0008`): positive and finite. The upper limit stays in the service, because
    it depends on the geometry. `PartUpdate` takes `name`, `max_mesh_size_mm` or both.
  - T091: the frontend proxy listens on port 4200 on the host (`compose.yaml`), not 8080;
    the test uses `E2E_FRONTEND_URL` like `test_client_address.py`. The restart is
    `docker compose restart` of all services, and the test also checks that the session
    survives it (REQ-AU-020).
  - T092: split in two. `backend/tests/unit/test_geometry_logging.py` checks the events of
    the upload without a database; the events that need stored rows (import, discard,
    `setup_changed`, `material_changed`) are checked in
    `backend/tests/integration/test_setup_logging.py`.
  - T093: the scan also covers a setup that is not ready (the findings and a refused mesh
    size), and one test follows the focus through the workspace and checks that every
    stop has a visible focus ring. No violation was found, so no style changed.
  - T095: besides the gates, quickstart Scenarios 1 and 2 were run once in a browser
    against the Compose stack by a script (5 s and 1 s; a script, so this says that the
    flow works, not how long a person needs). T096 stays open for that.
  - T096, T097: tasks for people, done on 2026-12-06 (see the tasks). The two facts of
    T097 are also in the docstring of `simulation_setup/__init__.py`.
  - T089, T090 (review of pull request 37): the largest dimension is stated with four
    decimals and never rounded up, in the API's message and in the Mesh step, so the
    stated value is itself accepted (REQ-SI-072).
  - T085 (review of pull request 37): the 409 of `duplicateSetup` keeps its own
    description in `backend/openapi.json`.
  - Second review of pull request 37:
    - REQ-SI-087: a `friction_high` finding carries `contact_id`; selecting it
      marks that contact in the Interactions step. The friction threshold is defined once,
      in `internal/loads.py`.
    - REQ-SI-096: duplicate and upload read the state of a pending import
      before they lock the setup, so a request never waits for a second connection while
      it holds the lock. If the pending upload is another one under the lock, the answer
      is the 409 "still being processed".
    - REQ-SI-094: mesh sizes and frictions entered during another save wait
      in `SetupStore`, not in the step, so they are still sent when the step is left.
    - REQ-SI-006: "Duplicate" no longer asks for a name. The copy is created at once as
      "<name> copy" ("copy 2" … when that name is in use) and opened, as for a copied
      material; it is renamed in the workspace header.
    - REQ-SI-005, REQ-SI-013: the proxy tests of `test_stack_geometry.py` use `E2E_CADDY_URL` when
      `E2E_FRONTEND_URL` is not set, so they also run against the staging variant, where
      only Caddy is published (spec 005).
  - Issue 129 (REQ-SI-073): a part whose largest dimension is below 0.01 mm gets the
    warning `part_below_min_mesh_size` in the readiness report, leading to the Mesh step.
    Tests first in `backend/tests/unit/test_readiness.py` and `readiness-step.spec.ts`; the
    rule is `_part_below_min_mesh_size` in `simulation_setup/internal/readiness.py`.
