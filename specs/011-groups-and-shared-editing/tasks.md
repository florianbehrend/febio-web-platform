---

description: "Task list for Groups and Shared Editing (spec 011, issue #91)"
---

# Tasks: Groups and Shared Editing

**Input**: Design documents from `specs/011-groups-and-shared-editing/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md),
[data-model.md](data-model.md), [contracts/](contracts/), [quickstart.md](quickstart.md)

**Tests**: Required. Constitution Principle II: acceptance tests from EARS criteria, written
**before** the code they cover. In every phase, write the test tasks first, run them and confirm
they **fail**, then implement. Python names: `def test_req_gr_053_...`. Vitest / Playwright
titles: `it('REQ-GR-075: ...')` / `test('REQ-GR-083: ...')`.

**Organization**: Three pull requests (research R17). Tasks marked **[1]**, **[2]**, **[3]**
belong to that PR. Issues: PR 1 #177, PR 2 #178, PR 3 #179.

| Phase | Story | Priority | PR | Outcome |
|-------|-------|----------|----|---------|
| 1–2 | — | — | 1 | Order with specs 009 and 010, `If-Match` parsing, 428 and 412 answers |
| 3 | US1 | P1 🎯 MVP | 1 | Version on setups and materials; a stale change is refused; conflict banner |
| 4 | — | — | 2 | `groups` module, migration, access decision |
| 5 | US2 | P1 | 2 | Groups and members, API and screens |
| 6 | US3 | P1 | 2 | Shared setups; member and owner-only rights; run and mesh rule |
| 7 | US5 | P1 | 2, 3 | Four-caller and group checks in CI |
| 8 | US6 | P3 | 2 | The `groups` administrator command |
| 9 | US4 | P2 | 3 | Shared materials |
| 10 | — | — | 1–3 | Spec amendments, AGENTS.md, gates, quickstart |

User Story 5 is checked per PR: its setup and group rows come with PR 2, its material rows with
PR 3.

## Format: `[ID] [P?] [Story] [PR] Description`

- **[P]**: Parallelizable (different files, no unfinished dependency).
- **[Story]**: US1–US6 from spec.md. Setup / Foundational / Polish: no story label.
- **[PR]**: [1], [2] or [3] (research R17).
- Paths relative to the repository root.

## Rules that apply to every task

- Follow [research.md](research.md) **R1–R17**. No new library, so no ADR.
- Order of checks for every item change ([data-model.md](data-model.md)): validate the body,
  lock the row, 404, decide access, compare `If-Match`, write. An outsider always gets the
  refusal of spec 006, byte for byte (REQ-GR-033, REQ-GR-055, SC-003).
- `groups` imports only `identity` and `core`; features use only its public surface (R1).
  `core` stays free of feature imports (R4).
- Responses carry account identifiers and display names, never sign-in names (REQ-GR-110). Log
  events carry identifiers only, never names (REQ-GR-111).
- Endpoints that use the database are `def`; errors are `ProblemError`; routers are added with
  `identity.include_protected`.
- After an API change: `uv run python -m febio_platform.app.export_openapi > openapi.json` and
  regenerate `frontend/src/app/core/api/schema.d.ts`.
- Migrations take the next free number on `main` when the PR is opened (R16; `0015` is the last
  one today). Each has a working `downgrade`.
- Test data uses Anna, Bert, Clara, Dora and "O-ring team" ([spec.md](spec.md)); nothing from
  the project partner.

## Later specs that change this one

Specs 013 and 014 were approved after this spec and build on it. Implement this spec as written
and leave their parts to them, but do not close the doors they need:

| Spec | What it changes here | Where | Consequence for these tasks |
|------|----------------------|-------|-----------------------------|
| 014 (#175) | `repo.touch(setup, actor)` becomes `touch(setup, actor, source, changes, kind=…)` and writes a history entry (014 research R3) | PR A of 014 | Keep `touch` the only place that raises the version (T019), so 014 changes one function |
| 014 (#175) | A call that changes no stored data raises no version; amends REQ-GR-051 (014 R3, T002, T012) | PR A of 014 | Not required here. Where a service function already returns early on an unchanged value, do not add a `touch` (T020) |
| 014 (#175) | The 412 body gains `changes_since`; REQ-GR-053 and REQ-GR-075 offer "Show what changed" (014 R9) | PR A of 014 | Build the 412 body as a schema with named extension members (T008), so a member can be added |
| 014 (#175) | The rollback of a refused upload uses "no later history entry" instead of the version comparison of R6 (014 R6) | PR A of 014 | Keep the rollback in one function (T022) |
| 014 (#176) | Deleting a group writes history entries through callbacks that the features register with `groups` (`before_group_delete`, 014 R10) | PR B of 014 | Delete a group in one service function that takes the group lock and then deletes (T042), so 014 can put its callbacks before it |
| 013 (#174) | An administrator repairs groups and shares items of deactivated owners in the app (REQ-AD-040 to REQ-AD-046); amends REQ-GR-100, REQ-GR-110, REQ-GR-120, REQ-GR-121 | PR 3 of 013 | Keep the administrator paths (`share_as_administrator`, `make_manager`, `delete_group`) in the public surfaces (T060, T065), so the `/admin` operations call the same code as the command |
| 013 (#174) | The four-caller checks gain the caller `administrator_outsider` (REQ-AD-092) | PR 3 of 013 | Define the callers as an enum in `backend/tests/ownership_requests.py` (T057), so a fifth caller is one more member |

---

## Phase 1: Setup (PR 1)

- [ ] T001 [1] Agree the order with the run operations of spec 010 (issues #105, #106): list in
  the PR description which run operations are on `main` when PR 1 opens. Those get
  `needs_version=False` here; for the others, the run PR adds the mark (plan, "Order with mesh
  generation and runs")
- [ ] T002 [1] List the callers of `repo.touch` in
  `backend/src/febio_platform/simulation_setup/internal/` and sort them in the PR description
  into inputs (raise the version: `service.py`, `import_job.py`) and mesh results (must not:
  `mesh_service.py` `start_mesh_generation`, `delete_mesh`, `dismiss_mesh_failure`,
  `reconcile_mesh_generation`, and `mesh_job.py` `_run`; REQ-GR-050, REQ-GR-054)

---

## Phase 2: Foundational for PR 1 (blocks User Story 1)

### Tests first

- [ ] T003 [P] [1] Unit tests in `backend/tests/unit/test_http_preconditions.py`:
  `test_req_gr_052_missing_if_match_is_none`,
  `test_req_gr_052_quoted_version_is_parsed`,
  `test_req_gr_052_malformed_or_star_if_match_is_400`
- [ ] T004 [P] [1] Contract test in `backend/tests/contract/test_error_shape.py`:
  `test_req_gr_053_precondition_failed_has_extension_members` (`current_version`,
  `last_changed_by`, `last_changed_at`, `last_changed_by_me`, `last_change_source`) and
  `test_req_gr_052_precondition_required_is_problem_details`

### Implementation

- [ ] T005 [1] Create `backend/src/febio_platform/core/http_preconditions.py`:
  `if_match_version(request) -> int | None`, a FastAPI dependency that accepts `"<n>"` with
  `n >= 1` and answers 400 "invalid input" for a malformed value or `*` (research R6)
- [ ] T006 [1] In the same file: `PreconditionRequired` and `PreconditionFailed(current_version,
  last_changed_by, last_changed_at, last_changed_by_me, last_change_source)`
- [ ] T007 [1] Map both in `backend/src/febio_platform/core/errors.py`: 428, title "Precondition
  Required", detail "Send the version of the item in If-Match."; 412, title "Precondition
  Failed", with the extension members ([contracts/rest-api.md](contracts/rest-api.md))
- [ ] T008 [1] Add a `PreconditionFailedProblem` schema for the 412 body, so `openapi.json`
  documents its members and spec 014 can add `changes_since`

**Checkpoint**: T003 and T004 pass.

---

## Phase 3: User Story 1 — A change never silently overwrites someone else's change (P1) 🎯 MVP

**Goal**: Every change of a setup or material names its version; a missing version is refused
with 428, an old one with 412, after the access check. Screens send changes of one item one
after the other and show who changed the item.

**Independent Test**: [quickstart.md](quickstart.md), PR 1, steps 1–5.

### Tests first

- [ ] T009 [P] [US1] [1] Integration tests in `backend/tests/integration/test_version_check.py`
  for every operation of `OWNER_ONLY_REQUESTS` with `needs_version=True` (renamed to
  `ITEM_WRITE_REQUESTS` in T057):
  `test_req_gr_052_every_item_write_without_if_match_is_428_and_changes_nothing`,
  `test_req_gr_053_every_item_write_with_an_old_version_is_412_and_changes_nothing`,
  `test_req_gr_123_every_write_operation_is_marked_for_the_version_check`
- [ ] T010 [P] [US1] [1] Integration tests in the same file:
  `test_req_gr_050_setup_starts_at_version_1_and_is_returned_with_etag`,
  `test_req_gr_051_accepted_change_raises_version_and_records_last_changed_by`,
  `test_req_gr_053_refusal_names_the_last_change_and_whether_it_was_mine`,
  `test_req_gr_055_outsider_without_if_match_gets_403_not_428`,
  `test_req_gr_054_mesh_operations_need_no_version_and_change_no_version_or_last_change`,
  `test_req_gr_054_create_copy_and_duplicate_need_no_version`,
  `test_req_gr_050_material_version_is_the_etag_and_two_changes_on_one_version_refuse_the_second`,
  `test_req_gr_113_stale_change_writes_one_version_conflict_event_with_both_versions`,
  `test_req_gr_113_missing_version_writes_one_version_missing_event`
- [ ] T011 [P] [US1] [1] Integration tests in `backend/tests/integration/test_geometry_import.py`:
  `test_req_gr_051_import_raises_the_version_for_the_uploader_as_processing`,
  `test_req_gr_051_change_made_before_the_parts_arrived_is_refused`,
  `test_req_gr_051_refused_upload_restores_the_version_when_no_change_came_between` (also
  asserts `last_changed_by`, `last_change_source` and `updated_at`; the change before the upload
  is an import, so its source is `processing`)
- [ ] T012 [P] [US1] [1] Unit test in `backend/tests/unit/test_import_params.py`:
  `test_req_gr_051_import_params_without_requested_by_still_load` (jobs submitted before the
  deploy, research R7)
- [ ] T013 [P] [US1] [1] Contract test in `backend/tests/contract/test_ownership_openapi.py`:
  `test_req_gr_052_item_writes_document_412_and_428`,
  `test_req_gr_050_items_carry_version_and_last_change`
- [ ] T014 [P] [US1] [1] Vitest in `frontend/src/app/core/api/problem.spec.ts` and
  `frontend/src/app/core/api/api-client.spec.ts`:
  `REQ-GR-053: a 412 answer returns the extension members`,
  `REQ-GR-052: ifMatch sends the quoted version`
- [ ] T015 [P] [US1] [1] Vitest in `frontend/src/app/features/setups/setup.store.spec.ts`:
  `REQ-GR-083: two saves of one setup go one after the other with the version of the previous answer`,
  `REQ-GR-083: a 412 discards the queued saves`
- [ ] T016 [P] [US1] [1] Vitest in
  `frontend/src/app/features/shared/stale-version-banner/stale-version-banner.spec.ts`:
  `REQ-GR-075: names the other account and the time`,
  `REQ-GR-075: says that the uploaded geometry has been imported`,
  `REQ-GR-075: says that the user changed the item in another tab`,
  `REQ-GR-075: the reload action says that typed values are discarded`
- [ ] T017 [P] [US1] [1] Playwright + axe with the API stubbed in `frontend/e2e/version.spec.ts`:
  `REQ-GR-075: a stale save shows the banner and keeps the typed values`,
  `REQ-GR-083: leaving two fields in a row is never refused`,
  `REQ-GR-074: the workspace header shows "Last changed by"`

### Implementation

- [ ] T018 [US1] [1] Migration `backend/migrations/versions/NNNN_item_version.py`: `setup.version`
  integer not null default 1 `CHECK (version >= 1)`; `setup.last_changed_by` uuid null FK
  `account.id`; `setup.last_change_source` text null, `request` or `processing`;
  `material.last_changed_by` uuid null FK `account.id` ([data-model.md](data-model.md));
  update `backend/src/febio_platform/simulation_setup/internal/models.py` and
  `backend/src/febio_platform/materials/internal/models.py`
- [ ] T019 [US1] [1] In `backend/src/febio_platform/simulation_setup/internal/repository.py`:
  `touch(setup, actor, source="request")` raises `version`, sets `last_changed_by`,
  `last_change_source` and `updated_at`. It is the only place that raises a setup's version
- [ ] T020 [US1] [1] Pass `actor` to every `repo.touch` of the input changes in
  `backend/src/febio_platform/simulation_setup/internal/service.py`; in `mesh_service.py` and
  `mesh_job.py` remove the `repo.touch` calls: mesh operations and finished meshes change
  neither `setup.version`, `last_changed_by` nor `setup.updated_at` (the mesh keeps its own
  `mesh.updated_at`), so "last changed" names the last change of an input (T002, REQ-GR-054,
  REQ-GR-061). The setup list is then ordered by input changes only
- [ ] T021 [US1] [1] `lock_setup_for_change(session, setup_id, actor, *, expected_version)` and
  `lock_material_for_change(…, expected_version)`: after the owner check, `None` raises
  `PreconditionRequired`, another version raises `PreconditionFailed` with the last change;
  `expected_version` has no default, so no caller can forget it. Callers that need no version
  (REQ-GR-054) pass the sentinel `NO_VERSION_CHECK`, which skips only the comparison, never the
  owner check: `start_mesh_generation`, `delete_mesh` and `dismiss_mesh_failure` in
  `mesh_service.py` (every call there), and sharing from PR 2 and PR 3 on (T050 and the material
  equivalents). The import job uses `lock_setup` and is not affected;
  log `version_missing` / `version_conflict` (REQ-GR-113,
  [contracts/configuration-and-logs.md](contracts/configuration-and-logs.md)). Changes that look
  up a part or contact first compare after `check_owner`, so 404 still comes first
  (REQ-OW-023)
- [ ] T022 [US1] [1] Geometry upload in `backend/src/febio_platform/simulation_setup/internal/service.py`
  (`_start_geometry_upload`): the rollback after an unavailable queue (503) restores `version`,
  `last_changed_by`, `last_change_source` and `updated_at` while the version is still the one it
  set (research R6), in one function
- [ ] T023 [US1] [1] `GeometryImportParams.requested_by: UUID | None = None`; the upload passes the
  actor; `import_job.py` calls `repo.touch(setup, requested_by, source="processing")`
  (research R7)
- [ ] T024 [US1] [1] Materials: `backend/src/febio_platform/materials/internal/service.py` sets
  `last_changed_by` where it raises `version`; `updateMaterial` and `deleteMaterial` compare the
  version. Materials have no `last_change_source` column: no job changes a material, so their
  412 always reports `request`
- [ ] T025 [US1] [1] Routers `backend/src/febio_platform/simulation_setup/router.py` and
  `backend/src/febio_platform/materials/router.py`: every operation listed in
  [contracts/rest-api.md](contracts/rest-api.md), PR 1, takes `Depends(if_match_version)` and
  passes it to the service; `getSetup`, `getMaterial` and successful writes return
  `ETag: "<version>"`; document 412 and 428
- [ ] T026 [US1] [1] Schemas: `SetupSummary`, `SetupDetail` and `MaterialView` gain `version`
  (setups), `last_changed_by` (display name or null, via `identity`) and `last_changed_at`
- [ ] T027 [US1] [1] `backend/tests/ownership_requests.py`: each entry gains `needs_version: bool`;
  `startSetupMesh`, `deleteSetupMesh`, `dismissSetupMeshFailure` and the run operations of T001
  set it to `False`; regenerate `backend/openapi.json` and
  `frontend/src/app/core/api/schema.d.ts`
- [ ] T028 [US1] [1] Frontend `frontend/src/app/core/api/api-client.ts` (`ifMatch` option) and
  `frontend/src/app/core/api/problem.ts` (412 members)
- [ ] T029 [US1] [1] `frontend/src/app/features/setups/setup.store.ts`: keep the last version,
  send it with every write, one queue of writes per setup (research R15); the material dialog
  and `frontend/src/app/features/materials/material-library.ts` do the same per material
- [ ] T030 [US1] [1] Create `frontend/src/app/features/shared/stale-version-banner/` with the
  texts of [contracts/ui-screens.md](contracts/ui-screens.md), role `alert`, focus on the banner,
  one action **Discard my changes and reload**; use it in
  `frontend/src/app/features/setups/setup-workspace/` and the material dialog
- [ ] T031 [US1] [1] "Last changed by Bert, 14:02" in the workspace header and in the rows of the
  material library (REQ-GR-074)

**Checkpoint**: PR 1 is complete; T009–T017 pass.

---

## Phase 4: Foundational for PR 2 (blocks User Stories 2, 3, 5, 6)

### Tests first

- [ ] T032 [P] [2] Unit tests in `backend/tests/unit/test_access_decision.py` for the table of
  research R4: `test_req_gr_030_member_may_change`,
  `test_req_gr_031_member_may_not_delete`,
  `test_req_gr_032_member_may_not_share`,
  `test_req_gr_035_members_keep_changing_while_the_owner_is_deactivated`,
  `test_req_gr_035_nobody_deletes_or_shares_while_the_owner_is_deactivated`,
  `test_req_gr_036_item_without_owner_is_outsider_for_everyone`
- [ ] T033 [P] [2] Architecture test: add `groups` to `MODULES` in
  `backend/tests/architecture/test_module_layout.py`;
  `test_req_gr_124_groups_imports_only_identity_and_core`

### Implementation

- [ ] T034 [2] `backend/src/febio_platform/core/ownership.py`: `Access`, `Need`,
  `decide(owner_id, owner_active, shared_group_ids, actor, actor_group_ids)`,
  `allows(access, need, owner_active)` (research R4)
- [ ] T035 [2] Create the module `backend/src/febio_platform/groups/` (`__init__.py` with a
  docstring, `schemas.py`, `router.py`, empty `internal/__init__.py`, `internal/models.py`,
  `repository.py`, `service.py`, `errors.py`); in `backend/pyproject.toml` a `forbidden`
  contract for `febio_platform.groups.internal` and the `groups` layer between the feature
  modules and `identity` (research R1)
- [ ] T036 [2] Migration `backend/migrations/versions/NNNN_groups_and_setup_share.py`:
  `account_group` (`id` uuid PK; `name` text not null, 1–80 characters after trimming, unique
  index on `lower(name)`; `created_at`), `group_member` (`group_id` FK `ON DELETE CASCADE`,
  `account_id` FK `account.id`, PK both, index on `account_id`; `manager` boolean not null
  default false; `added_at`), `setup_share` (`setup_id` FK `setup.id` `ON DELETE CASCADE`,
  `group_id` FK `account_group.id` `ON DELETE CASCADE`, PK both, index on `group_id`;
  `shared_at`) ([data-model.md](data-model.md))
- [ ] T037 [2] Public surface of `groups` ([contracts/module-interfaces.md](contracts/module-interfaces.md)):
  `groups_of(session, account_id)`, `is_member`, `is_manager`, `group_refs`, `GroupRef`; each
  takes the caller's `Session` first (research R3)
- [ ] T038 [2] `identity`: `active_accounts()` in `backend/src/febio_platform/identity/__init__.py`
  and `listAccounts` (`GET /api/v1/accounts`) in its router, active accounts only, sorted by
  display name, no sign-in names (REQ-GR-011, research R10)

**Checkpoint**: T032 and T033 pass; `uv run lint-imports` is green.

---

## Phase 5: User Story 2 — A designer creates a group and manages its members (P1)

**Goal**: Every signed-in user creates groups; managers manage them; everyone sees them.

**Independent Test**: [quickstart.md](quickstart.md), PR 2, steps 1 and 2.

### Tests first

- [ ] T039 [P] [US2] [2] Integration tests in `backend/tests/integration/test_groups.py`:
  `test_req_gr_001_creator_is_the_only_member_and_manager`,
  `test_req_gr_002_name_is_trimmed_and_1_to_80_characters`,
  `test_req_gr_003_name_taken_ignoring_case_is_409`,
  `test_req_gr_004_manager_adds_renames_removes_and_names_managers`,
  `test_req_gr_005_member_is_added_without_accepting`,
  `test_req_gr_006_member_leaves`,
  `test_req_gr_007_last_manager_cannot_leave_or_step_down`,
  `test_req_gr_007_two_managers_stepping_down_at_once_refuse_the_second`,
  `test_req_gr_008_deleting_a_group_removes_its_sharings_and_keeps_the_items`,
  `test_req_gr_009_non_manager_is_refused_and_the_group_is_unchanged`,
  `test_req_gr_010_every_user_lists_groups_with_members_managers_and_deactivated`,
  `test_req_gr_011_list_accounts_returns_active_accounts_without_sign_in_names`,
  `test_req_gr_012_deactivated_account_stays_a_member`,
  `test_req_gr_081_deactivated_account_cannot_be_added`,
  `test_req_gr_111_each_group_change_writes_one_event_without_names`
- [ ] T040 [P] [US2] [2] Vitest in `frontend/src/app/features/groups/group-list.spec.ts` and
  `frontend/src/app/features/groups/group-page.spec.ts`:
  `REQ-GR-077: my groups come first, then the others, with member counts`,
  `REQ-GR-078: managers see manager actions, members see Leave group`,
  `REQ-GR-079: deleting a group states how many items lose the sharing`,
  `REQ-GR-081: the add-member list holds only active accounts not yet in the group`,
  `REQ-GR-007: the last manager leaving shows the message`
- [ ] T041 [P] [US2] [2] Playwright + axe in `frontend/e2e/groups.spec.ts`:
  `REQ-GR-077: create a group from the Groups screen`,
  `REQ-GR-082: groups screens pass axe in light and dark theme`

### Implementation

- [ ] T042 [US2] [2] `backend/src/febio_platform/groups/internal/service.py`: create, rename,
  delete, add member, set manager, remove member and leave. Every change locks the
  `account_group` row first and counts managers after the lock (research R9); the unique index
  maps to 409 "A group named “…” already exists."; `NotGroupManager` → 403 "Only a manager of
  this group can change it.", `LastManager` → 409 "Name another manager first, or delete the
  group." (research R5). Deletion is one function that locks and then deletes (see "Later specs",
  014 R10)
- [ ] T043 [US2] [2] `backend/src/febio_platform/groups/router.py`: the eight group operations
  of [contracts/rest-api.md](contracts/rest-api.md) with `GroupSummary` and `GroupDetail`;
  include the router with `identity.include_protected` in
  `backend/src/febio_platform/app/main.py`
- [ ] T044 [US2] [2] Log events `group_created`, `group_renamed`, `group_deleted`,
  `group_member_added`, `group_member_removed`, `group_manager_changed`,
  `group_change_refused` ([contracts/configuration-and-logs.md](contracts/configuration-and-logs.md))
- [ ] T045 [US2] [2] Frontend: create `frontend/src/app/features/groups/` (group list, group page,
  create/rename dialog, add-member dialog); routes `groups` and `groups/:groupId` in
  `frontend/src/app/app.routes.ts`; a **Groups** entry in the navigation in
  `frontend/src/app/app.html` ([contracts/ui-screens.md](contracts/ui-screens.md))

**Checkpoint**: T039–T041 pass.

---

## Phase 6: User Story 3 — A team edits a shared setup together (P1)

**Goal**: The owner shares a setup with their groups; members change it like the owner; only
the owner deletes and shares; outsiders hear what they hear today.

**Independent Test**: [quickstart.md](quickstart.md), PR 2, steps 3–6 and 8.

### Tests first

- [ ] T046 [P] [US3] [2] Integration tests in `backend/tests/integration/test_setup_sharing.py`:
  `test_req_gr_020_owner_shares_with_own_groups_only`,
  `test_req_gr_021_non_owner_or_foreign_group_is_refused`,
  `test_req_gr_022_owner_or_group_manager_takes_the_sharing_back`,
  `test_req_gr_022_owner_takes_back_a_sharing_with_a_group_they_left`,
  `test_req_gr_024_duplicate_of_a_shared_setup_is_shared_with_nobody`,
  `test_req_gr_025_transfer_keeps_the_sharings`,
  `test_req_gr_026_sharing_needs_no_version_and_does_not_raise_it`,
  `test_req_gr_030_member_changes_every_input`,
  `test_req_gr_031_member_delete_is_403_owner_only`,
  `test_req_gr_032_member_share_is_403_owner_only`,
  `test_req_gr_033_outsider_and_other_group_member_get_todays_refusal_byte_for_byte`,
  `test_req_gr_034_change_after_unsharing_is_refused_as_outsider`,
  `test_req_gr_035_members_change_while_the_owner_is_deactivated`,
  `test_req_gr_060_items_state_owned_may_change_may_delete_may_share_and_shared_with`,
  `test_req_gr_061_items_carry_last_changed_by_and_time`,
  `test_req_gr_091_member_starts_deletes_and_dismisses_the_mesh`,
  `test_req_gr_090_owner_and_members_may_start_runs_outsiders_may_not` (calls `may_start_runs`
  as owner, member, outsider and member of another group, whether or not run operations exist),
  `test_req_gr_112_refusal_event_states_member_and_need`
- [ ] T047 [P] [US3] [2] Vitest in `frontend/src/app/features/shared/share-dialog/share-dialog.spec.ts`
  and `frontend/src/app/features/setups/setup-list/setup-list.spec.ts`:
  `REQ-GR-073: one choice per group, left groups only removable`,
  `REQ-GR-073: no group yet links to creating one`,
  `REQ-GR-070: with "Show everyone's" off the list shows shared setups`,
  `REQ-GR-071: a shared row shows the owner and the groups`,
  `REQ-GR-072: delete and share only when allowed`,
  `REQ-GR-076: a member who lost access sees the refusal and a read-only setup`,
  `REQ-GR-080: Share with this group lists only own setups not yet shared`
- [ ] T048 [P] [US3] [2] Playwright + axe in `frontend/e2e/sharing.spec.ts`:
  `REQ-GR-073: Anna shares a setup with O-ring team`,
  `REQ-GR-072: Bert edits the shared setup and is offered no delete or share`

### Implementation

- [ ] T049 [US3] [2] `simulation_setup`: model `SetupShare` in `internal/models.py`;
  `lock_setup_for_change(…, need=Need.CHANGE, expected_version)` reads the owner's state, the
  setup's sharings and `groups.groups_of(session, actor)` after the lock and calls `decide` /
  `allows`; `check_owner` stays as a wrapper for `need=DELETE`; `OwnerOnlyAction` → 403 with
  "Only the owner can delete this setup." / "Only the owner can change who this setup is shared
  with." (research R4, R5)
- [ ] T050 [US3] [2] `share_setup` / `unshare_setup` in
  `backend/src/febio_platform/simulation_setup/internal/service.py` (lock the setup, no version,
  idempotent, 422 for a group that is not one of the owner's, manager check through
  `groups.is_manager`) and `shareSetup` / `unshareSetup` in the router; log `item_shared` /
  `item_unshared`
- [ ] T051 [US3] [2] Responses: `SetupSummary` and `SetupDetail` gain `owned_by_me`,
  `may_delete`, `may_share`, `shared_with`; `may_change` includes members; lists compute
  `groups_of(viewer)` once and the sharings of all listed setups in one query (research R8)
- [ ] T052 [US3] [2] Mesh operations in `backend/src/febio_platform/simulation_setup/internal/mesh_service.py`
  use `need=Need.CHANGE` (REQ-GR-091); export `may_start_runs(setup_id, actor)` from
  `backend/src/febio_platform/simulation_setup/__init__.py` (research R14); if run operations
  exist on `main` (T001), use it for start, cancel, delete and settings (REQ-GR-090)
- [ ] T053 [US3] [2] Frontend: create `frontend/src/app/features/shared/share-dialog/`; **Share**
  in `setup-list` and the workspace header; labels from `owned_by_me` in
  `frontend/src/app/features/shared/own-items.ts` and `owner-label`; the "Share with this group"
  dialog on the group page (setups tab); read-only after a 403 (REQ-GR-076)

**Checkpoint**: T046–T048 pass.

---

## Phase 7: User Story 5 — The rule holds for every client and every future endpoint (P1)

**Goal**: CI calls every item write as owner, member, outsider and member of another group, and
every group write as manager, member and non-member, and fails for an undeclared operation.

**Independent Test**: `uv run pytest tests/contract -k req_gr` and `uv run pytest -m integration
-k "req_gr_120 or req_gr_121"`; add an unlisted operation and see the contract test fail.

### Tests first

- [ ] T054 [P] [US5] [2] Contract tests in `backend/tests/contract/test_ownership_coverage.py`:
  `test_req_gr_122_every_write_under_setups_materials_and_groups_is_declared`,
  `test_req_gr_122_create_group_is_on_the_open_list`,
  `test_req_gr_122_an_undeclared_group_operation_fails_the_check`
- [ ] T055 [P] [US5] [2] Integration tests in `backend/tests/integration/test_ownership_enforced.py`
  (replacing the REQ-OW-060 tests): `test_req_gr_120_every_setup_write_gives_the_declared_answer_to_each_caller`,
  `test_req_gr_120_refused_calls_leave_the_setup_unchanged`,
  `test_req_gr_121_every_group_write_gives_the_declared_answer_to_each_caller`. The two
  REQ-OW-060 material tests of this file stay, for owner and outsider, until T056 replaces them
- [ ] T056 [P] [US5] [3] Same file: `test_req_gr_120_every_material_write_gives_the_declared_answer_to_each_caller`,
  `test_req_gr_120_refused_calls_leave_the_material_unchanged`; they replace the REQ-OW-060
  material tests

### Implementation

- [ ] T057 [US5] [2] Restructure `backend/tests/ownership_requests.py` (research R12):
  `ITEM_WRITE_REQUESTS` replaces `OWNER_ONLY_REQUESTS`; each entry keeps `needs_version` (T027)
  and gains `expect: dict[Caller, int]` for `Caller` = `OWNER`, `MEMBER`, `OUTSIDER`,
  `OTHER_GROUP_MEMBER` (an enum, see "Later specs", 013); in PR 2 the material entries declare
  `OWNER` and `OUTSIDER` only and stay in the REQ-OW-060 material tests (T055);
  `GROUP_WRITE_REQUESTS` for `MANAGER`, `MEMBER`, `NON_MEMBER`; `createGroup` joins `OPEN_TO_EVERY_USER`; rows for `shareSetup` and
  `unshareSetup`; the integration fixture in `backend/tests/integration/conftest.py` builds
  Anna's setup and material, "O-ring team" with Bert, a second group with Dora, Clara in no
  group. Update the header docstring and `AGENTS.md` ("Backend rules")
- [ ] T058 [US5] [3] Rows for `shareMaterial` and `unshareMaterial`; the material entries get
  their `MEMBER` and `OTHER_GROUP_MEMBER` answers

**Checkpoint**: T054 and T055 pass in PR 2; T056 in PR 3.

---

## Phase 8: User Story 6 — The administrator repairs a group (P3)

**Goal**: A command on the server lists groups, names a manager, deletes a group, and shares or
unshares any item that has an owner.

**Independent Test**: [quickstart.md](quickstart.md), PR 2, step 7.

### Tests first

- [ ] T059 [P] [US6] [2] Integration tests in `backend/tests/integration/test_groups_command.py`:
  `test_req_gr_100_list_shows_groups_with_managers_and_members`,
  `test_req_gr_100_make_manager_names_an_active_member`,
  `test_req_gr_101_non_member_deactivated_or_unknown_account_changes_nothing_and_exits_1`,
  `test_req_gr_100_share_and_unshare_an_item_of_a_deactivated_owner`,
  `test_req_gr_101_predefined_or_unowned_item_cannot_be_shared`,
  `test_req_gr_102_delete_reports_the_sharings_lost`,
  `test_req_gr_114_each_run_writes_one_event_without_names`

### Implementation

- [ ] T060 [US6] [2] Public surfaces for the command: `list_groups_detail`, `make_manager`,
  `delete_group` in `backend/src/febio_platform/groups/__init__.py`;
  `setups_shared_with(group_id)`, `share_as_administrator`, `unshare_as_administrator` in
  `backend/src/febio_platform/simulation_setup/__init__.py` (research R13; spec 013 PR 3 calls
  the same functions)
- [ ] T061 [US6] [2] Create `backend/src/febio_platform/app/groups.py` with the subcommands
  `list`, `make-manager`, `delete`, `share`, `unshare` of
  [contracts/groups-cli.md](contracts/groups-cli.md); exit code 1 with one line and nothing
  changed for every refusal of REQ-GR-101; one `groups_admin_command` event per run; add it to
  "Commands" in `AGENTS.md`

**Checkpoint**: PR 2 is complete; T039–T041, T046–T048, T054, T055 and T059 pass.

---

## Phase 9: User Story 4 — A team edits a shared material together (P2)

**Goal**: Materials follow the rule of setups; predefined materials and materials without an
owner cannot be shared.

**Independent Test**: [quickstart.md](quickstart.md), PR 3.

### Tests first

- [ ] T062 [P] [US4] [3] Integration tests in `backend/tests/integration/test_material_sharing.py`:
  `test_req_gr_030_member_changes_values_and_name`,
  `test_req_gr_031_member_delete_is_403_owner_only`,
  `test_req_gr_032_member_share_is_403_owner_only`,
  `test_req_gr_033_outsider_gets_todays_refusal_byte_for_byte`,
  `test_req_gr_023_predefined_or_unowned_material_cannot_be_shared`,
  `test_req_gr_024_copy_of_a_shared_material_is_shared_with_nobody`,
  `test_req_gr_070_default_view_holds_own_shared_unowned_and_predefined`,
  `test_req_gr_008_deleting_a_group_removes_material_sharings`
- [ ] T063 [P] [US4] [3] Vitest in `frontend/src/app/features/materials/material-library.spec.ts`:
  `REQ-GR-071: a shared material shows the owner and the groups`,
  `REQ-GR-072: no Share for predefined or unowned materials`,
  `REQ-GR-080: Share with this group lists only own materials not yet shared`

### Implementation

- [ ] T064 [US4] [3] Migration `backend/migrations/versions/NNNN_material_share.py`:
  `material_share` as `setup_share`, with `material_id` FK `material.id` `ON DELETE CASCADE`;
  model `MaterialShare` in `backend/src/febio_platform/materials/internal/models.py`
- [ ] T065 [US4] [3] `lock_material_for_change(…, need=, expected_version)` with the access
  decision; `share_material` / `unshare_material` (422 for predefined or unowned, REQ-GR-023);
  `shareMaterial` / `unshareMaterial` in `backend/src/febio_platform/materials/router.py`;
  `MaterialView` gains the fields of T051; `materials_shared_with(group_id)`,
  `share_as_administrator`, `unshare_as_administrator` in
  `backend/src/febio_platform/materials/__init__.py`, used by `app/groups.py`
- [ ] T066 [US4] [3] Frontend: **Share** and the labels in
  `frontend/src/app/features/materials/material-library.ts`; the materials tab of "Share with
  this group"; the material choice for a part uses the default view of REQ-GR-070

**Checkpoint**: PR 3 is complete; T056, T062 and T063 pass.

---

## Phase 10: Polish and cross-cutting

- [ ] T067 [P] [1] Amend `specs/003-simulation-input-setup/spec.md`: REQ-SI-096 and every
  requirement that changes a setup or material need the version; the `*_changed` log events gain
  `version`
- [ ] T068 [P] [2] Amend `specs/006-resource-ownership/spec.md` for setups: the assumption "One
  kind of user", the clarification of 2026-12-05, REQ-OW-014, REQ-OW-031 to REQ-OW-033,
  REQ-OW-035, REQ-OW-044, REQ-OW-050, REQ-OW-060, REQ-OW-061 (`createGroup` on the open list,
  `/api/v1/groups` covered) and the assumption on runs; amend REQ-ME-060 in
  `specs/009-mesh-generation/spec.md` (REQ-GR-091)
- [ ] T069 [P] [3] Remaining amendments of spec 006 for materials (REQ-OW-020 wording kept,
  REQ-OW-035 for the library)
- [ ] T070 [P] [1] [2] `AGENTS.md`, in the PR that changes the rule. PR 1, "Backend rules":
  `lock_*_for_change(…, expected_version=)` and `NO_VERSION_CHECK`, writes read `If-Match`,
  `repo.touch(setup, actor)`, and `needs_version` for each entry of
  `backend/tests/ownership_requests.py`. PR 2: "Module rules" (the `groups` layer), "Backend
  rules" (`need=`, the four-caller table), "Repository layout" (`groups/`) and "Commands"
  (`groups`)
- [ ] T071 [P] [2] `test_req_gr_110_no_response_of_the_test_run_holds_another_users_sign_in_name`
  and `test_req_gr_111_log_holds_no_names_or_secrets` in
  `backend/tests/integration/test_groups.py` (SC-006, SC-007)
- [ ] T072 [1] [2] [3] Run [quickstart.md](quickstart.md) for the PR on local compose; tick it in
  the PR description
- [ ] T073 [1] [2] [3] Final quality gate per PR: `uv run ruff check . && uv run ruff format . &&
  uv run mypy && uv run lint-imports && uv run pytest --cov` and `-m integration`; frontend
  lint, `ng test` with coverage ≥ 70 %, Playwright + axe (REQ-GR-124)

---

## Dependencies

- Phase 1 → Phase 2 → Phase 3 (PR 1).
- Phase 4 needs PR 1 on `main`. Phase 5 needs Phase 4. Phases 6, 7 (PR 2 part) and 8 need
  Phase 5; Phase 8 also needs T050.
- Phase 9 needs PR 2 on `main`; T056 and T058 belong to it.
- Phase 10: each task lands with its PR.
- Outside this feature: the run operations of spec 010 (T001, T052). Spec 014 PR A (#175)
  needs PR 1; spec 014 PR B (#176) and spec 013 PR 3 (#174) need PR 2 and PR 3.

## Parallel examples

- Phase 3: T009–T017 (tests) in seven files at once; then T028–T031 (frontend) next to
  T019–T027 (backend).
- Phase 5: T039, T040 and T041 at once; T045 (frontend) next to T042–T044.
- Phase 6: T046, T047 and T048 at once; T053 next to T049–T052.

## Implementation strategy

MVP is PR 1 (Phases 1–3): two tabs or two people no longer overwrite each other, before groups
exist. PR 2 (Phases 4–8) delivers groups and shared setups with the CI checks and the command;
PR 3 (Phase 9 and the material parts of Phases 7 and 10) adds shared materials and closes #91.
