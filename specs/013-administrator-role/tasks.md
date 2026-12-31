---

description: "Task list for Administrator Role in the App (spec 013, issue #131)"
---

# Tasks: Administrator Role in the App

**Input**: Design documents from `specs/013-administrator-role/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md),
[data-model.md](data-model.md), [contracts/](contracts/), [quickstart.md](quickstart.md)

**Tests**: Required. Constitution Principle II: acceptance tests from EARS criteria, written
**before** the code they cover. In every phase, write the test tasks first, run them and confirm
they **fail**, then implement. Python names: `def test_req_ad_004_...`. Vitest / Playwright
titles: `it('REQ-AD-082: ...')` / `test('REQ-AD-085: ...')`.

**Organization**: Three pull requests (research R16). Tasks marked **[1]**, **[2]**, **[3]**
belong to that PR.

| Phase | Story | Priority | PR | Outcome |
|-------|-------|----------|----|---------|
| 1–2 | — | — | 1 | Module, migration, flags on the session, role dependency, record, CI table |
| 3 | US2 | P1 | 1 | Give and take back the role; never without an administrator |
| 4 | US1 | P1 🎯 MVP | 1 | Accounts and temporary passwords in the app |
| 5 | US5 | P3 | 1 | Record of administrator actions and commands |
| 6 | US3 | P2 | 2 | Ownership transfer in the app |
| 7 | US4 | P3 | 3 | Group repair in the app |
| 8 | — | — | 1–3 | Docs, gates, quickstart |

The role (US2) comes before accounts (US1) because every operation of US1 needs it; the MVP is
both together.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Parallelizable (different files, no unfinished dependency).
- **[Story]**: US1–US5 from spec.md. Setup / Foundational / Polish: no story label.
- Paths relative to the repository root.

## Rules that apply to every task

- Follow [research.md](research.md) **R1–R16**. No new library.
- `administration` uses only public surfaces of other modules; nothing below imports it (R1).
- An action and its record entry are written in one transaction (R9). Only the operations
  marked "changes data" in [contracts/rest-api.md](contracts/rest-api.md) write entries (R12).
- Passwords are `SecretStr`, come only in request bodies and are never logged, recorded or
  returned (REQ-AD-016, REQ-AD-066). Sign-in names appear only in administrator answers.
- Endpoints that use the database are `def`; errors are `ProblemError`; the router is added
  with `identity.include_protected`; every `/admin` operation has
  `Depends(identity.require_administrator)` and an entry in
  `backend/tests/administration_requests.py`.
- After an API change: `uv run python -m febio_platform.app.export_openapi > openapi.json` and
  regenerate `frontend/src/app/core/api/schema.d.ts`.
- Test data uses invented names ("Carla", "Dan", "O-ring team"); nothing from the project
  partner.

---

## Phase 1: Setup

- [x] T001 [1] Create the module `backend/src/febio_platform/administration/` with `__init__.py`
  (docstring: purpose and public API), `schemas.py`, `router.py` and an empty
  `internal/__init__.py`; add the `forbidden` contract for
  `febio_platform.administration.internal` and the layer between `febio_platform.app` and the
  feature layer in `backend/pyproject.toml`; add `febio_platform.administration` to the
  `source_modules` of **every existing** `forbidden` contract there, because they list their
  sources one by one and the layers contract allows imports downwards; add `administration` to
  `MODULES` in
  `backend/tests/architecture/test_module_layout.py` (AGENTS.md, "Adding a module")
- [x] T002 [P] [1] Add `temporary_password_valid_days: int = 7` (1–90) to
  `backend/src/febio_platform/core/config.py`, `TEMPORARY_PASSWORD_VALID_DAYS` to `.env.example`
  and to `specs/001-backend-foundation/contracts/configuration-and-logs.md`

---

## Phase 2: Foundational (blocks all stories)

### Tests first

- [x] T003 [P] [1] Unit tests in `backend/tests/unit/test_password_change_gate.py`:
  `test_req_ad_021_gate_allows_only_session_change_password_and_sign_out`,
  `test_req_ad_021_refusal_carries_code_password_change_required`
- [x] T004 [P] [1] Contract tests in `backend/tests/contract/test_administration_coverage.py`:
  `test_req_ad_091_every_admin_operation_is_in_the_request_table`,
  `test_req_ad_007_every_admin_operation_requires_the_administrator_dependency`,
  `test_req_ad_066_no_password_field_in_any_response_schema`
- [x] T005 [P] [1] Integration tests in `backend/tests/integration/test_administrator_role.py`:
  `test_req_ad_001_new_account_is_not_an_administrator`,
  `test_req_ad_008_session_answer_states_role_and_must_change_password`,
  `test_req_ad_007_plain_user_is_refused_and_nothing_changes`,
  `test_req_ad_067_refused_non_administrator_logs_one_event_with_account_and_operation`,
  `test_req_ad_067_refused_password_change_required_logs_one_event`

### Implementation

- [x] T006 [1] Add to `Account` in `backend/src/febio_platform/identity/internal/models.py`:
  `is_administrator` boolean not null default false with
  `CHECK (NOT is_administrator OR is_active)`; `must_change_password` boolean not null default
  false; `temporary_password_set_at` timestamptz null with
  `CHECK (must_change_password = (temporary_password_set_at IS NOT NULL))`
- [x] T007 [1] Add `AdministrationRecord` to
  `backend/src/febio_platform/administration/internal/models.py` with the columns of
  [data-model.md](data-model.md): `id` bigint identity PK; `created_at` timestamptz not null;
  `actor_kind` text not null, `administrator` or `server_command`; `actor_account_id` uuid null
  FK `account.id` with `CHECK ((actor_kind = 'server_command') = (actor_account_id IS NULL))`;
  `actor_name` text null; `action` text not null with a check on the action codes;
  `target_kind` text not null (`account`, `setup`, `material`, `group`, `items`); `target_id`
  uuid null; `target_name` text null, 1–200 characters; `details` jsonb not null default `{}`;
  `outcome` text not null, `done` or `refused`; `reason` text null
- [x] T008 [1] Migration `backend/migrations/versions/NNNN_administrator_role.py` (next free
  number): the columns and checks of T006 and the table of T007; working `downgrade`
- [x] T009 [1] In `backend/src/febio_platform/identity/schemas.py` and
  `internal/sessions.py`: `CurrentAccount` and `SessionView` gain `is_administrator` and
  `must_change_password`, filled from the account row that `find_valid_session` reads (R3);
  `AccountRecord` gains both and `account_id`
- [x] T010 [1] In `backend/src/febio_platform/core/errors.py`: add the optional member `code`
  to `Problem` and the optional argument `code` to `ProblemError`, left out of the answer when
  not set. In `backend/src/febio_platform/identity/internal/dependencies.py`: add
  `require_administrator` (403 "not allowed"); make `require_session` refuse with 403 and
  `code: "password_change_required"` outside `PASSWORD_CHANGE_OPERATION_IDS` (R7); log
  `administration_refused` with the account, the operation id and the reason in **both** cases
  (REQ-AD-067); export both and the constant from
  `backend/src/febio_platform/identity/__init__.py`
- [x] T011 [1] Create `backend/src/febio_platform/administration/internal/record.py`:
  `add_entry(session, *, actor, action, target_kind, target_id, target_name, details, outcome,
  reason)`, `record_command(session, action, …)` and `list_entries(session, *, limit, cursor)`
  (keyset on `id DESC`); export `record_command` from `administration/__init__.py`
- [x] T012 [1] Create `backend/tests/administration_requests.py`: one entry per `/admin`
  operation with a request that succeeds for an administrator (R14); include the router in
  `backend/src/febio_platform/app/main.py` with `identity.include_protected`

**Checkpoint**: T003–T005 pass; the module exists with an empty router.

---

## Phase 3: User Story 2 — Give and take back the administrator role (P1)

**Goal**: The first administrator comes from a command; administrators manage the role in the
app; the platform never loses its last active administrator.

**Independent Test**: [quickstart.md](quickstart.md), PR 1, steps 1, 6, 7 and 8.

### Tests first

- [x] T013 [P] [US2] [1] Integration tests in
  `backend/tests/integration/test_administrator_role.py`:
  `test_req_ad_003_administrator_grants_and_revokes_the_role`,
  `test_req_ad_006_role_change_takes_effect_at_the_next_request_without_new_sign_in`,
  `test_req_ad_004_last_administrator_cannot_lose_the_role`,
  `test_req_ad_004_last_administrator_cannot_be_deactivated`,
  `test_req_ad_009_two_administrators_revoking_each_other_leave_one` (two threads),
  `test_req_ad_009_revoke_and_deactivate_of_one_account_at_once_do_not_deadlock` (two threads),
  `test_req_ad_005_deactivation_removes_the_role_and_reactivation_does_not_restore_it`,
  `test_req_ad_012_two_administrators_resetting_each_other_do_not_deadlock` (two threads)
- [x] T014 [P] [US2] [1] Extend `backend/tests/integration/test_account_commands.py`:
  `test_req_ad_002_grant_admin_and_revoke_admin_commands`,
  `test_req_ad_002_list_shows_the_administrator_column`,
  `test_req_ad_004_commands_refuse_to_remove_the_last_administrator`,
  `test_req_ad_002_grant_admin_refuses_a_deactivated_account`,
  `test_req_ad_051_existing_account_commands_keep_their_output_and_exit_codes`
- [x] T015 [P] [US2] [1] Vitest in `frontend/src/app/core/auth/administrator.guard.spec.ts`:
  `REQ-AD-080: the Administration route is available only to an administrator`; in
  `frontend/src/app/core/auth/auth.service.spec.ts`:
  `REQ-AD-008: the session exposes is_administrator and must_change_password`

### Implementation

- [x] T016 [US2] [1] In `backend/src/febio_platform/identity/internal/accounts.py`:
  `grant_administrator(account_id, *, session)` and
  `revoke_administrator(account_id, *, session)`; a helper that takes
  `pg_advisory_xact_lock` and raises `LastAdministrator` when no administrator would remain
  (R4); the core `deactivate(account_id, *, session)` and `reactivate(account_id, *, session)`
  call it **before** they lock the account row, and `deactivate` removes the role (R5); every
  lock on an account row uses `with_for_update(key_share=True)` (R4); the core functions
  return `AccountChange` (account, sessions ended, role removed); add
  `account_by_sign_in_name(sign_in_name, *, session)`; remove `deactivate_account` and
  `reactivate_account` (R11); export from `identity/__init__.py`
- [x] T017 [US2] [1] Add `adminGrantAdministrator` and `adminRevokeAdministrator` to
  `backend/src/febio_platform/administration/router.py` and
  `administration/internal/accounts.py` with the refusals of
  [contracts/rest-api.md](contracts/rest-api.md) (404, 409 `last_administrator`, 409 target
  deactivated), record entry and log event
- [x] T018 [US2] [1] In `backend/src/febio_platform/app/accounts.py`: every command opens one
  `session_scope`, finds the account with `identity.account_by_sign_in_name`, calls the core
  function and logs `account_command` after the commit or with the refusal (R11); commands
  `grant-admin` and `revoke-admin`, the `administrator` column in `list`, the refusal of the
  last administrator in `deactivate` ([contracts/accounts-cli.md](contracts/accounts-cli.md))
- [x] T019 [US2] [1] In `frontend/src/app/core/auth/`: read the two flags in `auth.service.ts`,
  add `administrator.guard.ts`; in `frontend/src/app/app.routes.ts` add `/administration` with
  the guard and the navigation entry (REQ-AD-080, REQ-AD-081)
- [x] T020 [US2] [1] Make T013–T015 pass

**Checkpoint**: An administrator exists and can name others.

---

## Phase 4: User Story 1 — Manage accounts in the app (P1) 🎯 MVP

**Goal**: Accounts are created, reset, deactivated and reactivated in the app; a password set by
an administrator must be changed.

**Independent Test**: [quickstart.md](quickstart.md), PR 1, steps 2–5.

### Tests first

- [x] T021 [P] [US1] [1] Integration tests in `backend/tests/integration/test_admin_accounts.py`:
  `test_req_ad_010_list_has_sign_in_names_for_administrators_and_no_password_data`,
  `test_req_ad_011_create_account_with_temporary_password`,
  `test_req_ad_020_account_created_or_reset_in_the_app_is_marked_must_change_password`,
  `test_req_ad_011_duplicate_sign_in_name_and_password_rule_are_refused`,
  `test_req_ad_012_temporary_password_ends_all_sessions_of_the_account`,
  `test_req_ad_013_deactivate_and_reactivate`,
  `test_req_ad_014_own_account_cannot_be_deactivated_or_reset`,
  `test_req_ad_070_plain_users_never_see_sign_in_names`,
  `test_req_ad_064_action_in_the_app_logs_one_event_and_no_account_command`,
  `test_req_ad_068_listing_accounts_logs_no_event`,
  `test_req_ad_023_answer_states_when_the_temporary_password_stops_working`
- [x] T022 [P] [US1] [1] Integration tests in
  `backend/tests/integration/test_temporary_password.py`:
  `test_req_ad_021_only_session_change_password_and_sign_out_are_allowed`,
  `test_req_ad_022_changing_the_password_removes_the_mark`,
  `test_req_ad_022_new_password_must_differ_from_the_temporary_one`,
  `test_req_ad_022_unmarked_account_is_not_held_to_the_differ_rule`,
  `test_req_ad_023_expired_temporary_password_is_refused_like_a_wrong_password`,
  `test_req_ad_023_expired_and_wrong_password_take_similar_time`,
  `test_req_ad_024_password_set_by_command_is_not_temporary`
- [x] T023 [P] [US1] [1] Integration tests in
  `backend/tests/integration/test_administration_refused.py`:
  `test_req_ad_090_every_admin_operation_refuses_a_plain_user_and_a_user_who_must_change`,
  `test_req_ad_093_every_protected_operation_refuses_a_user_who_must_change_the_password`
- [x] T024 [P] [US1] [1] Vitest in
  `frontend/src/app/features/administration/accounts/accounts.spec.ts`:
  `REQ-AD-082: the table lists accounts with their states and actions`,
  `REQ-AD-082: actions on the own account are disabled with the reason`,
  `REQ-AD-083: deactivating asks for confirmation and says what happens`,
  `REQ-AD-084: the temporary password is hidden, can be shown and is not kept`; in
  `frontend/src/app/core/auth/password-change.guard.spec.ts`:
  `REQ-AD-085: a user who must change the password sees only the change-password page`
- [x] T025 [P] [US1] [1] Playwright + axe in `frontend/e2e/administration.spec.ts` with the API
  stubbed: `REQ-AD-011: an administrator creates an account`,
  `REQ-AD-085: first sign-in with a temporary password leads through the password change`,
  `REQ-AD-088: a taken-back role is explained`,
  `REQ-AD-089: Accounts has no axe violations in both themes`

### Implementation

- [x] T026 [US1] [1] In `backend/src/febio_platform/identity/internal/accounts.py`: the core
  functions `add_account(..., *, session, temporary=False)`, `account_records(*, session)`,
  `set_temporary_password(account_id, password, *, session)` and
  `set_permanent_password(account_id, password, *, session)`, which write no log event;
  remove `create_account`, `set_password` and `list_accounts` (R11) and move the tests that
  call them to the core functions; `set_permanent_password` clears the mark (R6, REQ-AD-024)
- [x] T027 [US1] [1] In `backend/src/febio_platform/identity/router.py` and
  `internal/sessions.py`: `changePassword` clears the mark and, only for an account that must
  change its password, refuses the temporary password as the new one (REQ-AD-022); `signIn`
  refuses an expired temporary password after verifying it, with the answer and counting of a
  failed attempt (R8)
- [x] T028 [US1] [1] Add `adminListAccounts`, `adminCreateAccount`,
  `adminSetTemporaryPassword`, `adminDeactivateAccount`, `adminReactivateAccount` to
  `backend/src/febio_platform/administration/router.py` and `internal/accounts.py`, with
  `AdminAccountView` in `schemas.py` (with `temporary_password_expires_at` from
  `temporary_password_set_at` and the configured period, REQ-AD-023), the refusals of
  [contracts/rest-api.md](contracts/rest-api.md), record entries and log events; regenerate
  `backend/openapi.json` and `frontend/src/app/core/api/schema.d.ts`
- [x] T029 [US1] [1] Create `frontend/src/app/features/administration/` with the shell (four
  routed parts, REQ-AD-081) and `accounts/` (table, create dialog, temporary-password dialog,
  confirmations) per [contracts/ui-screens.md](contracts/ui-screens.md); add the `/admin`
  calls to `frontend/src/app/core/api/api-client.ts`
- [x] T030 [US1] [1] Add `frontend/src/app/core/auth/password-change.guard.ts` to every route;
  add the forced-change note to `frontend/src/app/pages/change-password/`; handle 403 "not
  allowed" inside Administration (REQ-AD-085, REQ-AD-088)
- [x] T031 [US1] [1] Make T021–T025 pass; run `ruff`, `mypy`, `lint-imports`, `pytest --cov`,
  `ng test`, Playwright

**Checkpoint**: No server command is needed for accounts once the first administrator exists.

---

## Phase 5: User Story 5 — See what administrators did (P3)

**Goal**: Every action and every command is in the record, readable by administrators.

**Independent Test**: [quickstart.md](quickstart.md), PR 1, step 9.

### Tests first

- [x] T032 [P] [US5] [1] Integration tests in
  `backend/tests/integration/test_administration_record.py`:
  `test_req_ad_060_each_changing_operation_writes_one_entry_with_actor_target_and_outcome`,
  `test_req_ad_060_refused_action_writes_a_refused_entry_with_its_reason`,
  `test_req_ad_061_entry_keeps_the_name_after_the_group_is_deleted` (PR 3 completes it),
  `test_req_ad_062_record_is_paged_newest_first_and_refused_to_plain_users`,
  `test_req_ad_063_api_offers_no_way_to_change_or_delete_an_entry`,
  `test_req_ad_065_account_commands_write_entries_as_server_command`,
  `test_req_ad_065_command_change_and_its_entry_are_one_transaction`,
  `test_req_ad_066_no_entry_and_no_log_event_contains_a_password`,
  `test_req_ad_068_lists_previews_and_reading_the_record_write_no_entry`
- [x] T033 [P] [US5] [1] Vitest in
  `frontend/src/app/features/administration/record/record.spec.ts`:
  `REQ-AD-062: the record lists entries newest first with actor, action, target and outcome`,
  `REQ-AD-065: an entry of a command shows "Server command"`

### Implementation

- [x] T034 [US5] [1] Add `adminListRecord` to
  `backend/src/febio_platform/administration/router.py` (`limit` 1–200 default 50, `cursor`)
  with `RecordEntryView` in `schemas.py`
- [x] T035 [US5] [1] In `backend/src/febio_platform/app/accounts.py`: call
  `administration.record_command` in the session that T018 opens for `create`, `set-password`,
  `deactivate`, `reactivate`, `grant-admin` and `revoke-admin`, with the target and the details
  from the `AccountChange` the core function returned (R11); a failing record entry rolls the
  change back
- [x] T036 [US5] [1] Create `frontend/src/app/features/administration/record/` per
  [contracts/ui-screens.md](contracts/ui-screens.md), with the action and reason codes in words
- [x] T037 [US5] [1] Make T032–T033 pass
- [x] T037a [US2] [US5] [1] Review of PR 1: a grant, revoke, deactivation or reactivation of an
  account already in that state writes no entry and logs `unchanged` (REQ-AD-069); tests
  `test_req_ad_069_*` in `test_administrator_role.py` and `test_account_commands.py` first

**Checkpoint**: PR 1 is complete (US1, US2, US5).

---

## Phase 6: User Story 3 — Transfer ownership in the app (P2)

**Goal**: An administrator gives items of deactivated accounts, items without an owner or one
item a new owner.

**Independent Test**: [quickstart.md](quickstart.md), PR 2.

### Tests first

- [x] T038 [P] [US3] [2] Integration tests in `backend/tests/integration/test_admin_ownership.py`:
  `test_req_ad_033_overview_lists_deactivated_owners_and_items_without_owner`,
  `test_req_ad_031_preview_states_the_numbers_and_changes_nothing`,
  `test_req_ad_030_transfer_of_one_item_of_a_deactivated_account_and_of_items_without_owner`,
  `test_req_ad_030_item_and_account_with_an_active_owner_are_refused_also_in_the_preview`,
  `test_req_ad_030_administrator_cannot_move_an_active_users_item_to_themself`,
  `test_req_ad_035_transfer_to_the_acting_administrator_is_refused_also_after_deactivating_the_owner`,
  `test_req_ad_030_reactivation_of_the_owner_waits_for_a_running_transfer` (two threads),
  `test_req_ad_036_setup_and_material_views_state_whether_the_owner_is_active`,
  `test_req_ad_068_refused_preview_writes_no_record_entry`,
  `test_req_ad_030_transfer_can_be_limited_to_setups_or_materials`,
  `test_req_ad_032_deactivated_target_unknown_source_and_predefined_material_are_refused`,
  `test_req_ad_034_transfer_moves_all_or_nothing` (the kept sharings: T045a),
  `test_req_ad_050_administrator_outsider_cannot_change_or_delete_another_users_item`,
  `test_req_ad_065_transfer_command_writes_a_record_entry`
- [x] T039 [P] [US3] [2] Vitest in
  `frontend/src/app/features/administration/ownership/ownership.spec.ts`:
  `REQ-AD-086: the overview lists deactivated owners with their numbers`,
  `REQ-AD-083: the transfer states the numbers before it runs and reports them afterwards`;
  Playwright in `frontend/e2e/administration.spec.ts`:
  `REQ-AD-086: an administrator transfers a single setup from its menu`

### Implementation

- [x] T040 [US3] [2] Add the optional keyword `actor` to `transfer_setups` and
  `transfer_materials` (unused until spec 014) and `owner_state`, `count_setups`,
  `count_materials` and `deactivated_owner_counts`, and `owner_is_active` to the setup and
  material views (REQ-AD-036; `owner_state` reads the owner's row `FOR SHARE`), to the
  public surfaces of `backend/src/febio_platform/simulation_setup/` and
  `backend/src/febio_platform/materials/`
  ([contracts/module-interfaces.md](contracts/module-interfaces.md))
- [x] T041 [US3] [2] Create `backend/src/febio_platform/administration/internal/ownership.py` and
  add `adminOwnershipOverview`, `adminPreviewTransfer`, `adminTransferOwnership` to the router,
  reusing `transfer_setups` and `transfer_materials` (with `actor=` the administrator) in one
  transaction with the record entry, and refusing a source with an active owner with
  `owner_active` (REQ-AD-030) and the caller's own account as the target with `own_account`
  (REQ-AD-035); a refused preview writes no record entry (REQ-AD-068);
  add their entries to `backend/tests/administration_requests.py`; regenerate
  `backend/openapi.json` and `frontend/src/app/core/api/schema.d.ts`
- [x] T042 [US3] [2] In `backend/src/febio_platform/app/ownership.py`: call
  `administration.record_command` in the transaction of the transfer (R11)
- [x] T043 [US3] [2] Create `frontend/src/app/features/administration/ownership/` (overview,
  transfer dialog); add "Transfer ownership…" for administrators, on items whose owner is
  deactivated or missing (`owner_is_active`), to `frontend/src/app/features/setups/` and
  `frontend/src/app/features/materials/`
- [x] T044 [US3] [2] Amend `specs/006-resource-ownership/spec.md` (REQ-OW-040 and the
  assumptions on the administrator) and make T038–T039 pass
- [x] T044a [US3] [2] Review of PR 2: a transfer that moves nothing, in the app or by the command,
  writes no entry and logs `unchanged` (REQ-AD-069); tests `test_req_ad_069_transfer_*` in
  `test_admin_ownership.py` first
- [x] T044b [US3] [2] Approving review of PR 2: the transfer log names both accounts by ID
  (REQ-AD-064); the preview and the refused entry read without row locks (REQ-AD-068); an
  unknown source account has its own message; `account_is_active` on `account_active_state`;
  `transfer_setups` and `transfer_materials` select with the preview's condition (REQ-AD-031);
  the dialog's accounts can be loaded again and the Ownership table is hidden when a reload
  fails (REQ-AD-086). Tests `test_req_ad_064_transfer_log_*`, `test_req_ad_068_preview_*`,
  `test_req_ad_032_unknown_source_*` and the Vitest of REQ-AD-086 first

**Checkpoint**: PR 2 is complete.

---

## Phase 7: User Story 4 — Repair groups in the app (P3)

**Goal**: An administrator names a manager for a group without one, deletes groups and shares
items of deactivated owners. Needs PR 2 and PR 3 of spec 011.

**Independent Test**: [quickstart.md](quickstart.md), PR 3.

### Tests first

- [ ] T045 [P] [US4] [3] Integration tests in `backend/tests/integration/test_admin_groups.py`:
  `test_req_ad_040_groups_without_an_active_manager_are_marked`,
  `test_req_ad_041_administrator_names_an_active_member_as_manager`,
  `test_req_ad_042_group_with_active_manager_deactivated_account_and_non_member_are_refused`,
  `test_req_ad_043_preview_and_deletion_report_the_sharings_lost`,
  `test_req_ad_044_item_of_a_deactivated_owner_is_shared_and_unshared`,
  `test_req_ad_045_item_of_an_active_owner_is_refused`,
  `test_req_ad_046_sharing_with_a_group_of_the_acting_administrator_is_refused`,
  `test_req_ad_068_refused_deletion_preview_writes_no_record_entry`,
  `test_req_ad_065_groups_command_writes_record_entries`
- [ ] T045a [P] [US4] [3] Integration test in
  `backend/tests/integration/test_admin_ownership.py`, the half of REQ-AD-034 that needs the
  sharings of spec 011: `test_req_ad_034_transfer_keeps_the_sharings_of_the_items` (REQ-GR-025)
- [ ] T046 [P] [US4] [3] Extend the four-caller checks of spec 011 in
  `backend/tests/ownership_requests.py` and `backend/tests/integration/test_ownership_enforced.py`
  with the caller `administrator_outsider`:
  `test_req_ad_092_administrator_gets_the_outsiders_answer_for_every_item_operation`,
  `test_req_ad_092_administrator_gets_the_non_members_answer_for_every_group_operation`
- [ ] T047 [P] [US4] [3] Vitest in
  `frontend/src/app/features/administration/groups/groups.spec.ts`:
  `REQ-AD-087: groups without an active manager are marked and offer "Name a manager"`,
  `REQ-AD-083: deleting a group states how many items lose the sharing`

### Implementation

- [ ] T048 [US4] [3] Add `has_active_manager(session, group_id)` to
  `backend/src/febio_platform/groups/__init__.py`
- [ ] T049 [US4] [3] Create `backend/src/febio_platform/administration/internal/groups.py` and
  add `adminListGroups`, `adminNameGroupManager`, `adminPreviewGroupDeletion`,
  `adminDeleteGroup`, `adminShareSetup`, `adminUnshareSetup`, `adminShareMaterial`,
  `adminUnshareMaterial` to the router with the refusals of
  [contracts/rest-api.md](contracts/rest-api.md), record entries and log events; add their
  entries to `backend/tests/administration_requests.py`; regenerate `backend/openapi.json` and
  `frontend/src/app/core/api/schema.d.ts`
- [ ] T050 [US4] [3] In `backend/src/febio_platform/app/groups.py` (spec 011): call
  `administration.record_command` for every change (R11)
- [ ] T051 [US4] [3] Create `frontend/src/app/features/administration/groups/`; make the "Share"
  dialog of spec 011 available to an administrator for items of deactivated owners
  (`owner_is_active`), without the administrator's own groups (REQ-AD-046), with the note of [contracts/ui-screens.md](contracts/ui-screens.md)
- [ ] T052 [US4] [3] Amend `specs/011-groups-and-shared-editing/spec.md` (REQ-GR-100,
  REQ-GR-110, REQ-GR-120, REQ-GR-121) and make T045–T047 pass

**Checkpoint**: PR 3 is complete.

---

## Phase 8: Polish and cross-cutting

- [x] T053 [P] [1] Update `AGENTS.md`: "Repository layout" and "Module rules" (the
  `administration` module and its layer), "Backend rules" (`identity.require_administrator`,
  `backend/tests/administration_requests.py`), "Commands" (`grant-admin`, `revoke-admin`);
  update `deploy/README.md` with naming the first administrator
- [x] T054 [P] [1] Amend `specs/004-user-auth/spec.md` (REQ-AU-015, REQ-AU-024, REQ-AU-028,
  REQ-AU-050, REQ-AU-054, the assumption "One kind of user") and
  `specs/004-user-auth/contracts/account-cli.md`
- [x] T055 [P] [1] Architecture test in `backend/tests/architecture/test_module_layout.py`:
  `test_req_ad_063_no_update_or_delete_of_the_administration_record` and
  `test_req_ad_050_no_module_below_imports_administration`
- [ ] T056 [1] Run [quickstart.md](quickstart.md), PR 1, on local compose; tick it in the PR
- [ ] T057 [2] Run [quickstart.md](quickstart.md), PR 2, on local compose; tick it in the PR
- [ ] T058 [3] Run [quickstart.md](quickstart.md), PR 3, on local compose; tick it in the PR
- [ ] T059 Final quality gate per PR: `uv run ruff check . && uv run ruff format . && uv run mypy
  && uv run lint-imports && uv run pytest --cov` and `-m integration`; frontend lint, `ng test`
  with coverage ≥ 70 %, Playwright + axe (REQ-AD-094)

---

## Dependencies

- Phase 1 → Phase 2 → Phase 3 → Phase 4. Phase 5 needs Phase 4 (actions to record).
- Phase 6 needs Phases 2 and 3 and the shell of T029. Phase 7 needs Phase 6 only for the shared
  shell and dialogs.
- Outside this feature: Phase 7 and T046 need PR 2 and PR 3 of spec 011.

## Parallel examples

- Phase 2: T003, T004 and T005 are in three different files; T006 and T007 in two modules.
- Phase 4: T021–T025 (tests) in parallel; then T026–T028 (backend) next to T029–T030
  (frontend, against the stubbed API).
- Phase 6: T039 and T043 (frontend) next to T040–T042 (backend).

## Implementation strategy

MVP is Phases 1–4: the role and the accounts in the app, which removes most server commands.
Phase 5 completes PR 1. PR 2 follows on `main`; PR 3 waits for the groups of spec 011.
