---

description: "Task list for History of Changes for Setups and Materials (spec 014, issue #132)"
---

# Tasks: History of Changes for Setups and Materials

**Input**: Design documents from `specs/014-change-history/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md),
[data-model.md](data-model.md), [contracts/](contracts/), [quickstart.md](quickstart.md)

**Tests**: Required. Constitution Principle II: acceptance tests from EARS criteria, written
**before** the code they cover. In every phase, write the test tasks first, run them and confirm
they **fail**, then implement. Python names: `def test_req_ch_001_...`. Vitest / Playwright
titles: `it('REQ-CH-071: ...')` / `test('REQ-CH-074: ...')`.

**Organization**: Two pull requests (research R15). Tasks marked **[A]** belong to PR A, **[B]**
to PR B.

PR B is delivered in two parts, as the plan allows: first the history of materials (Phase 6),
which needs only PR A, then the entries for ownership and sharing (Phase 7) after spec 011 PR 2
and PR 3.

| Phase | Story | Priority | PR | Outcome |
|-------|-------|----------|----|---------|
| 1–2 | — | — | A | Shared types, table, `touch(changes=)`, `record`, CI declaration |
| 3 | US1 | P1 🎯 MVP | A | Entries for every setup input; read operation; history panel |
| 4 | US2 | P2 | A | "Show what changed" after a refused save |
| 5 | US4 (geometry) | P3 | A | Upload and import entries |
| 6 | US3 | P2 | B | History of materials |
| 7 | US4 (ownership, sharing) | P3 | B | Transfer and sharing entries |
| 8 | — | — | A, B | Docs, gates, quickstart |

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Parallelizable (different files, no unfinished dependency).
- **[Story]**: US1–US4 from spec.md. Setup / Foundational / Polish: no story label.
- Paths relative to the repository root.

## Rules that apply to every task

- Follow [research.md](research.md) **R1–R15**. No new library.
- A change and its entry are written in one transaction, only through `repo.touch` or
  `repo.record` (R3, R4). No code updates a history row; the only deletion is that of a refused
  upload's entry (R6).
- Entries hold field codes from [data-model.md](data-model.md) and names as text; never account
  identifiers in responses, sign-in names or file content (REQ-CH-042, REQ-CH-080).
- Endpoints that use the database are `def`; errors are `ProblemError`; routers are added with
  `identity.include_protected` (AGENTS.md).
- After an API change: `uv run python -m febio_platform.app.export_openapi > openapi.json` and
  regenerate `frontend/src/app/core/api/schema.d.ts`.
- Test data uses invented names ("Housing", "Seal", "NBR 70"); nothing from the project partner.

---

## Phase 1: Setup

- [X] T001 [A] Confirm that PR 1 of spec 011 is on `main` (`setup.version`,
  `repo.touch(setup, actor)`, 412 answer, `features/shared/stale-version-banner`); note in the PR
  description which of its names differ from [contracts/module-interfaces.md](contracts/module-interfaces.md)
  and adapt the tasks below
- [X] T002 [A] Check whether an unchanged save raises the version today; if it does, list the
  affected service functions in `backend/src/febio_platform/simulation_setup/internal/service.py`
  and `backend/src/febio_platform/materials/internal/service.py` for T012 (research R3).
  `assign_material` is already known to: it rewrites the copy and calls `repo.touch` on every
  call, also when the part already holds the current library values (REQ-CH-012)

---

## Phase 2: Foundational (blocks all stories)

### Tests first

- [X] T003 [P] [A] Unit tests in `backend/tests/unit/test_history_changes.py`:
  `test_req_ch_006_changed_returns_none_for_equal_values`,
  `test_req_ch_006_change_keeps_equal_values`,
  `test_req_ch_002_changed_keeps_subject_and_unit`,
  `test_req_ch_040_cursor_round_trip_and_malformed_cursor_is_422`
- [X] T004 [P] [A] Architecture tests in `backend/tests/architecture/test_history_rules.py`:
  `test_req_ch_001_every_touch_call_passes_changes`,
  `test_req_ch_051_no_update_of_history_rows_and_delete_only_for_a_refused_upload`
- [X] T005 [P] [A] Contract test in `backend/tests/contract/test_history_declared.py`:
  `test_req_ch_091_every_item_write_request_declares_history`
- [X] T006 [P] [A] Integration tests in `backend/tests/integration/test_setup_history.py`:
  `test_req_ch_008_failed_change_leaves_no_entry_and_no_version`,
  `test_req_ch_030_migration_writes_one_baseline_entry_per_existing_setup`,
  `test_req_ch_061_deleting_a_setup_deletes_its_history`

### Implementation

- [X] T007 [A] Create `backend/src/febio_platform/core/history.py`: `Change`, `Kind`, `Source`,
  `changed(field, old, new, *, subject=None, unit=None) -> Change | None`, `encode_cursor`,
  `decode_cursor` (422 when malformed), `HistoryEntryView`, `HistoryPage`
  ([contracts/module-interfaces.md](contracts/module-interfaces.md))
- [X] T008 [A] Add `SetupHistory` to
  `backend/src/febio_platform/simulation_setup/internal/models.py` with the columns of
  [data-model.md](data-model.md): `seq` bigint identity PK; `setup_id` uuid not null FK
  `setup.id` `ON DELETE CASCADE`; `version` integer not null `CHECK (version >= 1)`; `kind` text
  not null with a check on the ten kinds; `source` text not null with a check on `request`,
  `processing`, `administrator`, `system`; `account_id` uuid null FK `account.id` with
  `CHECK (source <> 'system' OR account_id IS NULL)`; `changes`
  jsonb not null default `[]`; `created_at` timestamptz not null; index `(setup_id, seq DESC)`
- [X] T009 [A] Migration `backend/migrations/versions/NNNN_setup_history.py` (next free number):
  the table and index of T008 and one `baseline` row per existing setup with its version,
  `source = system`, no account (research R7); working `downgrade`
- [X] T010 [A] In `backend/src/febio_platform/simulation_setup/internal/repository.py`: change
  `touch` to `touch(setup, actor, source, changes, kind="changed")` that refuses empty
  `changes`, raises the version, inserts an entry of that kind and returns its `seq`; add
  `record(setup, kind, actor, source, changes)` that inserts an entry with the current version
  and refuses empty `changes` except for `created` and `baseline`, and
  `remove_upload_entry(setup, seq) -> bool` that deletes the entry only while no later entry
  exists; add `change(...)` next to `changed(...)` in
  `backend/src/febio_platform/core/history.py` (research R3, R4, R6)
- [X] T011 [A] Add `history=` to every setup entry of `ITEM_WRITE_REQUESTS` in
  `backend/tests/ownership_requests.py`: the field codes the call records, or `NO_HISTORY` with
  a reason for `deleteSetup` and the mesh and run operations; `always_records=True` for
  `uploadSetupGeometry` only (research R12)
- [X] T012 [A] Make unchanged saves raise no version in the service functions listed by T002,
  at least `assign_material` (done with T019), and amend REQ-GR-051 in
  `specs/011-groups-and-shared-editing/spec.md`: a call that changes no stored data raises no
  version
- [X] T013 [A] Add `account_labels(ids, *, session=None)` to `backend/src/febio_platform/identity/__init__.py`
  if spec 011 added no equivalent (display name and active state, research R11)

**Checkpoint**: T003–T006 pass except the tests that need Phase 3.

---

## Phase 3: User Story 1 — See what changed in a setup (P1) 🎯 MVP

**Goal**: Every change of a setup input writes one entry; every signed-in user reads them.

**Independent Test**: [quickstart.md](quickstart.md), PR A, steps 1–4, 7 and 8.

### Tests first

- [X] T014 [P] [US1] [A] Integration tests in `backend/tests/integration/test_setup_history.py`:
  `test_req_ch_001_change_writes_one_entry_with_account_time_and_version`,
  `test_req_ch_002_entry_has_old_and_new_value_with_unit`,
  `test_req_ch_004_entry_keeps_part_name_after_rename_and_delete`,
  `test_req_ch_005_one_request_with_two_inputs_writes_one_entry`,
  `test_req_ch_006_unchanged_value_writes_no_entry`,
  `test_req_ch_007_created_and_duplicated_first_entries`,
  `test_req_ch_009_refused_change_writes_no_entry`,
  `test_req_ch_012_material_assignment_names_materials_not_parameters`,
  `test_req_ch_012_update_to_current_library_values_raises_the_version_and_writes_an_entry`,
  `test_req_ch_012_assigning_an_unchanged_library_material_again_writes_no_entry`,
  `test_req_ch_010_movement_and_force_not_along_an_axis_are_recorded_as_vectors`,
  `test_req_ch_081_log_events_of_specs_006_and_011_are_unchanged`
- [X] T015 [P] [US1] [A] Integration test in
  `backend/tests/integration/test_history_per_operation.py`:
  `test_req_ch_090_every_setup_write_operation_records_exactly_its_declared_entry` (changed
  value → one entry by a request; unchanged value → none, or one again for the upload with
  `always_records`; outsider → none)
- [X] T016 [P] [US1] [A] Integration tests for reading in
  `backend/tests/integration/test_setup_history.py`:
  `test_req_ch_040_history_is_paged_newest_first`,
  `test_req_ch_040_outsider_reads_the_same_entries`,
  `test_req_ch_042_entries_show_display_name_and_deactivated_mark_and_no_sign_in_name`,
  `test_req_ch_043_unknown_setup_is_not_found`
- [X] T017 [P] [US1] [A] Vitest in
  `frontend/src/app/features/shared/history-panel/history-panel.spec.ts`:
  `REQ-CH-071: an entry shows time, name, version and "old → new" with units`,
  `REQ-CH-075: times are shown in local time with the full date and time available`,
  `REQ-CH-010: a vector is shown as direction and size, or as three components`,
  `REQ-CH-072: older entries load on request and the oldest entry is announced`,
  `REQ-CH-073: only a first entry (created, duplicated, copied or baseline) says that there are
  no changes yet`,
  `REQ-CH-076: old and new value are told apart in words, not by colour`,
  `REQ-CH-077: a failed load offers "Try again"`; and in
  `frontend/src/app/features/shared/history-labels.spec.ts`:
  `REQ-CH-002: every setup field code of the data model has a label`,
  `an unknown field code is shown as the code`
- [X] T018 [P] [US1] [A] Playwright + axe in `frontend/e2e/history.spec.ts` with the API stubbed:
  `REQ-CH-070: History opens from the action and from "last changed by"`,
  `REQ-CH-076: the history panel is keyboard reachable and has no axe violations`

### Implementation

- [X] T019 [US1] [A] Create `backend/src/febio_platform/simulation_setup/internal/history.py`:
  one builder per input that returns `Change` objects with the field codes and subjects of
  [data-model.md](data-model.md) (`setup.name`, `part.name`, `part.mesh_size`, `part.material`,
  `part.material_values`, `part.fixation`, `part.movement`, `part.force`, `contact`,
  `contact.friction`); whether an input changed is decided from the stored data (research R3).
  `assign_material` in `service.py` changes nothing when the part already holds the current
  values of that library material (REQ-CH-012)
- [X] T020 [US1] [A] In `backend/src/febio_platform/simulation_setup/internal/service.py`: pass
  the changes of T019 to `repo.touch` in every function that changes an input (rename, part
  name and mesh size, material assignment, fixation, movement, force, contacts); write the
  `created` and `duplicated` entries with `repo.record` at version 1 (REQ-CH-007)
- [X] T021 [US1] [A] Add `list_history(session, setup_id, *, limit, cursor, after_version)` to
  `backend/src/febio_platform/simulation_setup/internal/repository.py` (keyset on `seq DESC`,
  research R8) and a service function that resolves accounts with `identity.account_labels` and
  returns `HistoryPage`
- [X] T022 [US1] [A] Add `listSetupHistory` (`GET /setups/{setup_id}/history`) to
  `backend/src/febio_platform/simulation_setup/router.py` with `limit` 1–200 default 50, `cursor`
  and `after_version` ([contracts/rest-api.md](contracts/rest-api.md)); regenerate
  `backend/openapi.json` and `frontend/src/app/core/api/schema.d.ts`
- [X] T023 [P] [US1] [A] Create `frontend/src/app/features/shared/history-labels.ts`: typed map
  from field code to words and value formatting, reusing the formatters of the input screens;
  unknown codes return the code
- [X] T024 [US1] [A] Create `frontend/src/app/features/shared/history-panel/` (component,
  template, styles) per [contracts/ui-screens.md](contracts/ui-screens.md); add
  `listSetupHistory` to `frontend/src/app/core/api/api-client.ts`
- [X] T025 [US1] [A] In `frontend/src/app/features/setups/`: add the "History" action and make
  the "last changed by" line open the panel (REQ-CH-070)
- [X] T026 [US1] [A] Make T014–T018 pass; run `ruff`, `mypy`, `lint-imports`, `pytest --cov`,
  `ng test`, Playwright

**Checkpoint**: A designer sees who changed what in a shared setup.

---

## Phase 4: User Story 2 — See what changed since my version (P2)

**Goal**: After a refused save the user sees the changes made in between.

**Independent Test**: [quickstart.md](quickstart.md), PR A, step 6.

### Tests first

- [X] T027 [P] [US2] [A] Integration tests in `backend/tests/integration/test_setup_history.py`:
  `test_req_ch_041_after_version_returns_exactly_the_entries_with_a_higher_version`,
  `test_req_ch_041_sharing_entry_at_the_named_version_is_not_returned`,
  `test_req_ch_045_changes_since_counts_the_same_entries_as_after_version`,
  `test_req_ch_045_stale_version_answer_states_changes_since`
- [X] T028 [P] [US2] [A] Vitest in
  `frontend/src/app/features/shared/stale-version-banner/stale-version-banner.spec.ts`:
  `REQ-CH-074: "Show what changed" lists the entries since the held version`,
  `REQ-CH-074: the action is not offered when changes_since is 0`; Playwright in
  `frontend/e2e/history.spec.ts`: `REQ-CH-074: a refused save shows the colleague's change`

### Implementation

- [X] T029 [US2] [A] Add `changes_since` to the 412 Problem Details in
  `backend/src/febio_platform/core/errors.py` and fill it where the setup's version check
  raises (count of entries after the named version, research R9); amend REQ-GR-053 and
  REQ-GR-075 in `specs/011-groups-and-shared-editing/spec.md`
- [X] T030 [US2] [A] In `frontend/src/app/features/shared/stale-version-banner/`: add "Show what
  changed", opening the history panel with `after_version` and the heading of
  [contracts/ui-screens.md](contracts/ui-screens.md)
- [X] T031 [US2] [A] Make T027–T028 pass

**Checkpoint**: The refusal of spec 011 says what changed, not only who.

---

## Phase 5: User Story 4, geometry part (P3)

**Goal**: Upload and import appear in the history.

**Independent Test**: [quickstart.md](quickstart.md), PR A, step 5.

### Tests first

- [X] T032 [P] [US4] [A] Integration tests in `backend/tests/integration/test_setup_history.py`:
  `test_req_ch_013_upload_entry_names_the_uploaded_file_and_not_a_changed_geometry`,
  `test_req_ch_013_upload_with_the_same_file_name_raises_the_version_and_writes_an_entry`,
  `test_req_ch_009_upload_refused_with_503_leaves_no_entry_and_the_earlier_version`,
  `test_req_ch_009_upload_refused_with_503_after_another_change_keeps_its_entry`,
  `test_req_ch_009_upload_refused_with_503_after_an_entry_at_the_same_version_keeps_both`
  (an entry recorded with `repo.record` between the upload and the 503),
  `test_req_ch_014_import_of_a_file_with_equal_name_and_part_count_writes_an_entry`,
  `test_req_ch_015_lost_worker_and_time_limit_write_no_entry`,
  `test_req_ch_014_import_entry_is_by_processing_for_the_uploader_with_files_and_part_counts`,
  `test_req_ch_017_removing_a_failed_upload_writes_one_entry_and_nothing_without_one`,
  `test_req_ch_014_import_entry_counts_removed_inputs_and_lists_no_parts`,
  `test_req_ch_015_failed_import_writes_one_entry_without_a_new_version`,
  `test_req_ch_016_mesh_and_run_operations_write_no_entry`
- [X] T033 [P] [US4] [A] Vitest in `frontend/src/app/features/shared/history-labels.spec.ts`:
  `REQ-CH-071: geometry entries read "Geometry: <old file> → <new file>" and "<n> parts (before:
  <m>)" and are marked "by processing"`

### Implementation

- [X] T034 [US4] [A] In `backend/src/febio_platform/simulation_setup/internal/service.py`
  record `geometry.pending_file` in the upload (always, with `change`) and in
  `dismiss_failed_import`, and in the step that takes a refused upload back call
  `remove_upload_entry` and restore the version only when it returns true, in place of the
  version comparison of spec 011 (research R6); in
  `backend/src/febio_platform/simulation_setup/internal/import_job.py` record the
  `geometry_imported` entry with `geometry.file`, `geometry.parts` and the
  `geometry.removed_*` counts through
  `repo.touch(..., source="processing", kind="geometry_imported")`, always, and
  `geometry_import_failed` through `repo.record` where the job catches the failure of the
  import itself (research R6)
- [X] T035 [P] [US4] [A] Add the geometry labels and the marks "by processing" and "by an
  administrator" to `frontend/src/app/features/shared/history-labels.ts` and the panel
- [X] T036 [US4] [A] Make T032–T033 pass

**Checkpoint**: PR A is complete (US1, US2, geometry).

---

## Phase 6: User Story 3 — History of a material (P2)

**Goal**: User materials have the same history as setups.

**Independent Test**: [quickstart.md](quickstart.md), PR B, steps 1 and 2.

### Tests first

- [X] T037 [P] [US3] [B] Integration tests in
  `backend/tests/integration/test_material_history.py`:
  `test_req_ch_011_name_density_and_parameter_changes_write_entries_with_units`,
  `test_req_ch_007_copied_material_starts_with_copied_from`,
  `test_req_ch_044_predefined_material_has_no_history`,
  `test_req_ch_030_migration_writes_one_baseline_entry_per_user_material`,
  `test_req_ch_061_deleting_a_material_deletes_its_history`; extend
  `test_req_ch_090_...` in `backend/tests/integration/test_history_per_operation.py` to the
  material operations
- [X] T038 [P] [US3] [B] Vitest for the material labels in
  `frontend/src/app/features/shared/history-labels.spec.ts` and Playwright in
  `frontend/e2e/history.spec.ts`: `REQ-CH-070: a user material offers History, a predefined one
  does not`

### Implementation

- [X] T039 [US3] [B] Add `MaterialHistory` to
  `backend/src/febio_platform/materials/internal/models.py` (as T008, with `material_id` FK
  `material.id` `ON DELETE CASCADE`) and migration
  `backend/migrations/versions/NNNN_material_history.py` with one `baseline` row per existing
  user material
- [X] T040 [US3] [B] In `backend/src/febio_platform/materials/internal/repository.py` and
  `service.py`: `touch(material, actor, source, changes)` and `record(...)`; pass the changes
  `material.name`, `material.model`, `material.density`, `material.parameter`,
  `material.hardness`; write `created` and `copied` entries; add `history=` to the material
  entries of `backend/tests/ownership_requests.py`
- [X] T041 [US3] [B] Add `listMaterialHistory` (`GET /materials/{material_id}/history`) to
  `backend/src/febio_platform/materials/router.py`, with 200 and no entries for a predefined
  material; fill `changes_since` in the material's 412 answer; regenerate `backend/openapi.json`
  and `frontend/src/app/core/api/schema.d.ts`
- [X] T042 [US3] [B] In `frontend/src/app/features/materials/`: "History" action and
  last-changed link for user materials; material labels in
  `frontend/src/app/features/shared/history-labels.ts`
- [X] T043 [US3] [B] Make T037–T038 pass

**Checkpoint**: A changed material parameter is traceable.

---

## Phase 7: User Story 4, ownership and sharing (P3)

**Goal**: Transfer and sharing appear in the history without raising the version.

**Independent Test**: [quickstart.md](quickstart.md), PR B, steps 3–5.

### Tests first

- [ ] T044 [P] [US4] [B] Integration tests in `backend/tests/integration/test_setup_history.py`
  and `test_material_history.py`:
  `test_req_ch_020_transfer_writes_owner_entry_by_administrator_without_new_version`,
  `test_req_ch_021_share_and_unshare_write_entries_without_new_version`,
  `test_req_ch_021_sharing_by_the_administrator_command_names_no_account`,
  `test_req_ch_020_administrator_entry_may_hold_an_account_and_system_entry_may_not`,
  `test_req_ch_022_deleting_a_group_writes_unshared_entries_for_its_items`,
  `test_req_ch_022_deleting_a_group_while_an_item_is_shared_with_it_does_not_deadlock` (two
  threads),
  `test_req_ch_022_sharing_committed_between_the_item_and_group_locks_gets_an_unshared_entry`
  (the sharing commits between `lock_items` and the group lock),
  `test_req_ch_020_two_transfers_at_once_record_the_owner_each_one_replaced` (two threads),
  `test_req_ch_020_transfer_to_the_current_owner_writes_no_entry`,
  `test_req_ch_020_transfer_in_the_app_names_the_administrator_and_the_old_owner`

### Implementation

- [ ] T045 [US4] [B] Record `owner_transferred` with `repo.record(..., source="administrator")`
  in the transfer functions of `simulation_setup` and `materials` that
  `backend/src/febio_platform/app/ownership.py` calls: add the optional keyword
  `actor: uuid.UUID | None = None` (if spec 013 has not added it) and write it as the entry's
  account; lock the selected items `FOR UPDATE` in the order of their ids and read each owner
  under that lock, leave out items that already have the new owner (no entry), so that each
  entry has the owner the transfer replaced (research R4)
- [ ] T046 [US4] [B] Record `shared` and `unshared` in `share_setup`, `unshare_setup` and the
  material equivalents of spec 011 (needs its PR 2 and PR 3)
- [ ] T047 [US4] [B] Add `before_group_delete(lock_items, record)` to
  `backend/src/febio_platform/groups/__init__.py`; in the deletion's transaction call every
  `lock_items` before the group row is locked and every `record` after it; register one pair
  each in `simulation_setup/__init__.py` and `materials/__init__.py`: `lock_items` locks the
  items shared with the group in the order of their ids, `record` reads the sharings again,
  locks the items it finds (also one shared between the two calls) and writes `unshared` for
  them (research R10)
- [X] T048 [P] [US4] [B] Add the labels for `owner` and `sharing` to
  `frontend/src/app/features/shared/history-labels.ts` (done with T023: the data model lists
  both codes for setups)
- [ ] T049 [US4] [B] Make T044 pass

**Checkpoint**: PR B is complete.

---

## Phase 8: Polish and cross-cutting

- [X] T050 [P] [A] Update `AGENTS.md`, "Backend rules": every change of a setup or material
  passes its changes to `repo.touch`; a new write operation declares `history=` in
  `backend/tests/ownership_requests.py` (REQ-CH-091)
- [X] T051 [P] [A] Performance check for SC-004: an integration test that inserts 1,000 entries
  and reads the first page with one indexed query, in
  `backend/tests/integration/test_setup_history.py`
- [X] T052 [P] [A] Test `test_req_ch_080_entries_and_responses_hold_no_sign_in_name_or_file_content`
  in `backend/tests/integration/test_setup_history.py`
- [ ] T053 [A] Run [quickstart.md](quickstart.md), PR A, on local compose; tick it in the PR
- [ ] T054 [B] Run [quickstart.md](quickstart.md), PR B, on local compose; tick it in the PR
- [ ] T055 Final quality gate per PR: `uv run ruff check . && uv run ruff format . && uv run mypy
  && uv run lint-imports && uv run pytest --cov` and `-m integration`; frontend lint, `ng test`
  with coverage ≥ 70 %, Playwright + axe (REQ-CH-092)

---

## Dependencies

- Phase 1 → Phase 2 → Phase 3. Phases 4 and 5 need Phase 3 and are independent of each other.
- Phase 6 needs Phase 2 (shared types) and the panel of Phase 3. Phase 7 needs Phase 3 for
  setups and Phase 6 for materials; T046 and T047 also need PR 2 and PR 3 of spec 011.
- Outside this feature: PR 1 of spec 011 before T001.

## Parallel examples

- Phase 2: T003, T004, T005 and T006 are in four different files.
- Phase 3: T014–T018 (tests) in parallel; then T023 (labels) next to T019–T022 (backend).
- Phase 7: T048 (frontend labels) next to T045–T047 (backend).

## Implementation strategy

MVP is Phases 1–3: the history of a setup with the entries of every input, readable by everyone.
Phases 4 and 5 complete PR A. PR B (Phases 6 and 7) follows when PR A is merged; its sharing
tasks wait for spec 011.
