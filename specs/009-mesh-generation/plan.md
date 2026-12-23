# Implementation Plan: Mesh Generation

**Branch**: `009-mesh-generation` | **Date**: 2026-12-18 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/009-mesh-generation/spec.md`

**Status**: Draft (not approved; PR #137 has changes requested)

## Summary

Generate a finite-element mesh for a ready setup as a background job, honouring each part's
`max_mesh_size_mm`, show per-part statistics and a 3D mesh preview in the existing Mesh step,
and mark the mesh out of date when mesh inputs change. The mesher is Netgen (ADR-013): each
part's half-plane section is meshed and revolved into hex8. Axisymmetric loads use the
platform sector angle (default 3°, at most 10°, ADR-014). A load more than 1° off the
axis, a part that is not a body of revolution, or a section that touches the axis is
refused (REQ-ME-013, REQ-ME-015). The
revolution check uses 0.05 mm on CAD surface samples plus a 1 % revolved-volume
comparison. Free tetrahedra and 180°/360° models are not used. After import take-over,
revolution analysis runs as job `geometry_revolution_analysis`, registered in
`simulation_setup` like `geometry_import` (REQ-ME-016). One active analysis job per
geometry; a dead job is a failed analysis. The start request does not parse CAD.
`geometry` does not import `jobs`. A load is along the axis within 1°. The sector angle
is at most 10°.
Held-stiff parts are solid
meshes like every other part (REQ-ME-006); ADR-014's rigid steel outlines belong to later
model generation, not this feature. Ownership follows spec 006. Progress and failure follow
the geometry-import pattern (spec 003).

Details: [research.md](research.md).

## Technical Context

**Language/Version**: Python 3.13 (backend); TypeScript strict, Angular 22 (frontend)

**Primary Dependencies**: existing FastAPI, Celery + Valkey, SQLAlchemy 2.0, Alembic,
Pydantic v2, structlog, Angular Material, three.js (ADR-008). **New**: `netgen-mesher`
(pinned exact version, ADR-013). CAD shapes for sections come from `geometry`'s public
surface / BREP already produced by the import path (ADR-007); Netgen is imported only in
one internal file (same pattern as `OCP` in `cad_kernel.py`).

**Storage**: PostgreSQL 17 (new `setup_mesh` / `setup_mesh_part` tables and stored
revolution fields on geometry — see [data-model.md](data-model.md); stored mesh and pending
generation kept apart); mesh binaries and a mesh-preview glTF under `STORAGE_DIR` in
`mesh/{generation_id}/`.

**Testing**: pytest (unit, contract, architecture, integration; e2e with compose);
coverage ≥ 70 %. Vitest ≥ 70 %. Playwright + axe. Reference case (Seating 1.0 / Housing 0.4 /
O-Ring 0.1 mm) must finish "ready" as a 3° sector within SC-001 on staging (Principle II).

**Target Platform**: Linux containers (Docker Compose, CI, staging VM). Netgen 6.2.2608
installs from the PyPI wheel on x86-64 and is built from source on Linux arm64 (#99, #128,
research R8).

**Project Type**: Web application (`backend/` + `frontend/`)

**Performance Goals**: start confirmed < 2 s (REQ-ME-003, SC-002); reference mesh "ready"
within 2 minutes on staging (SC-001); mesh view opens < 10 s on a typical office laptop
(SC-005).

**Constraints**: no long work in a request (job queue); synchronous DB in endpoints;
Problem Details; module boundaries; only `solver_adapter` may spawn processes (so Netgen
must run in-process in the worker — research R8); LGPL obligations for Netgen when
distributing images (ADR-013); no partner CAD in git.

**Scale/Scope**: tens of designers, hundreds of setups, few parts per setup; REQ-ME-001…067
plus REQ-ME-015 and REQ-ME-016; job types `mesh_generation` and
`geometry_revolution_analysis`; Mesh step UI extension; two migrations
(mesh tables, geometry revolution analysis); operator settings for limits and sector angle
(REQ-ME-067). Default `MESH_ELEMENT_LIMIT` is 3,000; after meshing the actual count is
checked against that limit.

No open NEEDS CLARIFICATION items. Decisions are in [research.md](research.md) (R1–R12).
Packaging (#99, #101) is recorded under [Risks](#risks-and-open-points).

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

Checked against constitution v1.1.0.

| # | Rule | Status | How this plan complies |
|---|------|--------|------------------------|
| I | Feature starts as a Spec Kit spec | ✅ Pass | [spec.md](spec.md), clarified 2026-12-09 and 2026-12-22, renumbered 009 on 2026-12-18 |
| I | EARS requirements with unique REQ-IDs | ✅ Pass | `REQ-ME-001` … `REQ-ME-067`, plus `REQ-ME-015` and `REQ-ME-016` |
| I | Commits, tests, PRs reference REQ-IDs | ✅ Pass (planned) | Test names start with `test_req_me_…` |
| I | Behaviour change updates the spec in the same PR | ✅ Pass | Spec 003 is unchanged here. Spec 010 still describes a full 3D tetrahedral mesh; T059 is the follow-up before that feature is implemented |
| II | Acceptance tests from EARS, written first | ✅ Pass (planned) | Per user story in tasks.md |
| II | Coverage ≥ 70 % | ✅ Pass | Existing CI gates |
| II | Reference-case test within tolerance | ✅ Pass | Spec Reference Case + SC-001; volume / edge / counts per REQ-ME-005, 007, 011 |
| III | Humans approve spec and plan | ⏳ Pending | Spec and plan are Draft until a human approves PR #137 |
| III | Independent reviewer; same-repo branch | ✅ Pass | `009-mesh-generation` in this repository |
| IV | AI features | N/A | None |
| V | Modular monolith | ✅ Pass | No new feature module; work lives in `simulation_setup` (+ Netgen import gate). Uses `geometry`, `jobs`, `identity` public surfaces only |
| V | FEBio only through solver adapter | ✅ Pass | No FEBio; meshing only |
| V | API-first OpenAPI | ✅ Pass | [contracts/openapi.yaml](contracts/openapi.yaml); regenerate `openapi.json` / `schema.d.ts` |
| TC | Python / TypeScript / Docker | ✅ Pass | |
| TC | No long work in a request | ✅ Pass | Job types `mesh_generation` and `geometry_revolution_analysis` |
| TC | Open-source commercial-use deps + ADR | ✅ Pass | ADR-013 (Netgen LGPL-2.1); ADR-014 for wedge idealisation decisions consumed here |
| WF | Protected main; green CI + approval | ✅ Pass (at PR time) | |

**Gate result (pre-research)**: PASS, with plan approval still pending.

**Re-check after Phase 1 design**: PASS. Design adds Netgen behind one internal import
contract, job types `mesh_generation` and `geometry_revolution_analysis`, tables under
`simulation_setup` plus stored revolution fields on geometry, and Mesh-step UI. No
Complexity Tracking rows. Packaging of Netgen on Linux (#99 / #101) follows spike #99 /
PR #128.

## Project Structure

### Documentation (this feature)

```text
specs/009-mesh-generation/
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
└── tasks.md                # Phase 2 (/speckit-tasks — not created here)
```

### Source Code (repository root)

```text
docs/adr/ADR-013-mesher.md
docs/adr/ADR-014-idealisation-and-model-generation.md
spikes/042-mesher-idealisation/          # reference scripts; not product code

backend/
├── pyproject.toml                       # + netgen-mesher pin; import-linter for netgen
├── migrations/versions/0013_setup_mesh.py
├── migrations/versions/0014_geometry_revolution.py
├── openapi.json                         # regenerated
└── src/febio_platform/
    ├── core/config.py                   # MESH_* settings (REQ-ME-067)
    ├── app/{main,worker}.py             # register mesh and revolution-analysis jobs
    └── simulation_setup/
        ├── __init__.py                  # public: start/delete/dismiss/mesh views
        ├── schemas.py / router.py
        └── internal/
            ├── mesh_job.py              # job type mesh_generation
            ├── mesh_service.py          # lock, ownership, state machine
            ├── mesh_repository.py
            ├── mesh_models.py           # setup_mesh, setup_mesh_part
            ├── mesher.py                # ONLY file that imports netgen
            ├── sector.py                # stored revolution / axis / sector choice
            ├── mesh_stats.py            # quality (scaled Jacobian), estimates
            └── mesh_preview.py          # surface edges → glTF for the viewer

frontend/
└── src/app/features/setups/
    ├── setup.store.ts                   # poll while generating; mesh state
    └── steps/mesh-step.*                # generate, stats, failure note, mesh view toggle

backend/tests/{unit,integration,contract}/
frontend/{e2e,src/**/*.spec.ts}
```

**Structure Decision**: Extend the existing web app. Meshing is owned by `simulation_setup`
(setup lifecycle, readiness gate, Mesh step). Netgen is isolated like OCP. No new top-level
feature module and no separate mesh-worker image for the OCCT clash (R8).

## Risks and open points

| ID | Risk | Mitigation |
|----|------|------------|
| #99 | No Linux arm64 wheel for `netgen-mesher`; emulated amd64 hangs at `import netgen` | Wheel on x86-64; source build of 6.2.2608 on arm64; platform marker so `uv sync` still works (#128) |
| #101 | Two OCCT builds in one Linux process | #128: wheel + CAD kernel in one process on a GitHub x86-64 runner. No separate mesh worker image for this clash. |
| ADR-013 | Steel mesh sizes unused in *solver* wedge | Out of scope here; this feature meshes steel as solids (R3). UI copy for solver path is #98 |
| ADR-013 | Finer sizes (e.g. 0.05 mm) unproven | Element estimate + limit (REQ-ME-012); readable failure / time limit |
| Licence | LGPL notices when distributing images | Follow ADR-013 when image build lands (#99) |

## Requirement-to-test traceability

| Area | REQ-IDs | Primary tests (planned) |
|------|---------|-------------------------|
| Start / job / ready | REQ-ME-001…004, 009…011 | integration `test_mesh_generation.py` |
| Sector / sizes / solids | REQ-ME-005…008, 013, 014, 015, 016 | unit sector + integration reference case |
| Failures / dismiss | REQ-ME-020…027, 013, 015, 016 | integration failure paths |
| Statistics / quality | REQ-ME-030…032 | unit `mesh_stats` + API |
| Preview | REQ-ME-040…044 | contract + frontend mesh-step / e2e |
| Stale / delete / duplicate | REQ-ME-050…058 | integration |
| Ownership / API / UI / logs | REQ-ME-060…067 | ownership_requests + contract + e2e |
| Staging time | SC-001 | recorded in tasks / staging notes like spec 005 |

## Delivery

Prefer one implementation PR series after a human approves the Draft spec, plan and tasks
(PR #137), split by user story if needed (US1 job+stats → US2 preview → US3 stale → US4
failures), closing #44.
