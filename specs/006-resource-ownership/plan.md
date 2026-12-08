# Implementation Plan: Resource Ownership

**Branch**: `006-resource-ownership-impl` | **Date**: 2026-12-07 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/006-resource-ownership/spec.md`

**Status**: Approved (2026-12-08, project owner, in the review of pull request 69)

## Summary

Give setups and user-created materials an owner, and let only the owner change them. Every
signed-in user keeps reading, copying and duplicating everything. `setup` and `material` get a
nullable `owner_id` that references `account`; `NULL` means "no owner". The check runs in the
service, right after the row lock that every change already takes (REQ-SI-096). This places it
in the same transaction as the change, so a transfer at the same moment is handled correctly
(REQ-OW-024). A non-owner gets `403` Problem Details and one `ownership_refused` log event. Responses gain
`owner_display_name` and `may_change`, so the screens filter "own items" and turn read-only
without ever seeing an account ID. A contract test fails CI when a write operation under
`/materials` or `/setups` is neither checked nor on the fixed open list. An integration test
calls each checked operation as a non-owner. An administrator command
`python -m febio_platform.app.ownership transfer` gives items an owner.

Delivery is in two pull requests on this plan: **PR 1** covers setups plus the shared pieces
and closes #41; **PR 2** covers materials and closes #27 (research R8).

## Technical Context

**Language/Version**: Python 3.13 (backend); TypeScript ~6.0 strict, Angular 22.3 (frontend)

**Primary Dependencies**: existing FastAPI, SQLAlchemy 2.0, Alembic, Pydantic v2, structlog,
Angular Material (`mat-slide-toggle`). **No new libraries**, so no new ADR.

**Storage**: PostgreSQL 17. `setup.owner_id` (migration `0009`, PR 1) and `material.owner_id`
plus a check constraint (migration `0010`, PR 2). See [data-model.md](data-model.md).

**Testing**: pytest (unit, contract, architecture, integration with real PostgreSQL in the
existing `not e2e` CI job), coverage ≥ 70 %. Vitest (≥ 70 %), and Playwright + axe with the
API stubbed.

**Target Platform**: Linux containers (Docker Compose locally, in CI and on the staging VM);
current desktop browsers (spec 002).

**Project Type**: Web application (`backend/` + `frontend/`)

**Performance Goals**: no measurable change. Each change does one more comparison on a row it
already locked. List and detail responses do one more indexed query for display names.

**Constraints**: synchronous database access; Problem Details errors; module boundaries
(features use only `identity`'s public surface and never another feature's internals); no
account IDs or sign-in names in responses (REQ-OW-050) or logs (SC-006).

**Scale/Scope**: tens of accounts, hundreds of setups and materials. 18 owner-only operations
(16 for setups, 2 for materials); 5 operations open to everyone; 2 migrations; 1 new command;
4 screens changed; no new endpoint.

No open NEEDS CLARIFICATION items. All technical questions are resolved in
[research.md](research.md) (R1–R8).

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

Checked against constitution v1.1.0.

| # | Rule | Status | How this plan complies |
|---|------|--------|------------------------|
| I | Feature starts as a Spec Kit spec | ✅ Pass | [spec.md](spec.md), reviewed and merged with #52 on 2026-12-06 |
| I | EARS requirements with unique REQ-IDs | ✅ Pass | `REQ-OW-001` … `REQ-OW-062` |
| I | Commits, tests, PRs reference REQ-IDs | ✅ Pass (planned) | Test names start with the REQ-ID (`test_req_ow_021_...`); see [traceability](#requirement-to-test-traceability) |
| I | Behaviour change updates the spec in the same PR | ⚠️ Action required | Spec 003 (assumption "No authentication yet", REQ-SI-002 and the Setup entity in PR 1; REQ-SI-036 and the Material entity in PR 2; log events in its configuration contract). Spec 004 (assumptions "One kind of user", "Ownership is out of scope") in PR 1. The spec's status changes from Draft to Approved with this plan |
| II | Acceptance tests from EARS criteria, written first | ✅ Pass (planned) | Each story's tests come before its implementation in tasks.md and must fail first |
| II | Coverage ≥ 70 % enforced by CI | ✅ Pass | Existing gates in `backend-ci.yml` and `frontend-ci.yml` (REQ-OW-062) |
| II | Reference-case tests for simulation features | N/A | No simulation feature |
| III | Humans approve spec and plan | ✅ Pass | Spec merged with #52; plan approved 2026-12-07 |
| III | Independent reviewer agent; same-repo branch | ✅ Pass (at PR time) | Branch in this repository; Claude Code Review and Copilot run on each PR |
| III | AGENTS.md consistent with the constitution | ⚠️ Action required | AGENTS.md "Backend rules" gains: after locking a setup or material, check the owner (`lock_*_for_change`); a new write operation under `/setups` or `/materials` needs an entry in `tests/ownership_requests.py`; the transfer command under "Commands" (PR 1) |
| IV | AI features | N/A | No AI features |
| V | Modular monolith with separated modules | ✅ Pass | No new module. `simulation_setup` and `materials` use only `identity`'s public surface (`display_names`, `current_account`). The shared `OwnerSource` type lives in `core`. The transfer command, which spans modules, lives in the composition root `app` |
| V | FEBio only through the solver adapter | ✅ Pass | Untouched |
| V | API-first; documented REST API with OpenAPI | ✅ Pass | No new operation; new fields and `403` responses in [contracts/openapi.yaml](contracts/openapi.yaml); `backend/openapi.json` and `schema.d.ts` regenerated |
| TC | Backend Python, frontend TypeScript; everything in Docker | ✅ Pass | The command runs in the API container |
| TC | Simulations only via job queue | ✅ Pass | No change; the import job is not affected (research R2) |
| TC | Open-source deps, frameworks documented as ADRs | ✅ Pass | No new dependency |
| WF | `main` protected; PR with green CI + 1 approval | ✅ Pass | Two PRs, each green on its own |

**Gate result (pre-research)**: PASS, with three tracked actions (spec 003/004 amendments,
AGENTS.md, plan approval) that are part of this feature's tasks.

**Re-check after Phase 1 design**: PASS. The design adds no dependency and no endpoint. It
keeps every cross-module link either a public-surface call or a table-name foreign key, which
spec 003 already uses for `setup.geometry_id`. The only new shared code is a small type in
`core`. No entries are needed in Complexity Tracking.

## Project Structure

### Documentation (this feature)

```text
specs/006-resource-ownership/
├── spec.md                          # Specification (merged with #52)
├── plan.md                          # This file
├── research.md                      # Phase 0: decisions R1–R8
├── data-model.md                    # Phase 1: owner_id columns, states, ordering of checks
├── quickstart.md                    # Phase 1: validation guide
├── contracts/
│   ├── openapi.yaml                 # New fields, 403, open and owner-only operation lists
│   ├── module-interfaces.md         # Public-surface changes of identity, simulation_setup, materials, app
│   ├── ownership-cli.md             # The transfer command
│   ├── configuration-and-logs.md    # ownership_refused, ownership_transferred, account_id on changes
│   └── ui-screens.md                # Switch, owner label, read-only workspace, 403 handling
├── checklists/requirements.md       # Spec quality checklist
└── tasks.md                         # Phase 2 (/speckit-tasks, not created here)
```

### Source Code (repository root)

```text
AGENTS.md                                       # + ownership rule, ownership_requests.py, transfer command
specs/003-simulation-input-setup/spec.md        # amendments (PR 1 setups, PR 2 materials)
specs/003-simulation-input-setup/contracts/configuration-and-logs.md  # account_id on *_changed
specs/004-user-auth/spec.md                     # assumptions amended (PR 1)

backend/
├── openapi.json                                # regenerated
├── migrations/versions/
│   ├── 0009_setup_owner.py                     # PR 1
│   └── 0010_material_owner.py                  # PR 2
├── src/febio_platform/
│   ├── core/ownership.py                       # OwnerSource = FromAccount | Unowned | SingleItem
│   ├── identity/
│   │   ├── __init__.py                         # + display_names, find_account, AccountRef
│   │   ├── schemas.py                          # + AccountRef
│   │   └── internal/accounts.py                # + display_names, find_account
│   ├── simulation_setup/                       # PR 1
│   │   ├── __init__.py                         # + transfer_setups
│   │   ├── schemas.py                          # + owner_display_name, may_change
│   │   ├── router.py                           # actor from current_account; NotSetupOwner → 403
│   │   └── internal/
│   │       ├── models.py                       # + owner_id
│   │       ├── errors.py                       # + NotSetupOwner
│   │       ├── repository.py                   # + lock_setup_for_change, check_owner, transfer
│   │       └── service.py                      # actor / viewer on every function
│   ├── materials/                              # PR 2, same shape as simulation_setup
│   └── app/ownership.py                        # transfer command (PR 1; materials in PR 2)
└── tests/
    ├── ownership_requests.py                   # OPEN_TO_EVERY_USER, OWNER_ONLY_REQUESTS (, PENDING_PR_2)
    ├── contract/test_ownership_coverage.py     # REQ-OW-061: no unlisted write operation; 403 documented
    ├── contract/test_ownership_openapi.py      # fields of openapi.yaml are in the generated description
    ├── unit/test_ownership_cli.py              # argument parsing, messages, exit codes
    ├── unit/test_setup_router.py               # (extended) 403 mapping, actor passed through
    └── integration/
        ├── test_ownership_enforced.py          # REQ-OW-060: every operation as non-owner → 403, unchanged, one log event
        ├── test_setup_ownership.py             # US2 scenarios, privacy (SC-004), deactivated owner, concurrency
        ├── test_material_ownership.py          # US1 scenarios (PR 2)
        └── test_ownership_transfer.py          # US4 scenarios, one transaction, log event

frontend/
├── src/app/core/api/schema.d.ts                # regenerated
├── src/app/features/shared/
│   ├── own-items.ts (+ .spec.ts)               # visibleItems(items, showEveryone)
│   └── owner-label/ (+ .spec.ts)
├── src/app/features/setups/                    # PR 1
│   ├── setup-list/                             # owner column, switch, actions, empty-own text
│   ├── setup.store.ts                          # readOnly, reload on 403
│   ├── setup-workspace/                        # read-only banner with Duplicate
│   └── steps/*.ts / *.html                     # disabled inputs, hidden actions while readOnly
├── src/app/features/materials/                 # PR 2: library and material choice
└── e2e/ownership.spec.ts                       # Bert's view of Anna's setup (+ material in PR 2), axe
```

**Structure Decision**: The existing web-application layout. No new module: ownership is a
rule inside the two modules that own the items, and they use `identity` through its public
surface. The command lives in `app` because it spans `identity`, `simulation_setup` and
`materials`, like the account commands.

## Design Overview

### A change request

```text
PUT /api/v1/setups/{id}/parts/{part}/fixation   (Bert)
  require_session                     → account (spec 004)
  FastAPI body validation             → 422 for invalid bodies, unknown fields such as "owner_id" (REQ-OW-004)
  router: service.set_fixation(id, part, data, actor=account.account_id)
    session_scope:
      lock_setup                      → SELECT … FOR UPDATE; none → SetupNotFound → 404
      get_part                        → none → PartNotFound → 404             (REQ-OW-023)
      check_owner(setup, actor)       → owner_id ≠ actor → log ownership_refused → NotSetupOwner → 403
      … the change as before …        → 409 / 422 from the service
    log setup_changed(account_id=…)                                           (REQ-OW-053)
```

### A read

```text
GET /api/v1/setups   (any signed-in user)
  list_setups(viewer=account.account_id)
    rows, inputs as before
    names = identity.display_names({row.owner_id for row in rows if row.owner_id})   (1 query)
    SetupSummary(…, owner_display_name=names.get(row.owner_id), may_change=row.owner_id == viewer)
```

### A transfer

```text
python -m febio_platform.app.ownership transfer --from bert --to anna
  session_scope:
    to   = identity.find_account("anna")   → missing / inactive → exit 1, nothing changed
    from = identity.find_account("bert")   → missing → exit 1
    setups    = simulation_setup.transfer_setups(session=s, to=…, source=FromAccount(…))
    materials = materials.transfer_materials(session=s, to=…, source=FromAccount(…))   (PR 2)
  log ownership_transferred; print counts
```

## Requirement-to-Test Traceability

Tests are written before the code they cover (Principle II). Test names or docstrings start
with the REQ-ID.

| Requirements | PR | Test layer | What the tests check |
|---|---|---|---|
| REQ-OW-002, 003 (setups) | 1 | integration | Created and duplicated setups belong to the caller, also when duplicating someone else's |
| REQ-OW-001, 003 (materials) | 2 | integration | Created and copied materials belong to the caller; a copy of a predefined material too |
| REQ-OW-004 | 1, 2 | integration | `owner_id` / `owner` in the body of create, rename, duplicate, update → 422, nothing stored |
| REQ-OW-005, 043 | 2 | integration, migration | Predefined materials keep `NULL`; the check constraint refuses an owner; the transfer refuses one |
| REQ-OW-006 | 1, 2 | integration (`test_migrations.py`) | Rows from before the upgrade have no owner afterwards; downgrade/upgrade round trip |
| REQ-OW-010, 011, 012 | 1, 2 | integration | Bert lists and reads Anna's setup with every input and the preview; duplicates it; assigns Anna's material to his own part |
| REQ-OW-013, 014, 050 | 1, 2 | integration, contract | Fields present; `null` / "predefined"; `may_change` per viewer; no account ID or sign-in name in any response of the test run (SC-004) |
| REQ-OW-020, 021, 022 | 1, 2 | integration | Each refusal is 403 Problem with the message; unowned items refused for everyone |
| REQ-OW-023 | 1, 2 | integration | Missing setup, part, contact, material → 404 for owner and non-owner alike |
| REQ-OW-024 | 1 | integration | A change waiting on the row lock while a transfer commits is refused (two threads, as in `test_concurrent_changes.py`) |
| REQ-OW-025, 060 | 1 (setups), 2 (materials) | integration | `test_ownership_enforced.py`: every owner-only operation as non-owner → 403, item unchanged (SC-002), one `ownership_refused` (SC-006); the same request as owner succeeds |
| REQ-OW-061 | 1, 2 | contract | `test_ownership_coverage.py`: an unlisted write operation fails and is named; a temporary test router proves the failure; every owner-only operation documents 403 |
| REQ-OW-030 – 036 | 1 (setups), 2 (materials) | frontend unit + e2e (axe) | Switch and filter; owner label; actions per `may_change`; read-only workspace and banner; 403 reloads and shows the message; empty-own text |
| REQ-OW-040 – 043 | 1 (setups), 2 (materials) | unit (CLI), integration | Each source; `--only`; counts; target missing or deactivated; unknown item; predefined item; one transaction (failure halfway changes nothing) |
| REQ-OW-044 | 1 | integration | Deactivated owner: items still show the display name, refused for everyone (the owner cannot sign in) |
| REQ-OW-051, 052, 053 | 1, 2 | integration | Event fields; no names or bodies in the captured log of the run |
| REQ-OW-062 | 1, 2 | CI | Existing gates green, coverage ≥ 70 % in both CIs |
| SC-003, SC-005 | 2 | review | Quickstart steps 2.5 and 3 walked through by a second team member |

## Implementation Order (input for `/speckit-tasks`)

### PR 1: setups and shared pieces (closes #41)

1. **Setup**: migration `0009` and `Setup.owner_id`; `core/ownership.py`;
   `identity.display_names` and `find_account` with tests; `tests/ownership_requests.py`.
2. **Foundation**: `NotSetupOwner`, `lock_setup_for_change` / `check_owner`, the `403`
   mapping and documentation, `actor` / `viewer` threaded through service and router. The
   existing tests use one account, which becomes the owner of everything they create, so they
   stay green.
3. **US3 for setups (P1)**: the coverage contract test, with materials in `PENDING_PR_2`, and
   the enforcement integration test. Write both first; both must fail before step 2's check is
   wired in.
4. **US2 (P1)**: response fields, the US2 scenarios, privacy, deactivated owner and the
   concurrency test; then the frontend: `visibleItems`, owner label, setup list, store
   `readOnly`, banner, steps, 403 reload, e2e.
5. **US4 for setups (P2)**: `transfer_setups`, `app/ownership.py`, CLI tests.
6. **Polish**: logs (`account_id` on `setup_changed`), regenerate `openapi.json` and
   `schema.d.ts`, amend specs 003 and 004, update AGENTS.md, run the quickstart.

### PR 2: materials (closes #27)

7. Migration `0010` and `Material.owner_id` with the check.
8. US1 tests first; then `NotMaterialOwner`, `lock_material_for_change`, `actor` / `viewer`,
   response fields; remove `PENDING_PR_2`.
9. `transfer_materials`, and `--only materials` and material items in the command.
10. Frontend: library (switch, owner label, actions, empty-own text) and the material choice
    in the materials step; e2e.
11. Polish: `account_id` on `material_changed`, regenerate, amend spec 003 REQ-SI-036, and
    run quickstart step 4.

## Risks

| Risk | Mitigation |
|---|---|
| A write function is missed and stays open | The coverage contract test (R5) fails on any unlisted operation; the integration test proves each listed one |
| An owner-only operation is added by a parallel PR (e.g. #45 simulation runs) after PR 1 | Same contract test: it fails on that PR until the operation is listed and checked. The spec's assumption already says runs follow this rule |
| Existing tests break because `actor` / `viewer` are now required | Integration tests already sign in with a real account (`api` fixture). Unit router tests use `TEST_ACCOUNT`. Service-level tests pass an `actor` explicitly. This is done in the foundation step |
| Right after deploying PR 1, nobody can change existing setups | Expected (REQ-OW-006); the read-only banner explains it. The deploy note in the PR description tells the administrator to run `transfer --unowned --only setups --to <account>` |
| Migration numbers clash with other open PRs (#62, #57) | Whoever merges second renumbers `down_revision`; `alembic check` and `test_migrations.py` catch mistakes |
| Disabling every input in every step misses one | Steps read `SetupStore.readOnly`; a frontend test opens each step read-only and asserts no enabled form control. The API refuses anyway (REQ-OW-025) |

## Complexity Tracking

No constitution violations to justify.
