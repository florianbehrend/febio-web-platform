---

description: "Task list for spec 010, running a simulation (#45: #103, #104, #105, #106)"
---

# Tasks: Running a Simulation

**Input**: Design documents from `specs/010-simulation-run/` (spec and plan approved in the
review of pull request 135)

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md),
[data-model.md](data-model.md), [contracts/](contracts/), [quickstart.md](quickstart.md)

**Tests**: Required (constitution Principle II). Every test is written and seen failing before
the code it covers. Test names start with their REQ-ID (`test_req_rn_008_...`). Tests that
need FEBio carry the new marker `solver` and run in the solver CI job of spec 008
(REQ-SR-060).

**Organization**: Grouped by the four pull requests of plan.md, "Delivery in pull requests"
(one phase group per issue of #45). Inside each group, tasks carry the user story they serve
(spec.md: US1 to US3 are P1, US4 and US5 are P2, US6 is P3). Paths are relative to the
repository root. `src/` means `backend/src/febio_platform/`, `tests/` means `backend/tests/`,
`fe/` means `frontend/src/app/features/setups/`.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, no dependency on an unfinished task)
- **[Story]**: US1 to US6 from spec.md

## Notes for the reviewers of this task list

Three points refine the approved plan without changing behaviour. They are listed here so the
reviewer of the first pull request can accept or reject them.

1. **Run tables move from PR 3 to PR 2.** The attempt handler of #104 records each attempt's
   outcome in `simulation_run` and `simulation_attempt` (research R5), so those two tables and
   their migration land with #104. `simulation_check`, the start service and the API stay in
   #105.
2. **One more public function on `simulation_setup`: `load_mesh_part(path) -> MeshPart`.**
   Spec 009 keeps the `.meshbin` format internal to `simulation_setup` (spec 009
   data-model.md, "Files on disk"), so `simulation` needs a public reader for the copied mesh.
   Added to [contracts/module-interfaces.md](contracts/module-interfaces.md) in T003.
3. **`solver_adapter/internal/febio.py` becomes the package `internal/febio/`**, as the plan's
   source tree shows (`internal/febio/writer.py` …). The adapter moves unchanged to
   `internal/febio/adapter.py` (T006).

**Dependencies outside this feature**: #103 needs spec 008 (#43, pull request 145) and the
spec 009 backend (pull request 138: mesh storage, revolution axis, `cut_plane_nodes`) on
`main`. The migration of T037 takes the next free number after spec 009's migrations.

---

# PR 1 — #103: generate the solver input from a setup and its mesh

## Phase 1: Setup (module skeleton, settings, contract amendments)

**Purpose**: The `simulation` module exists and is fenced in; the configuration and the
adapter contract are amended (plan, "Complexity Tracking").

- [x] T001 Create the module `src/simulation/` per AGENTS.md "Adding a module": `__init__.py` with a docstring (purpose: runs of a setup; public API: `register_job_types`, `router`, `remove_orphan_run_files`, `recover_lost_attempts`, filled in later PRs), an empty `internal/__init__.py`, and `schemas.py`.
- [x] T002 In `backend/pyproject.toml`: change the layers contract to `app` → `results` → `simulation` → `simulation_setup : projects` → `jobs : solver_adapter : geometry : materials` → `identity` → `core` (contracts/module-interfaces.md, "Module map"); add the forbidden contract `febio_platform.simulation.internal is private to simulation`; add `simulation` to every independence/forbidden contract that lists `febio_platform.results`; add the pytest marker `solver: needs FEBio in the solver image`. Add `simulation` to `MODULES` in `tests/architecture/test_module_layout.py` and run `uv run lint-imports`.
- [x] T003 [P] Documentation: AGENTS.md "Module rules" (`simulation` may use `simulation_setup`, `geometry`, `jobs` and `solver_adapter`, public surface only) and "Repository layout" (add `simulation/`); add `load_mesh_part` to the `simulation_setup` table in `specs/010-simulation-run/contracts/module-interfaces.md`.
- [x] T004 [P] Amend the solver adapter contract (REQ-BF-054, research R2) in `specs/001-backend-foundation/contracts/solver-adapter.md` and note it in `specs/008-febio-solver-runtime/contracts/solver-adapter.md`: new protocol method `write_model(model: ModelDescription, model_dir: Path) -> None`, new field `SolverResult.max_penetration_mm: float | None = None`.
- [x] T005 [P] Write failing test `tests/unit/test_config.py::test_req_rn_059_simulation_settings` (defaults 3600, 21600, 120, `False`; values ≤ 0 rejected), then add `simulation_sector_max_runtime_seconds`, `simulation_full3d_max_runtime_seconds`, `simulation_check_max_runtime_seconds`, `simulation_full3d_enabled` to `src/core/config.py`, `.env.example` and `specs/001-backend-foundation/contracts/configuration-and-logs.md` (contracts/configuration-and-logs.md of this feature).
- [x] T006 Move `src/solver_adapter/internal/febio.py` to `src/solver_adapter/internal/febio/adapter.py` with `internal/febio/__init__.py` re-exporting `FebioSolverAdapter`, `check_solver`, `smoke_model_path`; fix the package-data path of `smoke.feb`. No behaviour change: `uv run pytest` and `uv run pytest -m e2e -k req_sr` stay green.

**Checkpoint**: `lint-imports`, `mypy` and the existing tests pass; the module is empty.

---

## Phase 2: Foundational (model description and run settings)

**Purpose**: The solver-neutral types every later task builds on (research R2, R9a, R10).

**⚠️ CRITICAL**: No US1 implementation before this phase is done.

- [x] T007 [P] Write failing tests `tests/unit/solver_adapter/test_model_description.py`: `test_req_rn_011_model_description_is_frozen_and_ordered` (frozen dataclasses; node and element sequences keep their order; equal inputs compare equal), `test_req_rn_066_output_requests_default` (the default output request lists node displacement, element stress, contact gap, contact pressure, rigid body reaction force per rigid part with a fixation or movement, simulation time).
- [x] T008 Create `src/solver_adapter/schemas.py` with the frozen `ModelDescription` (research R2, R9a): `DeformablePart` (part id, nodes `(x, y, z)` mm, elements with type `hex8 | penta6 | tet4 | tet10`, material in the stored form of spec 003), `RigidPart` (part id, surface nodes, quad facets, centre of mass, material density), `SymmetryPlane` (part id, node ids, normal), `Fixation`, `PrescribedMovement` (rigid part id, vector mm, load curve), `Force`, `Contact` (surface pair, friction load curve, penalty, two-pass flag, segment-type hint), `LoadCurve` (points), `Step` (name, duration, initial and largest time step, cutback rule), `SolverSettings` (analysis type, full Newton, displacement tolerance, energy tolerance, minimum residual), `OutputRequests`. Re-export from `src/solver_adapter/__init__.py`.
- [x] T009 Add `write_model` to the `SolverAdapter` protocol and `max_penetration_mm: float | None = None` to `SolverResult` in `src/solver_adapter/__init__.py`; `StubSolverAdapter.write_model` in `src/solver_adapter/internal/stub.py` writes `model.json` (canonical JSON of the description) so handler tests can inspect it. Test `tests/unit/test_stub_adapter.py::test_req_rn_001_stub_writes_model`.
- [x] T010 [P] Write failing tests `tests/unit/simulation/test_settings.py`: `test_req_rn_010_default_settings` (every value of research R10: static, full Newton, displacement tolerance 0.001, energy tolerance 0.01, minimum residual 1e-6 N, halving cutbacks, largest step 0.05 mm travel, sliding-elastic penalty 500 single pass, profile segments ≤ 0.05 mm, friction ramp from 0.01), `test_req_rn_041_sharp_corner_settings` (corner radius 0.1 mm, segments ≤ 0.03 mm, penalty 100, two-pass), `test_req_rn_044_user_limits` (`corner_radius_mm` 0 to 0.5, `contact_penalty` 10 to 1000, `max_step_mm` 0.005 to 0.1; out of range → error naming the limit; user settings keep the sharp-corner values for every other field).
- [x] T011 Implement `RunSettings` (frozen Pydantic, canonical JSON) and `SettingsOrigin` (`default | sharp_corner | user`) in `src/simulation/schemas.py`, and `DEFAULT_SETTINGS`, `SHARP_CORNER_SETTINGS`, `user_settings(base, corner_radius_mm, contact_penalty, max_step_mm)` in `src/simulation/internal/settings.py`.

**Checkpoint**: types and settings exist and are tested; nothing writes a `.feb` yet.

---

## Phase 3: User Story 1 — generate the solver input (Priority: P1) 🎯 MVP

**Goal**: A ready setup with a ready mesh becomes a complete, deterministic solver input.

**Independent Test**: Generate the input for the reference case and check, without running the
solver, every part and material, the rigid parts, an interference of 0.120 mm ± 0.005 mm, the
contacts, the 4.0 mm movement and the default settings (spec US1).

### Tests for User Story 1 (write first, see them fail)

- [x] T012 [P] [US1] `tests/unit/test_cad_kernel.py` (generated reference assembly of `tests/fixtures/geometry/`): `test_req_rn_008_section_outlines` (one closed `(r, z)` polyline per solid, deflection 0.002 mm, area within 1 % of the stored `section_area_mm2` of spec 009), `test_req_rn_008_radial_interference_reference` (O-ring vs Seating → 0.120 mm ± 0.005 mm; two parts that do not overlap → `None`), `test_req_rn_009_axial_play` (gap from the O-ring to the flank in the movement direction, positive).
- [x] T013 [P] [US1] `tests/unit/simulation_setup/test_snapshot.py`: `test_req_rn_030_snapshot_resolves_material_values` (values, not ids; editing the material afterwards does not change the snapshot), `test_req_rn_030_snapshot_canonical_json` (same setup → same bytes), `test_req_rn_030_copy_mesh` (files copied unchanged into `dest`, `MeshInfo` with kind, sector angle, axis, cut-plane nodes, per-part file and element types, mesh fingerprint; `MeshNotReady` for a missing, generating, failed or out-of-date mesh), `test_load_mesh_part_round_trip`.
- [x] T014 [P] [US1] `tests/unit/simulation/test_roles.py`: `test_req_rn_003_held_stiff_parts_are_rigid`, `test_req_rn_004_no_deformable_part_refused` (error code `no_deformable_part`, reason "at least one part must be deformable"), `test_req_rn_007_contacts_only_for_setup_pairs`, `test_req_rn_012_deformable_contact_marked` (contact kept; mark `deformable_contact` with text "not validated: contact between two deformable parts"), roles of spec Assumptions (seat = rigid part overlapping a seal; moving part = part with a prescribed movement; several of each allowed).
- [x] T015 [P] [US1] `tests/unit/simulation/test_corners.py`, ported cases from `spikes/042-mesher-idealisation/build_feb.py`: `test_req_rn_013_reachable_corner_rule` (corner below 160° between profile segments and within reach of a deformable part along the movement → reported with part id, `r`, `z`, angle; the same corner out of reach → not reported; result independent of input order), `test_req_rn_041_round_corners` (radius 0.1 mm rounds only sharp corners), `test_req_rn_041_subdivide` (no segment longer than the limit).
- [x] T016 [P] [US1] `tests/unit/simulation/test_model_builder.py` on a small synthetic 3° sector (two hex8 rings and two rigid outlines, no CAD): `test_req_rn_005_symmetry_on_both_cut_planes` and `force_scale == 120`, `test_req_rn_006_movement_exact_vector_in_step_2`, `test_req_rn_006_force_applied_to_part`, `test_req_rn_008_rigid_starts_moved_inward` (by interference + 0.02 mm, back to the true position at the end of the first half of step 1), `test_req_rn_009_two_steps_and_seating` (step 1 seats the seal onto the flank found by `axial_play`, friction ≤ 0.01 in step 1, friction reaches the setup value before the moving part reaches the seal), `test_req_rn_010_settings_recorded`, `test_req_rn_011_identical_twice`, `test_req_rn_014_full3d_without_symmetry_or_interference` (marks `full3d`, plus `tetrahedra` with its text when the mesh has tetrahedra), `test_req_rn_041_sharp_corner_settings_change_outlines_and_contact` (automatic changes list names "corners rounded by 0.1 mm, softer contact"), `test_req_rn_066_metadata` (force scale, units mm/N/MPa/s, simulation time at which step 2 begins, total travel; travel 0 throughout step 1).
- [x] T017 [P] [US1] `tests/unit/solver_adapter/test_febio_materials.py`: `test_req_rn_002_conversion` per model (linear elastic E, ν; Neo-Hooke from C10 and K; Mooney-Rivlin from C10, C01, K; Yeoh from C1..C3 and K; density always), with FEBio's material names and parameter names from spec 003 research R11.
- [x] T018 [P] [US1] `tests/unit/solver_adapter/test_febio_writer.py`: `test_req_rn_011_feb_identical_twice` (byte-identical files), `test_req_rn_066_feb_output_section` (plot variables `displacement`, `stress`, `contact gap`, `contact pressure`; log-file rigid body data `Fx;Fy;Fz` for each rigid part with a fixation or movement), `test_feb_is_valid_xml_for_febio_4` (root `febio_spec version="4.0"`, sections in FEBio's order), using a description built by hand.
- [x] T019 [US1] `tests/integration/solver_adapter/test_material_checks.py` (markers `integration`, `solver`, research R11): `test_req_rn_002_single_element_<model>` for the four models — one hex8 stretched uniaxially to 10 %, written with `write_model` and solved with `FebioSolverAdapter` at a fixed thread count; nominal stress within 1 % of the analytical response.
- [x] T020 [US1] `tests/integration/test_simulation_input.py::test_req_rn_001_reference_case_input` (reference case of spec 003 through the API with `tests/integration/reference_helpers.py`, meshed with spec 009 at 3°): O-ring deformable with the Yeoh values in FEBio's units; Housing and Seating rigid; symmetry on both cut planes; interference 0.120 mm ± 0.005 mm; friction 0.01 and 0.05 cases of spec US1 scenario 3; 4.0 mm movement; default settings; no partner file used (Workflow rule 8). Also `test_req_rn_004_all_held_stiff_refused` through `build_model`.

### Implementation for User Story 1

- [x] T021 [P] [US1] Port `section`, `outline`, `half_plane`, `moved`, `clearance`, `separate`, `touch` from `spikes/042-mesher-idealisation/idealise.py` into `src/geometry/internal/cad_kernel.py` (typed, no prints, structlog only), and expose `section_outlines(geometry_id, axis)`, `radial_interference(geometry_id, body_a, body_b, axis)` (bisection to 0.001 mm) and `axial_play(geometry_id, body_a, body_b, axis, direction)` in `src/geometry/__init__.py`, with `Outline` and `Axis` in `src/geometry/schemas.py`. Callable only from job handlers (docstring).
- [x] T022 [P] [US1] `SetupSnapshot`, `MeshInfo`, `MeshPart` (frozen Pydantic) in `src/simulation_setup/schemas.py`; `snapshot_setup`, `copy_mesh`, `load_mesh_part`, `MeshNotReady` in `src/simulation_setup/internal/snapshot.py`, exported from `src/simulation_setup/__init__.py`. `copy_mesh` reads the stored mesh state of spec 009 and raises `MeshNotReady` with the state name.
- [x] T023 [P] [US1] `src/simulation/internal/roles.py`: rigid/deformable split, seats, moving parts, contact list, the `no_deformable_part` error and the `deformable_contact` mark.
- [x] T024 [P] [US1] `src/simulation/internal/corners.py`: `reachable_corners`, `round_corners`, `subdivide`, `near_runs`, ported from `spikes/042-mesher-idealisation/build_feb.py` with the 160° rule of research R4 as a named constant.
- [x] T025 [US1] `src/simulation/internal/model_builder.py`: `build_model(snapshot, mesh_info, mesh_parts, outlines, interferences, plays, settings) -> BuiltModel` (the `ModelDescription` plus `marks`, `automatic_changes`, `force_scale`, `step2_start_time`, `total_travel_mm`, model size of REQ-RN-062). Rigid surfaces from outlines revolved over the sector angle (`shells` of the spike), symmetry from `cut_plane_nodes`, interference offset and seating step, friction load curves, settings mapped to `SolverSettings` and contact options. Pure function: no database, no files, no OCP.
- [x] T026 [P] [US1] `src/solver_adapter/internal/febio/materials.py`: stored form of spec 003 → FEBio material element (research R11).
- [x] T027 [US1] `src/solver_adapter/internal/febio/writer.py`: `ModelDescription` → `model.feb` with `xml.etree.ElementTree` (research R14), ported from `build_feb.py` (nodes, elements, rigid shells, symmetry as fixed normal displacement, rigid body constraints, sliding-elastic contacts, load curves, two steps, output section of REQ-RN-066); deterministic attribute and element order. `FebioSolverAdapter.write_model` calls it; `prepare()` finds the written file.
- [x] T028 [US1] Run T012 to T020 green, including `uv run pytest -m "integration and solver" -k req_rn_002`; record the reference-case input summary (nodes, elements, interference found) in this file under "Reference results".

**Checkpoint (PR 1 done)**: the reference-case input is generated and checked; material
meanings are verified against FEBio; nothing runs yet. PR description lists REQ-RN-001 to
REQ-RN-014, REQ-RN-041, REQ-RN-044 (limits only), REQ-RN-059, REQ-RN-066, REQ-RN-067 (text
only, used in PR 4).

**Notes from PR 1 (#103)**, where the implementation refines the tasks above without
changing behaviour:

1. Spec 009 stores a part mesh as `{part_id}.mesh.json` (not `.meshbin`); `copy_mesh` copies
   these files and `load_mesh_part` reads them.
2. T013: `snapshot_setup` and `copy_mesh` need the database, so their tests are in
   `tests/integration/test_simulation_snapshot.py`; `test_req_rn_030_load_mesh_part_round_trip`
   stays a unit test.
3. T012, T020: spec 003's generated `assembly.step` matches only the bounding boxes, and its
   O-ring overlaps nothing. `tests/fixtures/geometry/generate.py` adds `groove_assembly.step`:
   overall sizes of the provided assembly, an O-ring that overlaps its seating by 0.120 mm, a
   flank 0.25 mm below and a housing with a 15° lead-in; `groove_sharp_assembly.step` has no
   lead-in, so its bore corner is reachable. The provided assembly itself is checked by
   `test_req_rn_001_provided_reference_input`, skipped where the file is not available.
4. T025: `build_model` takes one `GeometryMeasurements` (outlines, interferences, plays and
   approaches) that `measure_geometry` fills in the job. The approach (how far a moving part
   travels before it touches a seal) fixes where the friction ramp ends: at half the
   approach, at most 30 % and at least 2 % of the second step (REQ-RN-009).
5. T021: `axial_play` also takes `radial_offset_mm`, the seal stretched by its interference
   (spike 2); `radial_interference` is signed (positive: the rigid part clears towards the
   axis, negative: away from it).
6. T024: rigid outlines are rounded, subdivided, then cut to the reach of the seals. The spike
   cut first, which loses a long straight edge whose end points are out of reach. The
   reachable-corner rule applies to the corners of moving parts, as in the spike, and adds no
   tolerance.
7. T005: the two run time limits are capped by `JOB_MAX_RUNTIME_LIMIT_SECONDS`
   (`Settings.simulation_runtime_limit`, research R12) rather than refused at start, so an
   operator who lowers the job ceiling need not lower them too.
8. T019: the material checks are in `tests/integration/solver_adapter/` and run inside the
   solver image with `backend/tests/solver/run_in_solver_image.sh`, a new step of the e2e CI
   job. Linear elastic is checked at 0.1 % strain, because FEBio treats it as Saint
   Venant–Kirchhoff at large strains.
9. T027: the writer renumbers each deformable part's nodes in reverse Cuthill-McKee order.
   FEBio is built without MKL and solves with Skyline, whose work grows with the matrix
   profile; spec 009 lists all nodes of one cut plane before those of the other. Without the
   renumbering the reference case had 4.8 times the non-zeros and did not finish in 50
   minutes; with it, it finishes in 2 to 5 minutes.
10. T027: the plot file is written for every converged time step (REQ-RN-066). The spike's
   axial springs, which hold a seal without changing its force, are part of the model
   description (`GroundedSprings`).
11. T024, human review of #157: REQ-RN-017 is new. A sector model refuses a movement or a
   force across the axis (`movement_across_axis`, `force_across_axis`) instead of writing it.
   Before, a radial or tangential movement was written without a mark, and a moving seat
   with interference ended in a `SolverError`.
12. Issue #163, after the review of #157: REQ-RN-018 is new. A force in a direction in which
   its part is held (a prescribed movement, or a fixation in that direction) is refused with
   `force_without_effect`. Before, it was written to the input and FEBio ignored it. After
   the review of #167: a part left out of the model is skipped, the check runs before the one
   of REQ-RN-017, and both reasons use the part's unique name (`Housing_1`).

---

# PR 2 — #104: run the input through the solver and keep its output

## Phase 4: User Story 2 — run and keep the output (Priority: P1)

**Goal**: One attempt is solved in the solver worker with progress as travel; its output files,
log excerpt and metadata are kept with the run.

**Independent Test**: Run the reference case for friction 0.01 in a solver worker; it reaches
4.0 mm, its files are kept with the run, and its peak force is within 5 % of 3.893 N.

### Tests for User Story 2 (write first, see them fail)

- [x] T029 [P] [US2] `tests/integration/test_migrations.py::test_req_rn_031_simulation_tables`: upgrade creates `simulation_run` and `simulation_attempt` with the columns, nullability and checks of data-model.md (`model_kind` in `sector | full3d`; `settings_origin` in `default | sharp_corner | user`; `kind` in `first | retry | repeat`; `outcome` in `normal | ended_early | solver_stalled | timeout | solver_killed | worker_lost | cancelled | prepare_failed` or null; unique (`run_id`, `number`); `setup_id` ON DELETE CASCADE; `rerun_of` ON DELETE SET NULL); downgrade removes them.
- [x] T030 [P] [US2] `tests/unit/simulation/test_progress.py`: `test_req_rn_053_travel_from_sim_time` (research R8: 0 during step 1, linear in step 2, clamped to the total), `test_req_rn_053_force_only_share_of_time`.
- [x] T031 [P] [US2] Record a real FEBio output fixture: run a two-part contact model (synthetic, no partner geometry) in the solver image and save its log and plot output under `tests/fixtures/febio/contact/`; note the FEBio version.
- [x] T032 [P] [US2] `tests/unit/solver_adapter/test_febio_output.py`: `test_req_rn_063_max_penetration_from_contact_gap` (largest gap of the fixture, positive where the seal penetrates, mm; `None` when no contact data), `test_req_rn_062_time_steps_counted`.
- [x] T033 [P] [US2] `tests/unit/simulation/test_state.py`: `test_req_rn_031_derived_state` — one case per row of data-model.md "Derived run state", plus: normal termination before the full travel counts as a failure; a `repeat` keeps the state of the attempt it repeats; time limit → `outcome = timeout` with reason "time limit reached".
- [x] T034 [US2] `tests/integration/simulation/test_attempt_job.py` (stub adapter, run rows created with the repository): `test_req_rn_032_outputs_kept` (output files under `runs/{run_id}/attempt-1/output/`, log excerpt ≤ 100 lines, travel, run time, metadata), `test_req_rn_062_model_size_and_file_size_recorded`, `test_req_rn_053_progress_recorded_every_5_s`, `test_req_rn_034_cancel_stops_solver` (cancel requested during the run → adapter `stop(CANCELLED)` within 5 s, outcome `cancelled`), `test_req_rn_035_setup_deleted_stops_solver`, `test_req_rn_001_prepare_failed` (a build error → outcome `prepare_failed`, run `failed`), `test_req_rn_058_attempt_log_events` (`run_attempt_started`, `run_attempt_ended` with the fields of contracts/configuration-and-logs.md and no geometry, mesh or input content).
- [ ] T035 [US2] `tests/integration/simulation/test_req_rn_reference_case.py` (markers `integration`, `solver`; in process through the `simulation_attempt` job until the start API of #105 exists, then also as `e2e`; run in the backend image, which has FEBio; skipped without FEBio or the provided model; fixed solver thread count, spec "Reference Case"). Written; stays open until it has passed once with FEBio and the provided model: friction 0.01 and 0.05 reach 4.0 mm with normal termination; interference 0.120 mm ± 0.005 mm; peak force (rigid body reaction of the moving part × `force_scale`, read in the test, REQ-RN-061) within 5 % of 3.893 N and 5.177 N; `max_penetration_mm` recorded; run marked validated (REQ-RN-065).

### Implementation for User Story 2

- [x] T036 [P] [US2] `src/simulation/internal/models.py`: `SimulationRun` and `SimulationAttempt` with every field of data-model.md, the indexes on (`setup_id`, `fingerprint`) and (`setup_id`, `started_at desc`), no unique index on the fingerprint.
- [x] T037 [US2] Migration `backend/migrations/versions/00NN_simulation_runs.py` (next free number after spec 009) for T036.
- [x] T038 [P] [US2] `src/simulation/internal/repository.py` (create run and attempt, record outcome, read run with attempts and their jobs) and `src/simulation/internal/storage.py` (`run_dir`, `attempt_dirs`, file sizes; layout of data-model.md "Files on disk").
- [x] T039 [P] [US2] `src/simulation/internal/state.py`: derived run state and reasons in plain words (research R7, REQ-RN-047), the `incomplete` mark text (highest force is not a peak mounting force), `validated` (REQ-RN-065), `can_change_settings` (data-model.md "Validation rules").
- [x] T040 [P] [US2] `src/solver_adapter/internal/febio/output.py`: contact gap → `max_penetration_mm`, time steps; `collect_results()` fills `SolverResult.max_penetration_mm`.
- [x] T041 [US2] `src/simulation/internal/attempt_job.py`: `SimulationAttemptParams(run_id, attempt)`; handler per contracts/module-interfaces.md "Job types": load snapshot and mesh copy → `build_model` (record `force_scale` and `step2_start_time` on the attempt) → `write_model` into `attempt-N/model/` (record its `reaction_files`) → `prepare` → `started` → poll `progress` every 5 s (record travel, check run exists and not cancelled, else `stop`) → `collect_results` → record outcome, files and metadata → return. `SolverStalled` is recorded, then re-raised so the job fails with `solver_stalled` (REQ-SR-037). The handler never changes job status.
- [x] T042 [US2] `register_job_types()` in `src/simulation/__init__.py`: `simulation_attempt` on the solver queue (REQ-SR-025) with ceiling `simulation_full3d_max_runtime_seconds`; call it from the solver worker's composition root in `src/app/worker.py`.

**Checkpoint**: an attempt runs end to end in the solver worker; the reference case is within
5 %.

---

## Phase 5: User Story 4, automatic part — retry once with the sharp-corner settings (Priority: P2)

**Goal**: A first attempt with default settings that ends early is retried once with the
sharp-corner settings.

**Independent Test**: The second example model (#117), run with default settings, stops,
retries automatically and ends "finished" with the mark "settings changed, not validated"
(SC-004, retry path; the corner-warning path is T045a in PR 3).

- [x] T043 [P] [US4] `tests/integration/simulation/test_retry.py` (stub adapter): `test_req_rn_040_retry_after_ended_early`, `test_req_rn_040_retry_after_stall`, `test_req_rn_040_no_retry_after_timeout_killed_cancelled_worker_lost_prepare_failed`, `test_req_rn_040_no_retry_when_first_used_sharp_corner_settings` (edge case: choices offered at once), `test_req_rn_042_retry_marks_and_changes` (all four automatic changes named: corners rounded by 0.1 mm, finer rigid profiles, two-pass contact, softer contact; mark `settings_changed`; penetration recorded), `test_req_rn_043_incomplete_after_failed_retry` (travel, reason, log excerpt), `test_req_rn_047_incomplete_reason_codes`, `test_cancel_during_retry_is_cancelled` (edge case), `test_req_rn_058_retry_submitted_logged` (fields of contracts/configuration-and-logs.md).
- [x] T044 [US4] In `src/simulation/internal/attempt_job.py`: when REQ-RN-040 applies, create attempt 2 (`kind = retry`, `SHARP_CORNER_SETTINGS`) and submit its job before returning or failing; log `run_retry_submitted`.
- [x] T044a [US4] REQ-RN-042 now names all four changes: first change the expected text in `tests/unit/simulation/test_model_builder.py::test_req_rn_041_sharp_corner_settings_change_outlines_and_contact` to "corners rounded by 0.1 mm, finer rigid profiles, two-pass contact, softer contact" and see it fail, then change `SHARP_CORNER_CHANGE` in `src/simulation/internal/model_builder.py`.
- [ ] T045 [US4] `tests/integration/simulation/test_req_rn_second_model.py` (markers `integration`, `solver`, in process like T035 until #105; skipped when the local, git-ignored second example model `circular_model.stp` is absent or FEBio is not installed, Workflow rule 8; the forces are written with `record_property`). Written; stays open until it has passed once and its results are recorded: `test_req_rn_040_second_model_retry_finishes` (run created with `DEFAULT_SETTINGS` through the repository, without the check: attempt 1 ends early, attempt 2 `retry` finishes; SC-004, retry path). Record the forces, largest penetration and attempts under "Reference results" (forces only, no geometry).

**Review follow-ups (PR 2)**

- [x] T045b [US2] REQ-RN-038, REQ-RN-032: first `test_req_rn_038_solver_limit_leaves_time_to_keep_output` (the adapter gets the job's limit less the time used and 60 s) and `test_req_rn_038_job_time_limit_keeps_output_and_ends_run` (the job's soft limit raised at 75 %: output kept, `run.ended_at` set, outcome `timeout`) in `tests/integration/simulation/test_attempt_job.py`; then `FINISH_MARGIN_SECONDS` in `attempt_job._options`.
- [x] T045c [US2] REQ-RN-039: first `test_req_rn_039_platform_error_during_solve` (an `OSError` in `on_poll` at 75 %: outcome `platform_error`, output kept, run incomplete and ended, settings can be changed, no retry), then a handler path that collects, records `platform_error` and raises again; migration `0018_attempt_platform_error.py` adds the code to `ck_simulation_attempt_outcome`.
- [x] T045d [US4] REQ-RN-047: first `test_req_rn_047_incomplete_mark_describes_last_attempt` (attempt 1 ends early further than the retry: the mark names the retry's travel and reason), then `read_run` takes the last attempt's travel.
- [x] T045e [US3] REQ-RN-034: first `test_req_rn_034_cancel_after_normal_end_is_finished` (unit, `derive_state`), then `derive_state`.
- [x] T045f [US2] ADR-013: `geometry.load_cad_kernel()` called by the mesher before it imports Netgen, so OCP's Open CASCADE always loads first; `test_req_me_013_netgen_after_cad_kernel_keeps_cad_files_readable` (fresh process). `solver_helpers.py` takes `YEOH` from `reference_helpers.py`, not from a test module.

**Checkpoint (PR 2 done)**: PR description lists REQ-RN-031, REQ-RN-032, REQ-RN-034 (handler
side), REQ-RN-035 (handler side), REQ-RN-040 to REQ-RN-043, REQ-RN-047, REQ-RN-053 (data),
REQ-RN-058 (attempt events), REQ-RN-062, REQ-RN-063, REQ-RN-065, and the reference results.

---

# PR 3 — #105: simulation job and API (start, state, cancel, snapshot)

## Phase 6: User Story 3 — start, cancel and keep runs (Priority: P1)

**Goal**: Runs are started, listed, cancelled and deleted through `/api/v1`, each with its own
snapshot.

**Independent Test**: Through the API, start a run, change the friction, start a second run,
cancel the first, and check that each keeps its inputs and state (spec US3).

### Tests for User Story 3 (write first, see them fail)

- [ ] T046 [P] [US3] `tests/integration/test_migrations.py::test_req_rn_013_simulation_check_table` (`setup_id` PK and FK CASCADE, `snapshot_fingerprint` char(64), `result` jsonb nullable).
- [ ] T047 [P] [US3] `tests/unit/simulation/test_fingerprint.py`: `test_req_rn_024_fingerprint_includes_settings`, `test_req_rn_033_snapshot_fingerprint_excludes_settings`, stable across runs of the interpreter.
- [ ] T047a [P] [US3] `tests/unit/simulation/test_corners.py::test_req_rn_013_reach_margin` (a corner 0.01 mm inside the seal's band → not reported; 0.03 mm inside → reported; research R4) and `tests/integration/simulation/test_run_check.py::test_req_rn_013_provided_reference_has_no_corner` (skipped where the provided assembly is absent, Workflow rule 8); then add `REACH_MARGIN_MM = 0.02` to `src/simulation/internal/corners.py`.
- [ ] T048 [P] [US3] `tests/integration/simulation/test_run_check.py`: `test_req_rn_013_check_runs_as_job` (no CAD read in the request), `test_req_rn_021_sharp_corner_reported`, `test_req_rn_022_readiness_warnings_listed`, `test_req_rn_004_check_refuses_no_deformable_part`, `test_req_rn_016_full3d_refused_when_off` (no full 3D warning), `test_req_rn_023_full3d_warning_names_limit` (setting on), `test_req_rn_015_full3d_overlap_refused`, `test_req_rn_058_check_log_events`.
- [ ] T049 [P] [US3] `tests/integration/simulation/test_runs_api.py`: `test_req_rn_025_start_confirmed_within_2_s_waiting`, `test_req_rn_020_refusals_with_reason_and_link` (setup not ready, no mesh, generating, failed, out of date), `test_req_rn_027_start_needs_current_check_and_confirmed`, `test_req_rn_021_first_attempt_uses_sharp_corner_settings`, `test_req_rn_024_duplicate_refused_names_run` (waiting, running, retrying, finished block; failed, incomplete, cancelled do not), `test_req_rn_026_several_runs_per_setup`, `test_req_rn_030_run_keeps_snapshot_after_setup_change`, `test_req_rn_033_changed_since`, `test_req_rn_034_cancel_waiting_and_running`, `test_req_rn_036_delete_inactive_only`, `test_req_rn_035_setup_delete_removes_runs_and_files`, `test_req_rn_060_files_listed_and_downloaded_through_run`, `test_req_rn_058_run_log_events` (`run_started`, `run_refused`, `run_cancelled`, `run_deleted`).
- [ ] T050 [P] [US3] `tests/integration/test_concurrent_changes.py::test_req_rn_037_two_starts_one_run` (same snapshot at the same moment: one run, one duplicate refusal).
- [ ] T051 [P] [US3] Ownership: add start, check, cancel, delete and rerun to `tests/ownership_requests.py` (REQ-RN-051, REQ-OW-061); `tests/integration/simulation/test_run_ownership.py::test_req_rn_050_non_owner_refused_but_can_read`.
- [ ] T045a [US4] In `tests/e2e/test_req_rn_second_model.py` (markers `e2e`, `solver`, skipped as T045): `test_req_rn_021_second_model_warned_and_finishes` (the check reports the housing corner; the started run's attempt 1 uses `SHARP_CORNER_SETTINGS`, finishes, no retry; SC-004, corner-warning path). Needs T055 and T056.
- [ ] T052 [P] [US3] `tests/integration/simulation/test_recover_lost.py`: `test_req_rn_048_worker_lost_repeated_once` (same settings, not counted as the retry, `run_attempt_repeated` logged), `test_req_rn_048_second_loss_ends_run_with_reason`.

### Implementation for User Story 3

- [ ] T053 [US3] `SimulationCheck` in `src/simulation/internal/models.py` and migration `backend/migrations/versions/00NN_simulation_check.py`.
- [ ] T054 [P] [US3] `src/simulation/internal/fingerprint.py`: SHA-256 of the canonical JSON of snapshot + mesh fingerprint (+ settings for the run fingerprint) (research R6).
- [ ] T055 [US3] `src/simulation/internal/check_job.py`: `simulation_check` on the general queue (limit `simulation_check_max_runtime_seconds`): snapshot → outlines → corners, overlaps, kind, readiness warnings, refusal → store with the fingerprint (data-model.md `result` shape).
- [ ] T056 [US3] `src/simulation/internal/service.py`: `start_check`, `start_run`, `cancel_run`, `delete_run`, `rerun` — each locks the setup row and checks the owner first (`lock_setup_for_change`, `actor=`), refuses with `ProblemError` (RFC 9457) and the reasons of REQ-RN-004, -015, -016, -020, -024, -027; creates the run folder, `snapshot.json` and the mesh copy; submits attempt 1 with `max_runtime_seconds` from the sector or full 3D setting (REQ-RN-038).
- [ ] T057 [US3] `src/simulation/schemas.py` (request and response models of contracts/openapi.yaml: `RunCheck`, `StartRunRequest` with `confirmed`, `Run`, `RunList`, `RunFile`, `RerunRequest`) and `src/simulation/router.py` (every operation of contracts/openapi.yaml under `/api/v1/setups/{setupId}`); add it in `src/app/main.py` with `identity.include_protected`; `def` endpoints (synchronous database access).
- [ ] T058 [US3] `recover_lost_attempts()` and `remove_orphan_run_files()` in `src/simulation/__init__.py`; schedule both from the scheduler's composition root in `src/app/worker.py` (every 60 s and with the existing orphan clean-up).
- [ ] T059 [US3] Regenerate `backend/openapi.json` (`uv run python -m febio_platform.app.export_openapi > openapi.json`) and check it against `specs/010-simulation-run/contracts/openapi.yaml` (REQ-RN-056).

## Phase 7: User Story 4 (rerun) and User Story 6 (full 3D) — interface part

- [ ] T060 [P] [US4] `tests/integration/simulation/test_rerun.py`: `test_req_rn_044_three_fields_prefilled_and_limited` (`can_change_settings` and the last attempt's values in `getRun`), `test_req_rn_045_rerun_linked_without_retry` (mark `settings_changed_by_user` with the values), `test_req_rn_046_still_offered_later`, `test_req_rn_043_not_offered_after_prepare_failed`.
- [ ] T061 [US4] `rerun` in `src/simulation/internal/service.py` and the `rerunWithSettings` route.
- [ ] T062 [P] [US6] `tests/integration/simulation/test_full3d_runs.py` (setting on, synthetic non-revolved parts without overlap): `test_req_rn_014_full3d_marks`, `test_req_rn_038_full3d_limit_used`.

**Checkpoint (PR 3 done)**: every operation of the API works with the stub adapter and one
end-to-end run with FEBio. PR description lists REQ-RN-013, REQ-RN-015, REQ-RN-016, REQ-RN-020
to REQ-RN-027, REQ-RN-030, REQ-RN-033 to REQ-RN-038, REQ-RN-044 to REQ-RN-046, REQ-RN-048,
REQ-RN-050, REQ-RN-051, REQ-RN-056, REQ-RN-058, REQ-RN-060.

---

# PR 4 — #106: start a run and follow it in the workspace

## Phase 8: User Story 5 — the Run step (Priority: P2), with the screens of US4 and US6

**Goal**: Designers start, follow, cancel, delete and rerun runs in the setup workspace.

**Independent Test**: In the browser, start a run of the reference case, leave, return, see it
reach "finished"; check the run list and axe (spec US5).

- [ ] T063 [US5] Regenerate `frontend/src/app/core/api/schema.d.ts` from `backend/openapi.json`; `fe/runs.api.ts` (typed calls, no `any`) and `fe/runs.store.ts` (polling every 2 s while a run of the setup is active, 30 s otherwise, research R13).
- [ ] T064 [P] [US5] Vitest `fe/runs.store.spec.ts`: `REQ-RN-053` polling intervals and state updates without reload; `REQ-RN-052` waiting text without position.
- [ ] T065 [P] [US5] Vitest `fe/steps/run-step.spec.ts`: `REQ-RN-020` disabled start with reason and link; `REQ-RN-022` start dialog lists readiness warnings, full 3D warning (`REQ-RN-023`) and sharp corners (`REQ-RN-021`), focus on the first warning; `REQ-RN-016` refusal text replaces the button; `REQ-RN-054` log excerpt shown for incomplete and failed, behind "Show solver log" for finished; `REQ-RN-055` run list columns, marks, "setup changed since", file size, links between runs; `REQ-RN-067` held-stiff note; `REQ-RN-050` read-only viewers see no buttons.
- [ ] T066 [P] [US4] Vitest `fe/steps/run-settings-form.spec.ts`: `REQ-RN-044` three fields with units, limits, the one-line explanations of contracts/ui-screens.md, prefilled; out-of-range values show the limit; "Leave as it is".
- [ ] T067 [US5] Implement `fe/steps/run-step.{ts,html,scss}` (start area, start dialog, run list, run detail with progress bar "2.1 of 4.0 mm", cancel, delete with confirmation) and add the step after Mesh in `fe/steps.ts` (REQ-SI-097 Back/Next); Angular Material and spec 007 design language.
- [ ] T068 [US4] Implement `fe/steps/run-settings-form.{ts,html,scss}`.
- [ ] T069 [US5] Playwright `frontend/e2e/run-step.spec.ts` with axe: start the reference case, leave and return, see "finished" (SC-006 path); keyboard-only start and cancel (REQ-RN-057); live region announces state changes.

**Checkpoint (PR 4 done)**: PR description lists REQ-RN-016 (screen), REQ-RN-020 to REQ-RN-023
(screens), REQ-RN-043, REQ-RN-044, REQ-RN-050, REQ-RN-052 to REQ-RN-055, REQ-RN-057,
REQ-RN-067.

---

## Phase 9: Polish and cross-cutting

- [ ] T070 Run the quickstart's manual scenarios 1 to 11 locally and on staging; record the peak forces for friction 0.01 and 0.05 with commit, machine and run time under "Reference results" below (SC-001, SC-002).
- [ ] T071 [P] Check coverage stays ≥ 70 % (`uv run pytest --cov`) after each PR.
- [ ] T072 [P] Hand-over comment on #46 / #107: where the output files and metadata are (REQ-RN-060, REQ-RN-066), the force scale and the step 2 start time, and that an incomplete run's curve must be shown up to the travel reached with the `incomplete` mark, without reporting its highest force as the peak mounting force (REQ-RN-047, ADR-014 step 4).
- [ ] T073 [P] Hand-over comment on #94: measured run times and file sizes on staging (REQ-RN-062) for the solver worker's limits.

## Reference results

To be filled in by T028, T035 and T070.

T028 (PR 1): the generated input, run by hand in the solver image (FEBio 4.13, Skyline, 2
threads). "Reference" is the provided assembly rebuilt locally from solver spike 1's section
profiles (not committed); its input has 471 hex8 (spec 009 mesh, O-ring 0.1 mm), about 1,500
rigid facets and 80 steps of 0.05 mm in the second step. The groove assembly is the generated
test file of `tests/fixtures/geometry/`; it has no reference force.

| Date | Commit | Machine | Case | Interference (mm) | Peak force (N) | Δ to reference | Run time |
|------|--------|---------|------|-------------------|----------------|----------------|----------|
| 2026-12-29 | uncommitted (PR 1) | laptop, Apple silicon | reference, friction 0.01 | 0.120 | 3.882 at 2.51 mm | −0.3 % | 2 min 18 s |
| 2026-12-29 | uncommitted (PR 1) | laptop, Apple silicon | reference, friction 0.05 | 0.120 | 5.098 at 2.49 mm | −1.5 % | 4 min 51 s |

---

## Dependencies and execution order

- **PR 1 (#103)**: Phase 1 → Phase 2 → Phase 3. Needs spec 008 and the spec 009 backend on
  `main`.
- **PR 2 (#104)**: needs PR 1. Phase 4 → Phase 5.
- **PR 3 (#105)**: needs PR 2 (run tables, attempt job).
- **PR 4 (#106)**: needs PR 3 (API in `openapi.json`). T063 can start from
  `contracts/openapi.yaml` with a mocked API while PR 3 is in review.
- **Polish**: T070 needs PR 4 on staging; T071 runs with every PR.

### User story dependencies

- US1 is the base of every other story.
- US2 needs US1. US4's automatic retry needs US2; its rerun needs US3.
- US3 needs US2 (it submits attempts). US6 needs US1 (input) and US3 (check, start).
- US5 needs US3 (API) and shows US4 and US6.

### Parallel opportunities

- Phase 1: T003, T004, T005 in parallel once T001 and T002 are done.
- Phase 2: T007 and T010 in parallel; T008 and T011 in parallel after them.
- Phase 3 tests T012 to T018 in parallel; implementation T021, T022, T023, T024, T026 in
  parallel; T025 needs T021 to T024; T027 needs T026.
- Phase 4: T029 to T033 in parallel; T036, T038, T039, T040 in parallel.
- Phase 6: T046 to T052 in parallel.
- Phase 8: T064 to T066 in parallel; T067 and T068 in parallel after T063.

```text
# PR 1, after Phase 2: one developer on geometry, one on the model, one on the writer
T012 + T021   geometry: outlines, interference, axial play (cad_kernel.py)
T014..T016 + T023..T025   simulation: roles, corners, model builder
T017..T018 + T026..T027   solver_adapter: materials, .feb writer
```

## Implementation strategy

- **MVP**: PR 1 (#103). It carries most of the engineering knowledge of the spikes and can be
  tested without a solver worker (spec US1, "Why this priority").
- **Incremental delivery**: each PR ends at a checkpoint that is reviewed and merged on its
  own; PR 2 is the first that produces a real result, PR 3 the first a user can call, PR 4 the
  first a designer can use.
