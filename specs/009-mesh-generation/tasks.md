---

description: "Task list for Mesh Generation (spec 009, issue #44)"
---

# Tasks: Mesh Generation

**Input**: Design documents from `specs/009-mesh-generation/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md),
[data-model.md](data-model.md), [contracts/](contracts/), [quickstart.md](quickstart.md)

**Tests**: Required. Constitution Principle II: acceptance tests from EARS criteria, written
**before** the code they cover. In every phase, write test tasks first, run them and confirm
they **fail**, then implement. Python names: `def test_req_me_001_...`. Vitest / Playwright
titles: `it('REQ-ME-040: ...')` / `test('REQ-ME-063: ...')`.

**Organization**: One feature closing **#44**. Deliver by user story after foundation:

| Phase | Story | Priority | Outcome |
|-------|-------|----------|---------|
| 1–2 | — | — | Deps, settings, migrations, stored revolution analysis, job shell, ownership entries |
| 3 | US1 | P1 🎯 MVP | Generate mesh as job; stats; 3° sector hex8 path |
| 4 | US2 | P1 | 3D mesh edge preview in Mesh step |
| 5 | US3 | P2 | Out of date / delete / duplicate / geometry replace |
| 6 | US4 | P2 | Readable failures, dismiss, element/time limits |
| 7 | — | — | Polish, packaging gates #99/#101, staging SC-001 |

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Parallelizable (different files, no unfinished dependency).
- **[Story]**: US1–US4 from spec.md. Setup / Foundational / Polish: no story label.
- Paths relative to the repository root.

## Rules that apply to every task

- Follow [research.md](research.md) **R1–R12**. ADR-014 rigid steel outlines are **out of
  scope**; mesh every part as a solid (REQ-ME-006), including held-stiff.
- Sector path (REQ-ME-013): Netgen section triangles starting at **2×** `max_mesh_size_mm`,
  split to quads, project boundary midpoints onto the outline, revolve **one layer** of
  **hex8**; retry finer triangle sizes if a section edge exceeds 1.25× (R2, R5). Default
  sector angle **3°**, at most **10°** (R10). No free tetrahedra, 180° or 360°. Refuse a
  non-revolution part or a load more than 1° off the axis (REQ-ME-013) and a section
  that touches the axis (REQ-ME-015).
- Edge check: no section-plane edge longer than **1.25×** size after retry; otherwise the
  generation fails (REQ-ME-005, R5).
- Quality: scaled Jacobian (hex/quad), threshold **0.3** (R7).
- Only `simulation_setup/internal/mesher.py` may import `netgen` (R1, R2). No `subprocess`
  outside `solver_adapter`.
- Every mesh write: `lock_setup_for_change` then owner check (REQ-ME-060, REQ-ME-058).
- New owner-only writes → `backend/tests/ownership_requests.py` (REQ-ME-061).
- After API changes: `uv run python -m febio_platform.app.export_openapi > openapi.json` then
  `npm run api:generate`.
- Commits name the REQ-IDs they implement. Do not commit partner CAD.

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Pin Netgen, settings, import-linter, schema migration, and empty internal modules.

- [x] T001 Pin `netgen-mesher==6.2.2608` (ADR-013) in `backend/pyproject.toml` / uv lock with
  platform marker `sys_platform != "linux" or platform_machine != "aarch64"`; Dockerfile
  stage: PyPI wheel on Linux x86-64, source build of the same version on Linux arm64
  (`TARGETARCH`); document that emulated amd64 on Apple silicon is unsupported (#99, #128)
- [x] T002 [P] Add Mesh settings to `backend/src/febio_platform/core/config.py` with defaults from
  research R10: `mesh_sector_angle_deg=3`, `mesh_generation_max_runtime_seconds=1200`,
  `mesh_generation_max_wait_seconds=1800`, `mesh_element_limit=3000`,
  `mesh_quality_threshold=0.3`, `mesh_view_surface_element_limit=250000`; validators (angle in
  (0, 10], wait > runtime, threshold in (0, 1], limits ≥ 1; runtime ≤
  `job_max_runtime_limit_seconds`); unit tests in `backend/tests/unit/test_config.py`; rows in
  `.env.example` and `specs/001-backend-foundation/contracts/configuration-and-logs.md` plus
  `specs/009-mesh-generation/contracts/configuration-and-logs.md`
- [x] T003 [P] Add import-linter forbidden contract in `backend/pyproject.toml`: `netgen` /
  `netgen.*` only allowed from `febio_platform.simulation_setup.internal.mesher` (mirror OCP
  rule); extend `backend/tests/architecture/` if needed so a stray import fails CI
- [x] T004 Create migration `backend/migrations/versions/0014_setup_mesh.py`
  (`revision="0014"`, `down_revision="0013"`): tables `setup_mesh` and `setup_mesh_part` per
  [data-model.md](data-model.md) (`setup_id` UNIQUE FK CASCADE; stored mesh fields separate
  from `pending_generation_id` / `pending_job_id` / `pending_fingerprint`; `failure_dismissed`
  default false; `preview_available` default false; part unique (`setup_mesh_id`,
  `setup_part_id`); quality fields double NOT NULL when a stored part row exists;
  `cut_plane_nodes` jsonb per data-model.md (REQ-ME-013)); no data backfill
- [x] T004b Create migration `backend/migrations/versions/0015_geometry_revolution.py`
  (`revision="0015"`, `down_revision="0014"`): stored revolution analysis per geometry body
  (`is_revolution`, `axis_name`, `axis_origin`, `section_area_mm2`,
  `section_touches_axis`) plus geometry-level `analysis_job_id` and
  `analysis_failure_detail`; null analysis means not ready (REQ-ME-016). Store section
  area, axis contact and the analysis job id, not only the axis
- [x] T005 Add ORM models matching T004 and T004b so `alembic check` is clean; wire
  metadata for Alembic
- [x] T006 [P] Create empty modules with docstrings naming purpose:
  `backend/src/febio_platform/simulation_setup/internal/mesher.py`,
  `sector.py`, `mesh_stats.py`, `mesh_preview.py`, `mesh_storage.py`, `mesh_job.py`,
  `mesh_repository.py`, `mesh_service.py`
- [x] T007 [P] Extend `backend/tests/integration/test_migrations.py` with
  `test_req_me_010_setup_mesh_tables_exist_after_0014` and
  `test_req_me_016_geometry_revolution_columns_exist_after_0015` (upgrade/downgrade round
  trip)

**Checkpoint**: `uv sync` on x86-64 (and on native arm64 once T001 is in); `alembic upgrade
head && alembic check`; `lint-imports` green.

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Geometry BREP helper, mesh state/fingerprint helpers, job registration stub,
schemas/router stubs, ownership_requests entries. No full meshing yet.

**⚠️ CRITICAL**: No user-story implementation until this phase completes.

### Tests first ⚠️

- [x] T008 [P] Unit tests in `backend/tests/unit/test_mesh_fingerprint.py`:
  `test_req_me_050_fingerprint_includes_geometry_parts_sizes_sector_axis_and_loads_along_axis`;
  `test_req_me_052_fingerprint_ignores_friction_material_names_fixation_and_raw_load_directions`;
  `test_req_me_052_fingerprint_treats_load_within_1_degree_as_along_axis`
- [x] T009 [P] Unit tests in `backend/tests/unit/test_mesh_state.py`: mapping generating / ready /
  out_of_date / failed / absent per data-model.md (REQ-ME-027, REQ-ME-051)
- [x] T010 [P] Unit tests in `backend/tests/unit/test_element_estimate.py`:
  `test_req_me_012_estimate_from_section_area_not_volume`;
  `test_req_me_012_reference_case_estimate_under_default_limit`;
  `test_req_me_012_estimate_refuses_when_over_limit` (names parts with most elements);
  `test_req_me_012_actual_count_over_limit_fails_after_meshing`
- [x] T011c [P] Tests: `test_req_me_016_analysis_runs_after_import_takeover`;
  `test_req_me_016_older_geometry_filled_by_analysis_job`;
  `test_req_me_016_failed_analysis_is_not_reported_as_not_revolution`;
  `test_req_me_016_failed_analysis_start_resubmits_job`;
  `test_req_me_016_import_succeeds_when_analysis_fails`;
  `test_req_me_016_empty_section_cut_is_failed_analysis`;
  `test_req_me_016_dead_analysis_job_is_failed_analysis`;
  `test_req_me_016_one_active_analysis_job_per_geometry`;
  `test_req_me_016_setup_includes_analysis_state`;
  `test_req_me_013_016_reference_case_recognised_as_body_of_revolution` (absence of the
  git-ignored reference file is not a pass)

### Implementation

- [x] T011 Add public BREP export on `geometry` if missing (e.g.
  `export_body_brep(geometry_id, body_id, dest: Path)`), public
  `analyse_revolution(geometry_id)`, and public read of stored revolution analysis in
  `backend/src/febio_platform/geometry/` +
  `specs/003-simulation-input-setup/contracts/module-interfaces.md`; no Netgen in geometry.
  Revolution analysis uses the CAD kernel and stays inside `geometry`. `geometry` does
  not import `jobs`
- [x] T011b `geometry.process_geometry` does not run revolution analysis. After
  `geometry_import` take-over, `simulation_setup` submits
  `geometry_revolution_analysis` if analysis is missing (REQ-ME-016). The handler calls
  `geometry.analyse_revolution` (0.05 mm CAD surface samples plus 1 % revolved volume)
  and stores the result. If analysis fails, import still succeeds and
  `analysis_failure_detail` is stored. An empty section cut is a failed analysis. Store
  `analysis_job_id` and keep at most one active analysis job per geometry. If that job
  is gone, failed, or past its time limit while analysis is still missing, reading the
  setup, starting a mesh, or starting the worker stores a readable analysis-failure
  reason. Mesh start submits the job when analysis is null and no job is active, and
  still answers within 2 s as analysis-not-ready. If `analysis_failure_detail` is set,
  mesh start shows that reason and submits the job again if none is active. The worker,
  through `simulation_setup`, also submits it for ready geometries with null analysis
  on start, still one job per geometry. The setup response includes
  `geometry_analysis.state` (`pending` / `ready` / `failed`). Mesh start must not parse
  CAD. Make T011c pass
- [x] T012 Implement fingerprint + mesh API state helpers in
  `backend/src/febio_platform/simulation_setup/internal/` (pure functions covered by T008–T009)
- [x] T013 Implement element-count estimate from stored section area and `max_mesh_size_mm`
  (`ceil(1.5 × area / size²)`) for the start gate; after meshing, fail if the actual
  count exceeds `MESH_ELEMENT_LIMIT`. Make T010 pass. Do not use volume / size³
- [x] T014 Add Pydantic `MeshView` / `MeshPartStats` to
  `backend/src/febio_platform/simulation_setup/schemas.py` per
  `contracts/openapi.yaml`; optional `mesh` and `geometry_analysis` on `SetupDetail`
- [x] T015 Implement `register_job_types` extension for `mesh_generation` and
  `geometry_revolution_analysis` in
  `backend/src/febio_platform/simulation_setup/` with
  `max_runtime_seconds=settings.mesh_generation_max_runtime_seconds` for meshing; analysis
  handler calls `geometry.analyse_revolution`; mesh handler may be a stub that raises
  `NotImplementedError` until US1; ensure `app/main.py` and `app/worker.py` still
  call `register_job_types`
- [x] T016 Add router stubs in `backend/src/febio_platform/simulation_setup/router.py` for
  `startSetupMesh`, `getSetupMesh`, `deleteSetupMesh`, `dismissSetupMeshFailure`,
  `getSetupMeshPreview` per `contracts/openapi.yaml` (may return 501 until story impl); map
  ownership later
- [x] T017 Add to `backend/tests/ownership_requests.py` owner-only entries:
  `startSetupMesh` POST `/api/v1/setups/{setup_id}/mesh`,
  `deleteSetupMesh` DELETE same,
  `dismissSetupMeshFailure` DELETE `.../mesh/failure` (REQ-ME-061); leave GETs uncovered as
  open reads
- [x] T018 Regenerate `backend/openapi.json` and `frontend/src/app/core/api/schema.d.ts`; add
  contract assertions in `backend/tests/contract/` that mesh paths/schemas from
  `specs/009-mesh-generation/contracts/openapi.yaml` appear

**Checkpoint**: Foundation compiles; ownership coverage still green; stub routes listed;
T008–T010 green.

---

## Phase 3: User Story 1 — Generate a mesh for a ready setup (Priority: P1) 🎯 MVP

**Goal**: Owner starts meshing a ready setup; job runs in worker; mesh becomes `ready` with
per-part stats (counts, types, quality); sector hex8 for the reference case; solids for all
parts including held-stiff (REQ-ME-001…015, 030…032, 060, 066).

**Independent Test**: Enter spec 003 reference case (sizes 1.0 / 0.4 / 0.1), start mesh, wait
until ready; assert sector 3°, three part stats, edge/volume rules; reload keeps mesh
([quickstart.md](quickstart.md) happy path without preview).

### Tests for User Story 1 (write first; must fail) ⚠️

- [x] T019 [P] [US1] Integration tests in `backend/tests/integration/test_mesh_generation.py`:
  `test_req_me_001_003_start_returns_202_generating_within_2s`;
  `test_req_me_002_not_ready_refused`;
  `test_req_me_004_second_start_while_generating_conflict`;
  `test_req_me_060_non_owner_cannot_start`;
  `test_req_me_013_start_refused_when_part_is_not_revolution`;
  `test_req_me_013_start_refused_when_load_is_sideways`;
  `test_req_me_013_start_accepts_load_within_1_degree_of_axis`;
  `test_req_me_016_start_refused_when_analysis_not_ready`;
  `test_req_me_016_start_refused_when_analysis_failed_and_job_resubmitted`;
  `test_req_me_016_start_does_not_queue_second_analysis_job`
- [x] T020 [P] [US1] Integration tests in same file (use `run_jobs`):
  `test_req_me_009_013_014_reference_case_ready_as_3deg_sector`;
  `test_req_me_013_016_reference_case_recognised_as_body_of_revolution`;
  `test_req_me_005_007_021_edges_volume_no_inverted`;
  `test_req_me_006_held_stiff_parts_have_solid_hex_stats` (Housing and Seating of the
  reference case; skip is not a pass);
  `test_req_me_005_section_edges_within_1_25_after_retry`;
  `test_req_me_007_section_outline_nodes_within_0_001_mm`;
  `test_req_me_013_cut_plane_nodes_recorded`;
  `test_req_me_008_parts_share_no_nodes`;
  `test_req_me_011_second_run_same_counts`;
  `test_req_me_030_031_032_part_stats_and_quality_fields`
- [x] T021 [P] [US1] Unit tests in `backend/tests/unit/test_sector.py`:
  `test_req_me_013_sector_when_all_solids_of_revolution_and_loads_along_axis`;
  `test_req_me_013_refuse_when_load_is_sideways`;
  `test_req_me_013_load_within_1_degree_is_along_axis`;
  `test_req_me_013_refuse_when_part_is_not_revolution_or_axis_not_global`;
  `test_req_me_015_refuse_when_section_touches_axis`
- [x] T022 [P] [US1] Unit tests in `backend/tests/unit/test_mesher_hex.py` (fixture section BREP
  or synthetic): trisplit → all hex8; reject wrong element types; record longest section
  edge after the split against 1.25× size (R2, R5)
- [x] T023 [P] [US1] Frontend unit tests in
  `frontend/src/app/features/setups/steps/mesh-step.spec.ts`:
  `REQ-ME-063: generate only when may_change and ready`;
  `REQ-ME-064: polls while generating or while analysis is pending`;
  `REQ-ME-030: shows totals and per-part stats when ready`
- [x] T024 [P] [US1] Logging test in `backend/tests/unit/test_mesh_logging.py` or integration:
  `test_req_me_066_start_success_events_have_setup_account_counts_no_mesh_payload`

### Implementation for User Story 1

- [x] T057 [US1] Before T026: mesh Housing and Seating of the reference case with the
  section-revolve path and record counts and longest edge. Spike 042 sections already show
  that neither touches the axis. Measured with the product mesher (2026-12-28, macOS arm64,
  Netgen 6.2.2608, sector 3°): at 0.4 mm the two steel parts give 900 and 141 hex8, longest
  edge 1.18× and 1.24×, volume within 0.29 % and 0.36 %; at 1.0 mm they give 681 and 30
  hex8, longest edge 1.01× and 1.12×, same volume error. Neither touches the axis.
- [x] T058 [US1] Before T026: confirm the R2 retry and outline projection on the three
  reference sections so REQ-ME-005 and REQ-ME-007 can be promised. Measured as in T057:
  the O-Ring gives 174 hex8 at 0.15 mm (longest edge 1.17×, volume within 0.43 %) and 504
  hex8 at 0.1 mm (1.07×, 0.18 %). All three parts stay within 1.25× and 1 % at these sizes,
  outline nodes are on the outline (below 0.00001 mm). At 0.4 mm and more the O-Ring volume
  is off by 1.16 %, so the generation fails with the reason to use a smaller size.
- [x] T025 [US1] Implement `sector.py`: read stored analysis, 1° load-direction check, allow
  only `sector`, refuse non-revolution, loads more than 1° off the axis, and
  axis-touching sections; make T021 pass
- [x] T026 [US1] Implement `mesher.py`: Netgen section mesh, outline projection, retry
  sizing, revolve one layer of hex8; no free tetrahedra (R2, R6); pin RNG/seed for counts
  (R12); only file importing netgen
- [x] T027 [US1] Implement `mesh_stats.py`: scaled Jacobian quality, thresholds,
  edge-length, volume, and section-outline 0.001 mm checks (REQ-ME-005, 007, 021, 031);
  store cut-plane node sets (REQ-ME-013)
- [x] T028 [US1] Implement `mesh_storage.py` under
  `{STORAGE_DIR}/setups/{setup_id}/mesh/` per data-model.md
- [x] T029 [US1] Implement `mesh_repository.py` + `mesh_service.start_mesh_generation` /
  read path: readiness gate, stored-analysis gate (REQ-ME-016: if a stored analysis job
  is dead, record a failed analysis; if analysis is null or failed and no analysis job
  is active, submit `geometry_revolution_analysis` and refuse), estimate gate
  (REQ-ME-012), revolution / sideways / axis gates (REQ-ME-013, REQ-ME-015), ownership,
  create row + submit job. Do not parse CAD in the request
- [x] T030 [US1] Implement real `mesh_generation` handler in `mesh_job.py`: load BREPs, mesh
  each part as solid, validate including actual element count against the limit
  (REQ-ME-012), write files, commit stats; discard if setup gone / geometry
  replaced; log success/failure (REQ-ME-066)
- [x] T031 [US1] Wire router endpoints `startSetupMesh` / `getSetupMesh` to service; Problem
  Details for 403/404/409/422/503; embed `mesh` on `getSetup`; regenerate OpenAPI +
  `schema.d.ts`
- [x] T032 [US1] Update Mesh step UI in
  `frontend/src/app/features/setups/steps/mesh-step.{ts,html,scss}` and `setup.store.ts`:
  generate button, generating elapsed time, stats table, sector angle, analysis pending
  or failed state (REQ-ME-014, 016, 063, 064);
  make T023 pass
- [ ] T033 [US1] Make T019–T022 and T024 pass; run `ruff`, `mypy`, `lint-imports`,
  `pytest -m "not e2e" -k mesh`

**Checkpoint**: MVP — reference mesh ready with stats via API and Mesh step (no 3D edges yet).

---

## Phase 4: User Story 2 — Look at the mesh in 3D (Priority: P1)

**Goal**: Surface-edge glTF preview; hide/show parts; selection sync; view limit
(REQ-ME-040…044, 065).

**Independent Test**: With reference mesh ready, open mesh view, hide Housing/Seating, select
O-Ring; edges visible.

### Tests for User Story 2 ⚠️

- [x] T034 [P] [US2] Integration:
  `test_req_me_040_044_preview_gltf_when_under_limit`;
  `test_req_me_044_preview_404_when_over_view_limit` in
  `backend/tests/integration/test_mesh_preview.py`
- [x] T035 [P] [US2] Unit tests for edge extraction in
  `backend/tests/unit/test_mesh_preview.py`
- [x] T036 [P] [US2] Frontend tests:
  `REQ-ME-040: mesh view toggle loads preview`;
  `REQ-ME-041: part list selection highlights mesh part`;
  `REQ-ME-042: hide part removes it from view`;
  `REQ-ME-043: out_of_date banner` (fixture state);
  `REQ-ME-044: message when preview_available false` in mesh-step / viewer specs
- [x] T037 [P] [US2] Playwright (+ axe) in `frontend/e2e/` for mesh view keyboard/part list
  alternative (REQ-ME-065) with API stubbed mesh ready

### Implementation for User Story 2

- [x] T038 [US2] Implement `mesh_preview.py`: build edge glTF; set `preview_available` from
  `MESH_VIEW_SURFACE_ELEMENT_LIMIT` (R11); `open_mesh_preview` + router GET
- [x] T039 [US2] Extend three.js viewer (ADR-008) for mesh edges mode and part visibility /
  highlight; wire Mesh step (contracts/ui-screens.md)
- [x] T040 [US2] Make T034–T037 pass

**Checkpoint**: Designer can inspect the reference mesh in 3D.

---

## Phase 5: User Story 3 — Keep the mesh in step with the setup (Priority: P2)

**Goal**: Out-of-date on REQ-ME-050 inputs; ignore REQ-ME-052 inputs; delete; no copy on
duplicate; clear on new geometry (REQ-ME-050…058).

**Independent Test**: Change friction → still ready; change O-Ring size → out of date; delete;
duplicate has no mesh.

### Tests for User Story 3 ⚠️

- [x] T041 [P] [US3] Integration in `backend/tests/integration/test_mesh_staleness.py`:
  `test_req_me_051_mesh_size_change_marks_out_of_date`;
  `test_req_me_052_friction_or_rename_keeps_ready`;
  `test_req_me_050_sideways_load_change_marks_out_of_date`;
  `test_req_me_052_load_direction_within_1_degree_keeps_ready`;
  `test_req_me_053_new_geometry_ready_deletes_mesh`;
  `test_req_me_055_060_owner_deletes_mesh`;
  `test_req_me_056_duplicate_has_no_mesh`;
  `test_req_me_057_input_change_during_generate_finishes_out_of_date`;
  `test_req_me_025_delete_while_generating_conflict`
- [x] T042 [P] [US3] Frontend:
  `REQ-ME-051: shows out_of_date reason`;
  `REQ-ME-055: delete control when may_change`

### Implementation for User Story 3

- [x] T043 [US3] On setup mutations that affect fingerprint, recompute state on read (no
  eager rewrite required); ensure geometry import take-over deletes mesh files/rows
  (REQ-ME-053); setup delete cascades (REQ-ME-054); duplicate skips mesh (REQ-ME-056)
- [x] T044 [US3] Implement `delete_mesh` service + router; UI delete; make T041–T042 pass

**Checkpoint**: Mesh stays trustworthy relative to setup inputs.

---

## Phase 6: User Story 4 — Understand and fix a failed mesh generation (Priority: P2)

**Goal**: Element-limit and revolution/axis refusals; part mesh failure messages; time-limit;
dismiss; keep prior mesh on failure (REQ-ME-012, 013, 015, 020…027).

**Independent Test**: Tiny size → 422 before start naming parts; force a part failure → failed
or note; dismiss clears note.

### Tests for User Story 4 ⚠️

- [x] T045 [P] [US4] Integration:
  `test_req_me_012_element_limit_refused_before_job`;
  `test_req_me_012_actual_element_count_over_limit_fails_generation`;
  `test_req_me_013_015_016_non_revolution_sideways_axis_or_analysis_refused`;
  `test_req_me_020_027_part_failure_keeps_previous_mesh_with_note`;
  `test_req_me_027_first_failure_shows_failed_state`;
  `test_req_me_022_wait_exceeded_fails_with_readable_reason`;
  `test_req_me_024_dismiss_clears_failure`;
  `test_req_me_023_internal_failure_generic_message_details_in_log`
- [x] T046 [P] [US4] Frontend:
  `REQ-ME-027: failure note vs error state`;
  `REQ-ME-024: dismiss control`

### Implementation for User Story 4

- [x] T047 [US4] Surface readable reasons from mesher (thin part / size); map internal errors
  (REQ-ME-023); wait-limit reconciliation like geometry import (REQ-ME-022)
- [x] T048 [US4] Implement `dismiss_mesh_failure`; UI note + dismiss; make T045–T046 pass

**Checkpoint**: Failures are actionable; prior mesh never silently wiped.

---

## Phase 7: Polish & Cross-Cutting Concerns

**Purpose**: Packaging risks, docs, staging evidence, full quickstart.

- [x] T049 [P] Confirm Netgen + `cadquery-ocp` in one Linux x86-64 backend/worker process
  (#101, #128); do not add a separate mesh worker image for this clash unless the check
  fails; record result in `specs/009-mesh-generation/research.md` or plan Risks
- [x] T050 [P] Document wheel-on-x86-64 plus source-on-arm64 packaging, the platform marker,
  and LGPL notice obligations (#99, #128, ADR-013) in deploy/backend docs; do not claim
  emulated amd64 on Apple silicon
- [x] T051 Update `AGENTS.md` Decisions with ADR-013 / ADR-014; note Netgen import rule
  next to OCP (done in this docs PR)
- [ ] T052 [P] E2E Playwright reference-case mesh generation path (or extend
  `frontend/e2e/reference-case.spec.ts`) for US1+US2 smoke (REQ-ME-063)
- [ ] T053 Run [quickstart.md](quickstart.md) on local compose; tick checklist in PR
- [ ] T054 Record staging SC-001: reference mesh ready within 2 minutes on staging VM (2
  vCPU, 8 GB); note duration in this `tasks.md` or staging notes (like spec 005)
- [ ] T059 [P] Update spec 010 so it no longer expects a full 3D tetrahedral mesh from
  spec 009 (User Story 6, REQ-RN-014 to REQ-RN-016). Spec 009 v1 produces only a sector.
- [ ] T055 [P] Leave `specs/003-simulation-input-setup/spec.md` as amended by spec 010
  (REQ-RN-064); no REQ-SI changes
- [ ] T056 Final quality gate: `uv run ruff check . && uv run ruff format . && uv run mypy &&
  uv run lint-imports && uv run pytest --cov` (backend); `npm run check` + e2e (frontend);
  coverage ≥ 70 %

---

## Dependencies & Execution Order

### Phase dependencies

- **Phase 1** → **Phase 2** → user stories
- **US1 (Phase 3)** before US2–US4 for a useful MVP (preview/stale/fail need a mesh)
- **US2** can start after US1 stores part meshes
- **US3** / **US4** can proceed in parallel after US1 if staffed (different files mostly)
- **Phase 7** after desired stories

### User story dependencies

- **US1**: after Phase 2 only
- **US2**: needs US1 mesh files / stats
- **US3**: needs US1 ready mesh; preview optional
- **US4**: needs US1 start/job path

### Parallel opportunities

- T002, T003, T006, T007 in Phase 1
- T008–T010 tests; then T011 vs schema work carefully sequenced
- Within US1: T019–T024 tests in parallel; T025–T028 after tests exist
- US3 and US4 test tasks in parallel after US1

---

## Parallel Example: User Story 1

```text
# Tests together:
T019 integration start/refuse
T020 integration reference mesh
T021 unit sector choice
T022 unit mesher hex
T057 / T058 reference-section checks before T026
T023 frontend mesh-step
T024 logging

# Then: T057/T058, then sector → mesher → stats → storage → service → job → router → UI
```

---

## Implementation Strategy

### MVP (US1 only)

1. Phase 1 + 2  
2. Phase 3 (US1)  
3. Stop: API + Mesh step stats for reference case  
4. Demo / PR slice if desired  

### Incremental

1. MVP  
2. US2 preview  
3. US3 staleness  
4. US4 failures  
5. Phase 7 packaging + staging SC-001  

### Issue split (after this file)

Prefer one GitHub issue per user story (US1–US4) plus a foundation/packaging issue for
Phases 1–2 and T049–T050 (#99/#101), plus T059 for spec 010, all linked to #44.

---

## Notes

- Do not start `/speckit-implement` until a human is happy with this task list (Principle III).
- Optional next: `/speckit-analyze`, then issues per story.
- Spike code under `spikes/042-mesher-idealisation/` is reference only — copy algorithms, not
  partner geometry paths into the product tree.
