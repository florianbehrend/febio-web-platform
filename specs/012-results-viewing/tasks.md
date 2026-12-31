---

description: "Task list for Viewing Results (spec 012, issue #46)"
---

# Tasks: Viewing Results

**Input**: Design documents from `specs/012-results-viewing/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md),
[data-model.md](data-model.md), [contracts/](contracts/), [quickstart.md](quickstart.md)

**Tests**: Required. Constitution Principle II: acceptance tests from EARS criteria, written
**before** the code they cover. In every phase, write the test tasks first, run them and confirm
they **fail**, then implement. Python names: `def test_req_rs_021_...`. Vitest / Playwright
titles: `it('REQ-RS-051: ...')` / `test('REQ-RS-080: ...')`.

**Organization**: Five pull requests (research R16). Tasks marked **[1]** … **[5]** belong to
that PR. A user story can span two PRs (backend first, screen later).

| Phase | Story | Priority | PR | Outcome |
|-------|-------|----------|----|---------|
| 1–2 | — | — | 1 | Spec 010 additions, adapter reading, table, state rules, reading job and triggers |
| 3 | US1 | P1 🎯 MVP | 1, 2 | Curve and key values through the API, then on the result screen |
| 4 | US2 | P1 | 1, 2 | Incomplete runs, runs without a result, unreadable output |
| 5 | US5 | P1 | 2 | Chart without mouse and colour: table, text alternative, keyboard, themes |
| 6 | US4 | P2 | 2, 3 | Curve export (PR 2), comparison export (PR 3) |
| 7 | US3 | P1 | 3 | Comparison of two to four runs |
| 8 | US7 | P3 | 4 | Report of a run |
| 9 | US6 | P3 | 5 | 3D view (stretch goal) |
| 10 | — | — | 1–5 | Docs, gates, quickstart |

US3 is P1 but comes after US4's curve export because it needs PR 1 and the chart of PR 2's
US1/US5, and its own export belongs to it; PR 3 may start in parallel with PR 2 once the chart
component (T032, T040) is merged.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Parallelizable (different files, no unfinished dependency).
- **[Story]**: US1–US7 from spec.md. Setup / Foundational / Polish: no story label.
- Paths relative to the repository root.

## Rules that apply to every task

- Follow [research.md](research.md) **R1–R17**. No new library, backend or frontend.
- `results` uses only public surfaces of `simulation`, `simulation_setup`, `solver_adapter`,
  `jobs` and `identity`; nothing but `app` imports `results` (R1). Only the solver adapter opens
  solver files (REQ-RS-011).
- Output files are untrusted: every malformed output ends as "not available" with a reason,
  never as an error of the platform (REQ-RS-005, REQ-RS-007).
- API and exports give stored floats without rounding; screens and the report round to two
  decimals (REQ-RS-033).
- Endpoints that use the database are `def`; errors are `ProblemError`; the router is added
  with `identity.include_protected`.
- After an API change: `uv run python -m febio_platform.app.export_openapi > openapi.json` and
  `npm run api:generate` in `frontend/`.
- Log only the fields of [contracts/configuration-and-logs.md](contracts/configuration-and-logs.md);
  never file contents or user texts (REQ-RS-103).
- Test data is synthetic or the reference values of REQ-RS-111 (AGENTS.md rule 8); no file or
  geometry of the project partner.

---

## Phase 1: Setup

**Purpose**: Module surface, settings and spec amendments.

- [ ] T001 [1] Check the spec 010 state on `main`: whether `simulation_run`, `simulation_attempt`
  (migration 0017), `get_run` and the attempt handler are merged, and whether
  `simulation_attempt` has `step2_start_time` and `reaction_files`, and `write_model` returns the
  file names (research R3); list what is missing for
  T005–T008 in the PR description
- [ ] T002 [1] Replace the docstring of `backend/src/febio_platform/results/__init__.py` with the
  purpose and public API of [contracts/module-interfaces.md](contracts/module-interfaces.md)
  (`register`, `read_missing`, `router`); keep `results/internal/__init__.py` empty
- [ ] T003 [P] [1] Add `results_max_step_values_bytes: PositiveInt = 67108864` and
  `results_max_states_bytes: PositiveInt = 2147483648` and
  `results_reading_max_wait_seconds: PositiveInt = 1800` to `backend/src/febio_platform/core/config.py`,
  `.env.example` and `specs/001-backend-foundation/contracts/configuration-and-logs.md` (R15,
  REQ-RS-008)
- [ ] T004 [P] [1] AGENTS.md "Module rules": `results` may use `simulation`, `simulation_setup`,
  `solver_adapter` and `jobs` (public surface only); amend `specs/010-simulation-run/contracts/module-interfaces.md`
  with the `simulation` additions of this plan and `specs/008-febio-solver-runtime/contracts/solver-adapter.md`
  with `read_step_values`, `StepValues` and `OutputUnreadable`

---

## Phase 2: Foundational (blocking for every story)

**Purpose**: What a reading needs: spec 010's metadata, the adapter operation, the table, the
state rules, the job and its triggers.

### Spec 010 additions (in spec 010's open PR if possible, else here)

- [ ] T005 [1] Test in `backend/tests/unit/simulation/test_run_output.py`:
  `test_req_rn_066_attempt_records_step2_start_time_and_reaction_files` (the attempt handler
  stores `BuiltModel.step2_start_time` and the map `write_model` returned), and in
  `backend/tests/unit/solver_adapter/test_febio_writer.py`:
  `test_req_rs_009_write_model_returns_the_reaction_file_of_each_part` (rigid parts "O-Ring" and
  "O Ring" get different files, and the names are those in `model.feb`)
- [ ] T006 [1] Migration in `backend/migrations/versions/` (or in pull request 158's 0017):
  `simulation_attempt.step2_start_time double precision NULL`,
  `simulation_attempt.reaction_files jsonb NULL`; model in
  `backend/src/febio_platform/simulation/internal/models.py`; `write_model` returns
  `{part_id: file name}` (protocol, FEBio and stub; adapter contracts of specs 001 and 010); the
  attempt handler fills the first after `build_model` and the second after `write_model`
- [ ] T007 [1] Tests in `backend/tests/integration/test_simulation_run_output.py`:
  `test_req_rn_060_run_output_gives_the_last_attempt_and_snapshot`,
  `test_req_rs_010_lock_run_reports_a_deleted_run`,
  `test_req_rs_001_on_run_final_called_once_after_commit_without_pending_retry` (not called
  while a retry of REQ-RN-040 or a repeat of REQ-RN-048 is pending, called for finished,
  incomplete and failed, also for cancelled, which `results` then ignores),
  `test_req_rs_001_callback_error_does_not_change_the_run`
- [ ] T008 [1] In `backend/src/febio_platform/simulation/__init__.py` and `schemas.py`: `RunOutput`,
  `run_output(run_id)`, `run_visible(run_id, viewer)`, `lock_run(session, run_id) -> bool`,
  `lock_run_for_change(session, setup_id, run_id, actor)`, `on_run_final(callback)`,
  `final_runs(*, ended_after)`; the attempt handler and the cancel path call the
  callbacks after their commit where the run became final with nothing pending; a callback
  error is logged as `result_callback_failed` with `run_id` and `error_type` only

### Solver adapter: reading the step values (R2)

- [ ] T009 [P] [1] Fixtures in `backend/tests/fixtures/febio/results/` written by
  `make_outputs.py` (committed with its output): FEBio-format `model.log` and `rigid_<name>.txt`
  for (a) a 5° sector moving 4.0 mm along −z, (b) a 5° sector moving 1° off the axis, (c) full
  3D moving along (1, 1, 0)/√2, each with known forces per step; plus malformed copies (missing
  rigid file, block cut off, a non-number, times not increasing, different times in two files,
  a log that ended normally with a last time short of the end time). README states that all
  values are synthetic
- [ ] T010 [1] Tests in `backend/tests/unit/solver_adapter/test_febio_step_values.py`:
  `test_req_rs_004_reads_time_and_force_per_converged_step` (fixtures a–c, step 0 included,
  forces by part id from the files named in `reaction_files`),
  `test_req_rs_004_sign_of_reaction_force_on_the_contact_fixture` (pull request 158's
  `contact/rigid_Plate.txt`: `Fy < 0` while the plate is pushed along −y, R4),
  `test_req_rs_005_missing_file_is_output_missing`, `test_req_rs_005_cut_off_block_is_output_truncated`,
  `test_req_rs_007_malformed_values_are_output_malformed` (one test per malformed fixture),
  `test_req_rs_008_step_values_over_the_limit_are_refused_before_reading`
- [ ] T011 [1] `StepValues`, `OutputUnreadable` (codes `output_missing`, `output_truncated`,
  `output_malformed`, `step_values_too_large`, `states_too_large`) in
  `backend/src/febio_platform/solver_adapter/schemas.py`; `read_step_values` on the protocol in
  `solver_adapter/__init__.py`, in `internal/febio/output.py` (FEBio) and in
  `internal/stub.py` (reads a JSON file written by tests); the size check sums the file sizes
  first and reads nothing above `max_bytes`

### Reading rules (pure, R3–R5, R13)

- [ ] T012 [1] Tests in `backend/tests/unit/results/test_reading.py`:
  `test_req_rs_003_point_at_travel_zero_is_last_step_of_step_one`,
  `test_req_rs_003_steps_of_step_one_are_left_out`,
  `test_req_rs_020_one_point_per_converged_step_of_step_two`,
  `test_req_rs_021_sector_force_is_axial_component_times_scale_once`,
  `test_req_rs_021_sector_one_degree_off_axis_uses_axial_component_and_travel_along_movement`,
  `test_req_rs_023_full3d_force_along_movement_not_scaled`,
  `test_req_rs_022_no_point_is_added_or_smoothed`,
  `test_req_rs_024_force_driven_run_has_no_curve_and_says_why`,
  `test_req_rs_055_no_step_after_t2_gives_no_converged_step`,
  `test_req_rs_006_same_output_gives_identical_result_twice`
- [ ] T013 [1] Tests in `backend/tests/unit/results/test_key_values.py`:
  `test_req_rs_030_peak_travel_at_peak_and_force_at_end`,
  `test_req_rs_030_equal_largest_forces_take_the_smaller_travel`,
  `test_req_rs_031_peak_at_last_point_is_rising_at_end`,
  `test_req_rs_032_incomplete_has_highest_force_and_travel_reached_and_no_peak`,
  `test_edge_two_point_curve` (one converged step of step 2), `test_edge_negative_forces_are_kept`
- [ ] T014 [1] `backend/src/febio_platform/results/internal/reading.py`: `READING_RULES = 1`;
  `read_curves(step_values, run_output) -> list[Curve]` with `travel = clamp(t − t₂, 0, 1) ×
  |movement|`, `ε = 1e-9 × max(1, t₂)`, sector force `(F · a) × sign(d · a) × force_scale`,
  full 3D `F · d`; `key_values(points, complete)`; curves in part order of the snapshot
- [ ] T015 [1] Test `backend/tests/unit/results/test_reading_rules_pinned.py`:
  `test_req_rs_006_reference_outputs_pinned_to_rules_version` (fixtures a–c give exactly their
  stored values with `READING_RULES == 1`; a change of a number without a new version fails)

### Table, state and repository (R7, R8)

- [ ] T016 [1] Migration `backend/migrations/versions/NNNN_run_result.py` and model
  `backend/src/febio_platform/results/internal/models.py`: `run_result` as in
  [data-model.md](data-model.md): `run_id` PK "FK → `simulation_run.id` ON DELETE CASCADE",
  `state` "`reading` | `available` | `not_available` | `no_result` | `before_feature` (check
  constraint)",
  check "`state = available` ⇔ `curves`, `rules_version` and `read_at` are not null", check
  "`state` is `not_available` or `no_result` ⇔ `reason_code` is not null; `curves` is then null",
  check "`no_result` ⇔ `reason_code = no_converged_step`", check "`reading_token`,
  `reading_job_id` and `reading_started_at` all set or all null, and set where
  `state = reading`"; the data step
  inserts `before_feature` for every run whose derived state is final; add the table to
  `backend/tests/integration/test_migrations.py`
- [ ] T017 [1] Tests in `backend/tests/unit/results/test_state.py`, one per row of research R7:
  `test_req_rs_002_not_ended_and_retry_pending_are_no_result`,
  `test_req_rs_002_cancelled_is_no_result_also_with_partial_output`,
  `test_req_rs_002_no_converged_step_is_no_result`, `test_req_rs_002_before_feature_is_no_result`,
  `test_req_rs_002_eligible_without_row_is_being_read`,
  `test_req_rs_009_available_with_token_is_available_and_reading_again`,
  `test_req_rs_009_available_with_failure_keeps_result_and_names_the_failure`,
  `test_req_rs_002_not_available_has_reason`,
  `test_req_rs_002_not_available_with_token_is_being_read`,
  `test_req_rs_002_before_feature_with_token_is_being_read`,
  `test_req_rs_055_row_no_result_is_no_result_with_no_converged_step`
- [ ] T018 [1] `backend/src/febio_platform/results/internal/state.py` (`result_state(run, row)`,
  pure) and `repository.py` (get, insert under `ON CONFLICT DO NOTHING`, set token, store,
  store failure)

### Reading job and triggers (R6, R7)

- [ ] T019 [1] Integration tests in `backend/tests/integration/test_result_reading.py`:
  `test_req_rs_001_finished_run_is_read_after_it_ends` (stub adapter, `result_read` within the
  test's job runner), `test_req_rs_001_cancelled_run_is_never_read`,
  `test_req_rs_005_unreadable_output_gives_not_available_and_leaves_run_and_files_unchanged`,
  `test_req_rs_008_step_values_too_large_gives_not_available`,
  `test_req_rs_010_run_deleted_during_reading_stores_nothing`,
  `test_req_rs_009_callback_and_sweep_at_once_start_one_reading`,
  `test_req_rs_002_sweep_reads_a_run_whose_callback_was_lost`,
  `test_req_rs_002_sweep_never_reads_before_feature`,
  `test_req_rs_002_lost_reading_job_is_cleared_with_reading_lost`,
  `test_req_rs_002_daily_pass_finds_a_lost_callback_older_than_24_h`,
  `test_req_rs_009_lost_read_again_on_an_old_run_is_cleared_and_keeps_the_result`,
  `test_req_rs_009_token_of_an_unknown_job_is_cleared`,
  `test_req_rs_009_reading_waiting_in_the_queue_is_not_cleared_before_the_max_wait`,
  `test_req_rs_009_reading_queued_longer_than_the_max_wait_is_cleared`,
  `test_req_rs_009_running_reading_is_not_cleared`,
  `test_req_rs_009_job_with_another_token_stores_nothing`,
  `test_req_rs_002_submit_failure_at_run_end_leaves_no_row_and_the_sweep_reads_the_run`,
  `test_req_rs_055_no_step_after_t2_in_the_files_stores_no_result`,
  `test_req_rs_103_one_log_event_per_reading_without_file_contents`
- [ ] T020 [1] `backend/src/febio_platform/results/internal/jobs.py` and `service.py`:
  `start_reading(run_id, trigger)` (one transaction under `simulation.lock_run`: nothing if a
  token is set, else new token, `submit_job` with it in the params, insert or update the row
  with token and `reading_job_id`; `QueueUnavailable` rolls back and is raised to the caller:
  the callback and the sweep log it, the router of T026 answers 503), the `result_read`
  handler (`run_output` → `read_step_values` with `results_max_step_values_bytes`, no lock →
  `read_curves` → `lock_run` → the row's token is the one in the params? store, store
  `no_result` or store failure : nothing → log `result_read`), `read_missing(*, all_runs=False)`
  (24 h window, or none with `all_runs`; then every row with `reading_token IS NOT NULL`,
  whatever its age: clear under `lock_run` where the job is final without storing, unknown, or
  queued for longer than `results_reading_max_wait_seconds`, and record `reading_lost`);
  register in
  `results/__init__.py` `register()` (job type on the general queue, 300 s, and
  `simulation.on_run_final`)
- [ ] T021 [1] Composition root: call `results.register()` in `backend/src/febio_platform/app/`
  (API and worker), and register `results.read_missing()` every 60 s and
  `results.read_missing(all_runs=True)` once a day at a fixed time, as the ADR on periodic calls
  decides (research R6; blocked until it is accepted), next to
  `simulation.recover_lost_attempts`

**Checkpoint**: a finished run of the stub adapter gets an available result in the database.

---

## Phase 3: User Story 1 — See the mounting force of a run (P1) 🎯 MVP

**Goal**: Curve, key values, model statement and marks through the API (PR 1), then on the
result screen (PR 2).

**Independent Test**: Stored output with known values → `getRunResult` gives every point and
key value; the result screen shows the same.

### Tests for User Story 1

- [ ] T022 [P] [US1] [1] Contract tests in `backend/tests/contract/test_results_api.py`:
  `test_req_rs_100_get_run_result_shape_matches_contract`,
  `test_req_rs_021_result_states_full_ring_and_sector_angle` (scenario 2: forces 72 ×),
  `test_req_rs_025_curve_states_units_part_total_and_reached_travel`,
  `test_req_rs_033_api_gives_stored_values_without_rounding`,
  `test_req_rs_040_marks_and_validated_in_the_result` (scenario 5),
  `test_req_rs_042_setup_changed_since_is_stated`,
  `test_req_rs_101_viewer_who_may_see_the_run_sees_its_result`,
  `test_req_rs_101_not_signed_in_is_401`, `test_req_rs_101_unknown_or_hidden_run_is_404`
- [ ] T023 [P] [US1] [1] `backend/tests/integration/test_reference_outputs.py`:
  `test_req_rs_110_reference_outputs_through_the_api_within_1e_9` (fixtures a–c, every point
  and key value through `getRunResult`, relative difference ≤ 1e-9, SC-001)
- [ ] T024 [P] [US1] [1] Contract tests for read again:
  `test_req_rs_009_owner_reads_again_202_and_result_stays_available_meanwhile`,
  `test_req_rs_009_second_request_while_reading_starts_nothing`,
  `test_req_rs_009_read_again_starts_reading_for_eligible_run_without_row`,
  `test_req_rs_009_can_read_again_false_while_reading_and_for_other_users`,
  `test_req_rs_009_can_read_again_true_for_eligible_run_without_row`,
  `test_req_rs_002_not_available_read_again_is_being_read_meanwhile`,
  `test_req_rs_009_queue_unavailable_is_503_and_changes_nothing`,
  `test_req_rs_009_other_user_is_refused_403` (REQ-OW-021, after "not found", REQ-OW-023),
  `test_req_rs_009_failed_read_again_keeps_earlier_result_with_failure`,
  `test_req_rs_009_success_replaces_result_and_clears_failure`,
  `test_req_rs_055_read_again_of_cancelled_or_no_step_run_is_409`

### Implementation for User Story 1 (PR 1)

- [ ] T025 [US1] [1] `backend/src/febio_platform/results/schemas.py`: `ResultView` (with
  `reading_again`, `can_read_again`, `last_failure`), `CurveView`,
  `KeyValues` (finished and incomplete variants), `ModelView` with `statement` ("Force of the
  full ring, computed on a 5° sector." / "Full 3D model, not scaled."), `ResultState`,
  `can_read_again`
- [ ] T026 [US1] [1] `backend/src/febio_platform/results/router.py`: `getRunResult` and
  `readRunResultAgain` (with `simulation.lock_run_for_change`, then `start_reading(…,
  "read_again")`, `QueueUnavailable` → 503, log `result_read_requested`); add the router with
  `identity.include_protected`
- [ ] T027 [US1] [1] Add `readRunResultAgain` to `ITEM_WRITE_REQUESTS` in
  `backend/tests/ownership_requests.py` (REQ-RS-102, REQ-OW-061); with spec 014 merged,
  `history=NO_HISTORY` with the reason "changes no input of the setup"
- [ ] T028 [US1] [1] Regenerate `backend/openapi.json` and `frontend/src/app/core/api/schema.d.ts`

**Checkpoint PR 1**: quickstart PR 1 steps 1–6. REQ-RS-111 (agreement with the project
partner's values) is checked by the validation test of #76, not here.

### Implementation for User Story 1 (PR 2: screen)

- [ ] T029 [P] [US1] [2] Vitest in `frontend/src/app/features/results/result-screen/result-screen.spec.ts`:
  `REQ-RS-050: shows chart, key values, marks, model line and actions`,
  `REQ-RS-033: key values with two decimals`, `REQ-RS-041: not validated mark with text and
  reason next to the key values`, `REQ-RS-042: setup changed since`,
  `REQ-RS-053: being read polls and shows the result without reload`,
  `REQ-RS-053: reading again keeps the result with the note`,
  `REQ-RS-057: part choice with several driven parts, first by default`
- [ ] T030 [P] [US1] [2] Vitest in `frontend/src/app/features/results/result-chart/result-chart.spec.ts`:
  `REQ-RS-051: travel axis 0 to total travel, force axis includes zero, labels with units`,
  `REQ-RS-051: peak marked on a finished curve`, `REQ-RS-056: pointer and focus show travel and
  force of a point`, ticks at 1, 2, 5 × 10ⁿ
- [ ] T031 [P] [US1] [2] Chart tokens `--app-chart-1` … `--app-chart-4` as `light-dark()` pairs in
  `frontend/src/styles/_theme.scss` (light `#00727a`, `#005cbb`, `#a3460b`, `#7b3fa6`; dark
  `#a3cfcb`, `#abc7ff`, `#ffb68f`, `#dcb8ff`; research R11) and in
  `specs/002-frontend-foundation/contracts/design-tokens.md`
- [ ] T032 [US1] [2] `frontend/src/app/features/results/result-chart/` (`ResultChartComponent`, SVG,
  research R11: axes, ticks, polylines, peak marker, dash patterns and markers per curve, focus
  model)
- [ ] T033 [US1] [2] `frontend/src/app/features/results/results.api.ts` (generated client),
  `result-screen/`, `key-values/`, `marks/`; route `/setups/:setupId/runs/:runId/result` in
  `frontend/src/app/app.routes.ts`; poll every 2 s while `being_read` or `reading_again`
- [ ] T034 [US1] [2] Entry point: "Result" in the run list of spec 010
  (`frontend/src/app/features/setups/…/run-list`, once #106 is merged; otherwise noted in the PR)

---

## Phase 4: User Story 2 — Understand a run that did not reach the end (P1)

**Goal**: Incomplete curves, runs without a result, unreadable outputs.

**Independent Test**: Output ending at a known travel → curve ends there, no "peak force"
anywhere, marks on screen and in exports.

### Tests for User Story 2

- [ ] T035 [P] [US2] [1] Contract tests in `backend/tests/contract/test_results_api.py`:
  `test_req_rs_032_incomplete_result_has_highest_force_and_travel_reached`,
  `test_req_rn_047_incomplete_marked_in_the_result`,
  `test_req_rs_055_no_converged_step_is_no_result_with_the_run_reason`,
  `test_req_rs_055_cancelled_after_part_of_the_travel_has_no_result`,
  `test_req_rs_054_not_available_has_reason_and_can_read_again_for_the_owner`,
  `test_edge_retried_run_uses_the_last_attempt_even_when_shorter`
- [ ] T036 [P] [US2] [2] Vitest in `result-screen.spec.ts` and `result-chart.spec.ts`:
  `REQ-RS-052: not computed band from travel reached to total travel`,
  `REQ-RS-032: incomplete shows highest force reached and travel reached, never peak force`,
  `REQ-RS-054: not available shows reason, no chart, read again for owner only`,
  `REQ-RS-055: no result texts for cancelled, no converged step and before feature`,
  `REQ-RS-024: force-driven run says there is no curve`

### Implementation for User Story 2

- [ ] T037 [US2] [1] Plain texts for every `reason_code` and `no_result` reason in
  `backend/src/febio_platform/results/internal/state.py`; the run's reason of REQ-RN-043 for
  `cancelled` and `no_converged_step`
- [ ] T038 [US2] [2] Not-computed band (hatched, labelled "Not computed") in
  `result-chart/`; incomplete key values and the state texts of
  [contracts/ui-screens.md](contracts/ui-screens.md) in `result-screen/`

---

## Phase 5: User Story 5 — Use the chart without a mouse and without colour (P1)

**Goal**: Table, text alternative, keyboard, both themes (PR 2).

**Independent Test**: axe in both themes with 0 violations; keyboard only; table equals the
curve.

- [ ] T039 [P] [US5] [2] Vitest in `result-chart.spec.ts`:
  `REQ-RS-080: table view lists every point with headed columns and units`,
  `REQ-RS-081: text alternative names run and key values, or travel reached when incomplete`,
  `REQ-RS-056: arrow keys move between points, Page Up/Down switch curve`,
  `REQ-RS-062: curves differ by dash pattern and marker as well as colour`
- [ ] T040 [US5] [2] Table view ("Show as table"), `<title>`/`aria-describedby` text alternative
  and keyboard model in `frontend/src/app/features/results/result-chart/`
- [ ] T041 [US5] [2] Playwright in `frontend/e2e/results.spec.ts` with the API stubbed:
  `REQ-RS-082: result screen passes axe in light and dark theme` (finished, incomplete, being
  read, not available, no result), `REQ-RS-080: keyboard only reaches the chart, moves along
  points and opens the table` (SC-006)

---

## Phase 6: User Story 4 — Take the numbers out of the platform (P2)

**Goal**: Curve export (PR 2), comparison export (PR 3, after T051).

**Independent Test**: Export of a run with known values equals the API point by point.

- [ ] T042 [P] [US4] [2] Tests in `backend/tests/unit/results/test_export_csv.py`:
  `test_req_rs_070_curve_csv_rows_columns_and_header` (metadata rows, empty row, `Travel (mm)`,
  `Mounting force (N)`, full stop as decimal sign),
  `test_req_rs_033_csv_numbers_read_back_to_the_stored_floats` (SC-008),
  `test_req_rs_073_text_starting_with_formula_characters_is_prefixed` (`=`, `+`, `-`, `@`, tab,
  carriage return), `test_req_rs_074_incomplete_export_carries_mark_and_travel_reached`,
  `test_req_rs_075_export_contains_no_geometry_mesh_or_solver_input`,
  `test_req_rs_006_export_states_rules_version`
- [ ] T043 [P] [US4] [2] Contract tests: `test_req_rs_070_export_run_curve_headers` (`text/csv`,
  `Content-Disposition: attachment` with a file name without user text, `nosniff`),
  `test_req_rs_070_unknown_part_is_404`, `test_req_rs_070_result_not_available_is_409`
- [ ] T044 [US4] [2] `backend/src/febio_platform/results/internal/export.py` (`curve_csv`, UTF-8
  with BOM, `csv` module, `repr(float)`) and `exportRunCurve` in `router.py`; regenerate
  `openapi.json` and the frontend schema
- [ ] T045 [US4] [2] "Export curve" in `result-screen/` (link to the operation, same origin)
- [ ] T046 [P] [US4] [3] Tests: `test_req_rs_071_comparison_csv_has_a_run_column_and_every_point`,
  `test_req_rs_071_runs_without_curve_named_in_metadata_without_rows`
- [ ] T047 [US4] [3] `comparison_csv` in `export.py` and `exportComparison` in `router.py`;
  "Export comparison" on the comparison screen

---

## Phase 7: User Story 3 — Compare two designs in one chart (P1)

**Goal**: Comparison API with differences and input differences, comparison screen and bar
(PR 3).

**Independent Test**: The two reference runs → both curves, key-value differences, and only
"the friction of both contacts" as input difference.

### Tests for User Story 3

- [ ] T048 [P] [US3] [3] Unit tests in `backend/tests/unit/results/test_compare.py`:
  `test_req_rs_063_differences_to_the_reference_in_n_percent_and_mm`,
  `test_req_rs_063_no_percent_for_a_reference_force_at_or_below_zero`,
  `test_req_rs_064_pair_with_an_incomplete_run_has_no_difference`,
  `test_req_rs_064_other_pairs_keep_their_differences`,
  `test_req_rs_065_same_geometry_pairs_parts_by_body_whatever_their_names` (scenario 8),
  `test_req_rs_065_only_friction_differs_names_only_friction` (scenario 3),
  `test_req_rs_065_different_geometry_compares_only_model_and_settings` (scenario 9, also after a
  new upload of the same file), `test_req_rs_065_part_without_partner_is_named_only_in`
- [ ] T049 [P] [US3] [3] Contract tests in `backend/tests/contract/test_comparison_api.py`:
  `test_req_rs_060_two_to_four_runs_of_different_setups`,
  `test_req_rs_061_more_than_four_distinct_runs_is_400_without_naming_a_run`,
  `test_req_rs_061_a_run_named_twice_counts_once`,
  `test_req_rs_067_deleted_and_hidden_runs_are_gone_in_the_same_words`,
  `test_req_rs_067_run_without_curve_is_named_with_its_state_and_reference_moves_on`,
  `test_req_rs_067_one_curve_left_says_a_comparison_needs_two_runs`,
  `test_req_rs_069_part_choice_from_the_address_and_default_first_part`,
  `test_edge_runs_with_different_total_travel` (scenario 5), `test_edge_sector_and_full3d_marks`
- [ ] T050 [P] [US3] [3] Vitest in `frontend/src/app/features/results/comparison/comparison.spec.ts`
  and `comparison-bar/comparison-bar.spec.ts`: `REQ-RS-062: legend names setup and start time
  with line sample and marks`, `REQ-RS-063: make reference rewrites the address with that run
  first`, `REQ-RS-064: no difference text for an incomplete pair`, `REQ-RS-065: what differs
  lines`, `REQ-RS-061: a fifth run is refused with the limit`, `REQ-RS-061: a run without curve
  cannot be chosen`, `REQ-RS-069: choosing a part chooses the paired parts`,
  `REQ-RS-066: copy link gives the address`

### Implementation for User Story 3

- [ ] T051 [US3] [3] `backend/src/febio_platform/results/internal/compare.py` (pure: pairing by
  `body_id` where `geometry_id` is equal, input differences, key-value table and differences)
  and `compareRuns` in `router.py` with `simulation.run_visible` per run; `ComparisonView` in
  `schemas.py`; regenerate `openapi.json` and the frontend schema
- [ ] T052 [US3] [3] `frontend/src/app/features/results/comparison/` (route `/compare?runs=`,
  chart with all curves, table, what differs, notes, part choice, "Make reference", "Copy
  link") and `comparison-bar/` (local storage, limit four, shown in the workspace and the setup
  list); "Add to comparison" in the run list and "Compare" on the result screen (REQ-RS-068)
- [ ] T053 [US3] [3] Playwright in `frontend/e2e/results.spec.ts`: `REQ-RS-060: compare the two
  reference runs`, `REQ-RS-082: comparison passes axe in both themes`

---

## Phase 8: User Story 7 — Hand over a report of a run (P3)

**Goal**: One self-contained HTML page (PR 4).

**Independent Test**: The page opens offline and matches the snapshot and the result.

- [ ] T054 [P] [US7] [4] Tests in `backend/tests/unit/results/test_report.py`:
  `test_req_rs_072_report_contains_inputs_model_settings_marks_key_values_chart_and_versions`,
  `test_req_rs_072_report_has_no_script_and_no_external_reference`,
  `test_req_rs_073_names_with_markup_are_escaped`,
  `test_req_rs_074_incomplete_report_carries_mark_and_travel_reached_at_the_top`,
  `test_req_rs_072_solver_version_not_recorded_is_stated`,
  `test_edge_setup_renamed_after_run_states_both_names`; contract test for
  `Content-Security-Policy` and `Content-Disposition`
- [ ] T055 [US7] [4] `backend/src/febio_platform/results/internal/chart_svg.py` (the chart rules
  of research R11 as SVG) and `report_html` in `export.py` (`string.Template`, `html.escape` on
  every value); `exportRunReport` in `router.py`; "Export report" on the result screen;
  regenerate the API description

---

## Phase 9: User Story 6 — Look at the deformed seal (P3, stretch goal)

**Goal**: 3D view of stored states (PR 5). Only once Phases 3–7 are done.

**Independent Test**: A run with known stored states shows the right min / max for a chosen
travel and field.

- [ ] T056 [US6] [5] Check that spec 010's writer still asks for node displacement, element
  stress and contact pressure at every converged step (REQ-RS-094, `OutputRequests.default`).
  Fixture: a real `.xplt` of spec 010's contact fixture model (synthetic, no
  partner geometry) in `backend/tests/fixtures/febio/results/xplt/` with a README; decide from it
  whether reading the format fits the time left (research R12), and record the decision in
  research R12
- [ ] T057 [P] [US6] [5] Tests in `backend/tests/unit/solver_adapter/test_febio_states.py`:
  `test_req_rs_090_reads_states_with_displacements_stress_and_contact_pressure`,
  `test_req_rs_093_no_states_gives_no_3d_result`,
  `test_req_rs_008_states_over_the_limit_keep_the_curve`, malformed plot files give
  `output_malformed`
- [ ] T058 [US6] [5] `read_states` in `solver_adapter` (protocol, FEBio with `struct`, stub) and
  `results/internal/states.py` (time → travel, nearest state, von Mises from the Cauchy stress,
  min / max); `listRunStates`, `getRunState` in `router.py`; amend the adapter contract;
  regenerate the API description
- [ ] T059 [P] [US6] [5] Vitest and Playwright for `frontend/src/app/features/results/result-3d/`:
  `REQ-RS-091: slider snaps to stored states and states the travel`, `REQ-RS-092: scale with
  field, MPa, min and max, readable without red–green`, `REQ-RS-095: min and max as text`,
  `REQ-RS-093: no 3D result message`
- [ ] T060 [US6] [5] `result-3d/` on the viewer of spec 003 (ADR-008) and the route
  `/setups/:setupId/runs/:runId/result/3d`

---

## Phase 10: Polish and cross-cutting

- [ ] T061 [1] `backend/tests/architecture/`: `results` imports only public surfaces; no module
  but `app` imports `results`; no file in `results` opens a path under `runs/` (REQ-RS-011)
- [ ] T062 [P] [1–5] Update [quickstart.md](quickstart.md) with what each PR ran; tick tasks
- [ ] T063 [1–5] Gates per PR: `uv run ruff check . && uv run ruff format --check . && uv run mypy &&
  uv run lint-imports && uv run pytest --cov` (≥ 70 %), `uv run pytest -m integration`,
  `npm run check` in `frontend/` (≥ 70 %), Playwright with axe (REQ-RS-112, SC-009)
- [ ] T064 [2] Note in `specs/010-simulation-run/contracts/ui-screens.md` that the run list links
  to the result screen and offers "Add to comparison" (PR 3)

---

## Dependencies and order

- **Phase 1–2** block everything. T005–T008 depend on spec 010's run tables and attempt
  handler being on `main` (T001); T009–T015 can start at once (pure, fixtures).
- **PR 1**: Phase 1, 2, the [1] tasks of US1 and US2, T061.
- **PR 2**: after PR 1. US1 [2] → US2 [2] → US5 → US4 [2]. T034 waits for #106.
- **PR 3**: after PR 1 and T032/T040 (chart). US3 and US4 [3].
- **PR 4**: after PR 2. **PR 5**: after PR 2, only if time allows.

### Parallel opportunities

- Phase 2: T009/T010 (adapter) ∥ T012/T013 (rules) ∥ T016/T017 (table, state).
- US1 PR 1: T022 ∥ T023 ∥ T024. PR 2: T029 ∥ T030 ∥ T031.
- PR 2 and PR 3 in parallel once the chart component is merged; T048 and T049 need only PR 1.

## Implementation strategy

1. **MVP** = PR 1 + the US1 part of PR 2: a finished run shows its curve and key values,
   through the API and on screen, checked against known outputs to 1e-9.
2. Then US2 and US5 (same PR 2): honest incomplete results and accessibility, both P1.
3. PR 3 the comparison: the final demo's two reference curves (#50).
4. PR 4 and PR 5 only when the above is merged.
