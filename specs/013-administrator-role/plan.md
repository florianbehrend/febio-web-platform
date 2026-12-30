# Implementation Plan: Administrator Role in the App

**Branch**: `013-administrator-role` | **Date**: 2026-12-29 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/013-administrator-role/spec.md`

**Status**: Draft, awaiting human approval of spec and plan (Principle III)

## Summary

Give accounts an administrator role, so that the everyday tasks that need a server command today
(accounts, ownership transfer, group repair) can be done in the app, and keep a record of what
administrators did. An administrator gets no right to edit other users' items.

Technically: `identity` gains the role and the temporary-password state on the account and
decides both per request from the session lookup it already does (research R2, R3, R6, R7). A
transaction-level advisory lock keeps the platform from losing its last active administrator
(R4). A new module `administration`, in its own layer above the feature modules, owns the
operations under `/api/v1/admin` and the administration record; it calls the other modules only
through their public surfaces and writes each action and its record entry in one transaction
(R1, R9, R10). The server commands write record entries too (R11). A request table lists every
administration operation for the CI checks (R14).

Delivery is in three pull requests (R16): **PR 1** role, accounts and record, **PR 2**
ownership, **PR 3** groups.

## Technical Context

**Language/Version**: Python 3.13 (backend); TypeScript strict, Angular (frontend), as today

**Primary Dependencies**: existing FastAPI, SQLAlchemy 2.0, Alembic, Pydantic v2, structlog,
argon2-cffi (ADR-010), Angular Material. **No new libraries**, so no new ADR.

**Storage**: PostgreSQL 17. One migration, `NNNN_administrator_role` (PR 1), numbered after the
last migration on `main` when the PR is opened; see [data-model.md](data-model.md).

**Testing**: pytest (unit, contract, architecture, integration with real PostgreSQL), coverage
≥ 70 %. Vitest (≥ 70 %), Playwright + axe with the API stubbed.

**Target Platform**: Linux containers (Docker Compose locally, in CI and on the staging VM);
supported desktop browsers (spec 002).

**Project Type**: Web application (`backend/` + `frontend/`)

**Performance Goals**: no measurable change for normal requests: the two new flags come with
the account row that every protected request already reads. Administration requests are rare.

**Constraints**: synchronous database access; Problem Details; module boundaries (ADR-006);
passwords only in request bodies, never in logs, the record, errors or the API description
(REQ-AD-016, REQ-AD-066); sign-in names only in administrator answers (REQ-AD-070); identical
answer and timing for an expired temporary password and a wrong one (REQ-AU-002, REQ-AU-003).

**Scale/Scope**: tens of accounts, a handful of administrators, a few record entries per week.
19 new operations (8 in PR 1, 3 in PR 2, 8 in PR 3); 3 changed operations in PR 1 and one new
field in the setup and material views in PR 2; 1 migration; 1 new module; 2 new commands, 7
changed commands; 1 new frontend feature with 4 parts, 3 screens
changed.

**Depends on**: PR 1 and PR 2 need only what is on `main` (specs 004 and 006). PR 3 needs the
groups and sharing of spec 011 (its PR 2 and PR 3), which are planned but not implemented.
REQ-AD-092 is done in PR 3 for the same reason.

No open NEEDS CLARIFICATION items. All technical questions are resolved in
[research.md](research.md) (R1–R16).

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| # | Rule | Status | How this plan complies |
|---|------|--------|------------------------|
| I | Feature starts as a Spec Kit spec | ✅ Pass | [spec.md](spec.md), issue #131, decisions of 2026-12-29 |
| I | EARS requirements with unique REQ-IDs | ✅ Pass | `REQ-AD-001` … `REQ-AD-094` |
| I | Commits, tests, PRs reference REQ-IDs | ✅ Pass (planned) | Test names start with the REQ-ID (`test_req_ad_004_last_administrator_cannot_lose_the_role`) |
| I | Behaviour change updates the spec in the same PR | ⚠️ Action required | The notes in specs 004, 006 and 011 are in this PR. PR 1 amends spec 004 (REQ-AU-015, REQ-AU-024, REQ-AU-028, REQ-AU-050, REQ-AU-054 and its account-cli contract); PR 2 spec 006 (REQ-OW-040, assumptions); PR 3 spec 011 (REQ-GR-100, REQ-GR-110, REQ-GR-120, REQ-GR-121) |
| II | Acceptance tests from EARS criteria, written first | ✅ Pass (planned) | Each story's tests precede its implementation in [tasks.md](tasks.md) and must fail first |
| II | Coverage ≥ 70 % enforced by CI | ✅ Pass | Existing gates (REQ-AD-094) |
| II | Reference-case tests for simulation features | N/A | No simulation feature |
| III | Humans approve spec and plan | ⏳ Pending | This PR asks for approval of spec, plan and tasks |
| III | Independent reviewer agent; same-repo branch | ✅ Pass (at PR time) | Branch in this repository; Claude Code Review and Copilot |
| III | AGENTS.md consistent with the constitution | ⚠️ Action required | "Repository layout" and "Module rules": the `administration` module and its layer. "Backend rules": `Depends(identity.require_administrator)`; a new operation under `/api/v1/admin` needs an entry in `backend/tests/administration_requests.py`. "Commands": `grant-admin`, `revoke-admin` (PR 1) |
| IV | AI features | N/A | No AI feature |
| V | Modular monolith with separated modules | ✅ Pass | One new module in its own top layer with a `forbidden` contract for its internals; it uses only public surfaces; no module below imports it (R1) |
| V | FEBio only through the solver adapter | ✅ Pass | Untouched |
| V | API-first; documented REST API with OpenAPI | ✅ Pass | [contracts/rest-api.md](contracts/rest-api.md); `openapi.json` and `schema.d.ts` regenerated per PR |
| TC | Backend Python, frontend TypeScript; everything in Docker | ✅ Pass | The commands run in the API container |
| TC | Simulations only via job queue | ✅ Pass | No long work in a request: transfers and deletions touch a few hundred rows at most |
| TC | Open-source deps, frameworks documented as ADRs | ✅ Pass | No new dependency |
| WF | Public repository: partner named only as "project partner" | ✅ Pass | No partner name, files or geometry; test data uses invented names |

**Gate result (pre-research)**: PASS, with tracked actions (amendments of specs 004, 006 and
011, AGENTS.md, plan approval) that are tasks of this feature.

**Re-check after Phase 1 design**: PASS. The design adds no dependency. The new module has a
defined layer and private internals, and every cross-module call goes downwards through a public
surface. Nothing needs Complexity Tracking.

## Project Structure

### Documentation (this feature)

```text
specs/013-administrator-role/
├── spec.md                          # Specification
├── plan.md                          # This file
├── research.md                      # Phase 0: decisions R1–R16
├── data-model.md                    # Phase 1: columns, record table, action codes, order of checks
├── quickstart.md                    # Phase 1: validation guide per PR
├── contracts/
│   ├── rest-api.md                  # /admin operations, changed session answers
│   ├── module-interfaces.md         # identity additions, the administration module
│   ├── accounts-cli.md              # grant-admin, revoke-admin, changed commands
│   ├── configuration-and-logs.md    # TEMPORARY_PASSWORD_VALID_DAYS, log events
│   └── ui-screens.md                # Administration screen, forced password change
├── checklists/requirements.md       # Spec quality checklist
└── tasks.md                         # Phase 2
```

### Source Code (repository root)

```text
AGENTS.md                                       # module, layer, rules, commands (PR 1)
.env.example                                    # TEMPORARY_PASSWORD_VALID_DAYS (PR 1)
deploy/README.md                                # naming the first administrator (PR 1)
specs/004-user-auth/  specs/006-resource-ownership/  specs/011-groups-and-shared-editing/
                                                # amendments (PR 1, PR 2, PR 3)

backend/
├── pyproject.toml                              # administration layer + forbidden contract (PR 1)
├── openapi.json                                # regenerated (each PR)
├── migrations/versions/NNNN_administrator_role.py   # PR 1
├── src/febio_platform/
│   ├── core/config.py                          # temporary_password_valid_days (PR 1)
│   ├── identity/
│   │   ├── __init__.py  schemas.py  router.py  # flags, require_administrator, session= (PR 1)
│   │   └── internal/ models.py accounts.py dependencies.py sessions.py errors.py
│   ├── administration/                         # NEW (PR 1)
│   │   ├── __init__.py  schemas.py  router.py
│   │   └── internal/ models.py record.py accounts.py errors.py
│   │                 ownership.py (PR 2)  groups.py (PR 3)
│   ├── simulation_setup/  materials/           # counts for preview and overview (PR 2)
│   ├── groups/                                 # has_active_manager (PR 3, spec 011)
│   └── app/
│       ├── main.py                             # include the administration router (PR 1)
│       ├── accounts.py                         # grant-admin, revoke-admin, record entries (PR 1)
│       └── ownership.py  groups.py             # record entries (PR 2, PR 3)
└── tests/
    ├── administration_requests.py              # every /admin operation (PR 1, grows in 2 and 3)
    ├── contract/test_administration_coverage.py     # REQ-AD-091 (PR 1)
    ├── architecture/test_module_layout.py      # + administration (PR 1)
    ├── unit/test_password_change_gate.py       # PR 1
    ├── integration/test_administrator_role.py  # PR 1
    ├── integration/test_admin_accounts.py      # PR 1
    ├── integration/test_temporary_password.py  # PR 1
    ├── integration/test_administration_refused.py   # REQ-AD-090, REQ-AD-093 (PR 1)
    ├── integration/test_administration_record.py    # PR 1
    ├── integration/test_account_commands.py    # extended (PR 1)
    ├── integration/test_admin_ownership.py     # PR 2
    └── integration/test_admin_groups.py        # PR 3

frontend/src/app/
├── app.routes.ts                               # /administration/* with guards (PR 1)
├── core/auth/                                  # is_administrator, must_change_password,
│                                               #   administrator.guard, password-change.guard
├── core/api/                                   # /admin client; schema.d.ts
├── pages/change-password/                      # forced-change note (PR 1)
├── features/administration/                    # NEW: accounts, record (PR 1); ownership (PR 2);
│                                               #   groups (PR 3)
├── features/setups/  features/materials/       # "Transfer ownership…" for administrators (PR 2)
frontend/e2e/administration.spec.ts             # Playwright + axe, API stubbed (each PR)
```

**Structure Decision**: The existing web application layout. One new backend module
(`administration`) and one new frontend feature folder (`features/administration`).

## Delivery

| PR | Stories | Closes | Main content |
|----|---------|--------|--------------|
| 1 | US1, US2, US5 | – | Role, last-administrator rule, commands, accounts in the app, temporary passwords, `administration` module with the record, "Accounts" and "Record", CI tables, AGENTS.md, spec 004 amendments |
| 2 | US3 | – | Overview, preview and transfer in the app, "Ownership", "Transfer ownership…" on items, record entries of the transfer command, spec 006 amendments |
| 3 | US4 | the implementation issue | Group repair and sharing for deactivated owners, "Groups", the administrator as a caller in the tables of spec 011 (REQ-AD-092), spec 011 amendments |

Issue #131 asks for spec, plan and tasks; it closes with this pull request. The implementation
gets its own issues, one per PR above.

## Complexity Tracking

No violations to justify.
