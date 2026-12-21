# Implementation Plan: Running a Simulation

**Branch**: `010-simulation-run` | **Date**: 2026-12-18 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/010-simulation-run/spec.md`

**Status**: Draft, for review together with the spec (Principle III).

## Summary

A designer starts a simulation of a ready setup with a ready mesh. A new feature module
`simulation` checks the setup in a short job (sharp corners, full 3D overlap), then runs each
attempt as a job on the solver worker of spec 008. It builds a solver-neutral model
description from a snapshot of the setup, the run's copy of spec 009's mesh and section
outlines from the CAD kernel (ADR-014: rigid held-stiff parts, interference fit, seating,
friction ramp). The FEBio adapter writes the `.feb` file from that description, so FEBio
knowledge stays in the solver adapter (Principle V). A failed first attempt is retried once
with the sharp-corner settings of #117; after that the owner may change three settings or
keep the partial result. Runs keep their own snapshot, mesh copy, input and output files.

## Technical Context

**Language/Version**: Python 3.12 (backend), TypeScript with Angular (frontend), as in specs
001 and 002.

**Primary Dependencies**: Existing only: FastAPI, SQLAlchemy, Alembic, Celery through the
jobs module, cadquery-ocp in `geometry/internal/cad_kernel.py`, FEBio through the solver
adapter (spec 008), Angular Material. No new dependency (research R14).

**Storage**: PostgreSQL tables `simulation_run`, `simulation_attempt`, `simulation_check`
([data-model.md](data-model.md)); files under `STORAGE_DIR/runs/{run_id}/`.

**Testing**: pytest (unit, integration, contract, architecture, e2e; new marker `solver` for
tests that need the FEBio image), Vitest and Playwright with axe in the frontend.

**Target Platform**: Docker Compose locally and on the staging VM (2 vCPU, 8 GB, ADR-012),
solver worker of spec 008.

**Project Type**: Web application (backend + frontend).

**Performance Goals**: Start confirmed within 2 s (REQ-RN-025); reference case finished within
15 min on staging (SC-002); check job within 30 s for the reference case.

**Constraints**: No CAD reading or solving in a request; only `solver_adapter` knows FEBio;
only `cad_kernel.py` imports OCP; one solver run per solver worker (REQ-SR-021).

**Scale/Scope**: A handful of concurrent users; runs of a few hundred to a few thousand
elements for sectors, up to the spec 009 element limit for full 3D.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Check | Result |
|-----------|-------|--------|
| I. Spec-anchored | Spec 010 with EARS requirements REQ-RN-001 to REQ-RN-067; spec 003's symmetry exclusion amended in this PR (`specs/003-simulation-input-setup/spec.md`, REQ-RN-064); spec 001's adapter contract amended with the first implementation PR (research R2) | Pass |
| II. Test-first | Acceptance tests from the EARS criteria named `test_req_rn_…`; reference case within 5 % (spec Reference Case); material checks against analytical responses (research R11) | Pass |
| III. Human-governed | Spec and plan wait for human approval before `/speckit-tasks` and implementation | Pending approval |
| IV. Controlled AI | No AI feature | N/A |
| V. Modular, swappable | New module `simulation` in its own layer; FEBio only in `solver_adapter` (model description, research R2); OCP only in `cad_kernel.py`; API documented in `openapi.json` | Pass |
| Technical constraints | Python and TypeScript; Docker; simulations only in solver workers through the job queue; no new dependencies | Pass |

Re-check after Phase 1: the design adds one protocol method to `SolverAdapter` and two public
functions to `geometry`; both keep the boundaries. No deviation to justify.

## Project Structure

### Documentation (this feature)

```text
specs/010-simulation-run/
├── spec.md
├── plan.md                 # This file
├── research.md             # Phase 0
├── data-model.md           # Phase 1
├── quickstart.md           # Phase 1
├── contracts/
│   ├── openapi.yaml
│   ├── module-interfaces.md
│   ├── configuration-and-logs.md
│   └── ui-screens.md
├── checklists/requirements.md
└── tasks.md                # Phase 2 (/speckit-tasks, not created here)
```

### Source Code (repository root)

```text
backend/
├── pyproject.toml                         # simulation layer + internal contract; pytest marker solver
├── migrations/versions/00NN_simulation_runs.py
├── openapi.json                           # regenerated
└── src/febio_platform/
    ├── core/config.py                     # SIMULATION_* settings
    ├── app/{main,worker}.py               # register simulation router and job types
    ├── geometry/
    │   ├── __init__.py                    # + section_outlines, radial_interference, axial_play
    │   └── internal/cad_kernel.py         # ported from spikes/042 idealise.py
    ├── simulation_setup/
    │   ├── __init__.py / schemas.py       # + snapshot_setup, copy_mesh, SetupSnapshot, MeshInfo
    │   └── internal/snapshot.py
    ├── solver_adapter/
    │   ├── __init__.py / schemas.py       # + ModelDescription, write_model, max_penetration_mm
    │   └── internal/febio/
    │       ├── writer.py                  # ModelDescription → .feb (from spikes/042 build_feb.py)
    │       ├── materials.py               # research R11 conversion
    │       └── output.py                  # contact gap → max penetration
    └── simulation/                        # NEW feature module
        ├── __init__.py                    # docstring: purpose and public API
        ├── schemas.py / router.py
        └── internal/
            ├── models.py / repository.py  # simulation_run, simulation_attempt, simulation_check
            ├── service.py                 # start, cancel, delete, rerun; locks the setup row
            ├── state.py                   # derived run state (research R7)
            ├── check_job.py               # simulation_check
            ├── attempt_job.py             # simulation_attempt, retry submission
            ├── model_builder.py           # snapshot + mesh + outlines → ModelDescription
            ├── roles.py                   # rigid / deformable, contacts, seat, moving part
            ├── corners.py                 # reachable sharp corners (spikes/042 build_feb.py)
            ├── settings.py                # RunSettings defaults, sharp-corner, user limits
            └── storage.py                 # run folders, orphan clean-up

backend/tests/
├── unit/simulation/                       # model builder, roles, settings, state, corners
├── integration/simulation/                # API, ownership guard entries, duplicates, cancel
├── integration/solver_adapter/            # material checks (marker solver)
├── contract/                              # openapi.json regenerated and checked
├── architecture/test_module_layout.py     # + simulation
└── e2e/test_req_rn_reference_case.py      # both friction values, within 5 %

frontend/src/app/features/setups/
├── steps/run-step.*                       # check, start dialog, run list, detail, settings form
├── runs.api.ts / runs.store.ts            # polling (research R13)
└── e2e/run-step.spec.ts
```

**Structure Decision**: Web application as in specs 003 and 009. Runs get their own feature
module `simulation` above `simulation_setup` (research R1). The spike code of
`spikes/042-mesher-idealisation/` is ported, not imported: CAD parts into `cad_kernel.py`,
`.feb` writing into the FEBio adapter, roles and corners into `simulation`.

## Delivery in pull requests

Matches the issues of #45, each with its own acceptance tests:

1. **#103** Model description, `write_model`, material conversion with the material checks,
   `geometry` section functions, `model_builder`, roles, corners, settings. Spec 001 adapter
   contract amendment. Tested by generating the reference case input and comparing it with
   the spike's model (interference 0.120 mm ± 0.005 mm).
2. **#104** Attempt handler with progress, outputs, largest penetration, retry; reference
   case through the solver in e2e.
3. **#105** Tables, migration, check job, start, cancel, delete, rerun, duplicates, ownership
   guard entries (all run routes are under `/api/v1/setups/{setupId}/runs`, so the existing
   coverage test finds them), `openapi.json`.
4. **#106** Run step in the workspace, Playwright and axe.

## Complexity Tracking

No constitution deviation. Two contract amendments are tracked instead:

| Amendment | Why | Where |
|-----------|-----|-------|
| `SolverAdapter.write_model` and `SolverResult.max_penetration_mm` | Keep FEBio's format inside the adapter (Principle V) | Spec 001 contract, PR 1 |
| New layer `simulation` in the import-linter contract, `results` moved above it | A module that reads setups without `simulation_setup` knowing about runs; results read runs | `backend/pyproject.toml`, AGENTS.md module rules, PR 1 |

## Open points for the reviewers

- Spec 008 is merged (PR 127); this plan uses its stop operation (REQ-SR-076), error codes
  (REQ-SR-037) and default stall timeout. Spec 009 is under review in PR 137; changes there to
  full 3D or to meshing held-stiff parts reach this plan before approval.
- The check job is a design choice not named in the spec (research R4): it keeps CAD work out
  of requests while still showing sharp corners before the start.
- Default time limits (research R12) are guesses until runs on staging are measured; the
  run-time estimate issue will replace them.
