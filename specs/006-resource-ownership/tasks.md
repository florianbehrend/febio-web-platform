---

description: "Task list for the Resource Ownership feature"
---

# Tasks: Resource Ownership

**Input**: Design documents from `specs/006-resource-ownership/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md),
[data-model.md](data-model.md), [contracts/](contracts/), [quickstart.md](quickstart.md)

**Tests**: Required. Constitution Principle II says acceptance tests come from the spec's EARS
criteria and are written **before** the code they cover. In every phase, write the test tasks
first, run them and confirm they **fail** before starting the implementation tasks. Python test
names start with the REQ-ID (`def test_req_ow_021_...`); Vitest and Playwright titles start
with it (`it('REQ-OW-033: ...')`).

**Organization**: Two pull requests, as approved in plan.md (research R8):

- **PR 1** (Phases 1–6) covers setups and the shared pieces. It closes #41 and delivers User
  Story 2, User Story 3 for setups, and User Story 4 for setups.
- **PR 2** (Phases 7–11) covers materials. It closes #27 and delivers User Story 1, and User
  Stories 3 and 4 for materials.

User Story 1 is P1 in the spec but comes in PR 2. That order was agreed in the plan: the
shared pieces are built once on setups and then repeated for materials.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel: different files, no dependency on an unfinished task.
- **[Story]**: The user story from spec.md (US1–US4).
- Paths are relative to the repository root. Backend code is in
  `backend/src/febio_platform/`, backend tests in `backend/tests/`, frontend code in
  `frontend/src/app/`.

## Rules that apply to every task

- Follow [research.md](research.md) R1–R8. No new dependency.
- Module rules (ADR-006): `simulation_setup` and `materials` use only `identity`'s public
  surface (`febio_platform.identity`), never `identity.internal` and never `identity`'s ORM
  models. The foreign keys to `account` are declared by table name (`ForeignKey("account.id",
  …)`), like `setup.geometry_id`.
- **Order of answers** for every change (data-model.md "Validation rules"): FastAPI body
  validation (422) → item, part or contact not found (404, REQ-OW-023) → not the owner (403)
  → the service's own 409/422.
- **Check after the lock**: the owner check runs right after `SELECT … FOR UPDATE` of the setup
  (or material) row, in the same transaction as the change, before anything is written
  (REQ-OW-024).
- Never return an account ID or a sign-in name (REQ-OW-050). Never log a sign-in name, display
  name or request body (REQ-OW-051, SC-006).
- Every commit message names the REQ-IDs it implements.
- After any API change, run `uv run python -m febio_platform.app.export_openapi > openapi.json`
  in `backend/`, then `npm run api:generate` in `frontend/`.

---

# PR 1: setups and shared pieces (closes #41)

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Schema, shared type and the `identity` functions every later phase uses.

- [x] T001 Create migration `backend/migrations/versions/0009_setup_owner.py` (`revision = "0009"`, `down_revision = "0008"`): add column `setup.owner_id uuid NULL` with foreign key `fk_setup_owner` → `account.id` `ON DELETE RESTRICT` and index `ix_setup_owner_id (owner_id)`; write no data, so existing rows keep `NULL` (REQ-OW-006); downgrade drops index, foreign key and column
- [x] T002 Add `owner_id: Mapped[uuid.UUID | None]` with `ForeignKey("account.id", ondelete="RESTRICT", name="fk_setup_owner")` and `Index("ix_setup_owner_id", "owner_id")` to `Setup` in `backend/src/febio_platform/simulation_setup/internal/models.py`, matching T001 so `alembic check` is clean
- [x] T003 [P] Create `backend/src/febio_platform/core/ownership.py` with frozen dataclasses `FromAccount(account_id: UUID)`, `Unowned()`, `SingleItem(item_id: UUID)` and the alias `OwnerSource = FromAccount | Unowned | SingleItem` (contracts/module-interfaces.md); it imports nothing from feature modules
- [x] T004 [P] Write unit and integration tests first: `backend/tests/integration/test_identity_lookups.py` with `test_req_ow_013_display_names_returns_names_of_active_and_deactivated_accounts`, `test_req_ow_013_display_names_omits_unknown_ids_and_runs_one_query`, `test_req_ow_042_find_account_normalises_name_like_sign_in`, `test_req_ow_042_find_account_raises_account_not_found`, `test_req_ow_044_find_account_reports_is_active_false_for_deactivated`
- [x] T005 Implement `display_names(account_ids: Collection[UUID]) -> dict[UUID, str]` (one `SELECT id, display_name … WHERE id IN (…)`, empty input → `{}` without a query) and `find_account(sign_in_name: str) -> AccountRef` (normalised like sign-in, raises `AccountNotFound`) in `backend/src/febio_platform/identity/internal/accounts.py`; add frozen `AccountRef(account_id: UUID, is_active: bool)` to `backend/src/febio_platform/identity/schemas.py`; export `display_names`, `find_account`, `AccountRef` from `backend/src/febio_platform/identity/__init__.py` and list them in its docstring and in `specs/004-user-auth/contracts/identity-module.md`
- [x] T006 [P] Extend `backend/tests/integration/test_migrations.py` with `test_req_ow_006_setups_from_before_0009_have_no_owner` (insert a setup at revision 0008, upgrade, assert `owner_id IS NULL`) and a 0009 downgrade/upgrade round trip

**Checkpoint**: `uv run alembic upgrade head && uv run alembic check` clean; T004/T006 green.

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Thread the acting account through the setup service and add the one place that
checks ownership. After this phase every setup change is owner-only and the existing suite is
green again.

**⚠️ CRITICAL**: No user story work can begin until this phase is complete.

### Test infrastructure

- [x] T007 Create `backend/tests/ownership_requests.py` with `OPEN_TO_EVERY_USER = {"createMaterial", "copyMaterial", "estimateNeoHookeFromHardness", "createSetup", "duplicateSetup"}` (REQ-OW-061, verbatim), `PENDING_PR_2 = {"updateMaterial", "deleteMaterial"}`, and `OWNER_ONLY_REQUESTS: dict[str, OwnerOnlyRequest]` with one entry per operation in `x-owner-only-operations.setups` of contracts/openapi.yaml (16 entries). Each entry gives `method`, a path template using `{setup_id}`, `{part_id}`, `{contact_id}`, `{other_part_id}`, and a valid JSON body, files or query that the owner's call would accept. Use `uploadSetupGeometry` with `replace=true` and a generated STEP fixture; `assignPartMaterial` with the predefined `STEEL_ID`
- [x] T008 Add to `backend/tests/integration/conftest.py` a fixture `client_as(make_account) -> Callable[[str, str], TestClient]` that creates an account with the given sign-in and display name and returns a `TestClient` signed in as it (reuse `open_session`), and a fixture `owned_setup(api, client_as, fixture_file, run_jobs)` that builds, as Anna, a setup with a ready geometry with at least two parts, a material assignment, a fixation, a movement, a force and a contact, and returns its IDs
- [x] T009 [P] Extend `backend/tests/conftest.py`: `authenticated_client` keeps `TEST_ACCOUNT`; add `OTHER_ACCOUNT` (`account_id=uuid.UUID(int=3)`, `display_name="Other User"`) and a helper `sign_in_as(app, account)` for router unit tests

### Backend implementation

- [x] T010 Add `class NotSetupOwner(Exception)` with docstring "The actor does not own the setup (REQ-OW-021, REQ-OW-022)." to `backend/src/febio_platform/simulation_setup/internal/errors.py`
- [x] T011 In `backend/src/febio_platform/simulation_setup/internal/repository.py` add `check_owner(setup: Setup, actor: uuid.UUID) -> None`, which logs `ownership_refused` (warning; fields `account_id=str(actor)`, `item_kind="setup"`, `item_id=str(setup.id)`, nothing else) and raises `NotSetupOwner` unless `setup.owner_id == actor` (`None` never matches, REQ-OW-022). Also add `lock_setup_for_change(session, setup_id, actor) -> Setup`, which calls `lock_setup`, raises `SetupNotFound` when the row is missing, then calls `check_owner`. Keep `lock_setup` unchanged for `duplicate_setup` and the import job
- [x] T012 In `backend/src/febio_platform/simulation_setup/internal/service.py` add keyword-only `actor: uuid.UUID` to `rename_setup`, `delete_setup`, `start_geometry_upload`, `dismiss_failed_import`, `update_part`, `assign_material`, `remove_material`, `set_fixation`, `remove_fixation`, `set_movement`, `remove_movement`, `set_force`, `remove_force`, `create_contact`, `update_contact`, `delete_contact`. In functions without a part or contact, replace `repo.lock_setup` + `None` check with `repo.lock_setup_for_change`. In functions with a part or contact, keep `lock_setup` and the part or contact lookup, then call `repo.check_owner` before anything else (404 before 403, REQ-OW-023). In `_start_geometry_upload` the check must run before `geometry.store_upload`. The second `lock_setup` in the queue-unavailable rollback stays unchecked
- [x] T013 In the same file, give `create_setup(name, *, actor)` and `duplicate_setup(setup_id, name, *, actor)` the new setup's `owner_id = actor` (REQ-OW-002, REQ-OW-003; extend `repo.create_setup` with an `owner_id` parameter); duplicate never checks the source's owner (REQ-OW-011)
- [x] T014 In `backend/src/febio_platform/simulation_setup/router.py` add `account: Annotated[CurrentAccount, Depends(identity.current_account)]` to every endpoint of T012/T013 and pass `actor=account.account_id`. Add `_not_owner() -> NoReturn` raising `ProblemError(403, "Forbidden", "Only the owner of this setup can change it. Duplicate it to make your own copy.")`, map `NotSetupOwner` to it in each endpoint and in `_part_change`, and add `403` to `problem_responses(...)` of the 16 owner-only operations
- [x] T015 Make the existing backend suite green with the new signatures: service-level calls in `backend/tests/integration/*.py` pass the signed-in account's ID as `actor`. Router unit tests in `backend/tests/unit/test_setup_router.py` and `test_loads_router.py` assert `actor=TEST_ACCOUNT.account_id` is passed through. The e2e tests in `backend/tests/e2e/test_stack_geometry.py` and `test_stack_load.py` keep working, because the signed-in CI account owns what it creates

**Checkpoint**: `uv run pytest -m "not e2e"`, `uv run mypy`, `uv run lint-imports` green.

---

## Phase 3: User Story 3 — The rule holds for every client and every future endpoint, setups (Priority: P1) 🔒

**Goal**: CI proves that every setup write operation refuses a non-owner and fails on any
unlisted write operation (REQ-OW-025, REQ-OW-060, REQ-OW-061).

**Independent Test**: Run `test_ownership_coverage.py` and `test_ownership_enforced.py`. Add a
throw-away `PATCH /api/v1/setups/{setup_id}/x` route without a check: the contract test fails
and names it.

### Tests for User Story 3 (write first; with T011's check temporarily disabled they must fail) ⚠️

- [x] T016 [P] [US3] Create `backend/tests/contract/test_ownership_coverage.py` (no database). `test_req_ow_061_every_write_operation_is_open_or_owner_only` collects every non-GET operation under `/api/v1/materials` and `/api/v1/setups` from `create_app(make_settings()).openapi()`. It fails with the operation ID unless the operation is in `OPEN_TO_EVERY_USER`, `OWNER_ONLY_REQUESTS` or `PENDING_PR_2`, and it prints the pending set. `test_req_ow_061_an_unlisted_operation_fails_the_check` builds an app with an extra `PATCH /api/v1/setups/{setup_id}/x` router added through `identity.include_protected` and asserts the collector reports `x`. `test_req_ow_061_owner_only_operations_document_403` checks the `403` response with the Problem schema. `test_req_ow_061_lists_match_design_contract` compares the lists with `x-open-to-every-user` / `x-owner-only-operations` in `specs/006-resource-ownership/contracts/openapi.yaml`
- [x] T017 [P] [US3] Create `backend/tests/integration/test_ownership_enforced.py`. `test_req_ow_060_every_owner_only_setup_operation_refuses_a_non_owner` is parametrized over `OWNER_ONLY_REQUESTS` with IDs = operation IDs. Using `owned_setup` and `client_as("bert", "Bert")`, it sends the request as Bert and asserts `403`, `application/problem+json`, title `Forbidden` and the detail of research R4. It then asserts that Anna's `getSetup` body is identical to before (including `updated_at`, SC-002), that exactly one `ownership_refused` event was captured with Bert's `account_id`, `item_kind="setup"` and the setup ID (SC-006), and that no geometry row or file was added for the upload case. `test_req_ow_060_each_listed_request_is_accepted_for_the_owner` sends the same request as Anna on a fresh duplicate and asserts 2xx
- [x] T018 [P] [US3] Create `backend/tests/integration/test_setup_ownership.py` with: `test_req_ow_004_owner_field_in_body_is_refused` (`owner_id` / `owner` in `createSetup`, `renameSetup`, `duplicateSetup`, `updatePart` → 422, nothing stored), `test_req_ow_022_setup_without_owner_refuses_everyone` (set `owner_id = NULL` directly, then rename as Anna → 403), `test_req_ow_023_missing_setup_part_or_contact_is_404_for_everyone` (owner and non-owner)

### Implementation for User Story 3

- [x] T019 [US3] Fix whatever T016–T018 reveal (an operation missing from the table, a check after the part lookup missing, 403 not documented) in `backend/src/febio_platform/simulation_setup/router.py` and `service.py`, without loosening the tests

**Checkpoint**: All setup write operations are proven owner-only; materials are reported as pending PR 2.

---

## Phase 4: User Story 2 — Only the owner changes a setup (Priority: P1) 🎯 MVP

**Goal**: Everyone reads every setup and sees its owner; only the owner changes it; the screens
show the user's own setups by default and turn read-only for others.

**Independent Test**: quickstart.md step 2.

### Backend tests for User Story 2 (write first, see them fail) ⚠️

- [x] T020 [P] [US2] In `backend/tests/integration/test_setup_ownership.py` add: `test_req_ow_002_created_setup_belongs_to_creator`, `test_req_ow_003_duplicate_of_someone_elses_setup_belongs_to_duplicator`, `test_req_ow_010_non_owner_reads_list_detail_readiness_and_preview`, `test_req_ow_011_non_owner_may_duplicate`, `test_req_ow_013_owner_display_name_and_null_for_unowned`, `test_req_ow_014_may_change_true_only_for_owner` (list and detail, for Anna, Bert and an unowned setup)
- [x] T021 [P] [US2] In the same file add `test_req_ow_050_no_account_id_or_sign_in_name_in_any_response`, which collects every response body of the module's test run as Bert and searches it for Anna's sign-in name and account ID (SC-004). Also add `test_req_ow_044_deactivated_owner_keeps_name_and_items_are_read_only` (deactivate Anna via `identity.deactivate_account`; her setup still shows "Anna", Bert gets 403, Anna's old session gets 401)
- [x] T022 [P] [US2] In `backend/tests/integration/test_concurrent_changes.py` add `test_req_ow_024_change_waiting_on_lock_is_refused_after_transfer`. Thread 1 opens a transaction, locks Anna's setup and sets `owner_id` to Bert's ID. Thread 2 starts `set_fixation(..., actor=anna)`, which waits. Thread 1 commits. Assert thread 2 raised `NotSetupOwner` and the fixation is unchanged. Use the existing `run(index, call)` helper pattern
- [x] T023 [P] [US2] In `backend/tests/integration/test_setup_logging.py` add `test_req_ow_053_setup_changed_names_the_acting_account` and `test_req_ow_051_refusal_event_has_no_names_or_body`

### Backend implementation for User Story 2

- [x] T024 [US2] Add `owner_display_name: str | None` and `may_change: bool` with the descriptions of `OwnershipFields` in contracts/openapi.yaml to `SetupSummary` and `SetupDetail` in `backend/src/febio_platform/simulation_setup/schemas.py`
- [x] T025 [US2] In `backend/src/febio_platform/simulation_setup/internal/service.py` add keyword-only `viewer: uuid.UUID` to `get_setup`, `list_setups` and `get_readiness`. `_detail` gets `owner_display_name` and `may_change = setup.owner_id == viewer` (false when `owner_id` is `None`). `list_setups` calls `identity.display_names` once for all owners. Every change function returns `get_setup(..., viewer=actor)`. The router passes `viewer=account.account_id` to the three reads
- [x] T026 [US2] Add `account_id=str(actor)` to every `log.info("setup_changed", …)` in `backend/src/febio_platform/simulation_setup/internal/service.py` (REQ-OW-053)
- [x] T027 [US2] Regenerate `backend/openapi.json`. Add `test_req_ow_013_generated_schemas_have_ownership_fields` to `backend/tests/contract/test_ownership_openapi.py`, comparing `SetupSummary` and `SetupDetail` with `OwnershipFields` of the design contract. Run `npm run api:generate` to update `frontend/src/app/core/api/schema.d.ts`

### Frontend tests for User Story 2 (write first, see them fail) ⚠️

- [x] T028 [P] [US2] Create `frontend/src/app/features/shared/own-items.spec.ts`: `REQ-OW-035: off shows items with may_change or no owner`, `REQ-OW-035: on shows every item`, `REQ-OW-035: predefined materials (owner null) stay visible when off`
- [x] T029 [P] [US2] Create `frontend/src/app/features/shared/owner-label/owner-label.spec.ts`: shows the display name, "no owner" for `null`, and nothing when `predefined` is set (REQ-OW-013, REQ-OW-030)
- [x] T030 [P] [US2] Extend `frontend/src/app/features/setups/setup-list/setup-list.spec.ts` with: `REQ-OW-032: owner column`, `REQ-OW-032: rename and delete only when may_change; duplicate always`, `REQ-OW-035: switch off hides other users' setups; on shows them`, `REQ-OW-036: empty-own text points to New setup and the switch`, and `REQ-OW-034: 403 on delete shows the detail in the message and reloads`. Extend the fixtures in `frontend/src/app/features/setups/testing/setup-fixtures.ts` with `owner_display_name` and `may_change`
- [x] T031 [P] [US2] Extend `frontend/src/app/features/setups/setup-workspace/setup-workspace.spec.ts`: `REQ-OW-033: banner names the owner or says no owner, with a Duplicate button that opens the copy`, and `REQ-OW-033: no enabled form control and no change action in any step while read-only` (open each step of `steps.ts`)
- [x] T032 [P] [US2] Add to `frontend/src/app/features/setups/setup.store.spec.ts`: `REQ-OW-033: readOnly is true unless may_change`, `REQ-OW-034: a 403 from any change reloads the setup and keeps the message at the action`

### Frontend implementation for User Story 2

- [x] T033 [P] [US2] Create `frontend/src/app/features/shared/own-items.ts` exporting `visibleItems<T extends { may_change: boolean; owner_display_name: string | null }>(items: readonly T[], showEveryone: boolean): T[]`
- [x] T034 [P] [US2] Create the standalone component `frontend/src/app/features/shared/owner-label/owner-label.ts` (+ `.html`, `.scss`) with inputs `ownerDisplayName: string | null` and `predefined = false`. Style it like the existing `.label` in the material library, with AA contrast in both themes
- [x] T035 [US2] Update `frontend/src/app/features/setups/setup-list/setup-list.ts`, `.html` and `.scss`. Add a `showEveryone` signal and a `mat-slide-toggle` "Show everyone's" in the header. Compute `visible = computed(() => visibleItems(...))`. Add an "Owner" column with `app-owner-label`. Show rename and delete buttons only when `setup.may_change`. Show the empty-own text of contracts/ui-screens.md when no visible row has `may_change`. Reload the list after an error from rename or delete
- [x] T036 [US2] In `frontend/src/app/features/setups/setup.store.ts` add `readonly readOnly = computed(() => this.detail()?.may_change !== true)`. In the central `change()` error path, on HTTP 403 keep the existing message handling and call the existing reload
- [x] T037 [US2] In `frontend/src/app/features/setups/setup-workspace/setup-workspace.ts` and `.html` add the read-only banner of contracts/ui-screens.md. Its "Duplicate" button calls `api.duplicateSetup` and navigates to the copy, and shows the Problem detail on error
- [x] T038 [US2] Bind every input's `disabled` to `store.readOnly()` and hide every change action (upload, replace, dismiss, remove, add contact, take over library values) while read-only. Do this in `frontend/src/app/features/setups/steps/geometry-step.*`, `materials-step.*`, `loads-step.*`, `interactions-step.*`, `mesh-step.*` and `vector-input.*`. Navigation, part selection and the 3D viewer stay enabled
- [x] T039 [US2] Create `frontend/e2e/ownership.spec.ts` (API stubbed with `page.route`, as in the existing e2e specs): `REQ-OW-035: Bert sees Anna's setup only with Show everyone's`, `REQ-OW-033: Anna's setup opens read-only with the banner; Duplicate opens an editable copy`, and an axe check of the list and the read-only workspace in light and dark theme

**Checkpoint**: User Story 2 works end to end (quickstart.md step 2).

---

## Phase 5: User Story 4 — The administrator gives items an owner, setups (Priority: P2)

**Goal**: `python -m febio_platform.app.ownership transfer` moves setups to an active account
(contracts/ownership-cli.md).

**Independent Test**: quickstart.md step 3.

### Tests for User Story 4 (write first, see them fail) ⚠️

- [x] T040 [P] [US4] Create `backend/tests/unit/test_ownership_cli.py`: argument parsing (exactly one of `--item`, `--from`, `--unowned`; `--only` not with `--item`; malformed UUID → exit 2), message and exit code for every row of the output table in contracts/ownership-cli.md, and in PR 1 `--only materials` → exit 1 "Materials get owners with a later update. Nothing was changed."
- [x] T041 [P] [US4] Create `backend/tests/integration/test_ownership_transfer.py`: `test_req_ow_040_unowned_setups_to_anna`, `test_req_ow_040_all_setups_of_a_deactivated_account_to_bert`, `test_req_ow_040_single_setup_moves_alone`, `test_req_ow_041_reports_counts`, `test_req_ow_042_target_missing_or_deactivated_changes_nothing`, `test_req_ow_042_unknown_item_changes_nothing`, `test_req_ow_042_failure_after_first_update_rolls_back_everything` (monkeypatch the second module call to raise), `test_req_ow_052_one_event_with_ids_and_counts_and_no_names`, and `test_req_ow_040_after_transfer_new_owner_may_change_and_old_may_not`

### Implementation for User Story 4

- [x] T042 [US4] Add `transfer_setups(*, session: Session, to: UUID, source: OwnerSource) -> int` to `backend/src/febio_platform/simulation_setup/internal/repository.py` and the service. It is one `UPDATE setup SET owner_id = :to WHERE …`: `owner_id = :account` for `FromAccount`, `owner_id IS NULL` for `Unowned`, `id = :item` for `SingleItem`. It returns the row count, which is 0 when a `SingleItem` is not a setup. Export it from `backend/src/febio_platform/simulation_setup/__init__.py` and update its docstring
- [x] T043 [US4] Create `backend/src/febio_platform/app/ownership.py` (argparse, `main(argv, stdin) -> int`, `if __name__ == "__main__"`), modelled on `app/accounts.py`. It resolves `--to` and `--from` with `identity.find_account`, refuses an inactive target, opens one `session_scope()` and calls `simulation_setup.transfer_setups`. For `--item` with result 0 it reports "No setup or material has the ID …". It writes user output with `sys.stdout.write` / `sys.stderr.write` and logs one `ownership_transferred` event with the fields of contracts/configuration-and-logs.md. It returns exit codes as in contracts/ownership-cli.md

**Checkpoint**: The administrator can give existing setups an owner.

---

## Phase 6: Polish for PR 1

- [x] T044 [P] Amend `specs/003-simulation-input-setup/spec.md`: replace the assumption "No authentication yet" for setups, update REQ-SI-002 (each setup shows its owner; only the owner changes it, see spec 006) and the Setup key entity. Add `account_id` to `setup_changed` in `specs/003-simulation-input-setup/contracts/configuration-and-logs.md`
- [x] T045 [P] Amend `specs/004-user-auth/spec.md` assumptions "One kind of user" and "Ownership is out of scope" (now "Ownership", pointing to spec 006)
- [x] T046 [P] Update `AGENTS.md`. "Backend rules" gains: "Every service function that changes a setup or material locks the row and then checks the owner (`lock_*_for_change` / `check_owner`, spec 006)"; and "A new write operation under `/api/v1/setups` or `/api/v1/materials` needs an entry in `backend/tests/ownership_requests.py`". "Commands" gains the `app.ownership transfer` line
- [x] T047 Run the full gates (`uv run ruff check . && uv run ruff format --check .`, `uv run mypy`, `uv run lint-imports`, `uv run pytest --cov`, `uv run pytest -m integration`, `npm run lint`, `npm run typecheck`, `npm run test:ci`, `npm run e2e`) and check coverage ≥ 70 % in both (REQ-OW-062)
- [x] T048 Walk through quickstart.md steps 1–3 and 5 on the local stack. In the PR description, reference REQ-OW-002–004, 010–014, 021–025, 032–036, 040–044, 050–053, 060–062, write "Closes #41", and add the deploy note: "after deploy run `transfer --unowned --only setups --to <account>`" — done 2026-12-08 by the project owner's session on the local Docker stack (generated
  STEP stand-in, accounts anna and bert): step 1, a setup created on `main` before the
  migration 0009 is in Bert's default list with "no owner" and opens read-only with "This setup
  has no owner."; step 2, Bert sees "O-ring demo" only with "Show everyone's", owner Anna, only
  Duplicate; all 15 inputs and 6 dropdowns of the Loads step are disabled in every step, the 3D
  preview loads; `PUT …/fixation` as Bert answers 403 `application/problem+json` with the
  Duplicate message, the setup is unchanged, and exactly one `ownership_refused` event names
  Bert's account ID and no names; Duplicate in the banner opens an editable copy that is in
  Bert's default list; step 3, the five transfer commands report their counts, the single item
  moves alone, `--to` a deactivated account exits 1 with "Nothing was changed."; step 5, the
  responses of the setup list, the setup and the material library contain neither Anna's
  account ID nor her sign-in name, only "Anna".

**Checkpoint**: PR 1 is ready for review.

---

# PR 2: materials (closes #27)

## Phase 7: Setup and foundation for materials

- [x] T049 Create migration `backend/migrations/versions/0010_material_owner.py` (`down_revision = "0009"`). It adds `material.owner_id uuid NULL` with foreign key `fk_material_owner` → `account.id` `ON DELETE RESTRICT`, index `ix_material_owner_id`, and check `ck_material_predefined_has_no_owner`: `NOT (predefined AND owner_id IS NOT NULL)`. It writes no data. Mirror the column, index and check in `Material` in `backend/src/febio_platform/materials/internal/models.py`. Extend `backend/tests/integration/test_migrations.py` with `test_req_ow_006_materials_from_before_0010_have_no_owner` and `test_req_ow_005_check_refuses_owner_on_predefined_material`
- [x] T050 Add `NotMaterialOwner` to `backend/src/febio_platform/materials/internal/errors.py`. Add `check_owner` / `lock_material_for_change` to `backend/src/febio_platform/materials/internal/repository.py`, as in T011, with `item_kind="material"`. The order is: missing → `MaterialNotFound`; predefined → `MaterialReadOnly` (unchanged message, REQ-OW-005); then the owner
- [x] T051 Add keyword-only `actor` to `update_material` and `delete_material`, and set `owner_id = actor` in `create_material` and `copy_material`, in `backend/src/febio_platform/materials/internal/service.py`. Add `viewer` to `list_materials` and `get_material`. Add `account_id` to every `material_changed` event. In `backend/src/febio_platform/materials/router.py`, pass `account.account_id` and map `NotMaterialOwner` to `ProblemError(403, "Forbidden", "Only the owner of this material can change it. Copy it to make your own version.")`. Document 403 on `updateMaterial` and `deleteMaterial`. Fix existing material tests for the new signatures

## Phase 8: User Story 1 — Only the owner changes a material (Priority: P1)

**Goal**: Everyone sees and copies every material; only the owner edits or deletes it.

**Independent Test**: quickstart.md step 4.

### Backend tests (write first, see them fail) ⚠️

- [x] T052 [P] [US1] Create `backend/tests/integration/test_material_ownership.py` with tests for: acceptance scenarios 1.1–1.6; `test_req_ow_001_created_material_belongs_to_creator`; `test_req_ow_003_copy_of_any_material_belongs_to_copier` (a predefined one too); `test_req_ow_012_non_owner_assigns_material_to_own_setup`; `test_req_ow_020_non_owner_edit_and_delete_refused_unchanged` (`version` and `updated_at` same); `test_req_ow_004_owner_field_in_material_input_refused`; `test_req_ow_013_014_material_fields`; `test_req_ow_050_no_ids_or_sign_in_names_in_material_responses`; `test_req_ow_053_material_changed_names_account`
- [x] T053 [P] [US1] Add a check to `backend/tests/integration/test_material_ownership.py` that Bert taking over new library values on a part of Anna's setup (`assignPartMaterial` with the same material) is refused with 403 (edge case)

### Backend implementation

- [x] T054 [US1] Add `owner_display_name` and `may_change` to `MaterialView` in `backend/src/febio_platform/materials/schemas.py` and fill them in `_view` in `backend/src/febio_platform/materials/internal/service.py` (one `identity.display_names` call per list; `may_change` false for predefined). Regenerate `backend/openapi.json` and `frontend/src/app/core/api/schema.d.ts`. Extend `backend/tests/contract/test_ownership_openapi.py` for `MaterialView`

### Frontend tests (write first, see them fail) ⚠️

- [x] T055 [P] [US1] Extend `frontend/src/app/features/materials/material-library.spec.ts` with: `REQ-OW-030: owner label beside predefined and hardness labels`; `REQ-OW-031: edit and delete only when may_change; copy always`; `REQ-OW-035: switch`; `REQ-OW-036: empty-own text with predefined materials still listed`; `REQ-OW-034: 403 on delete shows the message and reloads`. Extend `frontend/src/app/features/materials/testing/material-fixtures.ts`
- [x] T056 [P] [US1] Extend `frontend/src/app/features/materials/material-dialog.spec.ts` with `REQ-OW-034: 403 on save shows the detail in the dialog`, and `frontend/src/app/features/setups/steps/materials-step.spec.ts` with `REQ-OW-035: material choice filters own, unowned and predefined; switch shows all` and `REQ-OW-012: any material can be chosen`

### Frontend implementation

- [x] T057 [US1] Update `frontend/src/app/features/materials/material-library.ts`, `.html` and `.scss`: switch, `visibleItems`, `app-owner-label`, actions per `may_change`, empty-own text, and reload after 403
- [x] T058 [US1] Update `frontend/src/app/features/materials/material-dialog.ts` so that a 403 shows the Problem detail as a form error
- [x] T059 [US1] Update `frontend/src/app/features/setups/steps/materials-step.ts` and `.html`: the same switch and filter on the material choice list
- [x] T060 [US1] Extend `frontend/e2e/ownership.spec.ts` with the library scenario (Bert sees Anna's "NBR 70" only with the switch, can copy it, no edit or delete), with an axe check

## Phase 9: User Story 3 — The rule holds for every client, materials (Priority: P1) 🔒

- [x] T061 [US3] In `backend/tests/ownership_requests.py` remove `PENDING_PR_2`, and add `OWNER_ONLY_REQUESTS` entries for `updateMaterial` (a valid `MaterialInput` with a new name) and `deleteMaterial`. Update `test_ownership_coverage.py` so it no longer knows a pending set. Extend `owned_setup` in `backend/tests/integration/conftest.py` (or add `owned_material`) so that `test_ownership_enforced.py` covers the material operations with `item_kind="material"` and checks the material is unchanged

## Phase 10: User Story 4 — The administrator gives items an owner, materials (Priority: P2)

- [x] T062 [P] [US4] Extend `backend/tests/unit/test_ownership_cli.py` and `backend/tests/integration/test_ownership_transfer.py`: `--only materials`; both kinds counted; `test_req_ow_043_predefined_material_by_id_changes_nothing`; `test_req_ow_043_unowned_never_includes_predefined`; `test_req_ow_040_limited_to_setups_moves_no_material` (acceptance scenario 4.4)
- [x] T063 [US4] Add `transfer_materials(*, session, to, source) -> int` to the materials repository and service (`WHERE NOT predefined`; a `SingleItem` that names a predefined material raises `MaterialReadOnly`). Export it from `backend/src/febio_platform/materials/__init__.py`. In `backend/src/febio_platform/app/ownership.py` call it in the same session as `transfer_setups`; for `--item`, try setups first, then materials. Remove the PR 1 "later update" message

## Phase 11: Polish for PR 2

- [x] T064 [P] Amend `specs/003-simulation-input-setup/spec.md` REQ-SI-036 and the Material key entity to point to spec 006. Add `account_id` to `material_changed` in `specs/003-simulation-input-setup/contracts/configuration-and-logs.md`
- [ ] T065 Run the full gates as in T047, and walk through quickstart.md step 4 and SC-003 / SC-005 with a second team member. In the PR description, reference REQ-OW-001, 003–005, 012–014, 020, 022, 030, 031, 035, 036, 043, 051–053, 060–062, and write "Closes #27"

## Phase 12: A name taken by a hidden material (issue 79)

**Goal**: A refused name is explained when the clashing material is not shown (REQ-OW-037).
Frontend only; the API and its message stay as they are.

- [x] T066 Tests first, seen failing: in `frontend/src/app/features/materials/material-dialog.spec.ts` a 409 whose name belongs to a hidden material of a colleague shows the owner and "Show everyone's"; a 409 for any other name keeps the API's message. In `material-library.spec.ts` the library passes the hidden materials only while the switch is off. Extend `frontend/e2e/ownership.spec.ts` with Bert creating "NBR 70" (REQ-OW-037)
- [x] T067 `MaterialDialogData.hidden` in `frontend/src/app/features/materials/material-dialog.ts`, filled by `material-library.ts` with the materials the list does not show; `isConflict` in `frontend/src/app/core/api/problem.ts` (REQ-OW-037)

## Phase 13: Name the owner also when the material is listed (issue 82)

**Goal**: A name taken by a material of another user always names the owner; the hint about
"Show everyone's" appears only while that material is hidden (REQ-OW-037). Frontend only.

- [x] T068 Tests first, seen failing: in `frontend/src/app/features/materials/material-dialog.spec.ts` a 409 for a name of a colleague's material names the owner with the switch on (no hint) and off (with the hint); a clash with a material of the user's own, a predefined one or one without an owner keeps the API's message. Change the switch-on test in `material-library.spec.ts` and the second half of the REQ-OW-037 test in `frontend/e2e/ownership.spec.ts` to match
- [x] T069 Replace `MaterialDialogData.hidden` by `ofOthers` and `everyoneShown` in `frontend/src/app/features/materials/material-dialog.ts`, filled by `material-library.ts` with every material of another user and the state of the switch (REQ-OW-037)

## Phase 14: Go to the material that has the name (issue 83)

**Goal**: From the message of REQ-OW-037 the user reaches the clashing material in one step
(REQ-OW-038). Frontend only.

- [x] T070 Tests first, seen failing: in `frontend/src/app/features/materials/material-dialog.spec.ts` the button "Discard and show it" appears with the message of REQ-OW-037 only, hands the clashing material to the caller and closes the dialog without a request; in `material-library.spec.ts` choosing it with the switch off and on leaves the switch on and the row of the material focused and marked, and the mark goes when the switch changes or another action starts; the end-to-end test of REQ-OW-037 in `frontend/e2e/ownership.spec.ts` goes on to the action (REQ-OW-038)
- [x] T071 `MaterialDialogData.show` and the button in `frontend/src/app/features/materials/material-dialog.ts`; the marked row (`aria-current`, focus, background) in `material-library.ts`, `.html` and `.scss` (REQ-OW-038)

---

## Dependencies & Execution Order

### Phase dependencies

- **Phase 1 (Setup)**: no dependencies. T001 → T002; T004 → T005.
- **Phase 2 (Foundational)**: needs Phase 1. Blocks every story. T010 → T011 → T012 → T013 → T014 → T015. T007–T009 can be written alongside T010–T011.
- **Phase 3 (US3, setups)**: needs Phase 2. Its tests are the fastest way to find a missed endpoint, so it comes before US2.
- **Phase 4 (US2)**: needs Phase 2. Backend T020–T027 before frontend T028–T039; the frontend needs the regenerated `schema.d.ts` from T027.
- **Phase 5 (US4, setups)**: needs Phase 1 (T003, T005) and Phase 2. It is independent of Phase 4.
- **Phase 6**: needs Phases 3–5.
- **PR 2 (Phases 7–11)**: starts after PR 1 is merged. Phase 7 → Phase 8 → Phase 9; Phase 10 needs Phase 7; Phase 11 comes last.

### Within each story

Tests first and failing → schemas/models → service → router → regenerate the API description →
frontend tests → frontend implementation.

### Parallel opportunities

- Phase 1: T003, T004, T006 in parallel with T001/T002.
- Phase 2: T007, T008, T009 in parallel.
- Phase 3: T016, T017, T018 in parallel.
- Phase 4: backend tests T020–T023 in parallel; frontend tests T028–T032 in parallel; T033 and T034 in parallel.
- Phase 5 can run in parallel with Phase 4 (different files), by a second person.
- Phase 6: T044, T045, T046 in parallel.

### Parallel example: User Story 2

```text
Backend tests together:  T020 test_setup_ownership.py · T021 (same file, after T020) · T022 test_concurrent_changes.py · T023 test_setup_logging.py
Frontend tests together: T028 own-items.spec.ts · T029 owner-label.spec.ts · T030 setup-list.spec.ts · T031 setup-workspace.spec.ts · T032 setup.store.spec.ts
Building blocks:         T033 own-items.ts · T034 owner-label component
```

## Implementation Strategy

### MVP first (PR 1: Setup → Foundational → US3 → US2)

After Phase 4 the API is safe for setups and the screens show it. That is enough to close the
security gap of #41, even before the transfer command exists.

### Incremental delivery

1. Phases 1–2: every setup change is owner-only; existing tests green.
2. Phase 3: CI guards it.
3. Phase 4: users see owners and read-only screens.
4. Phase 5: the administrator assigns existing setups.
5. Phase 6: PR 1 is opened, reviewed and merged (closes #41).
6. Phases 7–11: the same for materials; PR 2 is merged (closes #27).
