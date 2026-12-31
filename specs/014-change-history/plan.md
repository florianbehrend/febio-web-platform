# Implementation Plan: History of Changes for Setups and Materials

**Branch**: `014-change-history` | **Date**: 2026-12-29 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/014-change-history/spec.md`

**Status**: Draft, awaiting human approval of spec and plan (Principle III)

## Summary

Give every setup and every user material a history: one entry per change with the account, the
time, the version and the changed inputs with old and new value. The history is read-only and is
kept as long as the item.

Technically: each feature owns a history table with a cascading foreign key to its item (research
R1). The function that raises an item's version (`repo.touch`, spec 011) takes the list of
changes as a required argument and writes the entry in the same transaction, so a version can
never rise without an entry (R3). Entries store stable field codes and the names as they were;
the frontend turns them into the words of the input screens (R2). Two read operations page
through the entries and can return "everything after version n", which the stale-version banner
of spec 011 uses to show what a colleague changed (R8, R9). The CI request table of spec 006
declares for every write operation which entry it must record (R12).

Delivery is in two pull requests (R15): **PR A** setups, **PR B** materials, ownership and
sharing.

## Technical Context

**Language/Version**: Python 3.13 (backend); TypeScript strict, Angular (frontend), as today

**Primary Dependencies**: existing FastAPI, SQLAlchemy 2.0, Alembic, Pydantic v2, structlog,
Angular Material. **No new libraries**, so no new ADR.

**Storage**: PostgreSQL 17. Two migrations, `NNNN_setup_history` (PR A) and
`NNNN_material_history` (PR B), numbered after the last migration on `main` when each PR is
opened; see [data-model.md](data-model.md).

**Testing**: pytest (unit, contract, architecture, integration with real PostgreSQL), coverage
≥ 70 %. Vitest (≥ 70 %), Playwright + axe with the API stubbed.

**Target Platform**: Linux containers (Docker Compose locally, in CI and on the staging VM);
supported desktop browsers (spec 002).

**Project Type**: Web application (`backend/` + `frontend/`)

**Performance Goals**: a change does one more insert in its transaction. The first page of a
history of 1,000 entries is shown within 2 s (SC-004); the query uses one index.

**Constraints**: synchronous database access; Problem Details; module boundaries (ADR-006); no
sign-in names, account identifiers or file content in entries or responses (REQ-CH-042,
REQ-CH-080); a change and its entry in one transaction (REQ-CH-008).

**Scale/Scope**: tens of accounts, hundreds of items, up to some thousand entries per item. 18
existing write operations pass their changes to `touch`; 2 new read operations; 1 changed
answer (412); 2 migrations; no new module; 1 new shared frontend component, 3 screens changed.

**Depends on**: spec 011, PR 1 (item version, `repo.touch(setup, actor)`, the 412 answer and the
stale-version banner) for PR A; spec 011, PR 2 and PR 3 (sharing, `groups`) for the sharing
entries of PR B. Spec 011 has a plan but is not implemented yet; this feature starts after its
PR 1 is on `main`.

No open NEEDS CLARIFICATION items. All technical questions are resolved in
[research.md](research.md) (R1–R15).

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| # | Rule | Status | How this plan complies |
|---|------|--------|------------------------|
| I | Feature starts as a Spec Kit spec | ✅ Pass | [spec.md](spec.md), issue #132, decisions of 2026-12-29 |
| I | EARS requirements with unique REQ-IDs | ✅ Pass | `REQ-CH-001` … `REQ-CH-092` |
| I | Commits, tests, PRs reference REQ-IDs | ✅ Pass (planned) | Test names start with the REQ-ID (`test_req_ch_006_unchanged_value_writes_no_entry`) |
| I | Behaviour change updates the spec in the same PR | ⚠️ Action required | Spec 011: the note at "No history of changes" is in this PR; REQ-GR-053 (`changes_since`) and REQ-GR-075 ("Show what changed") are amended in PR A, and so is the condition of the upload rollback of spec 011 research R6 (no later history entry instead of an unchanged version, research R6). REQ-GR-051 is clarified in PR A: a call that changes no stored data raises no version. `assignPartMaterial` raises it today on an unchanged call (research R3, T002, T012) |
| II | Acceptance tests from EARS criteria, written first | ✅ Pass (planned) | Each story's tests precede its implementation in [tasks.md](tasks.md) and must fail first |
| II | Coverage ≥ 70 % enforced by CI | ✅ Pass | Existing gates (REQ-CH-092) |
| II | Reference-case tests for simulation features | N/A | No simulation feature |
| III | Humans approve spec and plan | ⏳ Pending | This PR asks for approval of spec, plan and tasks |
| III | Independent reviewer agent; same-repo branch | ✅ Pass (at PR time) | Branch in this repository; Claude Code Review and Copilot |
| III | AGENTS.md consistent with the constitution | ⚠️ Action required | "Backend rules": every change of a setup or material passes its changes to `repo.touch`; a new write operation declares `history=` in `ownership_requests.py` (PR A) |
| IV | AI features | N/A | No AI feature |
| V | Modular monolith with separated modules | ✅ Pass | No new module. Each feature owns its table; shared pure code in `core`; `groups` calls features only through registered callbacks (R10) |
| V | FEBio only through the solver adapter | ✅ Pass | Untouched |
| V | API-first; documented REST API with OpenAPI | ✅ Pass | [contracts/rest-api.md](contracts/rest-api.md); `openapi.json` and `schema.d.ts` regenerated per PR |
| TC | Backend Python, frontend TypeScript; everything in Docker | ✅ Pass | |
| TC | Simulations only via job queue | ✅ Pass | The import job only writes one more row |
| TC | Open-source deps, frameworks documented as ADRs | ✅ Pass | No new dependency |
| WF | Public repository: partner named only as "project partner" | ✅ Pass | No partner name, files or geometry; test data uses invented names |

**Gate result (pre-research)**: PASS, with tracked actions (spec 011 amendments, AGENTS.md, plan
approval) that are tasks of this feature.

**Re-check after Phase 1 design**: PASS. The design adds no dependency and no module. The one
new cross-module link (`before_group_delete`) points from the features down to `groups`, as the
layers allow. PR A has one deviation from
Principle II, listed under Complexity Tracking.

## Project Structure

### Documentation (this feature)

```text
specs/014-change-history/
├── spec.md                          # Specification
├── plan.md                          # This file
├── research.md                      # Phase 0: decisions R1–R15
├── data-model.md                    # Phase 1: tables, change format, field codes
├── quickstart.md                    # Phase 1: validation guide per PR
├── contracts/
│   ├── rest-api.md                  # listSetupHistory, listMaterialHistory, changes_since
│   ├── module-interfaces.md         # core/history.py, touch/record, group-delete callback
│   ├── configuration-and-logs.md    # no new settings, one log event
│   └── ui-screens.md                # history panel, "Show what changed"
├── checklists/requirements.md       # Spec quality checklist
└── tasks.md                         # Phase 2
```

### Source Code (repository root)

```text
AGENTS.md                                       # touch(changes=) rule, history= in the request table
specs/011-groups-and-shared-editing/spec.md     # REQ-GR-053, REQ-GR-075 amendments (PR A)

backend/
├── openapi.json                                # regenerated (each PR)
├── migrations/versions/
│   ├── NNNN_setup_history.py                   # PR A
│   └── NNNN_material_history.py                # PR B
├── src/febio_platform/
│   ├── core/history.py                         # NEW: Change, Kind, Source, changed(), cursor, views (PR A)
│   ├── core/errors.py                          # 412 gains changes_since (PR A)
│   ├── identity/__init__.py                    # account_summaries (from spec 013)
│   ├── groups/                                 # before_group_delete (PR B)
│   ├── simulation_setup/
│   │   ├── router.py  schemas.py               # listSetupHistory (PR A)
│   │   └── internal/ models.py repository.py service.py import_job.py history.py
│   └── materials/                              # same shape (PR B)
└── tests/
    ├── ownership_requests.py                   # history= per entry (PR A setups, PR B materials)
    ├── unit/test_history_changes.py            # changed(), cursor (PR A)
    ├── contract/test_history_declared.py       # REQ-CH-091 (PR A)
    ├── architecture/test_history_rules.py      # touch needs changes; no update/delete (PR A)
    ├── integration/test_setup_history.py       # PR A
    ├── integration/test_history_per_operation.py  # REQ-CH-090 (PR A, extended in PR B)
    └── integration/test_material_history.py    # PR B

frontend/src/app/
├── core/api/                                   # listSetupHistory, listMaterialHistory; schema.d.ts
├── features/shared/
│   ├── history-panel/                          # NEW (PR A)
│   ├── history-labels.ts                       # field code -> words (PR A, PR B)
│   └── stale-version-banner/                   # "Show what changed" (PR A)
├── features/setups/                            # "History" action, last-changed link (PR A)
└── features/materials/                         # same (PR B)
frontend/e2e/history.spec.ts                    # Playwright + axe, API stubbed (PR A, PR B)
```

**Structure Decision**: The existing web application layout. No new module and no new frontend
feature folder; one shared component and one shared pure file in `core`.

## Delivery

| PR | Stories | Closes | Main content |
|----|---------|--------|--------------|
| A | US1, US2, US4 (geometry) | – | `core/history.py`, `setup_history`, entries for every setup input and the geometry import, `listSetupHistory`, `changes_since`, history panel, "Show what changed", CI check for setup operations, AGENTS.md, spec 011 amendments |
| B | US3, US4 (ownership, sharing) | the implementation issue | `material_history`, `listMaterialHistory`, ownership-transfer and sharing entries, group-deletion callback, library action, CI check for material operations |

Issue #132 asks for spec, plan and tasks; it closes with this pull request. The implementation
gets its own issues, one per PR above.

**Order with spec 011**: PR A starts when PR 1 of spec 011 is on `main`. In PR B the transfer and
material parts need only PR A; the sharing entries need PR 2 and PR 3 of spec 011 and are added
last, or in a follow-up if those land later.

## Complexity Tracking

| Deviation | What happened | How it is covered |
|-----------|---------------|-------------------|
| PR A (#175), Principle II: frontend tests not written first and seen to fail | The backend acceptance tests were seen to fail before the code existed. The Vitest and Playwright tests were written together with the components and first run against them. This cannot be repaired afterwards. | Every screen requirement of PR A (REQ-CH-070 to REQ-CH-077) has tests that run in CI. The approver of PR A decides whether to accept this. In PR B (#176) the tests of the material screens are written first and seen to fail. |
