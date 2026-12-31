# Implementation Plan: Groups and Shared Editing

**Branch**: `009-groups-and-shared-editing` (spec 011) | **Date**: 2026-12-18 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/011-groups-and-shared-editing/spec.md`

**Status**: Draft, awaiting human approval of spec and plan (Principle III)

## Summary

Let designers form groups and share setups and materials with them, so that group members edit
an item like its owner, while deleting and sharing stay with the owner. Every change to a setup
or material also names the version it was made on, so concurrent edits are refused instead of
silently overwritten.

Technically: a new `groups` module in its own layer between the feature modules and `identity`
(research R1) owns groups and memberships. Each feature owns its sharing table (`setup_share`,
`material_share`) with cascading foreign keys (R2). The access decision of spec 006 becomes one
pure function in `core` that returns owner, member or outsider (R4). It runs after the row lock
that every change already takes, so membership changes need no extra locks (R3). Setups gain a
`version`, and materials reuse theirs. Responses carry `ETag`, writes send `If-Match`, and the
answers are 428 and 412, checked after access so that outsiders' refusals stay exactly as today
(R5, R6). The CI request table of spec 006 grows to four callers per operation plus a table for
group operations (R12). An administrator command `groups` repairs groups (R13).

Delivery is in three pull requests on this plan (R17): **PR 1** version check, **PR 2** groups and
shared setups, **PR 3** shared materials.

## Technical Context

**Language/Version**: Python 3.13 (backend); TypeScript strict, Angular (frontend), as today

**Primary Dependencies**: existing FastAPI, SQLAlchemy 2.0, Alembic, Pydantic v2, structlog,
Angular Material. **No new libraries**, so no new ADR.

**Storage**: PostgreSQL 17. Three migrations, `NNNN_item_version` (PR 1),
`NNNN_groups_and_setup_share` (PR 2) and `NNNN_material_share` (PR 3), numbered after the last
migration on `main` when each PR is opened (mesh generation already uses `0014` and `0015`); see
[data-model.md](data-model.md).

**Testing**: pytest (unit, contract, architecture, integration with real PostgreSQL), coverage
≥ 70 %. Vitest (≥ 70 %), Playwright + axe with the API stubbed.

**Target Platform**: Linux containers (Docker Compose locally, in CI and on the staging VM);
supported desktop browsers (spec 002).

**Project Type**: Web application (`backend/` + `frontend/`)

**Performance Goals**: no measurable change. A change does one more indexed query (the actor's
groups and the item's sharings) on a row it already locked. Lists do two more queries per
request, not per item.

**Constraints**: synchronous database access; Problem Details; module boundaries (ADR-006); no
sign-in names in responses or logs; outsider refusals byte-identical to spec 006 (SC-003).

**Scale/Scope**: tens of accounts, a handful of groups, hundreds of items. 18 existing write
operations gain `If-Match`; 10 new operations (1 accounts, 7 groups, 2 setup sharing) in PR 2 and
2 in PR 3; 3 migrations; 1 new module; 1 new command; 2 new screens, 1 new dialog type, 3
screens changed.

No open NEEDS CLARIFICATION items. All technical questions are resolved in
[research.md](research.md) (R1–R17).

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| # | Rule | Status | How this plan complies |
|---|------|--------|------------------------|
| I | Feature starts as a Spec Kit spec | ✅ Pass | [spec.md](spec.md), from the design walk-through of 2026-12-18 (issue #91) |
| I | EARS requirements with unique REQ-IDs | ✅ Pass | `REQ-GR-001` … `REQ-GR-124` |
| I | Commits, tests, PRs reference REQ-IDs | ✅ Pass (planned) | Test names start with the REQ-ID (`test_req_gr_053_stale_version_is_refused`) |
| I | Behaviour change updates the spec in the same PR | ⚠️ Action required | Spec 003 (REQ-SI-096 and every change operation now needs the version; log events) in PR 1. Spec 006 (assumption "One kind of user", clarification 2026-12-05, REQ-OW-014, 031–033, 035, 044, 050, 060, 061 with `createGroup` on the open list, runs) in PR 2 for setups and PR 3 for materials. Spec 009 mesh generation (REQ-ME-060) in PR 2, or in its own PR if it lands later; spec 010 needs no amendment (REQ-RN-050 matches REQ-GR-090) |
| II | Acceptance tests from EARS criteria, written first | ✅ Pass (planned) | Each story's tests precede its implementation in tasks.md and must fail first |
| II | Coverage ≥ 70 % enforced by CI | ✅ Pass | Existing gates (REQ-GR-124) |
| II | Reference-case tests for simulation features | N/A | No simulation feature |
| III | Humans approve spec and plan | ⏳ Pending | This PR asks for approval of spec and plan |
| III | Independent reviewer agent; same-repo branch | ✅ Pass (at PR time) | Branch in this repository; Claude Code Review and Copilot |
| III | AGENTS.md consistent with the constitution | ⚠️ Action required | "Module rules": the `groups` layer. "Backend rules": `lock_*_for_change(…, need=, expected_version=)`; writes read `If-Match`; the four-caller table in `ownership_requests.py`; `repo.touch(setup, actor)`. "Commands": the `groups` command (PR 1 and PR 2) |
| IV | AI features | N/A | No AI features |
| V | Modular monolith with separated modules | ✅ Pass | New module `groups` below the features (R1), with a `forbidden` contract for `groups.internal` and a layers entry; features use only its public surface; sharing tables stay in their feature (R2) |
| V | FEBio only through the solver adapter | ✅ Pass | Untouched; runs only receive a rule (R14) |
| V | API-first; documented REST API with OpenAPI | ✅ Pass | [contracts/rest-api.md](contracts/rest-api.md); `openapi.json` and `schema.d.ts` regenerated per PR |
| TC | Backend Python, frontend TypeScript; everything in Docker | ✅ Pass | The command runs in the API container |
| TC | Simulations only via job queue | ✅ Pass | The import job gains `requested_by` only (R7) |
| TC | Open-source deps, frameworks documented as ADRs | ✅ Pass | No new dependency |
| WF | Public repository: partner named only as "project partner" | ✅ Pass | No partner name, files or geometry |

**Gate result (pre-research)**: PASS, with tracked actions (spec 003/006 amendments, AGENTS.md,
plan approval) that are tasks of this feature.

**Re-check after Phase 1 design**: PASS. The design adds no dependency. The one new module has
a defined layer and private internals; all cross-module links are public-surface calls or
foreign keys by table name, as spec 006 already uses. PR 1 has one deviation from Principle II,
listed under Complexity Tracking.

## Project Structure

### Documentation (this feature)

```text
specs/011-groups-and-shared-editing/
├── spec.md                          # Specification
├── plan.md                          # This file
├── research.md                      # Phase 0: decisions R1–R17
├── data-model.md                    # Phase 1: tables, derived fields, order of checks, states
├── quickstart.md                    # Phase 1: validation guide per PR
├── contracts/
│   ├── rest-api.md                  # If-Match/ETag, 412/428, groups, accounts, sharing
│   ├── module-interfaces.md         # Public-surface changes, new groups module
│   ├── groups-cli.md                # The administrator command
│   ├── configuration-and-logs.md    # New log events
│   └── ui-screens.md                # Conflict banner, share dialog, groups screens
├── checklists/requirements.md       # Spec quality checklist
└── tasks.md                         # Phase 2 (/speckit-tasks, not created here)
```

### Source Code (repository root)

```text
AGENTS.md                                       # module layer, If-Match rule, request table, command
specs/003-simulation-input-setup/spec.md        # amendments (PR 1)
specs/006-resource-ownership/spec.md            # amendments (PR 2, PR 3)

backend/
├── pyproject.toml                              # groups layer + forbidden contract (PR 2)
├── openapi.json                                # regenerated (each PR)
├── migrations/versions/
│   ├── NNNN_item_version.py                    # PR 1 (next free number)
│   ├── NNNN_groups_and_setup_share.py          # PR 2
│   └── NNNN_material_share.py                  # PR 3
├── src/febio_platform/
│   ├── core/
│   │   ├── ownership.py                        # + Access, Need, decide, allows (PR 2)
│   │   ├── http_preconditions.py               # if_match_version, 428/412 errors (PR 1)
│   │   └── errors.py                           # 412 extension members (PR 1)
│   ├── identity/                               # + listAccounts, active_accounts (PR 2)
│   ├── groups/                                 # NEW (PR 2)
│   │   ├── __init__.py  schemas.py  router.py
│   │   └── internal/ models.py repository.py service.py errors.py
│   ├── simulation_setup/
│   │   ├── schemas.py  router.py               # version fields, If-Match (PR 1); sharing (PR 2)
│   │   └── internal/ models.py repository.py service.py import_job.py errors.py
│   ├── materials/                              # same shape (PR 1 version, PR 3 sharing)
│   └── app/
│       ├── main.py                             # include groups router (PR 2)
│       └── groups.py                           # administrator command (PR 2)
└── tests/
    ├── ownership_requests.py                   # four callers + group table (PR 2)
    ├── unit/test_access_decision.py            # R4 table (PR 2)
    ├── contract/test_ownership_coverage.py     # + /groups, + new tables (PR 2)
    ├── integration/test_version_check.py       # PR 1
    ├── integration/test_ownership_enforced.py  # four callers (PR 2)
    ├── integration/test_groups.py              # PR 2
    └── architecture/test_module_layout.py      # + groups (PR 2)

frontend/src/app/
├── app.routes.ts                               # + groups, groups/:groupId (PR 2)
├── core/api/                                   # ifMatch option, 412 problem (PR 1); schema.d.ts
├── features/shared/
│   ├── stale-version-banner/                   # PR 1
│   ├── share-dialog/                           # PR 2
│   └── own-items.ts                            # default view by may_change (PR 2)
├── features/setups/                            # version in store (PR 1); share, labels (PR 2)
├── features/materials/                         # version (PR 1); share, labels (PR 3)
└── features/groups/                            # NEW: list, page, dialogs (PR 2)
```

**Structure Decision**: The existing web application layout. One new backend module (`groups`)
and one new frontend feature folder (`features/groups`); everything else extends existing files.

## Delivery

| PR | Stories | Closes | Main content |
|----|---------|--------|--------------|
| 1 | US1 | – | Version on setups and materials, `If-Match`/`ETag`, 412/428, conflict banner, version CI test, spec 003 amendments |
| 2 | US2, US3, US5 (setups), US6 | – | `groups` module, `listAccounts`, `setup_share`, access decision, groups screens, share dialog, four-caller CI tables, command, run rule, spec 006 amendments for setups, AGENTS.md |
| 3 | US4, US5 (materials) | #91 | `material_share`, library share action and labels, remaining spec 006 amendments |

**Order with mesh generation and runs**: PR 1 changes every write operation and every screen that
saves, as do the mesh pull requests (138, 139) and the run implementation (spec 010). The team
agrees the order before PR 1 starts. Whichever lands second adds the `If-Match` handling or the
`needs_version=False` marks and the request-table rows for the other's operations (REQ-GR-054,
REQ-GR-123), and the four-caller rows once PR 2 exists.

## Complexity Tracking

| Deviation | What happened | How it is covered |
|-----------|---------------|-------------------|
| PR 1 (#177), Principle II: tests not all written first and seen to fail | Only the tests of `core/http_preconditions` were seen to fail before the code existed. The API integration and contract tests were written before the code but not run against it first; the frontend tests were written after the code. This cannot be repaired afterwards. | Every REQ-ID of PR 1 has tests that run in CI. The approver of PR 1 decides whether to accept this. |
