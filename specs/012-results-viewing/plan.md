# Implementation Plan: Viewing Results

**Branch**: `012-results-viewing-plan` | **Date**: 2026-12-30 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/012-results-viewing/spec.md` (merged with #141,
issue #46)

**Status**: Draft, awaiting human approval of the plan (Principle III)

## Summary

Read the output that a run of spec 010 kept, once, outside a web request, and serve the
mounting force over the travel of each driven part, with its key values and marks; show it
on a result screen with an accessible chart; compare two to four runs; export curves; later a
report and, as a stretch goal, a 3D view.

Technically: the reserved module `results`, already in its layer above `simulation`, owns one
table `run_result` and a reading job (research R1, R7). The solver adapter gets a pure file
reading operation that returns time and reaction forces per converged step, so FEBio's
format stays in the adapter (R2). Travel follows from the simulation time and spec 010's
`t₂` (R3); the sector force is the axial component times the stored factor, once (R4). A
callback from `simulation` and a 60 s sweep start readings (R6); one token per run keeps
readings from running twice and from storing for a deleted run (R7). The frontend draws the
chart itself in SVG, with four new colour tokens (R11). No new library.

Delivery in five pull requests (R16): **PR 1** reading and API (#107), **PR 2** result
screen and curve export (#108), **PR 3** comparison (new issue), **PR 4** report and
**PR 5** 3D view (both #109, P3).

## Technical Context

**Language/Version**: Python 3.13 (backend); TypeScript strict, Angular 22 (frontend), as
today

**Primary Dependencies**: existing FastAPI, SQLAlchemy 2.0, Alembic, Pydantic v2, structlog,
Celery through `jobs` (ADR-002), Angular Material, three.js (ADR-008, PR 5 only). **No new
libraries** (research R17). The periodic calls of PR 1 need an ADR on how a module registers
one, in a pull request of its own and shared with spec 010 (research R6).

**Storage**: PostgreSQL 17, one table `run_result` in one migration (PR 1), numbered after the
last migration on `main` when the PR is opened ([data-model.md](data-model.md)). Output files
stay those of spec 010 under `STORAGE_DIR/runs/`.

**Testing**: pytest (unit for the pure rules on FEBio fixtures, contract for the operations,
architecture, integration with PostgreSQL), coverage ≥ 70 %. Vitest (≥ 70 %), Playwright with
axe and the API stubbed.

**Target Platform**: Linux containers (Docker Compose locally, in CI and on the staging VM);
supported desktop browsers (spec 002).

**Project Type**: Web application (`backend/` + `frontend/`)

**Performance Goals**: result available within 30 s after a run has ended (SC-003): the
callback submits the job at once, a reading of the reference case reads a few kB. A result
screen loads in under 2 s (SC-002): one row, a few kB of JSON.

**Constraints**: synchronous database access; Problem Details; module boundaries (ADR-006):
only the solver adapter knows FEBio's files (REQ-RS-011, Principle V); output files are
untrusted (REQ-RS-007); no rounding in the API and exports (REQ-RS-033); user texts never
executed in exports (REQ-RS-073); no file contents in logs (REQ-RS-103).

**Scale/Scope**: tens of runs per setup, at most four runs per comparison, a few hundred points
per curve. 2 new operations in PR 1, 1 in PR 2, 2 in PR 3, 1 in PR 4, 2 in PR 5; 1 table; 1 job
type; 3 settings; 1 new frontend feature with 2 screens (3 with PR 5).

**Depends on**:
- Spec 010: runs, attempts and their output (PRs #157, #158, #166 and the next ones). PR 1 of
  this feature needs `run_output`, `lock_run`, `on_run_final`, `final_runs` and two new
  attempt columns (`step2_start_time`, `reaction_files`;
  [contracts/module-interfaces.md](contracts/module-interfaces.md), research R3). They are
  proposed to spec 010 for its PR 2 or 3; PR 1 here starts when they are merged.
- An accepted ADR on periodic calls (research R6): PR 1 needs it for the sweep (T021), spec 010
  for `recover_lost_attempts` (its T058).
- PR 2 needs spec 010's run list (#106) only for its entry point.
- PR 4 states the solver version once #171 records it (REQ-RS-072).

No open NEEDS CLARIFICATION items. All technical questions are resolved in
[research.md](research.md) (R1 to R17).

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| # | Rule | Status | How this plan complies |
|---|------|--------|------------------------|
| I | Feature starts as a Spec Kit spec | ✅ Pass | [spec.md](spec.md), merged with #141, issue #46 |
| I | EARS requirements with unique REQ-IDs | ✅ Pass | `REQ-RS-001` … `REQ-RS-112` |
| I | Commits, tests, PRs reference REQ-IDs | ✅ Pass (planned) | Test names start with the REQ-ID (`test_req_rs_021_sector_force_is_axial_component_times_scale`) |
| I | Behaviour change updates the spec in the same PR | ⚠️ Action required | Spec 010's module-interfaces and data model gain `run_output`, `lock_run`, `on_run_final`, `final_runs` and two attempt columns (research R3); the spec 001/008 adapter contract gains `read_step_values` (PR 1) and `read_states` (PR 5). Each lands in the PR that needs it, or in spec 010's PR that adds the columns |
| II | Acceptance tests from EARS criteria, written first | ✅ Pass (planned) | tasks.md lists the failing tests before each implementation task |
| II | Reference case compared within a stated tolerance | ✅ Pass | REQ-RS-110: stored outputs with known values, relative 1e-9, for a sector, a sector 1° off its axis and full 3D. REQ-RS-111's tolerance against the project partner's values belongs to the validation test of #76, which uses this feature |
| II | Coverage ≥ 70 % | ✅ Pass (planned) | The rules are pure functions with unit tests; screens with Vitest |
| III | Human approval of spec and plan | ⏳ Pending | Spec approved and merged (#141); this plan awaits approval |
| III | Separate reviewer agent | ✅ Pass (planned) | Claude Code Review on every PR |
| IV | AI features propose only | ➖ n/a | No AI feature; the spec rules out an AI explanation of results |
| V | Modular monolith, module boundaries | ✅ Pass | `results` above `simulation`; public surfaces only; nothing imports `results` but `app` |
| V | Only the solver adapter touches FEBio | ✅ Pass | `read_step_values` and `read_states` in the adapter; `results` gets numbers (REQ-RS-011) |
| V | Frontend uses the documented REST API | ✅ Pass | Every screen uses the operations of [contracts/rest-api.md](contracts/rest-api.md); `openapi.json` regenerated per PR |
| — | Simulations never in a web request | ✅ Pass | Readings are jobs on the general queue; no request reads output files, except the 3D state of PR 5, which reads one state of a size-limited file (research R12) |
| — | Python backend, TypeScript frontend, Docker | ✅ Pass | No change |
| — | New dependencies open source, with an ADR | ✅ Pass | None (research R17) |
| — | Partner material | ✅ Pass | Fixtures are synthetic (as spec 010's contact fixture); REQ-RS-111's reference values are numbers, which rule 8 allows; no partner file or geometry |

**Re-check after Phase 1**: unchanged. The design adds no layer, no library and no exception.
One point needs the reviewers' attention: the 3D state of PR 5 is read in the request
(`getRunState`). It reads one state of one file whose size is limited by
`RESULTS_MAX_STATES_BYTES`; if that proves too slow, PR 5 moves it into a job that writes a
cached file per state, which the plan of PR 5 decides.

## Project Structure

### Documentation (this feature)

```text
specs/012-results-viewing/
├── spec.md
├── plan.md              # This file
├── research.md          # R1–R17
├── data-model.md        # run_result, derived state
├── quickstart.md        # Checks per PR
├── contracts/
│   ├── rest-api.md
│   ├── module-interfaces.md
│   ├── ui-screens.md
│   └── configuration-and-logs.md
├── checklists/requirements.md
└── tasks.md             # /speckit-tasks
```

### Source Code (repository root)

```text
backend/
├── migrations/versions/NNNN_run_result.py                     # PR 1
├── src/febio_platform/
│   ├── solver_adapter/
│   │   ├── __init__.py, schemas.py                           # read_step_values, StepValues, OutputUnreadable
│   │   └── internal/febio/output.py                          # rigid_body_data and log reading (PR 1), xplt (PR 5)
│   ├── simulation/                                           # run_output, lock_run, on_run_final, final_runs
│   ├── results/
│   │   ├── __init__.py, schemas.py, router.py
│   │   └── internal/
│   │       ├── reading.py, state.py                          # PR 1, pure
│   │       ├── models.py, repository.py, service.py, jobs.py # PR 1
│   │       ├── export.py                                     # PR 2 (CSV), PR 4 (report)
│   │       ├── compare.py                                    # PR 3, pure
│   │       ├── chart_svg.py                                  # PR 4
│   │       └── states.py                                     # PR 5
│   ├── core/config.py                                        # two settings
│   └── app/                                                  # register(), sweep in the scheduler
└── tests/
    ├── fixtures/febio/results/                               # synthetic outputs with known values
    ├── unit/results/, unit/solver_adapter/test_febio_step_values.py
    ├── contract/test_results_api.py
    ├── integration/test_result_reading.py
    └── ownership_requests.py                                 # readRunResultAgain
frontend/src/
├── styles/_theme.scss                                        # --app-chart-1…4
└── app/features/results/
    ├── result-chart/                                         # SVG chart, table view, text alternative
    ├── result-screen/, key-values/, marks/
    ├── comparison/, comparison-bar/                          # PR 3
    └── result-3d/                                            # PR 5
frontend/e2e/results.spec.ts
```

**Structure Decision**: the existing web application layout. Backend code goes into the
reserved `results` module and the public surfaces of `solver_adapter` and `simulation`;
frontend code into a new feature folder next to `setups` and `materials`.

## Delivery in pull requests

Research R16. Each PR has its acceptance tests and ends usable:

| PR | Issue | Content | Needs |
|----|-------|---------|-------|
| 1 | #107 | Adapter `read_step_values`; `run_result`; reading job, callback, sweep; state rules; `getRunResult`, `readRunResultAgain`; REQ-RS-110 test; settings; logs | Spec 010 additions of module-interfaces; ADR on periodic calls |
| 2 | #108 | Chart component and tokens; result screen; accessibility; `exportRunCurve` | PR 1; run list of #106 for the entry point |
| 3 | new | `compareRuns`, `exportComparison`; comparison screen and bar | PR 1 (parallel to PR 2, shares the chart) |
| 4 | #109 | `exportRunReport` with server-side SVG | PR 2 |
| 5 | #109 | `read_states`, `listRunStates`, `getRunState`, 3D view | PR 2; only if time allows |

When the plan is approved, #107 to #109 are rewritten in the format of #172 (scope with task
numbers, done when, depends on), #109 is split into report and 3D view, and an issue is
opened for the comparison.

## Complexity Tracking

No constitution deviation. Contract amendments tracked instead:

| Amendment | Why | Where |
|-----------|-----|-------|
| `SolverAdapter.read_step_values` (and `read_states`) | Keep FEBio's output format inside the adapter (Principle V, REQ-RS-011) | Spec 001/008 adapter contract, PR 1 (PR 5) |
| `SolverAdapter.write_model` returns `{part_id: file name}` | The reader needs the file of each part, and the naming rule stays in the adapter (Principle V, REQ-RS-009) | Spec 001/010 adapter contract, with the attempt columns, before PR 1 |
| `simulation`: `run_output`, `lock_run`, `on_run_final`, `final_runs`; attempt columns `step2_start_time`, `reaction_files` | Read an output again later without rebuilding the model; trigger a reading without `simulation` knowing `results` | Spec 010 module-interfaces and data model, before PR 1 |

## Open points for the reviewers

- **The ADR on periodic calls** (research R6) is not written yet. It concerns spec 010 as well
  and has to be agreed with its authors.
- **Spec 010 needs two more attempt columns** (research R3). Pull request 158 is open and adds
  the attempt table; adding them there avoids a second migration. Otherwise PR 1 of this
  feature adds them in a migration of its own, in `simulation`'s table, which the reviewers
  of spec 010 would have to accept.
- **The sign of FEBio's reaction force** is taken from the contact fixture of pull request 158
  (research R4) and pinned by a test. A reviewer with FEBio experience may confirm it for a
  prescribed rigid displacement in step 2 as well.
- **The 3D view reads in the request** (Constitution Check re-check); PR 5 may change that.
- **The comparison is not under `/setups`**: it reads runs of several setups and changes
  nothing, which REQ-RS-102 allows.
